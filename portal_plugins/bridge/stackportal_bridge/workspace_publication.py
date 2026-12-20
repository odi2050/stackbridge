"""Keep V2's page and chapter workflow, with resumable gallery publication."""
from hashlib import sha256

from bs4 import BeautifulSoup
from portal_integrations.bookstack import BookStack
from services import bookstack
from workspace.views import tls_verify_value

from .models import WorkspacePublication
from .publishing import publish_content


def publish_page(connection, document, content, book_id, chapter_id, event, report):
    url = connection["url"].rstrip("/")
    token = (connection["token_id"], connection["token_secret"])
    if not BeautifulSoup(content, "html.parser").select_one('img[src^="data:"]'):
        return bookstack.create_page(url, *token, document.title, content,
                                     book_id=book_id if not chapter_id else None, chapter_id=chapter_id)
    placement = {"chapter_id": chapter_id} if chapter_id else {"book_id": book_id}
    publication, _ = WorkspacePublication.objects.get_or_create(
        document=document, instance=url, book_id=book_id, chapter_id=chapter_id or 0, version=event.version,
        snapshot=sha256(content.encode()).hexdigest(),
    )
    client = BookStack(*token, url, tls_verify_value())
    try:
        return publish_content(content, document.title, placement, publication, client, report)
    finally:
        if publication.page_id:
            event.page_id = str(publication.page_id)
            event.save(update_fields=["page_id"])
