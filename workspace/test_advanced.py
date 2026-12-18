import json
from unittest.mock import patch, Mock
from django.contrib.auth import get_user_model
from django.test import TestCase, Client, override_settings
from django.urls import reverse
from django.utils import timezone
from datetime import timedelta
from services import rag_engine, settings
from . import collaboration, rag
from stackbridge_addons.flow import graph as workflow_graph
from .models import (Document, DocumentAnalysis, DocumentShare, CollaborativeDraft, DraftRevision,
                     DocumentIndex, DocumentChunk, RagAnswer, Workflow, WorkflowRun)


@override_settings(STACKBRIDGE_LEGACY_TOOLS=True)
class AdvancedModulesTests(TestCase):
    def setUp(self):
        self.config = {**settings.DEFAULTS, "ai_url": "https://ai.example/v1", "ai_model": "local"}
        patcher = patch("services.settings.load", return_value=self.config)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.alice = get_user_model().objects.create_user("alice")
        self.bob = get_user_model().objects.create_user("bob")
        self.carol = get_user_model().objects.create_user("carol")
        self.doc = Document.objects.create(owner=self.alice, title="VLAN", source_name="a.txt", original_html="<p>VLAN 42 : segmentation du réseau.</p>")
        self.doc2 = Document.objects.create(owner=self.alice, title="Routage VLAN", source_name="b.txt", original_html="<p>Le routage du VLAN 42 utilise une passerelle.</p>")
        self.private = Document.objects.create(owner=self.bob, title="Privé", source_name="c.txt", original_html="<p>VLAN 42 secret de Bob.</p>")
        self.client.force_login(self.alice)

    def graph(self):
        nodes = [
            ("s", "start", "", "document"), ("review", "manual", "", "document"),
            ("ai", "summary", "", "document"), ("test", "condition", "VLAN", "last_ai"),
            ("yes", "decision", "", "document"), ("end", "end", "", "document"),
            ("no", "manual", "", "document"),
        ]
        return {"nodes": [{"id": a, "type": b, "label": a, "x": i * 200, "y": 100, "prompt": c, "source": d} for i, (a,b,c,d) in enumerate(nodes)],
                "edges": [{"source": a, "target": b, "port": c} for a,b,c in [
                    ("s","review","next"), ("review","ai","next"), ("ai","test","next"),
                    ("test","yes","yes"), ("test","no","no"), ("yes","end","yes"),
                    ("yes","no","no"), ("no","end","next"),
                ]]}

    def test_graph_validation_rejects_cycles_disconnected_and_invalid_ports(self):
        graph = self.graph()
        workflow_graph.validate_graph(graph)
        graph["edges"][-1]["target"] = "review"
        with self.assertRaises(ValueError):
            workflow_graph.validate_graph(graph)
        graph = self.graph()
        graph["edges"].pop()
        with self.assertRaises(ValueError):
            workflow_graph.validate_graph(graph)
        graph = self.graph()
        graph["nodes"].append({"id":"isolated","type":"end","label":"Isolé","x":0,"y":0})
        with self.assertRaises(ValueError):
            workflow_graph.validate_graph(graph)
        graph = self.graph()
        graph["edges"][0]["port"] = "yes"
        with self.assertRaises(ValueError):
            workflow_graph.validate_graph(graph)

    def test_graph_builder_and_snapshot_with_branch_execution(self):
        route = reverse("stackflow_builder")
        self.assertContains(self.client.get(route), "Éditeur de workflow")
        response = self.client.post(route, {"name":"Automatisation", "graph":json.dumps(self.graph())})
        self.assertEqual(response.status_code, 302)
        w = Workflow.objects.get()
        self.client.post(reverse("stackflow"), {"action":"start", "workflow":w.pk, "document":self.doc.pk})
        run = WorkflowRun.objects.get()
        self.assertEqual(run.current_node, "review")
        self.assertContains(self.client.get(reverse("stackflow")), "review")
        # Alter the template; running graph must be unchanged.
        w.graph = workflow_graph.validate_graph(workflow_graph.template_graph())
        w.save()
        self.client.force_login(self.bob)
        self.assertEqual(self.client.get(reverse("stackflow_builder_edit", args=[w.pk])).status_code, 404)
        step = reverse("stackflow_step", args=[run.pk])
        self.assertEqual(self.client.post(step, {"action":"advance", "step":"0", "node":"review"}).status_code,404)
        self.client.force_login(self.alice)
        with patch("services.document_ai.analyze", return_value=("Résumé VLAN", "Texte")) as ai:
            self.client.post(step, {"action":"advance", "step":"0", "node":"review"})
            self.assertEqual(ai.call_count, 1)
        run.refresh_from_db()
        self.assertEqual(run.current_node, "yes")
        self.assertEqual(run.completed, 3)
        self.assertEqual(run.events[-1]["branch"], "yes")
        self.assertTrue(DocumentAnalysis.objects.filter(owner=self.alice, result="Résumé VLAN").exists())
        self.client.post(step, {"action":"advance", "step":"3", "node":"yes", "branch":"yes"})
        run.refresh_from_db()
        self.assertTrue(run.finished)
        self.assertEqual(run.completed, 4)

    def test_graph_failure_retry_and_lease_recovery(self):
        w = Workflow.objects.create(owner=self.alice,name="Graph",graph=workflow_graph.validate_graph(self.graph()))
        run = workflow_graph.start_run(self.alice,w,self.doc)
        step = reverse("stackflow_step",args=[run.pk])
        with patch("services.document_ai.analyze",side_effect=RuntimeError("AI unavailable")):
            self.client.post(step,{"action":"advance","node":"review","step":"0"})
        run.refresh_from_db()
        self.assertEqual((run.current_node,run.graph_state,run.completed), ("ai","failed",1))
        self.assertEqual(run.execution_token,"")
        run.graph_state="running";run.execution_token="old";run.execution_started=timezone.now()-timedelta(minutes=11);run.save()
        self.client.post(step,{"action":"recover"})
        run.refresh_from_db()
        self.assertEqual(run.execution_token,"")
        with patch("services.document_ai.analyze",return_value=("pas de terme trouvé","Texte")):
            self.client.post(step,{"action":"advance","node":"ai","step":"1"})
        run.refresh_from_db()
        self.assertEqual(run.current_node,"no")
        self.assertEqual(run.events[-1]["branch"],"no")

    def test_rag_indexes_and_retrieves_multiple_sources_without_cross_user_access(self):
        with patch.dict("os.environ",{"RAG_EMBEDDING_MODEL":""}):
            for doc in (self.doc,self.doc2):
                result=rag.index_document(self.alice,doc.pk,"original")
                self.assertEqual(result.chunks.count(),1)
            rag.index_document(self.bob,self.private.pk,"original")
            self.assertContains(self.client.get(reverse("stackai_rag")), "VLAN")
            self.assertNotContains(self.client.get(reverse("stackai_rag")), "Privé")
            with patch("services.rag_engine.generate",return_value="Le VLAN segmente [S1], avec passerelle [S2].") as generated:
                answer=rag.ask(self.alice,[self.doc.pk,self.doc2.pk],"VLAN 42")
                self.assertEqual(answer.citations.count(),2)
                self.assertEqual({c.document_id for c in answer.citations.all()},{self.doc.pk,self.doc2.pk})
                self.assertNotIn("secret de Bob", str(generated.call_args))
                with self.assertRaises(ValueError):
                    rag.ask(self.alice,[self.private.pk],"VLAN")
                self.assertEqual(generated.call_count,1)
            url=reverse("stackai_rag_result",args=[answer.pk])
            self.assertContains(self.client.get(url),"Sources transmises")
            self.client.force_login(self.bob)
            self.assertEqual(self.client.get(url).status_code,404)
            self.doc.original_html="<p>VLAN modifié</p>"; self.doc.save()
            with self.assertRaises(ValueError):
                rag.ask(self.alice,[self.doc.pk],"VLAN")
            self.doc.delete()
            self.assertFalse(RagAnswer.objects.filter(pk=answer.pk).exists())

    def test_embedding_hybrid_and_error_fallback(self):
        with patch.dict("os.environ", {"RAG_EMBEDDING_MODEL":"test-embed", "RAG_EMBEDDING_URL":"https://embed.example/v1"}):
            with patch("services.rag_engine.embeddings", return_value=[[1.0,0.0]]):
                rec=rag.index_document(self.alice,self.doc.pk,"original")
                self.assertTrue(rec.embedding_signature)
                with patch("services.rag_engine.generate",return_value="Réponse"):
                    answer=rag.ask(self.alice,[self.doc.pk],"connexion")
                    self.assertEqual(answer.retrieval_mode,"hybrid")
            with patch("services.rag_engine.embeddings",side_effect=ValueError("API indisponible")):
                rec=rag.index_document(self.alice,self.doc.pk,"original")
                self.assertFalse(rec.embedding_signature)
                self.assertEqual(rec.chunks.first().embedding,[])

    def test_embedding_response_validation_and_no_chat_secret_forwarding(self):
        config={**self.config,"ai_api_key":"secret-chat"}
        with patch.dict("os.environ", {"RAG_EMBEDDING_MODEL":"e","RAG_EMBEDDING_URL":"https://embed.example/v1","RAG_EMBEDDING_API_KEY":""}):
            cfg=rag_engine.embedding_config(config)
            self.assertEqual(cfg.key,"")
            response=Mock();response.ok=True
            response.json.return_value={"data":[{"index":1,"embedding":[0,3]},{"index":0,"embedding":[4,0]}]}
            with patch("services.rag_engine.ai.request",return_value=response) as request:
                self.assertEqual(rag_engine.embeddings(["a","b"],cfg),[[1.0,0.0],[0.0,1.0]])
                self.assertNotIn("Authorization",request.call_args.kwargs["headers"])
            response.json.return_value={"data":[{"index":0,"embedding":[0,0]}]}
            with patch("services.rag_engine.ai.request",return_value=response):
                with self.assertRaises(ValueError): rag_engine.embeddings(["a"],cfg)

    def test_merge_independent_and_overlapping_edits(self):
        self.assertEqual(collaboration.merge("Alpha beta gamma","Alpha BETA gamma","Alpha beta GAMMA"),"Alpha BETA GAMMA")
        self.assertEqual(collaboration.merge("abc","Xabc","abcY"),"XabcY")
        with self.assertRaises(collaboration.RevisionConflict):
            collaboration.merge("abc","aXc","aYc")
        with self.assertRaises(collaboration.RevisionConflict):
            collaboration.merge("abc","aXbc","aYbc")

    def test_collab_two_editors_reader_and_revocation(self):
        doc=self.doc;doc.original_html="<p>alpha beta gamma</p>";doc.save()
        editor=reverse("stackcollab_editor",args=[doc.pk])
        sync=reverse("stackcollab_sync",args=[doc.pk])
        self.client.post(editor,{"action":"create"})
        draft=CollaborativeDraft.objects.get(document=doc)
        self.assertContains(self.client.get(editor), "Édition simultanée")
        DocumentShare.objects.create(document=doc,recipient=self.bob,can_edit=True)
        DocumentShare.objects.create(document=doc,recipient=self.carol,can_edit=False)
        bob=Client();bob.force_login(self.bob)
        carol=Client();carol.force_login(self.carol)
        def save(client,rev,text):return client.post(sync,{"revision":rev,"text":text},content_type="application/json")
        self.assertEqual(save(carol,0,"hacked").status_code,403)
        self.assertEqual(save(self.client,0,"ALPHA beta gamma").status_code,200)
        result=save(bob,0,"alpha beta GAMMA")
        self.assertEqual(result.status_code,200,result.content)
        self.assertEqual(result.json()["text"],"ALPHA beta GAMMA")
        self.assertEqual(result.json()["revision"],2)
        conflict=save(self.client,0,"OTHER beta gamma")
        self.assertEqual(conflict.status_code,409)
        self.assertTrue(conflict.json()["conflict"])
        self.assertEqual(conflict.json()["text"],"ALPHA beta GAMMA")
        self.assertEqual(DraftRevision.objects.filter(draft=draft).count(),3)
        self.assertEqual(carol.post(sync,{"revision":0},content_type="application/json").json()["text"],"ALPHA beta GAMMA")
        DocumentShare.objects.filter(document=doc,recipient=self.bob).delete()
        self.assertEqual(save(bob,2,"new").status_code,404)
        self.assertEqual(self.client.post(editor,{"action":"export","revision":2}).status_code,302)
        doc.refresh_from_db()
        self.assertIn("alpha beta gamma",doc.original_html)
        exported=Document.objects.exclude(pk__in=[self.doc.pk,self.doc2.pk,self.private.pk]).get()
        self.assertIn("ALPHA beta GAMMA",exported.original_html)
        self.client.post(editor,{"action":"restore","revision":2,"restore_revision":0})
        draft.refresh_from_db()
        self.assertEqual(draft.content,"alpha beta gamma")
        self.assertEqual(draft.revision,3)

    def test_collab_sync_csrf_required(self):
        collaboration.create_draft(self.doc,self.alice,"test")
        client=Client(enforce_csrf_checks=True);client.force_login(self.alice)
        self.assertEqual(client.post(reverse("stackcollab_sync",args=[self.doc.pk]),{"revision":0,"text":"no"},content_type="application/json").status_code,403)
