"""Optional, authenticated tools sharing StackBridge's Django accounts and documents."""
from functools import wraps
import json
from django.conf import settings as django_settings
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_http_methods, require_POST
from services import settings, document_ai
from services.runtime import logger
from .models import Course, Document, DocumentAnalysis, DocumentComment, DocumentShare, QuizAttempt, Workflow, WorkflowRun
from stackbridge_addons.flow import graph as workflow_graph
from .module_forms import AnalysisForm, CourseForm, RunForm, WorkflowForm


def module_access(name):
    def decorate(view):
        @login_required
        @wraps(view)
        def wrapper(request, *args, **kwargs):
            if name not in django_settings.STACKBRIDGE_MODULES:
                raise Http404
            return view(request, *args, **kwargs)
        return wrapper
    return decorate


def create_analysis(user, doc, task, version="original", question=""):
    content = doc.ai_html if version == "ai" else doc.original_html
    result, scope = document_ai.analyze(content, task, question, settings.load())
    return DocumentAnalysis.objects.create(owner=user, document=doc, task=task, source_version=version, question=question, result=result, scope=scope)


@module_access("flow")
@require_http_methods(["GET", "POST"])
def flow(request):
    action = request.POST.get("action")
    form = WorkflowForm(request.POST if action == "create" else None)
    run_form = RunForm(request.POST if action == "start" else None, user=request.user)
    if request.method == "POST":
        if action == "create" and form.is_valid():
            Workflow.objects.create(owner=request.user, **form.cleaned_data)
            messages.success(request, "Workflow enregistré.")
            return redirect("stackflow")
        if action == "start" and run_form.is_valid():
            w = run_form.cleaned_data["workflow"]
            if w.graph:
                try:
                    workflow_graph.start_run(request.user, w, run_form.cleaned_data["document"])
                except ValueError as exc:
                    messages.error(request, str(exc))
                    return redirect("stackflow")
            else:
                WorkflowRun.objects.create(owner=request.user, workflow=w, document=run_form.cleaned_data["document"], steps=w.steps)
            messages.success(request, "Workflow démarré.")
            return redirect("stackflow")
    return render(request, "modules/flow.html", {"form": form, "run_form": run_form,
        "workflows": Workflow.objects.filter(owner=request.user).order_by("-created_at")[:50],
        "runs": WorkflowRun.objects.filter(owner=request.user, document__owner=request.user).select_related("workflow", "document").defer("document__original_html", "document__ai_html", "document__revisions").order_by("-created_at")[:50]})


@module_access("flow")
@require_http_methods(["GET", "POST"])
def flow_builder(request, pk=None):
    workflow = get_object_or_404(Workflow, pk=pk, owner=request.user) if pk else None
    graph = workflow.graph if workflow and workflow.graph else workflow_graph.template_graph(workflow.steps if workflow else [])
    name = workflow.name if workflow else "Nouveau workflow"
    error = ""
    if request.method == "POST":
        name = request.POST.get("name", "").strip()
        raw = request.POST.get("graph", "")
        try:
            if len(raw) > 60000 or not 1 <= len(name) <= 150:
                raise ValueError("Nom ou taille du workflow invalide.")
            parsed = json.loads(raw)
            graph = workflow_graph.validate_graph(parsed)
            if workflow:
                workflow.name, workflow.graph = name, graph
                workflow.save(update_fields=["name", "graph"])
            else:
                workflow = Workflow.objects.create(owner=request.user, name=name, graph=graph)
            messages.success(request, "Workflow visuel enregistré.")
            return redirect("stackflow")
        except (ValueError, TypeError) as exc:
            error = str(exc)
            # Preserve submitted editing state only if structurally representable by the browser.
            if isinstance(locals().get("parsed"), dict) and isinstance(parsed.get("nodes"), list) and isinstance(parsed.get("edges"), list):
                graph = parsed
    return render(request, "modules/flow_builder.html", {"workflow": workflow, "name": name, "graph": graph, "error": error})


