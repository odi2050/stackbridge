"""Run StackBridge's original API operations on the portal's worker."""
import json
from contextlib import ExitStack
from types import SimpleNamespace

from django.core.files.uploadedfile import UploadedFile
from django.http import HttpRequest, JsonResponse
from django.urls import reverse
from django.utils.datastructures import MultiValueDict
from django.views.decorators.http import require_GET, require_POST

from config import MAX_UPLOAD_MB
from stackportal.jobs import JobError, enqueue, job_directory, phase
from stackportal.models import Job
from workspace import views
from workspace.access import can_access


def queue(request, action, label, *, files=(), data=None, key=None):
    if not can_access(request.user, "import"):
        return views.error("Droit d’import requis.", 403)
    if not request.session.session_key:
        request.session.save()
    payload = {
        "session": request.session.session_key, "data": data or {},
        "key": str(key) if key else None, "names": [file.name for file in files],
    }
    try:
        job = enqueue(request, "bridge", action, label, payload, files, reuse=False)
    except JobError as exc:
        return views.error(str(exc), 409)
    return JsonResponse({"success": True, "job_url": reverse("bridge-job-status", args=[job.pk])}, status=202)


@views.api_access
@require_POST
def queue_analysis(request):
    files = request.FILES.getlist("files")
    if not files or len(files) > 2000 or sum(file.size for file in files) > MAX_UPLOAD_MB * 1024 * 1024:
        return views.error("Aucun fichier ou limite d’import dépassée.", 413)
    data = {field: request.POST.getlist(field) for field in ("relative_paths", "structure_mode", "structure", "image_only")}
    return queue(request, "workspace-analyze", "Conversion StackBridge", files=files, data=data)


def queue_json(request, action, label, key=None):
    try:
        data = views.body(request)
    except (ValueError, TypeError):
        return views.error("Objet JSON attendu.")
    if key and not views.get_doc(request, key):
        return views.error("Document introuvable.", 404)
    return queue(request, action, label, data=data, key=key)


@views.api_access
@require_POST
def queue_publication(request):
    return queue_json(request, "workspace-publish", "Publication BookStack")


@views.api_access
@require_POST
def queue_improvement(request, key):
    return queue_json(request, "workspace-ai", "Amélioration IA", key)


@views.api_access
@require_POST
def queue_revision(request, key):
    return queue_json(request, "workspace-revise", "Révision IA", key)


@views.api_access
@require_GET
def status(request, pk):
    job = Job.objects.filter(pk=pk, owner=request.user, module="bridge", action__startswith="workspace-").first()
    if not job:
        return views.error("Traitement introuvable.", 404)
    if job.state in (Job.State.QUEUED, Job.State.RUNNING):
        return JsonResponse({"state": job.state, "phase": job.phase}, status=202)
    if "response" in job.result:
        return JsonResponse(job.result["response"], status=job.result["status"])
    if job.state == Job.State.FAILED:
        return views.error(job.result.get("message", "Traitement interrompu."), 409)
    return views.error("Résultat indisponible.", 409)


def execute(job, payload, operation):
    request = HttpRequest()
    request.method = "POST"
    request.user = job.owner
    request.session = SimpleNamespace(session_key=payload["session"])
    request._body = json.dumps(payload["data"]).encode()
    phase(job, job.label)
    with ExitStack() as opened:
        files = []
        for index, name in enumerate(payload["names"]):
            source = job_directory(job.pk) / str(index)
            stream = opened.enter_context(source.open("rb"))
            files.append(UploadedFile(stream, name=name, size=source.stat().st_size))
        request.FILES = MultiValueDict({"files": files})
        request.POST = MultiValueDict(payload["data"] if job.action == "workspace-analyze" else {})
        request.bridge_phase = lambda label: phase(job, label)
        if job.action == "workspace-analyze":
            from services.converter import convert
            from stackportal.configuration import configured
            from .conversion import configure_ocr, convert_file

            configure_ocr()
            language = configured("OCR_LANG", "fra+eng")
            if request.POST.get("image_only") == "true":
                request.bridge_convert = lambda filename: convert_file(filename, True, language, request.bridge_phase)
            else:
                request.bridge_convert = lambda filename: convert(filename, language, progress=request.bridge_phase)
        if job.action == "workspace-publish":
            from .workspace_publication import publish_page
            request.bridge_publish = publish_page
        response = operation(request, key=payload["key"]) if payload["key"] else operation(request)
    result = json.loads(response.content)
    payload = {"response": result, "status": response.status_code}
    if response.status_code >= 400:
        raise JobError(result.get("message", "Traitement interrompu."), result=payload)
    return payload


def handler(operation):
    def run(job, payload):
        return execute(job, payload, operation)
    return run


HANDLERS = {
    "workspace-analyze": handler(views.analyze), "workspace-publish": handler(views.publish),
    "workspace-ai": handler(views.ai), "workspace-revise": handler(views.revise_ai),
}
