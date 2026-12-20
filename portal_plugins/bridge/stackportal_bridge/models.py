import uuid

from django.conf import settings
from django.db import models


class Document(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    batch = models.UUIDField(db_index=True)
    name = models.CharField(max_length=255)
    original = models.TextField()
    improved = models.TextField(blank=True)
    metadata = models.JSONField(default=dict)
    created = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name


class Publication(models.Model):
    document = models.ForeignKey(Document, on_delete=models.CASCADE, related_name="publications")
    instance = models.CharField(max_length=500)
    book_id = models.PositiveBigIntegerField()
    version = models.CharField(max_length=8)
    snapshot = models.CharField(max_length=64)
    page_id = models.PositiveBigIntegerField(null=True)
    images = models.JSONField(default=list)
    pending = models.CharField(max_length=60, blank=True)
    completed = models.BooleanField(default=False)
    updated = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["document", "instance", "book_id", "version", "snapshot"],
                                               name="unique_bridge_publication")]


class WorkspacePublication(models.Model):
    document = models.ForeignKey("workspace.Document", on_delete=models.CASCADE)
    instance = models.CharField(max_length=500)
    book_id = models.PositiveBigIntegerField()
    chapter_id = models.PositiveBigIntegerField(default=0)
    version = models.CharField(max_length=8)
    snapshot = models.CharField(max_length=64)
    page_id = models.PositiveBigIntegerField(null=True)
    images = models.JSONField(default=list)
    pending = models.CharField(max_length=60, blank=True)
    completed = models.BooleanField(default=False)
    updated = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["document", "instance", "book_id", "chapter_id", "version", "snapshot"],
                                               name="unique_workspace_publication")]
