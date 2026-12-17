import json
from uuid import UUID
from django.contrib import messages
from django.db.models import Count
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods, require_POST
from services import rag_engine, document_ai, settings
from services.runtime import logger
from . import collaboration, rag
from .models import CollaborativeDraft, Document, DocumentIndex, DraftRevision, RagAnswer
from .module_views import module_access, shared_docs
from .sanitize import clean_html
import markdown
import html


@module_access("ai")
@require_http_methods(["GET", "POST"])
def rag_workspace(request):
    if request.method == "POST":
        action = request.POST.get("action")
        if action in {"index", "remove_index"}:
            try:
                identifier = UUID(request.POST.get("document", ""))
            except ValueError:
                raise Http404
            doc = get_object_or_404(Document, pk=identifier, owner=request.user)
            try:
                if action == "remove_index":
                    DocumentIndex.objects.filter(document=doc).delete()
                    messages.success(request, "Index supprimé.")
                else:
                    record = rag.index_document(request.user, doc.pk, request.POST.get("version", "original"))
                    messages.success(request, "Document indexé : " + ("mode hybride avec embeddings." if record.embedding_signature else "mode lexical (BM25)."))
            except ValueError as exc:
                messages.error(request, str(exc))
            except Exception:
                logger.exception("RAG indexing failed actor=%s", request.user.pk)
                messages.error(request, "Indexation indisponible. Vérifiez le journal.")
        elif action == "index_selected":
            try:
                ids = {UUID(i) for i in request.POST.getlist("documents")}
                if not 1 <= len(ids) <= 5 or Document.objects.filter(pk__in=ids, owner=request.user).count() != len(ids):
                    raise ValueError("Sélectionnez 1 à 5 documents accessibles.")
                done = 0
                for identifier in ids:
                    try:
                        rag.index_document(request.user, identifier, "original")
                        done += 1
                    except Exception:
                        logger.exception("Bulk RAG indexing failed document=%s", identifier)
                messages.success(request, f"{done}/{len(ids)} documents indexés.")
            except ValueError as exc:
                messages.error(request, str(exc))
        elif action == "ask":
            ids = request.POST.getlist("documents")
            if len(ids) != len(set(ids)) or len(ids) > rag_engine.MAX_DOCUMENTS:
                messages.error(request, "Sélectionnez au maximum 20 documents distincts.")
            else:
                try:
                    result = rag.ask(request.user, [UUID(i) for i in ids], request.POST.get("question", ""))
                    return redirect("stackai_rag_result", pk=result.pk)
                except (ValueError, TypeError) as exc:
                    messages.error(request, str(exc))
                except Exception:
                    logger.exception("RAG query failed actor=%s", request.user.pk)
                    messages.error(request, "Question indisponible. Vérifiez le modèle IA et les index.")
        elif action == "delete_answer":
            val = request.POST.get("answer", "")
            if val.isdigit():
                RagAnswer.objects.filter(owner=request.user, pk=val).delete()
        else:
            raise Http404
        return redirect("stackai_rag")
    documents = Document.objects.filter(owner=request.user).defer("original_html", "ai_html", "revisions").select_related("rag_index").annotate(chunk_count=Count("rag_index__chunks")).order_by("-updated_at")[:100]
    docs = []
    for doc in documents:
        idx = getattr(doc, "rag_index", None)
        docs.append({"doc": doc, "index": idx, "fresh": bool(idx and idx.source_updated_at == doc.updated_at)})
    answers = RagAnswer.objects.filter(owner=request.user).order_by("-created_at")[:30]
    try:
        embeddings = rag_engine.embedding_config(settings.load())
        embedding_enabled = bool(embeddings)
    except ValueError:
        embedding_enabled = False
    return render(request, "modules/rag.html", {"docs": docs, "answers": answers, "embedding_enabled": embedding_enabled})


@module_access("ai")
@require_http_methods(["GET"])
def rag_result(request, pk):
    answer = get_object_or_404(RagAnswer.objects.prefetch_related("citations__document"), pk=pk, owner=request.user)
    return render(request, "modules/rag_result.html", {"answer": answer})


