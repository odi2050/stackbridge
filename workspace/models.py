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

class Workflow(models.Model):
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    name = models.CharField(max_length=150)
    steps = models.JSONField(default=list)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name


class WorkflowRun(models.Model):
    workflow = models.ForeignKey(Workflow, on_delete=models.CASCADE)
    document = models.ForeignKey(Document, on_delete=models.CASCADE)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    steps = models.JSONField(default=list)
    completed = models.PositiveIntegerField(default=0)
    events = models.JSONField(default=list)
    cancelled = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    @property
    def finished(self):
        return self.completed >= len(self.steps)

    @property
    def next_step(self):
        return self.steps[self.completed] if not self.finished else None


class DocumentAnalysis(models.Model):
    TASKS = [("summary", "Résumé"), ("keywords", "Mots-clés"), ("question", "Question sur le document")]
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    document = models.ForeignKey(Document, on_delete=models.CASCADE)
    task = models.CharField(max_length=16, choices=TASKS)
    question = models.CharField(max_length=500, blank=True)
    source_version = models.CharField(max_length=10)
    result = models.TextField()
    scope = models.CharField(max_length=255)
    created_at = models.DateTimeField(auto_now_add=True)


class DocumentShare(models.Model):
    document = models.ForeignKey(Document, on_delete=models.CASCADE, related_name="shares")
    recipient = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="shared_documents")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["document", "recipient"], name="one_share_per_recipient")]


class DocumentComment(models.Model):
    document = models.ForeignKey(Document, on_delete=models.CASCADE, related_name="comments")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    text = models.TextField()
    resolved = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)


class Course(models.Model):
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    title = models.CharField(max_length=150)
    lesson = models.TextField()
    questions = models.JSONField(default=list)
    published = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.title


class QuizAttempt(models.Model):
    course = models.ForeignKey(Course, on_delete=models.CASCADE)
    learner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    score = models.PositiveSmallIntegerField()
    total = models.PositiveSmallIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)
