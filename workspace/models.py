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
    expires_at = models.DateTimeField(null=True, blank=True, db_index=True)
    import_session = models.CharField(max_length=64, blank=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    class Meta:
        ordering = ["-updated_at"]
        permissions = [
            ("administer_stackbridge", "Administrer StackBridge"),
            ("use_import", "Utiliser l’import"),
            ("use_archive", "Consulter les documents conservés"),
            ("use_history", "Consulter l’historique des imports"),
            ("use_flow", "Utiliser StackFlow"),
            ("use_ai", "Utiliser StackAI"),
            ("use_collab", "Utiliser StackCollab"),
            ("use_learn", "Utiliser StackLearn"),
        ]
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
    graph = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name


class WorkflowRun(models.Model):
    workflow = models.ForeignKey(Workflow, on_delete=models.CASCADE)
    document = models.ForeignKey(Document, on_delete=models.CASCADE, null=True, blank=True)
    bookstack_page_id = models.PositiveBigIntegerField(null=True, blank=True)
    bookstack_instance = models.CharField(max_length=64, blank=True)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    steps = models.JSONField(default=list)
    graph = models.JSONField(default=dict, blank=True)
    current_node = models.CharField(max_length=40, blank=True)
    graph_state = models.CharField(max_length=12, default="waiting")
    execution_token = models.CharField(max_length=40, blank=True)
    execution_started = models.DateTimeField(null=True, blank=True)
    completed = models.PositiveIntegerField(default=0)
    events = models.JSONField(default=list)
    cancelled = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    @property
    def finished(self):
        return self.graph_state == "done" if self.graph else self.completed >= len(self.steps)

    @property
    def next_step(self):
        if self.graph:
            return next((node for node in self.graph.get("nodes", []) if node["id"] == self.current_node), None)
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
    can_edit = models.BooleanField(default=False)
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
    bookstack_page_id = models.PositiveBigIntegerField(null=True, blank=True)
    bookstack_instance = models.CharField(max_length=64, blank=True)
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


class DocumentIndex(models.Model):
    document = models.OneToOneField(Document, on_delete=models.CASCADE, related_name="rag_index")
    version = models.CharField(max_length=10)
    source_updated_at = models.DateTimeField()
    text_chars = models.PositiveIntegerField()
    indexed_chars = models.PositiveIntegerField()
    embedding_signature = models.CharField(max_length=64, blank=True)
    created_at = models.DateTimeField(auto_now=True)


class DocumentChunk(models.Model):
    index = models.ForeignKey(DocumentIndex, on_delete=models.CASCADE, related_name="chunks")
    position = models.PositiveIntegerField()
    text = models.TextField()
    embedding = models.JSONField(default=list, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["index", "position"], name="unique_rag_chunk_position")]


class RagAnswer(models.Model):
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    question = models.TextField()
    answer = models.TextField()
    retrieval_mode = models.CharField(max_length=24)
    created_at = models.DateTimeField(auto_now_add=True)


class RagCitation(models.Model):
    answer = models.ForeignKey(RagAnswer, on_delete=models.CASCADE, related_name="citations")
    document = models.ForeignKey(Document, on_delete=models.CASCADE, related_name="rag_citations")
    position = models.PositiveSmallIntegerField()
    chunk_number = models.PositiveIntegerField()
    source_version = models.CharField(max_length=10)
    excerpt = models.TextField()

    class Meta:
        ordering = ["position"]
        constraints = [models.UniqueConstraint(fields=["answer", "position"], name="unique_rag_citation_position")]


class CollaborativeDraft(models.Model):
    document = models.OneToOneField(Document, on_delete=models.CASCADE, related_name="collaborative_draft")
    content = models.TextField()
    revision = models.PositiveIntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)


class DraftRevision(models.Model):
    draft = models.ForeignKey(CollaborativeDraft, on_delete=models.CASCADE, related_name="history")
    revision = models.PositiveIntegerField()
    content = models.TextField()
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["draft", "revision"], name="unique_collab_revision")]
        ordering = ["-revision"]


class DraftPresence(models.Model):
    draft = models.ForeignKey(CollaborativeDraft, on_delete=models.CASCADE, related_name="presence")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    last_seen = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["draft", "user"], name="unique_draft_presence")]


from django.db.models.signals import pre_delete
from django.dispatch import receiver

@receiver(pre_delete, sender=Document)
def remove_derived_rag_answers(sender, instance, **kwargs):
    RagAnswer.objects.filter(citations__document=instance).delete()
