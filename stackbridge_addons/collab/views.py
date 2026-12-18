from django.contrib import messages
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods

from services.document_ai import plain_text
from workspace.access import feature_access
from workspace.bookstack_source import SourceError, catalog, connection_action, current_source


def comments_as_text(comments, depth=0):
    if depth > 25:
        return []
    output = []
    for node in comments:
        item = node.get("comment", node)
        author = item.get("created_by") or item.get("createdBy")
        output.append({
            "author": author.get("name", "") if isinstance(author, dict) else "",
            "text": plain_text(item.get("html") or ""),
            "created": item.get("created_at"),
            "local_id": item["local_id"],
            "depth": depth,
        })
        output.extend(comments_as_text(node.get("children") or node.get("replies") or [], depth + 1))
    return output


@feature_access("collab")
@require_http_methods(["GET", "POST"])
def index(request):
    if request.method == "POST":
        connection = connection_action(request, "stackcollab")
        if connection:
            return connection
    context = {**catalog(request), "catalog_url": reverse("stackcollab")}
    identifier = request.GET.get("page")
    if identifier:
        try:
            source = current_source(request)
            page = source.page(identifier)
            if request.method == "POST":
                text = request.POST.get("text", "").strip()
                if not 1 <= len(text) <= 4000:
                    raise SourceError("Saisissez un commentaire de 1 à 4 000 caractères.")
                source.add_comment(page["id"], text, request.POST.get("reply_to"))
                messages.success(request, "Commentaire publié dans BookStack.")
                return redirect(f"{reverse('stackcollab')}?page={page['id']}")
            threads = page.get("comments") or {}
            context.update(page=page, active=comments_as_text(threads.get("active", [])),
                           archived=comments_as_text(threads.get("archived", [])),
                           preview=plain_text(page.get("html") or "")[:12000])
        except SourceError as exc:
            context["error"] = str(exc)
    return render(request, "bookstack_collab.html", context)
