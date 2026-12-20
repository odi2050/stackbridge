import uuid

from django.conf import settings
from django.db import models


class Collection(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    name = models.CharField(max_length=120)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]


class IndexedSource(models.Model):
    collection = models.ForeignKey(Collection, on_delete=models.CASCADE, related_name="sources")
    key = models.CharField(max_length=64)
    title = models.CharField(max_length=255)
    source_url = models.URLField(max_length=600, blank=True)
    page_id = models.PositiveBigIntegerField(null=True)
    fingerprint = models.CharField(max_length=64)
    passages = models.JSONField(default=list)
    updated = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["title"]
        constraints = [models.UniqueConstraint(fields=["collection", "key"], name="unique_source_in_collection")]
