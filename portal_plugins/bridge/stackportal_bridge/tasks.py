from pathlib import Path

from django.conf import settings
from django.db import transaction

from portal_integrations.bookstack import BookStack
from portal_integrations.provider import config
from services.ai import improve
from stackportal.configuration import configured
from stackportal.jobs import JobError, job_directory, phase
from workspace.sanitize import clean_html

from .conversion import convert_stream, sources
from .models import Document
from .publishing import publish


def convert_batch(job, payload):
    converted, problems = [], []
    total_bytes = 0
    for name, stream in sources(job_directory(job.pk), payload["names"], settings.UPLOAD_LIMIT):
        phase(job, f"Conversion · {name}")
        try:
            content, metadata = convert_stream(
                name, stream, payload["image_only"], configured("OCR_LANG", "fra+eng"),
                lambda step: phase(job, f"{name} · {step}"),
            )
            sanitized = clean_html(content)
            total_bytes += len(sanitized.encode())
            if total_bytes > settings.UPLOAD_LIMIT:
                raise JobError("Le résultat de conversion dépasse 100 Mo. Divisez le lot.")
        except (JobError, OSError, ValueError, RuntimeError) as exc:
            detail = str(exc) if isinstance(exc, JobError) else "fichier illisible ou format invalide"
            problems.append(f"{name} · {detail}")
            continue
        converted.append(Document(owner=job.owner, batch=job.pk, name=Path(name).stem[:255],
                                  original=sanitized, metadata=metadata))
    if not converted:
        raise JobError("Aucun document converti. " + (problems[0] if problems else "Vérifiez les fichiers."))
    with transaction.atomic():
        Document.objects.bulk_create(converted)
    return {
        "message": f"{len(converted)} document(s) converti(s). " + (
            f"{len(problems)} en échec. " + " / ".join(problems[:5]) if problems else ""
        ),
        "route": "batch", "kwargs": {"pk": str(job.pk)}, "link_label": "Ouvrir les documents",
    }


def improve_document(job, payload):
    document = Document.objects.filter(pk=payload["document"], owner=job.owner).first()
    if document is None:
        raise JobError("Document introuvable.")
    cfg = config()
    phase(job, "Reformulation du document par le modèle")
    result = improve(document.original, cfg["ai_url"], cfg["ai_model"], cfg["ai_api_key"],
                     payload["level"], chunk_tokens=cfg["ai_chunk_tokens"], feedback=payload["feedback"])
    if not Document.objects.filter(pk=document.pk, owner=job.owner).update(improved=clean_html(result)):
        raise JobError("Le document a été supprimé pendant le traitement.")
    return {"message": "Version IA disponible. Les images d’origine restent dans la version originale.",
            "route": "document", "kwargs": {"pk": str(document.pk)}}


def publish_document(job, payload):
    document = Document.objects.filter(pk=payload["document"], owner=job.owner).first()
    if document is None:
        raise JobError("Document introuvable.")
    page_id = publish(document, payload["version"], payload["book_id"], BookStack(*payload["credentials"]),
                      lambda label: phase(job, label))
    return {"message": f"Page BookStack {page_id} publiée.", "route": "document",
            "kwargs": {"pk": str(document.pk)}, "link_label": "Voir la publication"}


HANDLERS = {"convert": convert_batch, "improve": improve_document, "publish": publish_document}

from .workspace_jobs import HANDLERS as WORKSPACE_HANDLERS

HANDLERS.update(WORKSPACE_HANDLERS)
