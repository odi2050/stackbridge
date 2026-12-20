import io
import json
import os
import tempfile
from pathlib import Path
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse

from stackportal.management.commands.run_portal_worker import run_one
from stackportal.models import Job, ModuleAccess, PortalPolicy, Preferences


class PortalTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user("test-user", password="local-password-123")
        self.client.force_login(self.user)

    def test_home_and_fallback(self):
        self.assertRedirects(self.client.get("/"), "/portail/")
        with self.settings(MODULES={}):
            self.assertContains(self.client.get("/portail/"), "Aucune application disponible.")
            Preferences.objects.create(user=self.user, landing="ai")
            PortalPolicy.objects.create(pk=1, landing="bridge")
            self.assertRedirects(self.client.get("/"), "/portail/")

    def test_job_status_private(self):
        job = Job.objects.create(owner=self.user, module="bridge", label="OCR", action="convert", input_data="secret")
        url = reverse("portal-job", kwargs={"pk": job.pk})
        self.assertEqual(self.client.get(url + "?status=1").json()["state"], "queued")
        self.assertNotContains(self.client.get(url), "secret")
        other = get_user_model().objects.create_user("other")
        self.client.force_login(other)
        self.assertEqual(self.client.get(url).status_code, 404)

    def test_non_staff_cannot_change_global_default(self):
        response = self.client.post(reverse("portal-preferences"), {"landing": "", "scope": "global"})
        self.assertEqual(response.status_code, 403)
        self.assertFalse(PortalPolicy.objects.exists())


