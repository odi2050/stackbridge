import time

from bs4 import BeautifulSoup

import app as stackbridge
from conftest import analyze_text


def test_navigation_and_revision_controls_are_rendered(client):
    response = client.get("/")
    assert response.status_code == 200
    soup = BeautifulSoup(response.get_data(as_text=True), "html.parser")
    links = {link.get("href") for link in soup.select(".step[data-target]")}
    assert links == {"#destination", "#documents", "#review", "#publish"}
    assert soup.select_one("#download-version") is not None
    assert soup.select_one("#revision-comments") is not None
    assert soup.select_one("#revise-ai") is not None


def test_text_analysis_preview_and_expiration(client, analyzed_item):
    response = client.get(f"/api/preview/{analyzed_item['id']}")
    assert response.status_code == 200
    assert "Hello StackBridge" in response.get_json()["html"]
    stackbridge.CACHE[analyzed_item["id"]]["time"] = time.time() - (stackbridge.TEMP_TTL_MINUTES * 60) - 1
    response = client.get(f"/api/preview/{analyzed_item['id']}")
    assert response.status_code == 404
    assert analyzed_item["id"] not in stackbridge.CACHE


def test_cached_document_is_private_to_browser_session(client, analyzed_item):
    other_browser = stackbridge.app.test_client()
    response = other_browser.get(f"/api/preview/{analyzed_item['id']}")
    assert response.status_code == 404


def test_logout_removes_documents_owned_by_session(client, analyzed_item):
    assert analyzed_item["id"] in stackbridge.CACHE
    response = client.get("/auth/logout")
    assert response.status_code == 302
    assert analyzed_item["id"] not in stackbridge.CACHE


def test_ai_uses_only_saved_connection_and_parallel_setting(client, analyzed_item, monkeypatch):
    captured = {}

    def fake_improve(*args, **kwargs):
        captured["args"] = args
        captured["kwargs"] = kwargs
        return "<h2>Version IA</h2>"

    monkeypatch.setattr(stackbridge, "improve", fake_improve)
    response = client.post(
        f"/api/ai/{analyzed_item['id']}",
        json={
            "level": "structure",
            "url": "http://attacker.invalid/v1",
            "model": "attacker-model",
            "api_key": "attacker-key",
        },
    )
    assert response.status_code == 200
    assert captured["args"][1] == "http://ai.internal/v1"
    assert captured["args"][2] == "model-a"
    assert captured["args"][3] == "saved-ai-secret"
    assert captured["args"][11] == "4"
    assert captured["kwargs"]["feedback"] == ""


def test_selected_ai_version_is_imported(client, analyzed_item, monkeypatch):
    stackbridge.CACHE[analyzed_item["id"]]["ai"] = "<h2>Version IA</h2>"
    captured = {}
    monkeypatch.setattr(stackbridge.bookstack, "chapters", lambda *args, **kwargs: {})

    def create_page(*args, **kwargs):
        captured["html"] = args[4]
        captured["kwargs"] = kwargs
        return {"id": 99}

    monkeypatch.setattr(stackbridge.bookstack, "create_page", create_page)
    response = client.post(
        "/api/import",
        json={"book_id": 1, "items": [{"id": analyzed_item["id"], "selected": True, "version": "ai"}]},
    )
    assert response.status_code == 200
    assert captured["html"] == "<h2>Version IA</h2>"
    assert response.get_json()["results"][0]["version"] == "ai"


def test_ai_import_never_falls_back_silently_to_original(client, analyzed_item, monkeypatch):
    create_page_called = False
    monkeypatch.setattr(stackbridge.bookstack, "chapters", lambda *args, **kwargs: {})

    def create_page(*args, **kwargs):
        nonlocal create_page_called
        create_page_called = True

    monkeypatch.setattr(stackbridge.bookstack, "create_page", create_page)
    response = client.post(
        "/api/import",
        json={"book_id": 1, "items": [{"id": analyzed_item["id"], "selected": True, "version": "ai"}]},
    )
    assert response.status_code == 400
    assert "version IA" in response.get_json()["message"]
    assert create_page_called is False


def test_new_chapter_id_is_used_for_page_creation(client, monkeypatch):
    item = analyze_text(client, name="Folder/page.txt")
    stackbridge.CACHE[item["id"]]["chapter"] = "Folder"
    captured = {}
    monkeypatch.setattr(stackbridge.bookstack, "chapters", lambda *args, **kwargs: {})
    monkeypatch.setattr(stackbridge.bookstack, "create_chapter", lambda *args, **kwargs: 42)

    def create_page(*args, **kwargs):
        captured.update(kwargs)
        return {"id": 100}

    monkeypatch.setattr(stackbridge.bookstack, "create_page", create_page)
    response = client.post(
        "/api/import",
        json={"book_id": 1, "items": [{"id": item["id"], "selected": True, "version": "original"}]},
    )
    assert response.status_code == 200
    assert captured["chapter_id"] == 42
    assert captured["book_id"] is None


def test_revision_chat_and_download(client, analyzed_item, monkeypatch):
    calls = []

    def fake_improve(*args, **kwargs):
        calls.append((args, kwargs))
        return "<h2>Révision finale</h2>" if kwargs.get("feedback") else "<h2>Version IA</h2>"

    monkeypatch.setattr(stackbridge, "improve", fake_improve)
    assert client.post(f"/api/ai/{analyzed_item['id']}", json={"level": "structure"}).status_code == 200
    response = client.post(
        f"/api/ai/{analyzed_item['id']}/revise",
        json={"comments": "Raccourcis l'introduction et conserve le tableau.", "level": "structure"},
    )
    assert response.status_code == 200
    revisions = response.get_json()["revisions"]
    assert revisions[-2]["role"] == "user"
    assert revisions[-1]["message"] == "Révision IA n°1 générée."
    assert calls[-1][1]["feedback"].startswith("Raccourcis")
    preview = client.get(f"/api/preview/{analyzed_item['id']}?version=ai")
    assert "Révision finale" in preview.get_json()["html"]
    download = client.get(f"/api/download/{analyzed_item['id']}?version=ai")
    assert download.status_code == 200
    assert "attachment" in download.headers["Content-Disposition"]
    assert b"R\xc3\xa9vision finale" in download.data


def test_fallback_requires_a_recent_oidc_failure(client, configured_settings, monkeypatch):
    oidc = {**configured_settings, "oidc_enabled": True, "oidc_local_fallback": True}
    monkeypatch.setattr(stackbridge.settings, "load", lambda: oidc.copy())
    response = client.get("/auth/local")
    assert response.status_code == 302
    with client.session_transaction() as user_session:
        assert not user_session.get("local_fallback")
        user_session["oidc_failure_at"] = time.time()
    response = client.get("/auth/local")
    assert response.status_code == 302
    with client.session_transaction() as user_session:
        assert user_session.get("local_fallback") is True


def test_oidc_error_page_keeps_original_destination(client, configured_settings, monkeypatch):
    oidc = {**configured_settings, "oidc_enabled": True}
    monkeypatch.setattr(stackbridge.settings, "load", lambda: oidc.copy())
    assert client.get("/auth/login?next=/requested-page").status_code == 200
    assert client.get("/auth/login?error=OIDC%20indisponible").status_code == 200
    with client.session_transaction() as user_session:
        assert user_session["login_next"] == "/requested-page"
