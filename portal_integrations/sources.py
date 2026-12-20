import html
from pathlib import Path

from stackportal.jobs import JobError, job_directory
from .bookstack import BookStack, base_url, positive_id, session_credentials

MAX_TEXT_FILE = 2 * 1024 * 1024


def source_input(request, *, max_items):
    values = request.POST.getlist("pages") + request.POST.get("page_ids", "").replace(",", " ").split()
    ids = list(dict.fromkeys(positive_id(value) for value in values))
    files = request.FILES.getlist("files")
    if not 1 <= len(ids) + len(files) <= max_items:
        raise JobError(f"Sélectionnez entre 1 et {max_items} sources.")
    if any(Path(file.name).suffix.lower() not in {".txt", ".md", ".markdown"} or file.size > MAX_TEXT_FILE for file in files):
        raise JobError("Fichiers acceptés : TXT ou Markdown, 2 Mo maximum par fichier.")
    return {
        "pages": ids, "files": [file.name[:255] for file in files],
        "credentials": session_credentials(request, "read") if ids else [],
    }, files


def read_sources(job, payload):
    sources = []
    if payload["pages"]:
        client = BookStack(*payload["credentials"])
        for identifier in payload["pages"]:
            record = client.page(identifier)
            sources.append({"id": identifier, "name": record["name"], "html": record["html"],
                            "url": f"{base_url()}/link/{identifier}"})
    for index, name in enumerate(payload["files"]):
        try:
            value = (job_directory(job.pk) / str(index)).read_text(encoding="utf-8-sig")
        except UnicodeDecodeError as exc:
            raise JobError(f"Enregistrez le fichier « {name} » au format UTF-8.") from exc
        sources.append({"id": f"file-{index}", "name": name, "html": f"<pre>{html.escape(value)}</pre>", "url": ""})
    return sources