class InstalledTests(TestCase):
    def setUp(self):
        if not {"bridge", "ai", "learn"} <= settings.MODULES.keys():
            self.skipTest("Installez les trois modules de test.")
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.enterContext(self.settings(DATA_DIR=Path(self.directory.name)))
        self.staff = get_user_model().objects.create_user("admin", is_staff=True)
        self.user = get_user_model().objects.create_user("author")
        self.client.force_login(self.user)

    def test_default_and_restricted_module(self):
        index = reverse("ai:index")
        self.client.force_login(self.staff)
        self.client.post(reverse("portal-preferences"), {"landing": "ai", "scope": "global"})
        self.client.force_login(self.user)
        self.assertRedirects(self.client.get("/"), index)
        self.client.post(reverse("portal-preferences"), {"landing": "bridge"})
        self.assertRedirects(self.client.get("/"), reverse("bridge:index"), fetch_redirect_response=False)
        self.client.post(reverse("portal-preferences"), {"landing": "portal"})
        self.assertRedirects(self.client.get("/"), reverse("portal-home"))
        access = ModuleAccess.objects.create(slug="ai")
        access.groups.add(Group.objects.create(name="analyse documentaire"))
        self.assertEqual(self.client.get(index).status_code, 404)
        self.assertNotContains(self.client.get(reverse("portal-home")), "StackAI")

    def test_scan_fallback_gallery_resume_and_preview(self):
        from PIL import Image
        from portal_integrations.bookstack import BookStackError
        from stackportal_bridge.models import Document, Publication

        output = io.BytesIO()
        Image.new("RGB", (200, 150), "white").save(output, "PNG")
        png = output.getvalue()
        with patch("services.converter.image_to_text", return_value=("", "OCR sans texte exploitable")):
            response = self.client.post(reverse("bridge:atelier"), {"files": SimpleUploadedFile("scan.png", png)})
            self.assertEqual(response.status_code, 302)
            self.assertFalse(Document.objects.exists())
            job = Job.objects.get(action="convert")
            self.assertEqual(job.state, Job.State.QUEUED)
            self.assertTrue(run_one())
        document = Document.objects.get()
        self.assertFalse(document.metadata["ocr"])
        self.assertContains(self.client.get(reverse("bridge:document", args=[document.pk])), "OCR sans texte exploitable")
        preview = self.client.get(reverse("bridge:preview", args=[document.pk]))
        self.assertContains(preview, "data:image/png;base64,")
        self.assertEqual(preview.headers["X-Frame-Options"], "SAMEORIGIN")

        env = {
            "STACKPORTAL_BOOKSTACK_URL": "https://bookstack.example",
            "STACKPORTAL_BOOKSTACK_WRITE_TOKEN_ID": "id",
            "STACKPORTAL_BOOKSTACK_WRITE_TOKEN_SECRET": "hidden-secret",
        }
        url = reverse("bridge:document", args=[document.pk])
        payload = {"action": "publish", "book_id": "3", "version": "original"}

        with patch.dict(os.environ, env), patch("portal_integrations.bookstack.BookStack.request") as request:
            request.side_effect = [{"id": 8}, BookStackError("Droits insuffisants.", definitive=True)]
            self.client.post(url, payload)
            job = Job.objects.get(action="publish")
            self.assertNotIn("hidden-secret", job.input_data)
            run_one()
            job.refresh_from_db()
            self.assertEqual(job.state, Job.State.FAILED)
            publication = Publication.objects.get()
            self.assertEqual(publication.page_id, 8)
            self.assertEqual(publication.pending, "")
            request.reset_mock()
            request.side_effect = [{"url": "/uploads/images/scan.png"}, {"id": 8}]
            self.client.post(url, payload)
            run_one()
            publication.refresh_from_db()
            self.assertTrue(publication.completed)
            self.assertEqual(request.call_count, 2)
            upload, update = request.call_args_list
            self.assertEqual(upload.args, ("POST", "image-gallery"))
            self.assertEqual(upload.kwargs["data"], {"type": "gallery", "uploaded_to": "8", "name": "Image 1"})
            self.assertEqual(upload.kwargs["files"]["image"][1], png)
            self.assertEqual(update.args, ("PUT", "pages/8"))
            self.assertIn("https://bookstack.example/uploads/images/scan.png", update.kwargs["json"]["html"])
            self.assertNotIn("base64", update.kwargs["json"]["html"])

    def test_image_pdf_skips_ocr(self):
        import pymupdf
        from stackportal_bridge.models import Document

        with pymupdf.open() as pdf:
            pdf.new_page()
            payload = pdf.tobytes()
        with patch("services.converter.image_to_text") as ocr:
            self.client.post(reverse("bridge:atelier"), {
                "files": SimpleUploadedFile("scan.pdf", payload), "image_only": "on",
            })
            run_one()
            ocr.assert_not_called()
        document = Document.objects.get()
        self.assertEqual(document.metadata["images"], 1)
        self.assertIn("data:image/png;base64,", document.original)

    def test_indeterminate_bookstack_result_is_not_replayed(self):
        from portal_integrations.bookstack import BookStack, BookStackError
        from stackportal_bridge.models import Document
        from stackportal_bridge.publishing import publish
        from stackportal.jobs import JobError
        import uuid

        document = Document.objects.create(owner=self.user, batch=uuid.uuid4(), name="Page", original="<p>Test.</p>")
        with patch.dict(os.environ, {"STACKPORTAL_BOOKSTACK_URL": "https://bookstack.example"}):
            with patch.object(BookStack, "request", side_effect=BookStackError("Délai dépassé.")) as call:
                client = BookStack("id", "secret")
                with self.assertRaises(BookStackError):
                    publish(document, "original", 1, client, lambda label: None)
                with self.assertRaisesMessage(JobError, "résultat incertain"):
                    publish(document, "original", 1, client, lambda label: None)
                self.assertEqual(call.call_count, 1)

    def test_ai_cites_multiple_documents(self):
        env = {"STACKPORTAL_AI_URL": "https://ai.example/v1", "STACKPORTAL_AI_MODEL": "test"}
        files = [SimpleUploadedFile("dot1x.txt", b"802.1X authentification filaire"),
                 SimpleUploadedFile("ise.md", b"802.1X journalisation Cisco ISE")]
        with patch.dict(os.environ, env), patch("services.document_ai.complete", return_value="Voir [S1] et [S2]."):
            response = self.client.post(reverse("ai:index"), {"files": files, "action": "question", "question": "802.1X ?"})
            self.assertRedirects(response, reverse("portal-job", args=[Job.objects.get().pk]))
            run_one()
        job = Job.objects.get()
        self.assertEqual(job.state, Job.State.DONE)
        self.assertEqual({row["title"] for row in job.result["citations"]}, {"dot1x.txt", "ise.md"})
        self.assertContains(self.client.get(reverse("ai:result", args=[job.pk])), "Voir [S1] et [S2].")

    def test_learn_generates_edits_publishes_and_scores(self):
        from stackportal_learn.models import Attempt, Course

        response = {
            "title": "Cours réseau", "lesson": "Le cours explique le contrôle d’accès.",
            "questions": [{"text": f"Question {i}", "options": list("ABCD"), "correct": 0, "explanation": "Voir le cours."}
                          for i in range(3)],
        }
        env = {"STACKPORTAL_AI_URL": "https://ai.example/v1", "STACKPORTAL_AI_MODEL": "test"}
        with patch.dict(os.environ, env), patch("services.document_ai.complete", return_value=json.dumps(response)):
            submitted = self.client.post(reverse("learn:index"), {
                "files": SimpleUploadedFile("reseau.md", b"Le protocole 802.1X controle les acces."),
                "action": "generate", "count": "3", "difficulty": "initiation",
            })
            self.assertEqual(submitted.status_code, 302)
            run_one()
        course = Course.objects.get()
        self.assertFalse(course.published)
        edit = reverse("learn:edit", args=[course.pk])
        self.assertContains(self.client.get(edit), "Modifier le brouillon")
        form = {
            "title": "Cours révisé", "lesson": "Introduction corrigée", "quiz-TOTAL_FORMS": "3",
            "quiz-INITIAL_FORMS": "3",
        }
        for index in range(3):
            values = {"text": f"Question {index}", "correct": "0", "explanation": "Voir le cours.",
                      **{f"option_{i}": value for i, value in enumerate("ABCD", 1)}}
            form.update({f"quiz-{index}-{key}": value for key, value in values.items()})
        self.assertEqual(self.client.post(edit, form).status_code, 302)
        course.refresh_from_db()
        self.assertEqual(course.title, "Cours révisé")
        url = reverse("learn:course", args=[course.pk])
        learner = get_user_model().objects.create_user("learner")
        self.client.force_login(learner)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.client.force_login(self.user)
        self.assertEqual(self.client.post(url, {"action": "publish"}).status_code, 302)
        self.client.force_login(learner)
        self.assertNotContains(self.client.get(url), "Voir le cours.")
        self.client.post(url, {"action": "quiz", "q0": "0", "q1": "1", "q2": "0"})
        self.assertEqual(Attempt.objects.get(learner=learner).score, 2)
        self.assertContains(self.client.get(url), "Voir le cours.")

    def test_collection_reuses_index_and_is_private(self):
        from stackportal_ai.models import Collection

        self.client.post(reverse("ai:index"), {"action": "new_collection", "name": "Réseau"})
        collection = Collection.objects.get(owner=self.user)
        url = reverse("ai:collection", args=[collection.pk])
        self.client.post(url, {
            "action": "add", "files": SimpleUploadedFile("8021x.txt", b"802.1X controle les ports Ethernet."),
        })
        run_one()
        source = collection.sources.get()
        self.assertIn("Ethernet", source.passages[0])
        env = {"STACKPORTAL_AI_URL": "https://ai.example/v1", "STACKPORTAL_AI_MODEL": "test"}
        with patch.dict(os.environ, env), patch("services.document_ai.complete", return_value="Ethernet [S1]."):
            self.client.post(url, {"action": "question", "question": "Ethernet ?"})
            run_one()
        result = Job.objects.get(action="analyze")
        self.assertEqual(result.result["citations"][0]["title"], "8021x.txt")
        self.client.force_login(self.staff)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.get(reverse("ai:result", args=[result.pk])).status_code, 404)

    def test_rag_checks_bookstack_access_before_using_cached_passage(self):
        from portal_integrations.bookstack import BookStackError
        from stackportal_ai.models import Collection

        collection = Collection.objects.create(owner=self.user, name="Documentation")
        collection.sources.create(
            key="1", title="Confidentiel", fingerprint="hash", source_url="https://bookstack.example/link/44",
            page_id=44, passages=["passage confidentiel"],
        )
        env = {
            "STACKPORTAL_BOOKSTACK_URL": "https://bookstack.example", "STACKPORTAL_BOOKSTACK_READ_TOKEN_ID": "id",
            "STACKPORTAL_BOOKSTACK_READ_TOKEN_SECRET": "hidden", "STACKPORTAL_AI_URL": "https://ai.example/v1",
            "STACKPORTAL_AI_MODEL": "test",
        }
        with patch.dict(os.environ, env), patch("services.document_ai.complete") as provider:
            with patch("portal_integrations.bookstack.BookStack.page", side_effect=BookStackError("Droits insuffisants.")):
                self.client.post(reverse("ai:collection", args=[collection.pk]),
                                 {"action": "question", "question": "passage confidentiel ?"})
                run_one()
            provider.assert_not_called()
        job = Job.objects.get(action="analyze")
        self.assertEqual(job.state, Job.State.FAILED)
        self.assertEqual(job.result["message"], "Droits insuffisants.")

    def test_module_settings_override_environment_and_hide_secrets(self):
        from portal_integrations.provider import config
        from stackportal.models import IntegrationSetting

        url = reverse("portal-configuration")
        self.assertEqual(self.client.get(url).status_code, 403)
        self.client.force_login(self.staff)
        self.assertContains(self.client.get(url), "StackAI")
        with self.settings(STACKBRIDGE_DEFAULTS_PROVIDER=None):
            response = self.client.post(url, {
                "section": "provider", "STACKPORTAL_AI_URL": "https://provider.test/v1",
                "STACKPORTAL_AI_MODEL": "local-model", "STACKPORTAL_AI_API_KEY": "private-key-fixture",
                "STACKPORTAL_AI_CHUNK_TOKENS": "1800",
            })
            self.assertRedirects(response, url + "?section=provider")
            self.assertNotContains(self.client.get(url + "?section=provider"), "private-key-fixture")
            self.assertNotIn("private-key-fixture", IntegrationSetting.objects.get(pk="STACKPORTAL_AI_API_KEY").value)
            with patch.dict(os.environ, {"STACKPORTAL_AI_MODEL": "old-model"}):
                self.assertEqual(config()["ai_model"], "local-model")
                self.assertEqual(config()["ai_api_key"], "private-key-fixture")

    def test_original_workspace_uses_background_without_leaving_import(self):
        from workspace.models import Document

        home = self.client.get(reverse("home"))
        self.assertContains(home, 'id="workspace-flow" hidden')
        self.assertContains(home, 'id="reload-books"')
        self.assertContains(home, 'src="/static/django-workspace.js"')
        request = self.client.post("/stackbridge/api/analyze", {
            "files": SimpleUploadedFile("original.txt", b"Original workflow"),
        })
        self.assertEqual(request.status_code, 202)
        endpoint = request.json()["job_url"]
        self.assertFalse(Document.objects.exists())
        self.assertEqual(self.client.get(endpoint).status_code, 202)
        run_one()
        result = self.client.get(endpoint).json()
        self.assertTrue(result["success"])
        document = Document.objects.get()
        self.assertContains(self.client.get(f"/stackbridge/api/preview/{document.pk}"), "Original workflow")
        self.client.force_login(self.staff)
        self.assertEqual(self.client.get(endpoint).status_code, 404)
        self.assertContains(self.client.get(reverse("admin")), "Journalisation détaillée globale")
        manifest = self.client.get(reverse("pwa_manifest"))
        self.assertEqual(manifest.json()["scope"], "/stackbridge/")
        self.assertEqual(self.client.get(reverse("pwa_worker")).headers["Service-Worker-Allowed"], "/stackbridge/")

    def test_workspace_gallery_resumes_the_original_page(self):
        from workspace.models import Document, ImportEvent
        from portal_integrations.bookstack import BookStackError
        from PIL import Image

        output = io.BytesIO()
        Image.new("RGB", (20, 20), "white").save(output, "PNG")
        self.client.post("/stackbridge/api/analyze", {
            "files": SimpleUploadedFile("test.png", output.getvalue()), "image_only": "true",
        })
        run_one()
        document = Document.objects.get()
        payload = {"book_id": 7, "items": [{"id": str(document.pk), "selected": True, "version": "original"}]}
        env = {
            "STACKPORTAL_BOOKSTACK_URL": "https://bookstack.example",
            "STACKPORTAL_BOOKSTACK_WRITE_TOKEN_ID": "id",
            "STACKPORTAL_BOOKSTACK_WRITE_TOKEN_SECRET": "hidden",
        }
        with patch.dict(os.environ, env), patch("workspace.views.bookstack.chapters", return_value={}), \
                patch("portal_integrations.bookstack.BookStack.request") as request:
            request.side_effect = [{"id": 8}, BookStackError("Droits insuffisants.", definitive=True)]
            queued = self.client.post("/stackbridge/api/import", payload, content_type="application/json")
            run_one()
            self.assertEqual(self.client.get(queued.json()["job_url"]).status_code, 400)
            self.assertEqual(ImportEvent.objects.get(status="failed").page_id, "8")
            request.reset_mock()
            request.side_effect = [{"url": "/uploads/reprise.png"}, {"id": 8}]
            queued = self.client.post("/stackbridge/api/import", payload, content_type="application/json")
            run_one()
            self.assertTrue(self.client.get(queued.json()["job_url"]).json()["success"])
            self.assertEqual([call.args[:2] for call in request.call_args_list],
                             [("POST", "image-gallery"), ("PUT", "pages/8")])
            self.assertEqual(ImportEvent.objects.get(status="success").page_id, "8")
