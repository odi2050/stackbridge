from hashlib import sha256

from django.db import transaction

from portal_integrations.bookstack import BookStack, base_url
from portal_integrations.sources import read_sources
from services import document_ai, rag_engine
from stackportal.jobs import JobError, phase

from .models import Collection, IndexedSource

MAX_SOURCES = 20


def digest(value):
    return sha256(value.encode()).hexdigest()


def index_values(content):
    text = document_ai.plain_text(content)[:rag_engine.MAX_TEXT]
    return {"fingerprint": digest(text), "passages": rag_engine.chunk_text(text)}


def add_sources(job, payload):
    collection = Collection.objects.filter(pk=payload["collection"], owner=job.owner).first()
    if not collection:
        raise JobError("Collection introuvable.")
    phase(job, "Chargement et découpage des sources")
    records, skipped = {}, 0
    for source in read_sources(job, payload):
        indexed = index_values(source["html"])
        if not indexed["passages"]:
            skipped += 1
            continue
        page_id = source["id"] if source["url"] else None
        identity = source["url"] if page_id else f'{source["name"]}:{indexed["fingerprint"]}'
        records[digest(identity)] = {
            "title": source["name"][:255], "source_url": source["url"], "page_id": page_id, **indexed,
        }
    if not records:
        raise JobError("Aucun document ne contient de texte exploitable.")
    with transaction.atomic():
        existing = set(collection.sources.values_list("key", flat=True))
        if len(existing | records.keys()) > MAX_SOURCES:
            raise JobError(f"Une collection est limitée à {MAX_SOURCES} sources.")
        for key, values in records.items():
            collection.sources.update_or_create(key=key, defaults=values)
    message = f"{len(records)} source(s) indexée(s)."
    if skipped:
        message += f" {skipped} source(s) sans texte ignorée(s)."
    return {"message": message, "route": "collection", "kwargs": {"pk": str(collection.pk)}}


def current_passages(job, identifier, credentials):
    collection = Collection.objects.filter(pk=identifier, owner=job.owner).first()
    if not collection:
        raise JobError("Collection introuvable.")
    sources = []
    for source in collection.sources.all():
        title = source.title
        passages = source.passages
        if source.page_id:
            if source.source_url != f"{base_url()}/link/{source.page_id}":
                raise JobError("Une source appartient à une autre instance BookStack. Retirez-la ou réindexez-la.")
            if not credentials:
                raise JobError("Connectez un jeton BookStack disposant d’un accès aux pages de la collection.")
            # A revoked source aborts the query before cached excerpts can leave the portal.
            record = BookStack(*credentials).page(source.page_id)
            title = record["name"][:255]
            indexed = index_values(record["html"])
            if indexed["fingerprint"] != source.fingerprint or title != source.title:
                source.title = title
                source.fingerprint = indexed["fingerprint"]
                source.passages = indexed["passages"]
                source.save(update_fields=["title", "fingerprint", "passages", "updated"])
            passages = indexed["passages"]
        sources.append({"name": title, "passages": passages, "url": source.source_url})
    if not sources:
        raise JobError("La collection ne contient aucune source.")
    return sources
