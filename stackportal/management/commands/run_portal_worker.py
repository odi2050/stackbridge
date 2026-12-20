import fcntl
import json
import logging
import shutil
import uuid
import time
from datetime import timedelta

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import close_old_connections
from django.utils import timezone

from stackportal.access import available
from stackportal.jobs import JobError, cipher, finish
from stackportal.models import Job

logger = logging.getLogger(__name__)


def run_one():
    job = Job.objects.filter(state=Job.State.QUEUED).select_related("owner").order_by("created").first()
    if job is None:
        return False
    Job.objects.filter(pk=job.pk).update(state=Job.State.RUNNING, phase="Démarrage")
    try:
        module = available(job.owner).get(job.module)
        if module is None:
            raise JobError("Le module est indisponible ou vos droits ont changé.")
        payload = json.loads(cipher().decrypt(job.input_data.encode()))
        result = module.handler(job.action)(job, payload)
    except JobError as exc:
        finish(job, Job.State.FAILED, {"message": str(exc), **exc.result})
    except Exception:
        logger.exception("Échec du traitement %s", job.pk)
        finish(job, Job.State.FAILED, {"message": "Traitement interrompu. Consultez les journaux du processus de fond."})
    else:
        finish(job, Job.State.DONE, result)
    return True


def cleanup():
    Job.objects.filter(finished__lt=timezone.now() - timedelta(days=7)).delete()
    for extension in settings.EXTENSIONS:
        for command in getattr(extension, "MAINTENANCE", ()):
            try:
                call_command(command)
            except Exception:
                logger.exception("Échec de la maintenance %s", command)
    cutoff = time.time() - 24 * 60 * 60
    for directory in (settings.DATA_DIR / "job-input").glob("*"):
        try:
            identifier = uuid.UUID(directory.name)
            stale = directory.stat().st_mtime < cutoff
        except (ValueError, FileNotFoundError):
            continue
        if stale and not Job.objects.filter(pk=identifier, state__in=[Job.State.QUEUED, Job.State.RUNNING]).exists():
            shutil.rmtree(directory, ignore_errors=True)


class Command(BaseCommand):
    help = "Exécute les tâches du portail. Un seul processus de fond par volume."

    def add_arguments(self, parser):
        parser.add_argument("--once", action="store_true")

    def handle(self, *args, **options):
        with (settings.DATA_DIR / "worker.lock").open("a") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise CommandError("Un processus de fond utilise déjà ce volume.") from exc
            for job in Job.objects.filter(state=Job.State.RUNNING).iterator():
                finish(job, Job.State.FAILED, {"message": (
                    "La tâche a été interrompue au redémarrage. Vérifiez toute publication BookStack avant de relancer."
                )})
            heartbeat = settings.DATA_DIR / "worker.ready"
            next_cleanup = 0
            while True:
                close_old_connections()
                heartbeat.touch()
                if time.monotonic() >= next_cleanup:
                    cleanup()
                    next_cleanup = time.monotonic() + 3600
                ran = run_one()
                if options["once"]:
                    return
                if not ran:
                    time.sleep(1)
