from datetime import timedelta

from django.db.models import Q
from django.utils import timezone

from .models import Document

TEMPORARY_LIFETIME = timedelta(hours=24)


def temporary_expiry(config):
    return None if config["retain_documents"] else timezone.now() + TEMPORARY_LIFETIME


def archived(config):
    query = Q(expires_at__isnull=True)
    days = int(config["retention_days"])
    if days:
        query &= Q(created_at__gt=timezone.now() - timedelta(days=days))
    return query if config["retain_documents"] else Q(pk__in=[])


def expired(config):
    now = timezone.now()
    query = Q(expires_at__lte=now)
    days = int(config["retention_days"])
    if days:
        query |= Q(expires_at__isnull=True, created_at__lte=now - timedelta(days=days))
    return Document.objects.filter(query)
