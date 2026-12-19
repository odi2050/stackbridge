from io import BytesIO
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings
from django.urls import get_script_prefix, set_script_prefix
from PIL import Image

from services import settings


class PWATests(TestCase):
    def setUp(self):
        self.config = {**settings.DEFAULTS, "token_secret": "private-token",
                       "oidc_client_secret": "private-oidc"}
        self.directory = TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        overrides = override_settings(DATA_DIR=self.directory.name)
        overrides.enable()
        self.addCleanup(overrides.disable)
        config = patch("services.settings.load", return_value=self.config)
        config.start()
        self.addCleanup(config.stop)

    def test_public_manifest_and_icons(self):
        response = self.client.get("/manifest.webmanifest")
        self.assertEqual(response["Content-Type"], "application/manifest+json")
        self.assertEqual(response["Cache-Control"], "no-store")
        manifest = response.json()
        self.assertEqual(manifest["id"], "/")
        self.assertEqual(manifest["start_url"], "/")
        self.assertEqual(manifest["scope"], "/")
        self.assertEqual(manifest["display"], "standalone")
        self.assertEqual(manifest["name"], "StackBridge")
        self.assertNotContains(response, "private-")
        for icon in manifest["icons"]:
            result = self.client.get(icon["src"])
            self.assertEqual(result.status_code, 200)
            self.assertEqual(result["Content-Type"], "image/png")
            self.assertEqual(result["Cache-Control"], "no-store")
            with Image.open(BytesIO(result.content)) as image:
                self.assertEqual(icon["sizes"], f"{image.width}x{image.height}")
        self.assertEqual(self.client.get("/pwa/icon-999.png").status_code, 404)

    def test_admin_branding_and_access(self):
        staff = get_user_model().objects.create_superuser("admin")
        user = get_user_model().objects.create_user("reader")
        self.config["instance_name"] = "Atelier Réseau"
        old = self.client.get("/manifest.webmanifest").json()
        self.client.force_login(user)
        self.assertEqual(self.client.post("/admin/brand", {"action": "remove"}).status_code, 302)
        self.client.force_login(staff)
        data = BytesIO()
        Image.new("RGB", (80, 40), "green").save(data, "PNG")
        self.client.post("/admin/brand", {"logo": SimpleUploadedFile("logo.png", data.getvalue(), "image/png")})
        self.client.logout()
        new = self.client.get("/manifest.webmanifest").json()
        self.assertEqual(new["name"], "Atelier Réseau")
        self.assertEqual(new["id"], old["id"])
        self.assertNotEqual(new["icons"], old["icons"])
        for entry in new["icons"]:
            image = Image.open(BytesIO(self.client.get(entry["src"]).content))
            self.assertEqual(image.getpixel((image.width // 2, image.height // 2)), (0, 128, 0))
            self.assertEqual(image.getpixel((0, 0)), (255, 255, 255))
        self.client.force_login(staff)
        self.client.post("/admin/brand", {"action": "remove"})
        self.assertEqual(self.client.get("/manifest.webmanifest").json()["icons"], old["icons"])

    def test_authentication_and_cache_headers(self):
        self.config["oidc_enabled"] = True
        login = self.client.get("/auth/login")
        self.assertContains(login, 'rel="manifest"')
        self.assertContains(login, "data-pwa-install")
        self.assertContains(login, "/auth/oidc/login")
        for url in ("/", "/auth/login", "/auth/oidc/callback?state=bad", "/api/documents"):
            self.assertEqual(self.client.get(url)["Cache-Control"], "no-store")
        worker = self.client.get("/service-worker.js")
        self.assertEqual(worker["Content-Type"], "application/javascript")
        self.assertEqual(worker["Service-Worker-Allowed"], "/")
        self.assertEqual(worker["Cache-Control"], "no-store")
        self.assertNotIn(b"caches.", b"".join(worker.streaming_content))
        self.client.force_login(get_user_model().objects.create_superuser("staff"))
        for url in ("/", "/documents/", "/history/", "/flow/", "/intelligence/", "/collaboration/", "/learn/"):
            response = self.client.get(url)
            self.assertContains(response, 'rel="manifest"')
            self.assertEqual(response["Cache-Control"], "no-store")
        self.assertEqual(self.client.post("/auth/logout")["Cache-Control"], "no-store")

    def test_prefix(self):
        original = get_script_prefix()
        try:
            # Django's WSGIHandler sets this from FORCE_SCRIPT_NAME; the test
            # client bypasses WSGIHandler, so reproduce that setup explicitly.
            set_script_prefix("/import-document/")
            client = Client(SCRIPT_NAME="/import-document")
            response = client.get("/manifest.webmanifest")
            manifest = response.json()
            self.assertEqual(manifest["scope"], "/import-document/")
            self.assertEqual(manifest["start_url"], manifest["scope"])
            self.assertEqual(manifest["id"], manifest["scope"])
            self.assertTrue(all(icon["src"].startswith("/import-document/pwa/") for icon in manifest["icons"]))
            self.assertEqual(client.get("/service-worker.js")["Service-Worker-Allowed"], manifest["scope"])
            self.assertContains(client.get("/auth/login"), 'href="/import-document/manifest.webmanifest"')
        finally:
            set_script_prefix(original)
