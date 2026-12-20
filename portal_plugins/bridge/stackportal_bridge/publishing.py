import base64
import binascii
import hashlib
import io
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup
from PIL import Image

from portal_integrations.bookstack import BookStackError, base_url, positive_id
from stackportal.jobs import JobError

MIMES = {"PNG": ("png", "image/png"), "JPEG": ("jpg", "image/jpeg"),
         "GIF": ("gif", "image/gif"), "WEBP": ("webp", "image/webp")}
PLACEHOLDER = "<p>Import StackBridge en cours.</p>"


def gallery_file(tag, index):
    try:
        encoded = tag["src"].split(",", 1)[1]
        data = base64.b64decode("".join(encoded.split()), validate=True)
        if len(data) > 48_000_000:
            raise JobError(f"Image {index} trop volumineuse pour la galerie BookStack.")
        with Image.open(io.BytesIO(data)) as image:
            if image.width * image.height > 30_000_000:
                raise JobError(f"Image {index} trop volumineuse.")
            if image.format in MIMES:
                extension, mime = MIMES[image.format]
                image.verify()
            else:
                extension, mime = MIMES["PNG"]
                with io.BytesIO() as output:
                    image.convert("RGB").save(output, "PNG")
                    data = output.getvalue()
        return f"stackbridge-{index}.{extension}", data, mime
    except (IndexError, KeyError, OSError, binascii.Error, Image.DecompressionBombError) as exc:
        raise JobError(f"Image {index} illisible.") from exc


def public_image_url(raw, instance):
    if not isinstance(raw, str) or not raw or any(char.isspace() or ord(char) < 32 for char in raw):
        raise JobError("URL d’image BookStack absente ou invalide.")
    url = urljoin(instance + "/", raw)
    parsed = urlsplit(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username:
        raise JobError("URL d’image BookStack invalide.")
    return url


def remote_step(publication, step, operation, apply):
    publication.pending = step
    publication.save(update_fields=["pending", "updated"])
    try:
        response = operation()
    except BookStackError as exc:
        if exc.definitive:
            publication.pending = ""
            publication.save(update_fields=["pending", "updated"])
        raise
    fields = apply(response)
    publication.pending = ""
    publication.save(update_fields=[*fields, "pending", "updated"])
    return response


def publish(document, version, book_id, client, report):
    content = document.improved if version == "ai" else document.original
    if not content:
        raise JobError("La version choisie n’est pas disponible.")
    snapshot = hashlib.sha256(content.encode()).hexdigest()
    publication, _ = document.publications.get_or_create(
        instance=base_url(), book_id=book_id, version=version, snapshot=snapshot,
    )
    return publish_content(content, document.name, {"book_id": book_id}, publication, client, report)["id"]


def publish_content(content, title, placement, publication, client, report):
    soup = BeautifulSoup(content, "html.parser")
    tags = soup.select('img[src^="data:"]')
    if publication.pending:
        raise JobError("Une requête BookStack a un résultat incertain. Vérifiez la publication et son étape avant de retenter.")
    if publication.completed:
        return {"id": publication.page_id}

    # Decode and check all local images before creating a page.
    for index, tag in enumerate(tags, 1):
        gallery_file(tag, index)

    def record_page(result):
        publication.page_id = positive_id(result.get("id"))
        if not tags:
            publication.completed = True
        return ["page_id", "completed"]

    page = {"id": publication.page_id}
    if publication.page_id is None:
        report("Création de la page BookStack")
        page = remote_step(publication, "création de page",
                    lambda: client.request("POST", "pages", json={
                        **placement, "name": title, "html": PLACEHOLDER if tags else content,
                    }), record_page)

    for index, tag in enumerate(tags, 1):
        if index > len(publication.images):
            report(f"Téléversement de l’image {index}/{len(tags)}")
            filename, data, mime = gallery_file(tag, index)

            def record_image(result):
                publication.images.append(public_image_url(result.get("url") or result.get("path"), publication.instance))
                return ["images"]

            remote_step(publication, f"image {index}",
                        lambda: client.upload_image(publication.page_id, index, filename, data, mime), record_image)
        tag["src"] = publication.images[index - 1]

    if tags:
        report("Finalisation de la page BookStack")

        def mark_completed(result):
            publication.completed = True
            return ["completed"]

        remote_step(publication, "mise à jour de la page", lambda: client.request(
            "PUT", f"pages/{publication.page_id}", json={"html": str(soup)},
        ), mark_completed)
    return page
