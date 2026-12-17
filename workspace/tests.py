from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase
from django.urls import reverse
from .models import Document, ImportEvent
from services import settings

class WorkspaceTests(TestCase):
    def setUp(self):
        self.config = {**settings.DEFAULTS, "bookstack_url":"https://bookstack.example", "token_id":"id", "token_secret":"secret", "ai_url":"https://ai.example", "ai_model":"test"}
        self.config_patch = patch("services.settings.load", return_value=self.config)
        self.config_patch.start()
        self.addCleanup(self.config_patch.stop)
        self.user = get_user_model().objects.create_user("alice", password="some-long-password-123")
        self.other = get_user_model().objects.create_user("bob", password="some-long-password-123")
        self.client.force_login(self.user)

    def upload(self):
        response = self.client.post("/api/analyze", {"files": SimpleUploadedFile("test.txt", b"Hello StackBridge"), "structure": "true", "relative_paths": ["root/sub/test.txt"]})
        self.assertEqual(response.status_code, 200, response.content)
        return Document.objects.get(pk=response.json()["items"][0]["id"])

    def test_home_and_lists(self):
        doc = self.upload()
        self.assertContains(self.client.get("/"), "Importer un document")
        self.assertContains(self.client.get("/documents/"), doc.title)
        self.assertContains(self.client.get("/history/"), "Historique des imports")
        self.assertEqual(doc.chapter, "sub")
        self.assertEqual(self.client.get("/admin").status_code, 302)
        self.user.is_staff = True
        self.user.save()
        self.assertContains(self.client.get("/admin"), "Connexion BookStack")

    def test_persistent_document_owner(self):
        doc = self.upload()
        client = Client()
        client.force_login(self.user)
        self.assertContains(client.get(f"/api/preview/{doc.pk}"), "Hello StackBridge")
        client.force_login(self.other)
        self.assertEqual(client.get(f"/api/preview/{doc.pk}").status_code, 404)
        self.assertEqual(client.get(f"/api/download/{doc.pk}").status_code, 404)
        self.assertNotContains(client.get("/documents/"), "test.txt")
        client.post(reverse("delete_document", args=[doc.pk]))
        self.assertTrue(Document.objects.filter(pk=doc.pk).exists())

    def test_ai_revision_publish_history(self):
        doc = self.upload()
        with patch("workspace.views.improve_document", return_value="<p>Improved</p>"):
            self.assertEqual(self.client.post(f"/api/ai/{doc.pk}", {}, content_type="application/json").status_code, 200)
            self.assertEqual(self.client.post(f"/api/ai/{doc.pk}/revise", {"comments":"Adjust"}, content_type="application/json").status_code, 200)
        doc.refresh_from_db()
        self.assertEqual(doc.ai_html, "<p>Improved</p>")
        with patch("services.bookstack.chapters", return_value={"sub": 1}), patch("services.bookstack.create_page", return_value={"id": 123}) as publish:
            response = self.client.post("/api/import", {"book_id":1, "items":[{"id":str(doc.pk),"selected": True,"version":"ai"}]}, content_type="application/json")
            self.assertEqual(response.status_code, 200, response.content)
            self.assertIn("<p>Improved</p>", publish.call_args.args)
        self.assertTrue(ImportEvent.objects.filter(owner=self.user, status="success", page_id="123").exists())
        self.client.post(reverse("delete_document", args=[doc.pk]))
        self.assertTrue(ImportEvent.objects.filter(owner=self.user, document=None).exists())

    def test_failed_publication_is_logged(self):
        doc = self.upload()
        with patch("services.bookstack.chapters", return_value={"sub": 1}), patch("services.bookstack.create_page", side_effect=RuntimeError("remote error")):
            response = self.client.post("/api/import", {"book_id":1, "items":[{"id":str(doc.pk),"selected":True,"version":"original"}]}, content_type="application/json")
            self.assertEqual(response.status_code, 400)
        self.assertTrue(ImportEvent.objects.filter(owner=self.user, status="failed").exists())

    def test_csrf_and_auth(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.user)
        self.assertEqual(client.post("/api/books", {}, content_type="application/json").status_code, 403)
        self.assertEqual(Client().get("/api/documents").status_code, 401)

    def test_sanitization(self):
        response = self.client.post("/api/analyze", {"files": SimpleUploadedFile("unsafe.html", b'<p onclick="evil()">OK</p><script>evil()</script><img src="https://evil.example/x"><svg onload="evil()"></svg>')})
        self.assertEqual(response.status_code, 200)
        doc = Document.objects.get()
        self.assertIn("OK", doc.original_html)
        self.assertNotIn("evil", doc.original_html)
        self.assertNotIn("<svg", doc.original_html)

    def test_oidc_local_fallback_window(self):
        import time
        self.config.update({"oidc_enabled": True, "oidc_local_fallback": True})
        self.client.logout()
        valid = {"username": "alice", "password": "some-long-password-123"}
        self.assertEqual(self.client.post(reverse("user_login"), valid).status_code, 200)
        with patch("workspace.views.oidc_discovery", side_effect=RuntimeError("Keycloak offline")):
            self.assertEqual(self.client.get(reverse("oidc_login")).status_code, 302)
        self.assertEqual(self.client.post(reverse("user_login"), valid).status_code, 302)
        self.assertTrue(self.client.session["local_fallback"])
        self.client.logout()
        session = self.client.session
        session["oidc_failure_at"] = time.time() - 700
        session.save()
        self.assertEqual(self.client.post(reverse("user_login"), valid).status_code, 200)
        self.assertNotIn("_auth_user_id", self.client.session)
