import json
from functools import partial

from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods
from requests import RequestException

from services import document_ai, settings
from services.runtime import logger
from . import graph as workflow_graph
from workspace.access import can_access, feature_access
from workspace.bookstack_source import SourceError, catalog, connection_action, current_source
from workspace.models import Workflow, WorkflowRun


def advance(run, request, page, action, node=None, step=None):
    execute_ai = partial(document_ai.analyze, config=settings.load())
    return workflow_graph.execute(run, request.user, action, node, step, request.POST.get("branch"),
                                  request.POST.get("note", ""), execute_ai,
                                  source_html=page["html"], allow_ai=can_access(request.user, "ai"))


@feature_access("flow")
@require_http_methods(["GET", "POST"])
def index(request):
    if request.method == "POST":
        connection = connection_action(request, "stackflow")
        if connection:
            return connection
        try:
            source = current_source(request)
            workflow = get_object_or_404(Workflow, pk=request.POST.get("workflow"), owner=request.user)
            page = source.page(request.POST.get("page"))
            run = workflow_graph.start_run(request.user, workflow, source={
                "bookstack_page_id": page["id"], "bookstack_instance": source.instance,
            })
        except (ValueError, KeyError) as exc:
            messages.error(request, str(exc) if isinstance(exc, ValueError) else "Cette page BookStack est indisponible.")
        else:
            if run.next_step and run.next_step["type"] not in {"manual", "decision", "end"}:
                try:
                    advance(run, request, page, "advance", run.current_node, str(run.completed))
                except (ValueError, RequestException):
                    messages.error(request, "Le bloc a échoué. Vérifiez ses paramètres et relancez-le.")
            return redirect("stackflow_step", pk=run.pk)
    context = {**catalog(request), "catalog_url": reverse("stackflow"),
               "workflows": Workflow.objects.filter(owner=request.user).order_by("-created_at")[:50]}
    if source := context.get("source"):
        context["runs"] = WorkflowRun.objects.filter(
            owner=request.user, bookstack_instance=source.instance, bookstack_page_id__isnull=False,
        ).select_related("workflow").defer("events", "graph").order_by("-created_at")[:50]
    return render(request, "bookstack_flow.html", context)


@feature_access("flow")
@require_http_methods(["GET", "POST"])
def step(request, pk):
    run = get_object_or_404(WorkflowRun.objects.select_related("workflow"), pk=pk, owner=request.user, bookstack_page_id__isnull=False)
    try:
        source = current_source(request)
        if source.instance != run.bookstack_instance:
            raise SourceError("Ce workflow cible une autre instance BookStack.")
        page = source.page(run.bookstack_page_id)
    except SourceError as exc:
        messages.error(request, str(exc))
        return redirect("stackflow")
    if request.method == "POST":
        try:
            messages.success(request, advance(run, request, page, request.POST.get("action"), request.POST.get("node"), request.POST.get("step")))
        except ValueError as exc:
            messages.error(request, str(exc))
        except Exception:
            logger.exception("BookStack workflow step failed run=%s", run.pk)
            messages.error(request, "Le bloc a échoué. Vérifiez ses paramètres et relancez-le.")
        return redirect("stackflow_step", pk=pk)
    return render(request, "bookstack_flow_run.html", {"run": run, "page": page})


@feature_access("flow")
@require_http_methods(["GET", "POST"])
def builder(request, pk=None):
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
            graph = workflow_graph.validate_graph(json.loads(raw))
            if workflow:
                workflow.name, workflow.graph = name, graph
                workflow.save(update_fields=["name", "graph"])
            else:
                Workflow.objects.create(owner=request.user, name=name, graph=graph)
            messages.success(request, "Workflow enregistré.")
            return redirect("stackflow")
        except (ValueError, TypeError) as exc:
            error = str(exc)
    return render(request, "modules/flow_builder.html", {"workflow": workflow, "name": name, "graph": graph, "error": error})
