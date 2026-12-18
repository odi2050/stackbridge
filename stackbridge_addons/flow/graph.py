"""Validated, bounded directed acyclic workflow graphs and resumable execution."""
import re
import uuid
from datetime import timedelta
from django.conf import settings
from django.utils import timezone
from services import document_ai
from services.runtime import logger
from workspace.models import DocumentAnalysis, WorkflowRun

TYPES = {"start", "end", "manual", "summary", "keywords", "question", "condition", "decision"}
AI_TYPES = {"summary", "keywords", "question"}
BRANCH_TYPES = {"condition", "decision"}
ID = re.compile(r"^[A-Za-z0-9_-]{1,40}$")
LEASE = timedelta(minutes=10)


def validate_graph(value):
    if not isinstance(value, dict) or not isinstance(value.get("nodes"), list) or not isinstance(value.get("edges"), list):
        raise ValueError("Graphe invalide.")
    if not 2 <= len(value["nodes"]) <= 25 or len(value["edges"]) > 48:
        raise ValueError("Le workflow doit contenir 2 à 25 blocs et au plus 48 connexions.")
    nodes, edges, known = [], [], set()
    for raw in value["nodes"]:
        if not isinstance(raw, dict):
            raise ValueError("Bloc invalide.")
        identifier, kind, label = raw.get("id"), raw.get("type"), raw.get("label")
        if not isinstance(identifier, str) or not ID.fullmatch(identifier) or identifier in known or not isinstance(kind, str) or kind not in TYPES:
            raise ValueError("Identifiant ou type de bloc invalide.")
        if not isinstance(label, str) or not 1 <= len(label.strip()) <= 150:
            raise ValueError("Chaque bloc doit avoir un nom.")
        x, y = raw.get("x"), raw.get("y")
        if type(x) is not int or type(y) is not int or not (0 <= x <= 2600 and 0 <= y <= 1500):
            raise ValueError("Position du bloc invalide.")
        prompt = raw.get("prompt", "")
        if not isinstance(prompt, str) or len(prompt) > 500:
            raise ValueError("Paramètre trop long.")
        if kind in {"question", "condition"} and not prompt.strip():
            raise ValueError("Une question ou condition nécessite un texte.")
        source = raw.get("source", "document")
        if not isinstance(source, str) or source not in {"document", "last_ai"}:
            raise ValueError("Source de condition invalide.")
        nodes.append({"id": identifier, "type": kind, "label": label.strip(), "x": x, "y": y,
                      "prompt": prompt.strip(), "source": source})
        known.add(identifier)
    lookup = {n["id"]: n for n in nodes}
    starts = [n for n in nodes if n["type"] == "start"]
    if len(starts) != 1 or not any(n["type"] == "end" for n in nodes):
        raise ValueError("Le graphe doit comporter un départ unique et au moins une fin.")
    out, ports = {n["id"]: [] for n in nodes}, set()
    for edge in value["edges"]:
        if not isinstance(edge, dict):
            raise ValueError("Connexion invalide.")
        a, b, port = edge.get("source"), edge.get("target"), edge.get("port")
        if not isinstance(a, str) or not isinstance(b, str) or not isinstance(port, str) or a not in known or b not in known or a == b or lookup[b]["type"] == "start":
            raise ValueError("Connexion invalide.")
        permitted = {"yes", "no"} if lookup[a]["type"] in BRANCH_TYPES else (set() if lookup[a]["type"] == "end" else {"next"})
        if port not in permitted or (a, port) in ports:
            raise ValueError("Chaque sortie doit avoir une connexion unique.")
        ports.add((a, port))
        edges.append({"source": a, "target": b, "port": port})
        out[a].append(b)
    for node in nodes:
        needed = 0 if node["type"] == "end" else (2 if node["type"] in BRANCH_TYPES else 1)
        if len(out[node["id"]]) != needed:
            raise ValueError(f"Connectez toutes les sorties de « {node['label']} ».")
    visited, visiting = set(), set()
    def visit(identifier):
        if identifier in visiting:
            raise ValueError("Les boucles ne sont pas autorisées dans ce moteur.")
        if identifier in visited:
            return
        visiting.add(identifier)
        for target in out[identifier]:
            visit(target)
        visiting.remove(identifier)
        visited.add(identifier)
    visit(starts[0]["id"])
    if visited != known:
        raise ValueError("Tous les blocs doivent être accessibles depuis le départ.")
    return {"nodes": nodes, "edges": edges}


