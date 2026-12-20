import time

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_GET, require_http_methods

from .access import available
from .models import Job, PortalPolicy, Preferences


def navigation(request):
    return {"portal_modules": available(request.user).values()}


@login_required
@require_GET
def start(request):
    policy = PortalPolicy.objects.filter(pk=1).first()
    personal = Preferences.objects.filter(user=request.user).first()
    allowed = available(request.user)
    if personal and personal.landing == "portal":
        return redirect("portal-home")
    for choice in (personal.landing if personal else "", policy.landing if policy else ""):
        if choice in allowed:
            return redirect(f"{choice}:index")
    return redirect("portal-home")


@login_required
@require_GET
def home(request):
    return render(request, "portal/home.html", {"jobs": request.user.job_set.all()[:5]})


@login_required
@require_http_methods(["GET", "POST"])
def preferences(request):
    modules = available(request.user)
    personal, _ = Preferences.objects.get_or_create(user=request.user)
    policy = PortalPolicy.objects.filter(pk=1).first()
    if request.method == "POST":
        value = request.POST.get("landing", "")
        if value not in {*modules, "", "portal"}:
            return HttpResponse("Application indisponible.", status=400)
        if request.POST.get("scope") == "global":
            if not request.user.is_staff:
                return HttpResponse(status=403)
            PortalPolicy.objects.update_or_create(pk=1, defaults={"landing": value})
        else:
            personal.landing = value
            personal.save(update_fields=["landing"])
        messages.success(request, "Préférence enregistrée.")
        return redirect("portal-preferences")
    return render(request, "portal/preferences.html", {"personal": personal, "policy": policy})


@login_required
@require_GET
def jobs(request):
    page = Paginator(request.user.job_set.all(), 25).get_page(request.GET.get("page"))
    return render(request, "portal/jobs.html", {"page": page})


@login_required
@require_GET
def job_detail(request, pk):
    job = get_object_or_404(Job, pk=pk, owner=request.user)
    module = available(request.user).get(job.module)
    label = job.phase
    if job.state == Job.State.QUEUED and not Job.objects.filter(state=Job.State.RUNNING).exists():
        try:
            online = time.time() - (settings.DATA_DIR / "worker.ready").stat().st_mtime < 15
        except FileNotFoundError:
            online = False
        if not online:
            label = "En attente du processus de fond."
    if request.GET.get("status") == "1":
        return JsonResponse({"state": job.state, "label": job.get_state_display(), "phase": label})
    result_url = ""
    if module and job.result.get("route"):
        result_url = reverse(f"{module.slug}:{job.result['route']}", kwargs=job.result.get("kwargs"))
    return render(request, "portal/job.html", {"job": job, "phase": label, "result_url": result_url})


@require_GET
def health(request):
    return JsonResponse({"status": "ok"})
