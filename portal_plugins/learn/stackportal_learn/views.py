from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods, require_POST

from portal_integrations.bookstack import BookStack, base_url, catalog_context, connection_action, session_credentials
from portal_integrations.sources import source_input
from stackportal.configuration import configured
from stackportal.access import module_view
from stackportal.jobs import JobError, submit

from .forms import CourseForm, QuestionSet
from .models import Attempt, Course


@module_view
@require_http_methods(["GET", "POST"])
def index(request):
    if request.method == "POST":
        connection = connection_action(request)
        if connection:
            return connection
        try:
            if request.POST.get("action") != "generate":
                raise JobError("Action invalide.")
            payload, files = source_input(request, max_items=3)
            audience = request.POST.get("audience", "").strip()
            difficulty = request.POST.get("difficulty")
            count = request.POST.get("count")
            if len(audience) > 100 or difficulty not in {"initiation", "intermédiaire", "avancé"} or count not in {"3", "5", "8"}:
                raise JobError("Vérifiez les réglages de la formation.")
            payload.update(audience=audience or configured("STACKPORTAL_LEARN_AUDIENCE", "adultes en formation"), difficulty=difficulty, count=int(count))
            return submit(request, "generate", "Génération d’une formation StackLearn", payload, files)
        except JobError as exc:
            messages.error(request, str(exc))
    courses = Course.objects.filter(Q(owner=request.user) | Q(published=True)).defer(
        "lesson", "questions",
    ).order_by("-updated")
    page = Paginator(courses, 25).get_page(request.GET.get("page"))
    for item in page.object_list:
        item.catalog_title = item.title
        if item.owner_id != request.user.pk and any(source["url"] for source in item.sources):
            item.catalog_title = "Formation BookStack"
    return render(request, "learn/index.html", {"page": page, "default_questions": configured("STACKPORTAL_LEARN_QUESTIONS", "5"),
                            "default_audience": configured("STACKPORTAL_LEARN_AUDIENCE", "adultes en formation"), **catalog_context(request, "pages", "read")})


def verify_sources(request, course):
    references = [source for source in course.sources if source["url"]]
    if references:
        client = BookStack(*session_credentials(request, "read"))
        for source in references:
            if source["url"] != f"{base_url()}/link/{source['id']}":
                raise JobError("La source du cours appartient à une autre instance BookStack.")
            client.page(source["id"])


@module_view
@require_http_methods(["GET", "POST"])
def course(request, pk):
    item = get_object_or_404(Course.objects.filter(Q(owner=request.user) | Q(published=True)), pk=pk)
    owner = request.user.pk == item.owner_id
    if not owner:
        try:
            verify_sources(request, item)
        except JobError as exc:
            messages.error(request, str(exc))
            return redirect("learn:index")
    attempts = item.attempt_set.filter(learner=request.user).order_by("-created")
    if request.method == "POST":
        action = request.POST.get("action")
        if action in {"publish", "unpublish"} and owner:
            item.published = action == "publish"
            item.save(update_fields=["published", "updated"])
            messages.success(request, "Cours publié." if item.published else "Cours repassé en brouillon.")
        elif action == "quiz" and item.published:
            feedback = []
            for index, question in enumerate(item.questions):
                answer = request.POST.get(f"q{index}")
                if answer not in {"0", "1", "2", "3"}:
                    messages.error(request, "Répondez à toutes les questions.")
                    return redirect("learn:course", pk=pk)
                feedback.append({
                    "text": question["text"], "selected": question["options"][int(answer)],
                    "correct": question["options"][question["correct"]], "ok": int(answer) == question["correct"],
                    "explanation": question["explanation"],
                })
            Attempt.objects.create(course=item, learner=request.user, score=sum(row["ok"] for row in feedback),
                                   total=len(feedback), feedback=feedback)
        else:
            raise Http404
        return redirect("learn:course", pk=pk)
    questions = [{"text": question["text"], "options": question["options"]} for question in item.questions]
    return render(request, "learn/course.html", {
        "course": item, "can_edit": owner, "questions": questions, "attempts": attempts[:10],
    })


@module_view
@require_http_methods(["GET", "POST"])
def edit(request, pk):
    item = get_object_or_404(Course, pk=pk, owner=request.user)
    if item.published:
        messages.error(request, "Repassez le cours en brouillon pour le modifier.")
        return redirect("learn:course", pk=pk)
    initial = [{
        "text": question["text"], "correct": question["correct"], "explanation": question["explanation"],
        **{f"option_{i}": value for i, value in enumerate(question["options"], 1)},
    } for question in item.questions]
    data = request.POST if request.method == "POST" else None
    content = CourseForm(data, instance=item)
    quiz = QuestionSet(data, initial=initial, prefix="quiz")
    empty = request.method == "POST" and (len(quiz.forms) != len(initial) or quiz.initial_form_count() != len(initial))
    if empty:
        messages.error(request, "Le nombre de questions a changé. Rechargez la page de modification.")
        return redirect("learn:edit", pk=pk)
    if request.method == "POST" and content.is_valid() and quiz.is_valid():
        questions = [{
            "text": entry["text"], "options": [entry[f"option_{i}"] for i in range(1, 5)],
            "correct": entry["correct"], "explanation": entry["explanation"],
        } for entry in quiz.cleaned_data]
        from django.utils import timezone
        updated = Course.objects.filter(pk=item.pk, published=False, updated=item.updated).update(
            title=content.cleaned_data["title"], lesson=content.cleaned_data["lesson"],
            questions=questions, updated=timezone.now(),
        )
        if not updated:
            messages.error(request, "Le cours a été modifié. Rechargez-le avant de continuer.")
        return redirect("learn:course", pk=pk)
    return render(request, "learn/edit.html", {"course": item, "content": content, "quiz": quiz})


@module_view
@require_POST
def delete(request, pk):
    get_object_or_404(Course, pk=pk, owner=request.user, published=False).delete()
    return redirect("learn:index")
