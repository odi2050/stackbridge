from django.shortcuts import render
from django.urls import reverse
from django.views.decorators.http import require_http_methods
from requests import RequestException

from services import document_ai, rag_engine, settings
from services.runtime import logger
from workspace.access import feature_access
from workspace.bookstack_source import SourceError, catalog, connection_action, current_source, positive_id


def answer_from_pages(pages, question, cfg):
    chunks = {}
    for page in pages:
        for index, content in enumerate(rag_engine.chunk_text(document_ai.plain_text(page["html"])), 1):
            chunks[(page["id"], index)] = {
                "title": page["name"], "position": index, "text": content, "url": page["url"],
            }
    candidates = [(key, row["title"], row["text"], [], "") for key, row in chunks.items()]
    ranked, _ = rag_engine.rank(question, candidates)
    try:
        embedding = rag_engine.embedding_config(cfg)
        if embedding and candidates:
            first_passages = [key for key, *_ in candidates if key[1] <= 3]
            shortlist = list(dict.fromkeys(ranked + first_passages))[:60]
            vectors = rag_engine.embeddings([question] + [chunks[key]["text"] for key in shortlist], embedding)
            semantic = [(key, chunks[key]["title"], chunks[key]["text"], vector, embedding.signature)
                        for key, vector in zip(shortlist, vectors[1:])]
            ranked, _ = rag_engine.rank(question, semantic, vectors[0], embedding.signature)
    except (ValueError, KeyError, RequestException):
        logger.warning("StackAI embeddings unavailable; keeping lexical results")
    if not ranked:
        raise SourceError("Aucun passage correspondant dans les pages sélectionnées.")
    budget = rag_engine.context_budget(cfg, question)
    passages = []
    for key in ranked:
        row = chunks[key]
        cost = len(row["title"]) + 40
        if budget - cost < 120 or len(passages) >= 8:
            break
        excerpt = row["text"][:budget - cost]
        passages.append({**row, "text": excerpt})
        budget -= cost + len(excerpt)
    if not passages:
        raise SourceError("Contexte insuffisant pour interroger ces pages.")
    return rag_engine.generate(cfg, question, passages), passages


@feature_access("ai")
@require_http_methods(["GET", "POST"])
def index(request):
    if request.method == "POST":
        connection = connection_action(request, "stackai")
        if connection:
            return connection
    context = {**catalog(request), "catalog_url": reverse("stackai")}
    if request.method == "POST":
        try:
            source = current_source(request)
            identifiers = list(dict.fromkeys(positive_id(value) for value in request.POST.getlist("pages")))
            action = request.POST.get("action")
            question = request.POST.get("question", "").strip()
            if action not in document_ai.TASKS or not 1 <= len(identifiers) <= 10:
                raise SourceError("Sélectionnez une à dix pages et une action.")
            if action != "question" and len(identifiers) != 1:
                raise SourceError("Sélectionnez une page pour un résumé ou des mots-clés.")
            if action == "question" and not 1 <= len(question) <= 500:
                raise SourceError("Saisissez une question de 1 à 500 caractères.")
            pages = [source.page(value) for value in identifiers]
            cfg = settings.load()
            if action == "question":
                context["answer"], context["citations"] = answer_from_pages(pages, question, cfg)
            else:
                result, scope = document_ai.analyze(pages[0]["html"], action, "", cfg)
                context.update(answer=result, scope=scope, citations=[{"title": pages[0]["name"], "url": pages[0]["url"]}])
            context["question"] = question
            context["selected"] = identifiers
        except (ValueError, RequestException, KeyError) as exc:
            logger.warning("StackAI request failed actor=%s error_type=%s", request.user.pk, type(exc).__name__)
            context["error"] = str(exc) if isinstance(exc, SourceError) else "Analyse indisponible. Vérifiez la configuration IA et le contenu des pages."
    return render(request, "bookstack_ai.html", context)
