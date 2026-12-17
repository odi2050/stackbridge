"""Persistent index and permission-scoped retrieval across private documents."""
from django.db import transaction
from django.db.models import F
from services import rag_engine, document_ai, settings
from services.runtime import logger
from .models import Document, DocumentIndex, DocumentChunk, RagAnswer, RagCitation


def index_document(user, doc_id, version):
    doc = Document.objects.get(pk=doc_id, owner=user)
    if version not in {"original", "ai"} or (version == "ai" and not doc.ai_html):
        raise ValueError("Version indisponible.")
    text = document_ai.plain_text(doc.ai_html if version == "ai" else doc.original_html)
    chunks = rag_engine.chunk_text(text)
    if not chunks:
        raise ValueError("Aucun texte exploitable.")
    config = settings.load()
    signature = ""
    vectors = []
    try:
        cfg = rag_engine.embedding_config(config)
        if cfg:
            vectors = rag_engine.embeddings(chunks, cfg)
            signature = cfg.signature
    except Exception:
        logger.warning("Semantic indexing unavailable document=%s; lexical fallback", doc.pk, exc_info=True)
    # An edit during indexing invalidates this snapshot. No partial index is committed.
    with transaction.atomic():
        if not Document.objects.filter(pk=doc.pk, owner=user, updated_at=doc.updated_at).exists():
            raise ValueError("Le document a changé pendant l'indexation.")
        record, _ = DocumentIndex.objects.update_or_create(document=doc, defaults={
            "version": version, "source_updated_at": doc.updated_at, "text_chars": len(text),
            "indexed_chars": min(len(text), rag_engine.MAX_TEXT), "embedding_signature": signature,
        })
        record.chunks.all().delete()
        DocumentChunk.objects.bulk_create([DocumentChunk(index=record, position=i + 1, text=chunk,
            embedding=vectors[i] if signature else []) for i, chunk in enumerate(chunks)])
    return record


def fresh_indexes(user, doc_ids):
    return DocumentIndex.objects.filter(document__owner=user, document_id__in=doc_ids,
                                        source_updated_at=F("document__updated_at"))


def ask(user, doc_ids, question):
    question = question.strip()
    if not 1 <= len(question) <= 1000 or not 1 <= len(doc_ids) <= rag_engine.MAX_DOCUMENTS:
        raise ValueError("Sélectionnez des documents et une question de 1 à 1 000 caractères.")
    if Document.objects.filter(pk__in=doc_ids, owner=user).count() != len(set(doc_ids)):
        raise ValueError("Document inaccessible.")
    indexes = list(fresh_indexes(user, doc_ids).values_list("pk", "document_id", "source_updated_at", "created_at", "version"))
    if len(indexes) != len(set(doc_ids)):
        raise ValueError("Indexez ou actualisez tous les documents sélectionnés.")
    config = settings.load()
    vector, signature = None, ""
    try:
        cfg = rag_engine.embedding_config(config)
        if cfg and DocumentIndex.objects.filter(pk__in=[i[0] for i in indexes], embedding_signature=cfg.signature).exists():
            vector = rag_engine.embeddings([question], cfg)[0]
            signature = cfg.signature
    except Exception:
        logger.warning("Semantic query unavailable; lexical fallback", exc_info=True)
    chunks = DocumentChunk.objects.filter(index_id__in=[i[0] for i in indexes], index__document__owner=user).select_related("index__document").defer("index__document__original_html", "index__document__ai_html", "index__document__revisions", "index__document__metadata").order_by("pk")
    if vector is None:
        chunks = chunks.defer("embedding")
    candidates = ((c.pk, c.index.document.title, c.text, c.embedding if vector else [], c.index.embedding_signature)
                  for c in chunks.iterator(chunk_size=40))
    ranked, mode = rag_engine.rank(question, candidates, vector, signature)
    if not ranked:
        return RagAnswer.objects.create(owner=user, question=question, answer="Aucun extrait pertinent trouvé dans les documents sélectionnés.", retrieval_mode=mode)
    by_id = chunks.in_bulk(ranked)
    budget = rag_engine.context_budget(config, question)
    selected, per_document, used = [], {}, 0
    first, rest, seen = [], [], set()
    for identifier in ranked:
        chunk = by_id.get(identifier)
        if not chunk:
            continue
        doc_id = chunk.index.document_id
        (rest if doc_id in seen else first).append(identifier)
        seen.add(doc_id)
    for identifier in first + rest:
        chunk = by_id.get(identifier)
        if not chunk:
            continue
        doc = chunk.index.document
        # Promote diversity while retaining ranking; two passages per source.
        if per_document.get(doc.pk, 0) >= 2:
            continue
        remaining = budget - used - len(doc.title) - 70
        if remaining < 120:
            break
        excerpt = chunk.text[:remaining]
        selected.append({"document": doc, "title": doc.title, "position": chunk.position,
                         "text": excerpt, "version": chunk.index.version})
        used += len(excerpt) + len(doc.title) + 70
        per_document[doc.pk] = per_document.get(doc.pk, 0) + 1
        if len(selected) >= 8:
            break
    if not selected:
        raise ValueError("Budget de contexte insuffisant.")
    answer = rag_engine.generate(config, question, selected)
    # Reject results computed against a changed corpus.
    with transaction.atomic():
        if any(not DocumentIndex.objects.filter(pk=idx, document_id=doc_id, document__owner=user,
                    source_updated_at=updated, document__updated_at=updated, created_at=timestamp, version=version).exists() for idx, doc_id, updated, timestamp, version in indexes):
            raise ValueError("L'index a changé pendant la recherche.")
        result = RagAnswer.objects.create(owner=user, question=question, answer=answer, retrieval_mode=mode)
        RagCitation.objects.bulk_create([RagCitation(answer=result, document=item["document"], position=i + 1,
            chunk_number=item["position"], source_version=item["version"], excerpt=item["text"]) for i, item in enumerate(selected)])
    return result