@module_access("flow")
@require_POST
def flow_step(request, pk):
    run = get_object_or_404(WorkflowRun, pk=pk, owner=request.user, document__owner=request.user)
    if run.graph:
        try:
            message = workflow_graph.execute(run, request.user, request.POST.get("action"), request.POST.get("node"),
                request.POST.get("step"), request.POST.get("branch"), request.POST.get("note", ""), create_analysis)
            messages.success(request, message)
        except ValueError as exc:
            messages.error(request, str(exc))
        except Exception:
            messages.error(request, "Échec du bloc. Vérifiez le journal et relancez-le.")
        return redirect("stackflow")
    if run.cancelled or run.finished:
        messages.error(request, "Ce workflow est terminé ou annulé.")
        return redirect("stackflow")
    if request.POST.get("action") == "cancel":
        WorkflowRun.objects.filter(pk=run.pk, completed=run.completed, cancelled=False).update(cancelled=True)
        return redirect("stackflow")
    if request.POST.get("action") != "advance" or request.POST.get("step") != str(run.completed):
        messages.error(request, "L'étape a déjà changé. Rechargez la page.")
        return redirect("stackflow")
    event = {"label": run.next_step["label"], "at": timezone.now().isoformat(), "note": request.POST.get("note", "")[:1000]}
    analysis = None
    if run.next_step["kind"] == "ai":
        if "ai" not in django_settings.STACKBRIDGE_MODULES:
            messages.error(request, "Activez StackAI pour exécuter cette étape.")
            return redirect("stackflow")
        try:
            analysis = create_analysis(request.user, run.document, "summary")
            event["analysis_id"] = analysis.pk
        except Exception:
            logger.exception("Workflow AI step failed run=%s", run.pk)
            messages.error(request, "Échec de l'analyse IA. L'étape n'a pas été validée.")
            return redirect("stackflow")
    updated = WorkflowRun.objects.filter(pk=run.pk, completed=run.completed, cancelled=False).update(completed=run.completed + 1, events=run.events + [event])
    if not updated:
        if analysis:
            analysis.delete()
        messages.error(request, "Le workflow a déjà changé.")
    else:
        messages.success(request, "Étape terminée.")
    return redirect("stackflow")


@module_access("ai")
@require_http_methods(["GET", "POST"])
def ai(request):
    form = AnalysisForm(request.POST or None, user=request.user)
    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        try:
            create_analysis(request.user, data["document"], data["task"], data["source_version"], data["question"])
            messages.success(request, "Analyse enregistrée.")
            return redirect("stackai")
        except Exception:
            logger.exception("Document insight failed actor=%s", request.user.pk)
            form.add_error(None, "Analyse indisponible. Vérifiez la configuration IA et le journal technique.")
    results = DocumentAnalysis.objects.filter(owner=request.user, document__owner=request.user).select_related("document").defer("document__original_html", "document__ai_html").order_by("-created_at")[:30]
    return render(request, "modules/ai.html", {"form": form, "results": results})


def shared_docs(user):
    return Document.objects.filter(Q(owner=user) | Q(shares__recipient=user)).distinct()


@module_access("collab")
@require_http_methods(["GET"])
def collab(request):
    docs = shared_docs(request.user).defer("original_html", "ai_html", "revisions").select_related("owner").order_by("-updated_at")[:100]
    return render(request, "modules/collab.html", {"docs": docs})


