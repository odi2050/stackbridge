from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from portal_integrations.bookstack import catalog_context, connection_action, session_credentials
from portal_integrations.sources import source_input
from stackportal.access import module_view
from stackportal.jobs import JobError, submit
from stackportal.models import Job

from .collections import MAX_SOURCES
from .models import Collection


@module_view
@require_http_methods(["GET", "POST"])
def index(request):
    if request.method == "POST":
        connection = connection_action(request)
        if connection:
            return connection
        try:
            action = request.POST.get("action")
            question = request.POST.get("question", "").strip()
            if action == "new_collection":
                name = request.POST.get("name", "").strip()
                if not 1 <= len(name) <= 120:
                    raise JobError("Indiquez un nom de collection de 1 à 120 caractères.")
                collection = Collection.objects.create(owner=request.user, name=name)
                return redirect("ai:collection", pk=collection.pk)
            if action not in {"summary", "keywords", "question"}:
                raise JobError("Choisissez une action.")
            if action == "question" and not 1 <= len(question) <= 500:
                raise JobError("Saisissez une question de 1 à 500 caractères.")
            payload, files = source_input(request, max_items=10 if action == "question" else 1)
            payload.update(action=action, question=question if action == "question" else "")
            return submit(request, "analyze", "Analyse documentaire StackAI", payload, files)
        except JobError as exc:
            messages.error(request, str(exc))
    recent = Job.objects.filter(owner=request.user, module="ai", state=Job.State.DONE).defer("input_data", "result")[:10]
    return render(request, "ai/index.html", {"jobs": recent, "collections": Collection.objects.filter(owner=request.user),
                                                   **catalog_context(request, "pages", "read")})


@module_view
@require_GET
def result(request, pk):
    job = get_object_or_404(Job, pk=pk, owner=request.user, module="ai", state=Job.State.DONE)
    return render(request, "ai/result.html", {"analysis": job.result})


@module_view
@require_http_methods(["GET", "POST"])
def collection(request, pk):
    item = get_object_or_404(Collection, pk=pk, owner=request.user)
    if request.method == "POST":
        connection = connection_action(request)
        if connection:
            return connection
        try:
            action = request.POST.get("action")
            if action == "add":
                payload, files = source_input(request, max_items=10)
                payload["collection"] = str(pk)
                return submit(request, "index_sources", f"Indexation · {item.name}", payload, files)
            if action == "question":
                question = request.POST.get("question", "").strip()
                if not 1 <= len(question) <= 500:
                    raise JobError("Saisissez une question de 1 à 500 caractères.")
                credentials = session_credentials(request, "read") if item.sources.filter(page_id__isnull=False).exists() else []
                return submit(request, "analyze", f"Question · {item.name}", {
                    "collection": str(pk), "action": "question", "question": question, "credentials": credentials,
                })
            raise JobError("Action invalide.")
        except JobError as exc:
            messages.error(request, str(exc))
    return render(request, "ai/collection.html", {
        "collection": item, "sources": item.sources.defer("passages"), "max_sources": MAX_SOURCES,
        **catalog_context(request, "pages", "read"),
    })


@module_view
@require_POST
def delete_collection(request, pk):
    get_object_or_404(Collection, pk=pk, owner=request.user).delete()
    return redirect("ai:index")


@module_view
@require_POST
def remove_source(request, pk, source_pk):
    item = get_object_or_404(Collection, pk=pk, owner=request.user)
    get_object_or_404(item.sources, pk=source_pk).delete()
    return redirect("ai:collection", pk=pk)
