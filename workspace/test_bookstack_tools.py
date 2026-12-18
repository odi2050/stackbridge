import io
import json
from datetime import timedelta
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import Client, TestCase, override_settings
from django.utils import timezone
from PIL import Image

from services import settings as app_settings
from stackbridge_addons.flow.graph import template_graph

from .bookstack_source import BookStackSource, SourceError
from .models import Course, Document, ImportEvent, QuizAttempt, Workflow, WorkflowRun


@override_settings(STACKBRIDGE_LEGACY_TOOLS=False)
class BookStackToolsTests(TestCase):
    def setUp(self):
        self.config = {
            **app_settings.DEFAULTS, "bookstack_url": "https://bookstack.example",
            "module_token_id": "read-only", "module_token_secret": "secret",
            "ai_url": "https://model.example/v1", "ai_model": "local",
        }
        cfg = patch("services.settings.load", side_effect=lambda: dict(self.config))
        cfg.start()
        self.addCleanup(cfg.stop)
        self.user = get_user_model().objects.create_user("reader")
        self.staff = get_user_model().objects.create_superuser("local-admin", password="random-test-pass-abc")
        self.client.force_login(self.user)
        self.members = Group.objects.create(name="Documentation")
        self.user.groups.add(self.members)

    def grant(self, *permissions):
        self.members.permissions.add(*Permission.objects.filter(content_type__app_label="workspace", codename__in=permissions))

    def remote(self, endpoint, **kwargs):
        self.called.append((endpoint, kwargs))
        if endpoint == "books":
            return {"data": [{"id": 5, "name": "Infrastructure"}]}
        if endpoint == "pages":
            return {"data": [{"id": 7, "name": "Segmentation"}, {"id": 8, "name": "Routage"}], "total": 2}
        if endpoint == "pages/7":
            return {"id": 7, "name": "Segmentation", "html": "<p>Le VLAN 42 segmente le réseau.</p>",
                    "comments": {"active": [{"comment": {"local_id": 11, "created_by": {"name": "Équipe réseau"},
                                                         "html": "<p>À valider.</p>"}, "children": [
                                                            {"comment": {"local_id": 12, "html": "<p>Validé.</p>"}, "children": []},
                                                         ]}], "archived": []}}
        if endpoint == "pages/8":
            return {"id": 8, "name": "Routage", "html": "<p>Le VLAN 42 utilise la passerelle.</p>"}
        if endpoint == "comments":
            return {"id": 100}
        raise SourceError("Page inaccessible.")

    def bookstack(self):
        self.called = []
        return patch.object(BookStackSource, "call", side_effect=self.remote)

    def test_role_hides_links_and_denies_deep_routes(self):
        self.grant("use_collab")
        with self.bookstack():
            self.assertContains(self.client.get("/"), "StackCollab")
            self.assertNotContains(self.client.get("/"), "StackLearn")
            self.assertEqual(self.client.get("/learn/").status_code, 404)
            self.assertEqual(self.client.get("/flow/builder/").status_code, 404)
            self.assertEqual(self.client.get("/collaboration/").status_code, 200)
        self.config["restrict_core"] = True
        self.assertNotContains(self.client.get("/"), "Nouvel import")
        self.assertEqual(self.client.post("/api/books").status_code, 403)
        self.grant("use_import")
        self.assertContains(self.client.get("/"), "Nouvel import")

    def test_local_and_oidc_administrators_have_the_same_access(self):
        self.config.update(oidc_enabled=True, oidc_issuer="https://sso.example/realm",
                           oidc_client_id="stackbridge", oidc_admin_role="/StackBridge")
        session = self.client.session
        session["verified_oidc"] = {"issuer": self.config["oidc_issuer"], "client": "stackbridge", "roles": ["/StackBridge"]}
        session.save()
        self.assertContains(self.client.get("/admin"), "Administration")
        self.assertContains(self.client.get("/gestion/"), "Comptes et droits")
        self.assertFalse(get_user_model().objects.get(pk=self.user.pk).is_superuser)
        self.config["oidc_admin_role"] = "/NewRole"
        self.assertEqual(self.client.get("/admin").status_code, 302)
        self.grant("administer_stackbridge")
        self.assertEqual(self.client.get("/gestion/").status_code, 200)
        self.client.force_login(self.staff)
        self.assertEqual(self.client.get("/gestion/").status_code, 200)

    def test_brand_upload_and_name(self):
        self.config["instance_name"] = "Atelier Réseau"
        with TemporaryDirectory() as directory, override_settings(DATA_DIR=directory):
            self.assertContains(self.client.get("/"), "Atelier Réseau")
            png = io.BytesIO()
            Image.new("RGB", (10, 10), "green").save(png, "PNG")
            self.client.force_login(self.staff)
            result = self.client.post("/admin/brand", {"logo": SimpleUploadedFile("icon.png", png.getvalue(), "image/png")})
            self.assertEqual(result.status_code, 302)
            self.assertEqual(self.client.get("/brand/logo.png")["Content-Type"], "image/png")
            self.assertContains(self.client.get("/"), "/brand/logo.png")
            self.client.post("/admin/brand", {"action": "remove"})
            self.assertEqual(self.client.get("/brand/logo.png").status_code, 404)

    def test_rag_reads_both_pages_from_bookstack(self):
        self.grant("use_ai")
        with self.bookstack(), patch("services.rag_engine.generate", return_value="Le VLAN 42 [S1] [S2]") as llm:
            response = self.client.post("/intelligence/", {"action": "question", "pages": ["7", "8"], "question": "Quel réseau utilise le VLAN 42 ?"})
        self.assertContains(response, "Le VLAN 42 [S1] [S2]")
        self.assertContains(response, "https://bookstack.example/link/7")
        self.assertContains(response, "https://bookstack.example/link/8")
        self.assertEqual({row["url"] for row in llm.call_args.args[2]}, {
            "https://bookstack.example/link/7", "https://bookstack.example/link/8"})
        self.assertFalse(Document.objects.exists())

    def test_collab_reads_threads_and_posts_replies_as_personal_user(self):
        self.grant("use_collab")
        with self.bookstack():
            result = self.client.get("/collaboration/?page=7")
            self.assertContains(result, "À valider.")
            self.assertContains(result, "Validé.")
            self.assertContains(result, "Équipe réseau")
            self.client.post("/collaboration/?page=7", {"text": "Test"})
            self.assertFalse(any(endpoint == "comments" for endpoint, _ in self.called))
            self.client.post("/collaboration/", {"action": "connect_bookstack", "token_id": "reader", "secret": "personal"})
            result = self.client.post("/collaboration/?page=7", {"text": "<script>", "reply_to": "11"})
            self.assertEqual(result.status_code, 302)
            self.assertEqual(self.called[-1], ("comments", {"payload": {"page_id": 7, "reply_to": 11, "html": "<p>&lt;script&gt;</p>"}}))

    def test_generated_course_checks_source_access_and_scores_quiz(self):
        self.grant("use_learn")
        lesson = {"title": "Le VLAN dans le réseau", "lesson": "Leçon générée",
                  "questions": [{"text": "Quel VLAN ?", "options": ["41", "42", "43", "44"], "correct": 1}]}
        with self.bookstack(), patch("services.document_ai.complete", return_value=json.dumps(lesson)):
            response = self.client.post("/learn/", {"action": "generate", "page": "7"})
            course = Course.objects.get(bookstack_page_id=7)
            self.assertRedirects(response, f"/learn/{course.pk}/", fetch_redirect_response=False)
            self.assertContains(self.client.get(response.url), "Leçon générée")
            self.client.post(response.url, {"action": "publish"})
            self.client.post(response.url, {"action": "quiz", "q0": "1"})
            self.assertEqual(QuizAttempt.objects.get().score, 1)
        with patch.object(BookStackSource, "call", side_effect=SourceError("Accès retiré.")):
            self.assertRedirects(self.client.get(response.url), "/learn/", fetch_redirect_response=False)

    def test_flow_runs_on_page_and_enforces_stackai_permission(self):
        self.grant("use_flow", "use_ai")
        workflow = Workflow.objects.create(owner=self.user, name="Résumé", graph=template_graph([{"label": "Résumé", "kind": "ai"}]))
        with self.bookstack(), patch("services.document_ai.analyze", return_value=("Résumé du VLAN", "texte intégral")) as llm:
            self.client.post("/flow/", {"action": "start", "workflow": workflow.pk, "page": "7"})
            run = WorkflowRun.objects.get()
            self.assertTrue(run.finished)
            self.assertEqual(run.bookstack_page_id, 7)
            self.assertIsNone(run.document)
            self.assertIn("VLAN 42", llm.call_args.args[0])
            self.assertContains(self.client.get(f"/flow/{run.pk}/step"), "Résumé du VLAN")
            self.members.permissions.remove(Permission.objects.get(content_type__app_label="workspace", codename="use_ai"))
            self.client.post("/flow/", {"action": "start", "workflow": workflow.pk, "page": "7"})
            self.assertEqual(llm.call_count, 1)
            self.assertEqual(WorkflowRun.objects.order_by("-pk").first().graph_state, "failed")

    def test_temporary_document_is_session_scoped_and_deleted_at_publish(self):
        self.config["retain_documents"] = False
        upload = self.client.post("/api/analyze", {"files": SimpleUploadedFile("example.txt", b"Contents")}).json()
        self.assertTrue(upload["temporary"])
        key = upload["items"][0]["id"]
        self.assertEqual(self.client.get(f"/api/preview/{key}").status_code, 200)
        other_session = Client()
        other_session.force_login(self.user)
        self.assertEqual(other_session.get(f"/api/preview/{key}").status_code, 404)
        self.assertEqual(self.client.get("/api/documents").json()["items"], [])
        with patch("services.bookstack.chapters", return_value={}), patch("services.bookstack.create_page", return_value={"id": 7}):
            response = self.client.post("/api/import", {"book_id": 1, "items": [{"selected": True, "id": key}]}, content_type="application/json")
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Document.objects.filter(pk=key).exists())
        self.assertEqual(ImportEvent.objects.get().page_id, "7")

    def test_scheduled_retention_excludes_expired_archives_and_preserves_audit(self):
        document = Document.objects.create(owner=self.user, title="Example", original_html="<p>Example</p>")
        Document.objects.filter(pk=document.pk).update(created_at=timezone.now() - timedelta(days=4))
        event = ImportEvent.objects.create(owner=self.user, document=document, title=document.title,
                                           book_id=1, page_id=7, status="success", version="original")
        self.config["retention_days"] = "2"
        self.assertEqual(self.client.get(f"/api/preview/{document.pk}").status_code, 404)
        call_command("maintain_documents")
        self.assertFalse(Document.objects.filter(pk=document.pk).exists())
        event.refresh_from_db()
        self.assertIsNone(event.document)
