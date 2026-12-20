import logging

from requests import RequestException

from portal_integrations.provider import config
from portal_integrations.sources import read_sources
from services import document_ai, rag_engine
from stackportal.jobs import JobError, phase

from .collections import add_sources, current_passages

logger = logging.getLogger(__name__)


def retrieve(question, sources, cfg):
    passages = {}
    for number, source in enumerate(sources):
        chunks = source.get("passages")
        if chunks is None:
            chunks = rag_engine.chunk_text(document_ai.plain_text(source["html"]))
        for position, excerpt in enumerate(chunks, 1):
            passages[number, position] = {
                "title": source["name"], "position": position, "text": excerpt, "url": source["url"],
            }
    candidates = [(key, row["title"], row["text"], [], "") for key, row in passages.items()]
    ranked, method = rag_engine.rank(question, candidates)
    try:
        embedding = rag_engine.embedding_config(cfg)
        if embedding and candidates:
            first = (key for key, *_ in candidates if key[1] <= 3)
            shortlist = list(dict.fromkeys([*ranked, *first]))[:60]
            vectors = rag_engine.embeddings([question, *(passages[key]["text"] for key in shortlist)], embedding)
            semantic = [(key, passages[key]["title"], passages[key]["text"], vector, embedding.signature)
                        for key, vector in zip(shortlist, vectors[1:])]
            ranked, method = rag_engine.rank(question, semantic, vectors[0], embedding.signature)
    except (ValueError, KeyError, RequestException):
        logger.warning("Embeddings StackAI indisponibles, recherche lexicale conservée")
    budget = rag_engine.context_budget(cfg, question)
    selected = []
    for key in ranked:
        row = passages[key]
        cost = len(row["title"]) + 45
        if budget - cost < 120 or len(selected) == 8:
            break
        excerpt = row["text"][:budget - cost]
        selected.append({**row, "text": excerpt})
        budget -= cost + len(excerpt)
    return selected, method


def analyze(job, payload):
    cfg = config()
    phase(job, "Chargement des sources")
    if payload.get("collection"):
        sources = current_passages(job, payload["collection"], payload.get("credentials"))
    else:
        sources = read_sources(job, payload)
    action = payload["action"]
    question = payload["question"]
    phase(job, "Sélection des passages")
    if action == "question":
        citations, strategy = retrieve(question, sources, cfg)
        scope = "Recherche hybride" if strategy == "hybrid" else "Recherche lexicale"
        if not citations:
            return {"message": "Aucun passage correspondant dans les sources sélectionnées.", "route": "index"}
        phase(job, "Génération de la réponse")
        answer = rag_engine.generate(cfg, question, citations)
    else:
        source = sources[0]
        if not document_ai.plain_text(source["html"]):
            raise JobError("Aucun texte exploitable dans cette source.")
        phase(job, "Analyse par le modèle")
        answer, scope = document_ai.analyze(source["html"], action, "", cfg)
        citations = [{"title": source["name"], "url": source["url"]}]
    return {"message": "Analyse disponible.", "route": "result", "kwargs": {"pk": str(job.pk)},
            "question": question, "answer": answer, "scope": scope, "citations": citations}


HANDLERS = {"analyze": analyze, "index_sources": add_sources}
