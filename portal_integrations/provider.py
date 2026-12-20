import os
from urllib.parse import urlsplit

from services.settings import DEFAULTS
from stackportal.jobs import JobError


def config():
    url = os.getenv("STACKPORTAL_AI_URL", "").rstrip("/")
    model = os.getenv("STACKPORTAL_AI_MODEL", "").strip()
    parts = urlsplit(url)
    if not model or parts.scheme not in {"https", "http"} or not parts.hostname or parts.username or parts.query or parts.fragment:
        raise JobError("Configurez le fournisseur IA et le modèle sur le serveur.")
    return {
        **DEFAULTS, "ai_url": url, "ai_model": model,
        "ai_api_key": os.getenv("STACKPORTAL_AI_API_KEY", ""),
        "ai_chunk_tokens": os.getenv("STACKPORTAL_AI_CHUNK_TOKENS", "2000"),
    }
