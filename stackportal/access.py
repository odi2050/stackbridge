from functools import wraps

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.http import Http404

from .models import ModuleAccess


def available(user):
    if not user.is_authenticated or not user.is_active:
        return {}
    if user.is_staff:
        return settings.MODULES
    memberships = set(user.groups.values_list("pk", flat=True))
    restrictions = {rule.slug: {group.pk for group in rule.groups.all()}
                    for rule in ModuleAccess.objects.prefetch_related("groups")}
    return {slug: module for slug, module in settings.MODULES.items()
            if not restrictions.get(slug) or memberships.intersection(restrictions[slug])}


def module_view(view):
    @login_required
    @wraps(view)
    def checked(request, *args, **kwargs):
        if request.resolver_match.namespace not in available(request.user):
            raise Http404
        return view(request, *args, **kwargs)
    return checked
