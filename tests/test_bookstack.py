from services import bookstack


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def raise_for_status(self):
        return None

    def json(self):
        return self.payload


def test_create_chapter_returns_numeric_identifier(monkeypatch):
    monkeypatch.setattr(bookstack, "request", lambda *args, **kwargs: FakeResponse({"id": 42, "name": "Documentation"}))
    assert bookstack.create_chapter("https://bookstack.example", "id", "secret", 1, "Documentation") == 42


def test_create_chapter_accepts_wrapped_api_response(monkeypatch):
    monkeypatch.setattr(bookstack, "request", lambda *args, **kwargs: FakeResponse({"data": {"id": 43}}))
    assert bookstack.create_chapter("https://bookstack.example", "id", "secret", 1, "Documentation") == 43
