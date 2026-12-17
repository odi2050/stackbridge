"""Isolated browser integration fixture. It must never be used as an application server."""
import json
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

if os.getenv("STACKBRIDGE_BROWSER_TEST") != "1" or not os.getenv("STACKBRIDGE_DATA_DIR"):
    raise SystemExit("Set STACKBRIDGE_BROWSER_TEST=1 and an isolated STACKBRIDGE_DATA_DIR.")
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "stackbridge.settings")
import django
django.setup()
from django.core.management import call_command
from django.contrib.auth import get_user_model
from workspace.models import Document
from services import settings
from stackbridge.wsgi import application
from waitress import serve

call_command("migrate", interactive=False, verbosity=0)
call_command("collectstatic", interactive=False, verbosity=0)
users = get_user_model()
alice = users.objects.create_user(username="alice", password="test-browser-password-123")
users.objects.create_user(username="bob", password="test-browser-password-123")
Document.objects.create(owner=alice, title="Procédure VLAN", source_name="vlan.txt",
                        original_html="<p>alpha beta gamma. Le VLAN 42 segmente le réseau.</p>")
Document.objects.create(owner=alice, title="Routage VLAN", source_name="routage.txt",
                        original_html="<p>Le VLAN 42 utilise une passerelle.</p>")
config = {**settings.DEFAULTS, "ai_url": "http://127.0.0.1:19091/v1", "ai_model": "fake-local"}
settings.load = lambda: config.copy()


class MockAI(BaseHTTPRequestHandler):
    def do_POST(self):
        self.rfile.read(int(self.headers.get("Content-Length", 0)))
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps({"choices": [{"message": {
            "content": "Le VLAN 42 segmente le réseau [S1] et utilise une passerelle [S2]."}}]}).encode())


threading.Thread(target=ThreadingHTTPServer(("127.0.0.1", 19091), MockAI).serve_forever, daemon=True).start()
serve(application, host="127.0.0.1", port=15050, threads=8)
