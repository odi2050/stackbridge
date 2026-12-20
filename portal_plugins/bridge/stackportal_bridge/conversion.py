import base64
import io
import os
import shutil
import tempfile
import zipfile
from pathlib import Path, PurePosixPath

import pymupdf
from PIL import Image, ImageOps

from services.converter import SUPPORTED, convert
from stackportal.jobs import JobError

MAX_FILES = 100
MAX_PDF_PAGES = 150


def safe_name(name):
    path = PurePosixPath(name.replace("\\", "/"))
    if path.is_absolute() or ".." in path.parts or not path.name or len(str(path)) > 255:
        raise JobError("Nom de fichier invalide dans le transfert.")
    return str(path)


def convert_file(path, image_only, lang, report):
    suffix = Path(path).suffix.lower()
    if suffix == ".pdf":
        with pymupdf.open(path) as document:
            if document.needs_pass or not 1 <= document.page_count <= MAX_PDF_PAGES:
                raise JobError(f"Le PDF doit être déverrouillé et contenir 1 à {MAX_PDF_PAGES} pages.")
            if image_only:
                pages = []
                for number, page in enumerate(document, 1):
                    report(f"Rendu de la page {number}/{document.page_count}")
                    zoom = min(2, 2200 / max(page.rect.width, page.rect.height))
                    image = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False)
                    encoded = base64.b64encode(image.tobytes("png")).decode()
                    pages.append(f'<p><img src="data:image/png;base64,{encoded}" alt="Page {number}"></p>')
                return "".join(pages), {"images": len(pages), "pages": len(pages), "ocr": False, "warnings": []}
            if any(max(page.rect.width, page.rect.height) > 2500 for page in document):
                raise JobError("PDF de grand format. Relancez la conversion en mode images uniquement.")
    if image_only and suffix in {".png", ".jpg", ".jpeg", ".webp"}:
        with Image.open(path) as source:
            if source.width * source.height > 30_000_000:
                raise JobError("Image trop volumineuse.")
            with io.BytesIO() as output:
                ImageOps.exif_transpose(source).convert("RGB").save(output, "PNG")
                raw = output.getvalue()
        encoded = base64.b64encode(raw).decode()
        return f'<p><img src="data:image/png;base64,{encoded}" alt="Image du document"></p>', {
            "images": 1, "ocr": False, "warnings": [],
        }
    # The optional image ships its own OCR executable and language files.
    ocr_bin = Path(__file__).resolve().parent.parent / "ocr" / "bin"
    if ocr_bin.is_dir() and str(ocr_bin) not in os.get_exec_path():
        os.environ["PATH"] = str(ocr_bin) + os.pathsep + os.environ.get("PATH", os.defpath)
    return convert(path, lang, progress=report)


def sources(directory, filenames, limit):
    remaining = limit
    count = 0
    for index, name in enumerate(filenames):
        path = directory / str(index)
        with path.open("rb") as stream:
            if Path(name).suffix.lower() == ".zip":
                try:
                    with zipfile.ZipFile(stream) as archive:
                        for member in archive.infolist():
                            if member.is_dir() or Path(member.filename).suffix.lower() not in SUPPORTED:
                                continue
                            remaining -= member.file_size
                            count += 1
                            if remaining < 0 or count > MAX_FILES or member.flag_bits & 1:
                                raise JobError("Archive chiffrée ou limite de taille ou de nombre de fichiers dépassée.")
                            with archive.open(member) as content:
                                yield safe_name(member.filename), content
                except zipfile.BadZipFile as exc:
                    raise JobError("Archive ZIP invalide.") from exc
            else:
                remaining -= path.stat().st_size
                count += 1
                if remaining < 0 or count > MAX_FILES:
                    raise JobError("Limite de taille ou de nombre de fichiers dépassée.")
                yield safe_name(name), stream


def convert_stream(name, stream, image_only, lang, report):
    with tempfile.NamedTemporaryFile(suffix=Path(name).suffix.lower()) as source:
        shutil.copyfileobj(stream, source)
        source.flush()
        return convert_file(source.name, image_only, lang, report)