@module_access("collab")
@require_http_methods(["GET", "POST"])
def draft_editor(request, key):
    doc = get_object_or_404(shared_docs(request.user), pk=key)
    owner = doc.owner_id == request.user.pk
    draft = CollaborativeDraft.objects.filter(document=doc).first()
    if request.method == "POST":
        if not owner:
            raise Http404
        action = request.POST.get("action")
        if action == "create":
            try:
                content = document_ai.plain_text(doc.ai_html if doc.preferred_version == "ai" and doc.ai_html else doc.original_html)
                collaboration.create_draft(doc, request.user, content)
                messages.success(request, "Brouillon créé sans modifier le document source.")
            except ValueError as exc:
                messages.error(request, str(exc))
                return redirect("stackcollab_doc", key=key)
        elif action in {"export", "restore"} and draft:
            try:
                expected = int(request.POST.get("revision", ""))
                if draft.revision != expected:
                    raise collaboration.RevisionConflict("Le brouillon a changé. Rechargez avant de continuer.")
                if action == "restore":
                    previous = get_object_or_404(DraftRevision, draft=draft, revision=request.POST.get("restore_revision"))
                    collaboration.update_draft(draft.pk, request.user, expected, previous.content, allow_merge=False)
                    messages.success(request, "Révision restaurée dans un nouvel état du brouillon.")
                else:
                    # An explicit new document leaves the original rich HTML untouched.
                    content = clean_html(markdown.markdown(html.escape(draft.content), extensions=["fenced_code", "tables"]))
                    newdoc = Document.objects.create(owner=request.user, title=(doc.title + " — version collaborative")[:255],
                        source_name="version-collaborative.md", original_html=content, size_bytes=len(draft.content.encode("utf-8")),
                        metadata={"source": "stackcollab", "document": str(doc.pk), "revision": draft.revision})
                    messages.success(request, "Une nouvelle version a été créée dans Mes documents.")
                    return redirect(f"{reverse('home')}?document={newdoc.pk}#review")
            except (ValueError, collaboration.RevisionConflict) as exc:
                messages.error(request, str(exc))
        else:
            raise Http404
        return redirect("stackcollab_editor", key=key)
    if not draft:
        raise Http404
    can_edit = owner or doc.shares.filter(recipient=request.user, can_edit=True).exists()
    history = draft.history.defer("content").select_related("author")[:20] if owner else []
    return render(request, "modules/collab_editor.html", {"doc": doc, "draft": draft, "can_edit": can_edit,
                  "is_owner": owner, "history": history, "initial": {"revision": draft.revision, "text": draft.content}})


@module_access("collab")
@require_POST
def draft_sync(request, key):
    doc = get_object_or_404(shared_docs(request.user), pk=key)
    draft = get_object_or_404(CollaborativeDraft, document=doc)
    can_edit = doc.owner_id == request.user.pk or doc.shares.filter(recipient=request.user, can_edit=True).exists()
    try:
        payload = json.loads(request.body)
        if not isinstance(payload, dict):
            raise ValueError("Requête invalide.")
        if "text" in payload:
            if not can_edit:
                return JsonResponse({"success": False, "error": "Accès en lecture seule."}, status=403)
            draft = collaboration.update_draft(draft.pk, request.user, payload.get("revision"), payload["text"])
        presence = collaboration.heartbeat(draft, request.user)
        result = {"success": True, "revision": draft.revision, "people": presence, "can_edit": can_edit}
        if "text" in payload or payload.get("revision") != draft.revision:
            result["text"] = draft.content
        return JsonResponse(result)
    except collaboration.RevisionConflict as exc:
        # Never disclose a new revision to someone whose access was revoked during the request.
        if not shared_docs(request.user).filter(pk=doc.pk).exists():
            raise Http404
        draft.refresh_from_db()
        return JsonResponse({"success": False, "conflict": True, "error": str(exc),
                             "revision": draft.revision, "text": draft.content}, status=409)
    except PermissionError:
        return JsonResponse({"success": False, "error": "Accès d'édition retiré."}, status=403)
    except (ValueError, TypeError, json.JSONDecodeError):
        return JsonResponse({"success": False, "error": "Requête ou taille du brouillon invalide."}, status=400)
