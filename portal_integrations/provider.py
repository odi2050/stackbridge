from urllib.parse import urlsplit

from django.conf import settings
from services.settings import DEFAULTS, load
from stackportal.configuration import configured
from stackportal.jobs import JobError


def config():
    values = load() if getattr(settings, "STACKBRIDGE_DEFAULTS_PROVIDER", None) else {
        **DEFAULTS, "ai_url": configured("STACKPORTAL_AI_URL"), "ai_model": configured("STACKPORTAL_AI_MODEL"),
        "ai_api_key": configured("STACKPORTAL_AI_API_KEY"),
        "ai_chunk_tokens": configured("STACKPORTAL_AI_CHUNK_TOKENS", "2000"),
    }
    url = values["ai_url"].rstrip("/")
    model = values["ai_model"].strip()
    parts = urlsplit(url)
    if not model or parts.scheme not in {"https", "http"} or not parts.hostname or parts.username or parts.query or parts.fragment:
        raise JobError("Renseignez le fournisseur IA et le modèle dans les paramètres.")
    return {
        **values, "ai_url": url, "ai_model": model,
        "embedding_model": configured("RAG_EMBEDDING_MODEL"),
        "embedding_url": configured("RAG_EMBEDDING_URL"),
        "embedding_key": configured("RAG_EMBEDDING_API_KEY"),
    }
