from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.test import TestCase, Client, override_settings
from django.urls import reverse
from services import settings, document_ai
from .models import Course, Document, DocumentAnalysis, DocumentComment, DocumentShare, QuizAttempt, Workflow, WorkflowRun


@override_settings(STACKBRIDGE_LEGACY_TOOLS=True)
class ModuleTests(TestCase):
    def setUp(self):
        config = {**settings.DEFAULTS, "ai_url": "https://ai.example", "ai_model": "local"}
        patcher = patch("services.settings.load", return_value=config)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.alice = get_user_model().objects.create_user("alice", email="alice@example.test")
        self.bob = get_user_model().objects.create_user("bob", email="bob@example.test")
        self.admin = get_user_model().objects.create_user("staff", is_staff=True)
        self.doc = Document.objects.create(owner=self.alice, title="Procédure", source_name="doc.txt", original_html="<p>VLAN 42</p>")
        self.other = Document.objects.create(owner=self.bob, title="Document privé", source_name="private.txt", original_html="<p>Secret Bob</p>")
        self.client.force_login(self.alice)

    def test_module_navigation_and_disabled_access(self):
        for route in ["stackflow", "stackai", "stackcollab", "stacklearn"]:
            self.assertEqual(self.client.get(reverse(route)).status_code, 200)
            self.assertEqual(Client().get(reverse(route)).status_code, 302)
        with override_settings(STACKBRIDGE_MODULES=frozenset({"ai"})):
            self.assertEqual(self.client.get(reverse("stackflow")).status_code, 404)
            self.assertNotContains(self.client.get(reverse("home")), "StackFlow")

    def test_workflow_and_automation(self):
        response = self.client.post(reverse("stackflow"), {"action":"create", "name":"Relecture", "steps":"Contrôler\n@resume\nValider"})
        self.assertEqual(response.status_code, 302)
        flow = Workflow.objects.get()
        self.client.post(reverse("stackflow"), {"action":"start", "workflow":flow.pk, "document":self.other.pk})
        self.assertFalse(WorkflowRun.objects.exists())
        self.client.post(reverse("stackflow"), {"action":"start", "workflow":flow.pk, "document":self.doc.pk})
        run = WorkflowRun.objects.get()
        advance = reverse("stackflow_step", args=[run.pk])
        self.assertContains(self.client.get(reverse("stackflow")), "Contrôler")
        self.client.post(advance, {"action":"advance", "step":"0"})
        self.client.post(advance, {"action":"advance", "step":"0"})
        run.refresh_from_db()
        self.assertEqual(run.completed, 1)
        with patch("services.document_ai.analyze", side_effect=ValueError("API indisponible")):
            self.client.post(advance, {"action":"advance", "step":"1"})
        run.refresh_from_db()
        self.assertEqual(run.completed, 1)
        with patch("services.document_ai.analyze", return_value=("Résumé", "Texte intégral")):
            self.client.post(advance, {"action":"advance", "step":"1"})
        run.refresh_from_db()
        self.assertEqual(run.completed, 2)
        self.assertTrue(DocumentAnalysis.objects.filter(owner=self.alice, result="Résumé").exists())
        self.client.force_login(self.bob)
        self.assertEqual(self.client.post(advance, {"action":"advance", "step":"2"}).status_code, 404)
        self.client.force_login(self.alice)
        self.client.post(advance, {"action":"advance", "step":"2"})
        run.refresh_from_db()
        self.assertTrue(run.finished)

    def test_ai_no_cross_owner_and_escaped_output(self):
        url = reverse("stackai")
        payload = {"document":self.other.pk, "task":"question", "source_version":"original", "question":"VLAN ?"}
        with patch("services.document_ai.analyze", return_value=("<script>bad()</script>", "Extrait")) as mock:
            self.client.post(url, payload)
            mock.assert_not_called()
            payload["document"] = self.doc.pk
            self.assertEqual(self.client.post(url, payload).status_code, 302)
        self.assertContains(self.client.get(url), "&lt;script&gt;bad()&lt;/script&gt;")
        self.client.force_login(self.bob)
        self.assertNotContains(self.client.get(url), "bad()")

    def test_bounded_text_extraction(self):
        result, scope = document_ai.select_extract("<p>" + ("premier " * 400) + "VLAN42 important</p>", "VLAN42", 600)
        self.assertIn("VLAN42", result)
        self.assertLessEqual(len(result), 600)
        self.assertIn("lexicale", scope)

    def test_share_permissions_comment_and_revocation(self):
        url = reverse("stackcollab_doc", args=[self.doc.pk])
        self.client.force_login(self.bob)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.client.force_login(self.alice)
        self.assertEqual(self.client.post(url, {"action":"share", "recipient":"bob@example.test"}).status_code, 302)
        share = DocumentShare.objects.get()
        self.client.force_login(self.bob)
        self.assertContains(self.client.get(url), "VLAN 42")
        self.assertEqual(self.client.get(f"/api/preview/{self.doc.pk}").status_code, 404)
        self.assertEqual(self.client.post(url, {"action":"share", "recipient":"staff"}).status_code, 404)
        self.client.post(url, {"action":"comment", "text":"Vérifier cette procédure"})
        comment = DocumentComment.objects.get()
        self.client.force_login(self.alice)
        self.client.post(url, {"action":"resolve", "comment":comment.pk})
        comment.refresh_from_db()
        self.assertTrue(comment.resolved)
        self.client.post(url, {"action":"revoke", "share":share.pk})
        self.client.force_login(self.bob)
        self.assertEqual(self.client.get(url).status_code, 404)

    def test_course_publication_and_quiz(self):
        url = reverse("stacklearn")
        payload = {"title":"Réseaux", "lesson":"Cours VLAN", "questions":"Un VLAN ? | Logique | Physique | Wifi | Fibre | 1\n2+2 ? | 1 | 2 | 3 | 4 | 4"}
        self.assertEqual(self.client.post(url, payload).status_code, 404)
        self.client.force_login(self.admin)
        self.assertEqual(self.client.post(url, payload).status_code, 302)
        course = Course.objects.get()
        detail = reverse("stacklearn_course", args=[course.pk])
        self.client.force_login(self.bob)
        self.assertEqual(self.client.get(detail).status_code, 404)
        self.client.force_login(self.admin)
        self.client.post(detail, {"action":"publish"})
        self.client.force_login(self.bob)
        self.assertContains(self.client.get(detail), "Cours VLAN")
        self.assertNotContains(self.client.get(detail), '"correct"')
        self.client.post(detail, {"action":"quiz", "q0":"0", "q1":"invalid"})
        self.assertFalse(QuizAttempt.objects.exists())
        self.assertEqual(self.client.post(detail, {"action":"quiz", "q0":"0", "q1":"3"}).status_code, 302)
        self.assertEqual(QuizAttempt.objects.get(learner=self.bob).score, 2)
        self.client.force_login(self.admin)
        self.client.post(detail, {"action":"unpublish"})
        self.client.force_login(self.bob)
        self.assertEqual(self.client.get(detail).status_code, 404)

    def test_post_requires_csrf(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.alice)
        self.assertEqual(client.post(reverse("stackflow"), {"action":"create"}).status_code, 403)
