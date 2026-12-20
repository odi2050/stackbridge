import html
from pathlib import Path

from django.conf import settings
from django.contrib import messages
from django.core.paginator import Paginator
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.clickjacking import xframe_options_sameorigin
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from portal_integrations.bookstack import catalog_context, connection_action, positive_id, session_credentials
from services.converter import SUPPORTED
from stackportal.configuration import configured
from stackportal.access import module_view
from stackportal.jobs import JobError, submit
from stackportal.models import Job

from .conversion import MAX_FILES, safe_name
from .models import Document


@module_view
@require_http_methods(["GET", "POST"])
def index(request):
    if request.method == "POST":
        try:
            files = request.FILES.getlist("files")
            if not files or len(files) > MAX_FILES or sum(file.size for file in files) > settings.UPLOAD_LIMIT:
                raise JobError(f"Déposez 1 à {MAX_FILES} fichiers, pour un total de 100 Mo maximum.")
            names = [safe_name(file.name) for file in files]
            if any(Path(name).suffix.lower() not in SUPPORTED | {".zip"} for name in names):
                raise JobError("Un des formats sélectionnés n’est pas pris en charge.")
            return submit(request, "convert", "Conversion de documents",
                          {"names": names, "image_only": request.POST.get("image_only") == "on"}, files)
        except JobError as exc:
            messages.error(request, str(exc))
    page = Paginator(Document.objects.filter(owner=request.user).defer("original", "improved").order_by("-created"),
                     30).get_page(request.GET.get("page"))
    return render(request, "bridge/index.html", {"documents": page, "supported": ",".join(sorted(SUPPORTED | {".zip"}))})


@module_view
@require_GET
def batch(request, pk):
    documents = Document.objects.filter(owner=request.user, batch=pk).defer("original", "improved").order_by("name")
    if not documents:
        raise Http404
    return render(request, "bridge/batch.html", {"documents": documents})


@module_view
@require_http_methods(["GET", "POST"])
def document(request, pk):
    item = get_object_or_404(Document.objects.defer("original", "improved"), pk=pk, owner=request.user)
    has_ai = Document.objects.filter(pk=pk).exclude(improved="").exists()
    if request.method == "POST":
        connection = connection_action(request)
        if connection:
            return connection
        try:
            action = request.POST.get("action")
            if action == "improve":
                level = request.POST.get("level")
                feedback = request.POST.get("feedback", "").strip()
                if level not in {"light", "structure", "enrich"} or len(feedback) > 4000:
                    raise JobError("Réglages IA invalides.")
                return submit(request, "improve", f"Amélioration · {item.name}", {
                    "document": str(pk), "level": level, "feedback": feedback,
                })
            if action == "publish":
                version = request.POST.get("version")
                if version not in {"original", "ai"} or (version == "ai" and not has_ai):
                    raise JobError("Version à publier indisponible.")
                return submit(request, "publish", f"Publication · {item.name}", {
                    "document": str(pk), "version": version, "book_id": positive_id(request.POST.get("book_id")),
                    "credentials": session_credentials(request, "write"),
                })
            raise JobError("Action invalide.")
        except JobError as exc:
            messages.error(request, str(exc))
    version = request.GET.get("version", "original")
    if version != "ai" or not has_ai:
        version = "original"
    return render(request, "bridge/document.html", {
        "item": item, "version": version, "ai_level": configured("STACKPORTAL_BRIDGE_LEVEL", "structure"), "has_ai": has_ai,
        "publications": item.publications.order_by("-updated"), **catalog_context(request, "books", "write"),
    })


@module_view
@require_POST
def delete(request, pk):
    item = get_object_or_404(Document.objects.defer("original", "improved"), pk=pk, owner=request.user)
    if Job.objects.filter(owner=request.user, module="bridge", state__in=[Job.State.QUEUED, Job.State.RUNNING],
                          action__in=["improve", "publish"]).exists():
        messages.error(request, "Attendez la fin des traitements StackBridge avant de supprimer un document.")
        return redirect("bridge:document", pk=pk)
    item.delete()
    return redirect("bridge:atelier")


@module_view
@require_GET
@xframe_options_sameorigin
def preview(request, pk):
    item = get_object_or_404(Document, pk=pk, owner=request.user)
    version = request.GET.get("version", "original")
    content = item.improved if version == "ai" and item.improved else item.original
    response = HttpResponse(
        '<!doctype html><html lang="fr"><meta charset="utf-8"><title>Aperçu</title>'
        '<style>body{font:16px/1.5 system-ui;margin:1.25rem}img{max-width:100%;height:auto}td{padding:.3rem}</style>'
        f'<main><h1>{html.escape(item.name)}</h1>{content}</main></html>'
    )
    if request.GET.get("download") == "1":
        response["Content-Disposition"] = f'attachment; filename="stackbridge-{item.pk}.html"'
    return response
