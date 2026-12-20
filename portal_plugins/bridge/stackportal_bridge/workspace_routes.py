from functools import wraps

from django.http import Http404
from django.urls import URLPattern, path, reverse

from stackbridge.urls import urlpatterns as original_patterns
from stackportal.access import available
from workspace.context import identity as original_identity
from workspace.middleware import AdministrationMiddleware

from . import workspace_jobs


def identity(request):
    if not getattr(request.resolver_match, "func", None) or not getattr(request.resolver_match.func, "bridge_workspace", False):
        return {}
    return {**original_identity(request), "bridge_base": reverse("home").rstrip("/"), "portal_workspace": True}


def secured(view):
    @wraps(view)
    def wrapped(request, *args, **kwargs):
        if request.user.is_authenticated and "bridge" not in available(request.user):
            raise Http404
        return AdministrationMiddleware(lambda active: view(active, *args, **kwargs))(request)
    wrapped.bridge_workspace = True
    return wrapped


background = {
    "api/analyze": workspace_jobs.queue_analysis,
    "api/import": workspace_jobs.queue_publication,
    "api/ai/<uuid:key>": workspace_jobs.queue_improvement,
    "api/ai/<uuid:key>/revise": workspace_jobs.queue_revision,
}
urlpatterns = [
    path(str(route.pattern), secured(background.get(str(route.pattern), route.callback)), name=route.name)
    for route in original_patterns if isinstance(route, URLPattern)
]
urlpatterns.append(path("api/jobs/<uuid:pk>", secured(workspace_jobs.status), name="bridge-job-status"))
