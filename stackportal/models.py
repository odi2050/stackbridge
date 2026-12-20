import uuid

from django.conf import settings
from django.contrib.auth.models import Group
from django.db import models


class Preferences(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    landing = models.CharField(max_length=45, blank=True)


class PortalPolicy(models.Model):
    landing = models.CharField(max_length=45, blank=True)


class ModuleAccess(models.Model):
    slug = models.CharField(max_length=40, unique=True)
    groups = models.ManyToManyField(Group, blank=True)


class Job(models.Model):
    class State(models.TextChoices):
        QUEUED = "queued", "En attente"
        RUNNING = "running", "En cours"
        DONE = "done", "Terminé"
        FAILED = "failed", "Échec"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    module = models.CharField(max_length=40)
    action = models.CharField(max_length=40)
    label = models.CharField(max_length=120)
    state = models.CharField(max_length=8, choices=State, default=State.QUEUED)
    input_data = models.TextField(blank=True)
    phase = models.CharField(max_length=200, blank=True)
    result = models.JSONField(default=dict)
    created = models.DateTimeField(auto_now_add=True)
    finished = models.DateTimeField(null=True)

    class Meta:
        ordering = ["-created"]
        indexes = [models.Index(fields=["state", "created"])]
        constraints = [
            models.UniqueConstraint(fields=["owner", "module", "action"],
                                    condition=models.Q(state__in=["queued", "running"]),
                                    name="one_active_job_per_action"),
        ]


class IntegrationSetting(models.Model):
    key = models.CharField(max_length=100, primary_key=True)
    value = models.TextField()
