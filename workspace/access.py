from functools import wraps

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.http import Http404

MODULES = ("flow", "ai", "collab", "learn")
CORE = ("import", "archive", "history")


def can_access(user, feature, config=None):
    if not user.is_authenticated:
        return False
    if feature in MODULES:
        if feature not in settings.STACKBRIDGE_MODULES:
            return False
        if settings.STACKBRIDGE_LEGACY_TOOLS:
            return True
    else:
        if config is None:
            from services.settings import load
            config = load()
        if not config.get("restrict_core"):
            return True
    return user.is_staff or user.has_perm(f"workspace.use_{feature}")


def feature_access(feature):
    def decorate(view):
        @login_required
        @wraps(view)
        def wrapper(request, *args, **kwargs):
            if not can_access(request.user, feature):
                raise Http404
            return view(request, *args, **kwargs)
        return wrapper
    return decorate