@module_access("collab")
@require_http_methods(["GET", "POST"])
def collab_doc(request, key):
    doc = get_object_or_404(shared_docs(request.user), pk=key)
    owner = doc.owner_id == request.user.pk
    if request.method == "POST":
        action = request.POST.get("action")
        if action == "share" and owner:
            identifier = request.POST.get("recipient", "").strip()[:254]
            users = list(get_user_model().objects.filter(Q(username__iexact=identifier) | Q(email__iexact=identifier), is_active=True).exclude(pk=request.user.pk)[:2]) if identifier else []
            if len(users) == 1:
                DocumentShare.objects.update_or_create(document=doc, recipient=users[0], defaults={"can_edit": request.POST.get("can_edit") == "1"})
                logger.info("Document shared actor=%s document=%s recipient=%s", request.user.pk, doc.pk, users[0].pk)
                messages.success(request, "Accès accordé.")
            else:
                messages.error(request, "Compte actif unique introuvable. Utilisez son identifiant exact.")
        elif action == "role" and owner:
            share = request.POST.get("share", "")
            if not share.isdigit() or request.POST.get("role") not in {"read", "edit"}:
                raise Http404
            DocumentShare.objects.filter(document=doc, pk=share).update(can_edit=request.POST["role"] == "edit")
            messages.success(request, "Droits de collaboration mis à jour.")
        elif action == "revoke" and owner:
            DocumentShare.objects.filter(document=doc, pk=request.POST.get("share") if request.POST.get("share", "").isdigit() else None).delete()
            logger.info("Document share revoked actor=%s document=%s", request.user.pk, doc.pk)
            messages.success(request, "Accès retiré.")
        elif action == "comment":
            comment = request.POST.get("text", "").strip()
            if 1 <= len(comment) <= 4000:
                DocumentComment.objects.create(document=doc, author=request.user, text=comment)
                messages.success(request, "Commentaire ajouté.")
            else:
                messages.error(request, "Commentaire de 1 à 4 000 caractères requis.")
        elif action == "resolve" and owner:
            DocumentComment.objects.filter(document=doc, pk=request.POST.get("comment") if request.POST.get("comment", "").isdigit() else None).update(resolved=True)
        else:
            raise Http404
        return redirect("stackcollab_doc", key=key)
    return render(request, "modules/collab_doc.html", {"doc": doc, "is_owner": owner,
        "shares": doc.shares.select_related("recipient") if owner else [],
        "has_draft": hasattr(doc, "collaborative_draft"),
        "comments": doc.comments.select_related("author").order_by("-created_at")[:100],
        "preview": document_ai.plain_text(doc.ai_html if doc.preferred_version == "ai" and doc.ai_html else doc.original_html)[:30000]})


@module_access("learn")
@require_http_methods(["GET", "POST"])
def learn(request):
    form = CourseForm(request.POST or None)
    if request.method == "POST":
        if not request.user.is_staff:
            raise Http404
        if form.is_valid():
            course = Course.objects.create(owner=request.user, **form.cleaned_data)
            messages.success(request, "Brouillon créé. Publiez-le pour le rendre accessible aux comptes de l'instance.")
            return redirect("stacklearn_course", pk=course.pk)
    courses = Course.objects.filter(Q(published=True) | Q(owner=request.user)).order_by("-created_at")[:100]
    attempts = QuizAttempt.objects.filter(learner=request.user).select_related("course").order_by("-created_at")[:20]
    return render(request, "modules/learn.html", {"form": form, "courses": courses, "attempts": attempts})


@module_access("learn")
@require_http_methods(["GET", "POST"])
def course_detail(request, pk):
    course = get_object_or_404(Course.objects.filter(Q(published=True) | Q(owner=request.user)), pk=pk)
    can_manage = course.owner_id == request.user.pk and request.user.is_staff
    last = QuizAttempt.objects.filter(course=course, learner=request.user).order_by("-created_at").first()
    if request.method == "POST":
        action = request.POST.get("action")
        if action in ("publish", "unpublish") and can_manage:
            course.published = action == "publish"
            course.save(update_fields=["published"])
            logger.info("Course visibility actor=%s course=%s published=%s", request.user.pk, course.pk, course.published)
            messages.success(request, "Visibilité mise à jour.")
            return redirect("stacklearn_course", pk=pk)
        if action != "quiz" or not course.published:
            raise Http404
        answers = [request.POST.get(f"q{i}") for i in range(len(course.questions))]
        if any(a not in {"0", "1", "2", "3"} for a in answers):
            messages.error(request, "Répondez à toutes les questions.")
        else:
            score = sum(int(answer) == question["correct"] for answer, question in zip(answers, course.questions))
            last = QuizAttempt.objects.create(course=course, learner=request.user, score=score, total=len(course.questions))
            messages.success(request, f"Score : {score}/{last.total}.")
            return redirect("stacklearn_course", pk=pk)
    # Do not expose correct answers in rendered markup.
    questions = [{"text": q["text"], "options": q["options"]} for q in course.questions]
    return render(request, "modules/course.html", {"course": course, "can_manage": can_manage, "last": last, "questions": questions})
