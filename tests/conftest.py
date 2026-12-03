import time

import pytest

import app as stackbridge


@pytest.fixture
def configured_settings():
    return {
        **stackbridge.settings.DEFAULTS,
        "bookstack_url": "https://bookstack.example",
        "token_id": "service-id",
        "token_secret": "service-secret",
        "ai_url": "http://ai.internal/v1",
        "ai_model": "model-a",
        "ai_api_key": "saved-ai-secret",
        "ai_chunk_tokens": "2000",
        "ai_parallel_chunks": "4",
        "oidc_enabled": False,
        "oidc_local_fallback": False,
    }


@pytest.fixture
def client(monkeypatch, configured_settings):
    stackbridge.app.config.update(TESTING=True, SECRET_KEY="test-secret")
    monkeypatch.setattr(stackbridge.settings, "load", lambda: configured_settings.copy())
    with stackbridge.CACHE_LOCK:
        stackbridge.CACHE.clear()
    with stackbridge.app.test_client() as test_client:
        yield test_client
    with stackbridge.CACHE_LOCK:
        stackbridge.CACHE.clear()


def analyze_text(client, name="document.txt", content=b"Hello StackBridge"):
    response = client.post(
        "/api/analyze",
        data={
            "structure": "false",
            "structure_mode": "full",
            "files": (__import__("io").BytesIO(content), name),
        },
        content_type="multipart/form-data",
    )
    assert response.status_code == 200
    return response.get_json()["items"][0]


@pytest.fixture
def analyzed_item(client):
    return analyze_text(client)


@pytest.fixture
def recent_oidc_failure(client):
    with client.session_transaction() as user_session:
        user_session["oidc_failure_at"] = time.time()
