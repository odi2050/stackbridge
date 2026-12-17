import uuid
from django.conf import settings
from django.db import models

class Document(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="documents")
    title = models.CharField(max_length=255)
    source_name = models.CharField(max_length=1024)
    chapter = models.CharField(max_length=255, blank=True)
    metadata = models.JSONField(default=dict)
    original_html = models.TextField()
    ai_html = models.TextField(blank=True)
    revisions = models.JSONField(default=list)
    size_bytes = models.PositiveBigIntegerField(default=0)
    preferred_version = models.CharField(max_length=10, default="original", choices=[("original", "Originale"), ("ai", "IA")])
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    class Meta:
        ordering = ["-updated_at"]
        indexes = [models.Index(fields=["owner", "-updated_at"])]
    def __str__(self):
        return self.title

class ImportEvent(models.Model):
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="imports")
    document = models.ForeignKey(Document, on_delete=models.SET_NULL, null=True, blank=True, related_name="imports")
    title = models.CharField(max_length=255)
    book_id = models.PositiveBigIntegerField()
    page_id = models.CharField(max_length=80, blank=True)
    version = models.CharField(max_length=10)
    status = models.CharField(max_length=12, choices=[("success", "Publié"), ("failed", "Échec"), ("pending", "En cours")])
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["owner", "-created_at"])]
