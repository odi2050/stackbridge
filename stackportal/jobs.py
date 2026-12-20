import json
import shutil
import uuid
from base64 import urlsafe_b64encode
from hashlib import sha256

from cryptography.fernet import Fernet
from django.conf import settings
from django.contrib import messages
from django.db import IntegrityError
from django.shortcuts import redirect
from django.utils import timezone

from .models import Job


class JobError(ValueError):
    """A message safe to display to the person who submitted the task."""

    def __init__(self, message, *, result=None):
        super().__init__(message)
        self.result = result or {}


def cipher():
    return Fernet(urlsafe_b64encode(sha256(("stackportal-jobs:" + settings.SECRET_KEY).encode()).digest()))


def job_directory(identifier):
    return settings.DATA_DIR / "job-input" / str(identifier)


def enqueue(request, module, action, label, params, files=(), *, reuse=True):
    identifier = uuid.uuid4()
    directory = job_directory(identifier)
    try:
        if files:
            directory.mkdir(mode=0o700, parents=True, exist_ok=False)
            for index, file in enumerate(files):
                with (directory / str(index)).open("xb") as target:
                    for part in file.chunks():
                        target.write(part)
        job = Job.objects.create(id=identifier, owner=request.user, module=module, action=action,
                                 label=label, input_data=cipher().encrypt(json.dumps(params).encode()).decode())
    except IntegrityError:
        shutil.rmtree(directory, ignore_errors=True)
        existing = Job.objects.filter(owner=request.user, module=module, action=action,
                                      state__in=[Job.State.QUEUED, Job.State.RUNNING]).first()
        if existing is None or not reuse:
            raise JobError("Un traitement de ce type est déjà en cours. Consultez l’activité avant de relancer.")
        return existing
    except Exception:
        shutil.rmtree(directory, ignore_errors=True)
        raise
    return job


def submit(request, action, label, params, files=()):
    try:
        job = enqueue(request, request.resolver_match.namespace, action, label, params, files)
    except JobError as exc:
        messages.info(request, str(exc))
        return redirect("portal-jobs")
    return redirect("portal-job", pk=job.pk)


def phase(job, label):
    Job.objects.filter(pk=job.pk, state=Job.State.RUNNING).update(phase=label[:200])


def finish(job, state, result):
    Job.objects.filter(pk=job.pk).update(state=state, result=result, finished=timezone.now(), input_data="", phase="")
    shutil.rmtree(job_directory(job.pk), ignore_errors=True)