def template_graph(steps=()):
    nodes = [{"id": "start", "type": "start", "label": "Départ", "x": 40, "y": 120}]
    for i, step in enumerate(steps, 1):
        nodes.append({"id": f"step-{i}", "type": "summary" if step["kind"] == "ai" else "manual",
                      "label": step["label"], "x": 40 + (i % 5) * 220, "y": 120 + (i // 5) * 180})
    i = len(nodes)
    nodes.append({"id": "end", "type": "end", "label": "Fin", "x": 40 + (i % 5) * 220, "y": 120 + (i // 5) * 180})
    return {"nodes": nodes, "edges": [{"source": a["id"], "target": b["id"], "port": "next"} for a, b in zip(nodes, nodes[1:])]}


def target(graph, node, port="next"):
    return next(e["target"] for e in graph["edges"] if e["source"] == node and e["port"] == port)


def start_run(user, workflow, doc=None, *, source=None):
    graph = validate_graph(workflow.graph or template_graph(workflow.steps))
    start = next(n for n in graph["nodes"] if n["type"] == "start")
    first = target(graph, start["id"])
    return WorkflowRun.objects.create(owner=user, workflow=workflow, document=doc, graph=graph, current_node=first, **(source or {}),
                                      graph_state="done" if next(n for n in graph["nodes"] if n["id"] == first)["type"] == "end" else "waiting")


def execute(run, user, action, node_id, expected_step, branch, note, analyze, *, source_html=None, allow_ai=None):
    """Claim the run by CAS; AI calls are outside the DB transaction. A lost lease cannot advance it."""
    if run.cancelled or run.finished:
        raise ValueError("Ce workflow est terminé ou annulé.")
    base = WorkflowRun.objects.filter(pk=run.pk, owner=user, cancelled=False)
    base = base.filter(document__owner=user) if source_html is None else base.filter(bookstack_page_id__isnull=False)
    if action == "recover":
        if not base.filter(graph_state="running", execution_started__lt=timezone.now() - LEASE).update(
                graph_state="failed", execution_token="", execution_started=None):
            raise ValueError("Une exécution est toujours active. Réessayez après dix minutes.")
        return "Exécution interrompue récupérée. Relancez le bloc."
    if action == "cancel":
        if not base.filter(execution_token="", completed=run.completed).update(cancelled=True):
            raise ValueError("Une exécution est en cours.")
        return "Exécution annulée."
    if action != "advance" or expected_step != str(run.completed) or node_id != run.current_node:
        raise ValueError("Le bloc a changé. Rechargez la page.")
    node = run.next_step
    if not node or node["type"] == "end":
        raise ValueError("Bloc invalide.")
    if node["type"] == "decision" and branch not in {"yes", "no"}:
        raise ValueError("Choisissez une sortie.")
    token = uuid.uuid4().hex
    claimed = base.filter(current_node=node_id, completed=run.completed, execution_token="", graph_state__in=["waiting", "failed"]).update(
        execution_token=token, execution_started=timezone.now(), graph_state="running")
    if not claimed:
        raise ValueError("Exécution déjà en cours ou modifiée.")
    event_list, completed, current = list(run.events), run.completed, run.current_node
    auto_ai = False
    try:
        # Continue through automatic blocks, stopping at human decisions or after one LLM call.
        for _ in range(5):
            node = next(n for n in run.graph["nodes"] if n["id"] == current)
            kind = node["type"]
            if kind == "end":
                state = "done"
                break
            if completed > run.completed and kind in {"manual", "decision"}:
                state = "waiting"
                break
            if kind in AI_TYPES and auto_ai:
                state = "waiting"
                break
            event = {"node_id": current, "label": node["label"], "kind": kind,
                     "at": timezone.now().isoformat(), "note": note[:1000] if completed == run.completed else ""}
            port, analysis = "next", None
            if kind in AI_TYPES:
                if not (allow_ai if allow_ai is not None else "ai" in settings.STACKBRIDGE_MODULES):
                    raise ValueError("Activez StackAI pour exécuter ce bloc.")
                question = node["prompt"] if kind == "question" else ""
                if source_html is not None:
                    event["result"] = analyze(source_html, kind, question)[0]
                else:
                    analysis = analyze(user, run.document, kind, "original", question)
                    event["analysis_id"] = analysis.pk
                auto_ai = True
            elif kind == "decision":
                port = branch
                event["branch"] = port
            elif kind == "condition":
                if node["source"] == "last_ai" and source_html is not None:
                    content = next((e["result"] for e in reversed(event_list) if "result" in e), None)
                    if content is None:
                        raise ValueError("Aucun résultat IA précédent pour cette condition.")
                elif node["source"] == "last_ai":
                    identifier = next((e.get("analysis_id") for e in reversed(event_list) if e.get("analysis_id")), None)
                    result = DocumentAnalysis.objects.filter(pk=identifier, owner=user, document=run.document).first()
                    if not result:
                        raise ValueError("Aucun résultat IA précédent pour cette condition.")
                    content = result.result
                else:
                    content = document_ai.plain_text(run.document.original_html if source_html is None else source_html)
                port = "yes" if node["prompt"].casefold() in content.casefold() else "no"
                event["branch"] = port
            next_id = target(run.graph, current, port)
            event_list.append(event)
            completed += 1
            state = "done" if next(n for n in run.graph["nodes"] if n["id"] == next_id)["type"] == "end" else "running"
            changed = base.filter(execution_token=token, current_node=current).update(
                current_node=next_id, completed=completed, events=event_list, graph_state=state)
            if not changed:
                if analysis:
                    analysis.delete()
                raise ValueError("Exécution remplacée. Rechargez la page.")
            current = next_id
            if state == "done":
                break
        if state == "running":
            state = "waiting"
        base.filter(execution_token=token).update(execution_token="", execution_started=None, graph_state=state)
        return "Workflow terminé." if state == "done" else "Progression enregistrée."
    except Exception:
        base.filter(execution_token=token).update(execution_token="", execution_started=None, graph_state="failed")
        logger.exception("Graph run failed run=%s node=%s", run.pk, current)
        raise


