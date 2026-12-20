from urllib.parse import urlsplit

from services.settings import DEFAULTS
from stackportal.configuration import configured
from stackportal.jobs import JobError


def config():
    url = configured("STACKPORTAL_AI_URL", "").rstrip("/")
    model = configured("STACKPORTAL_AI_MODEL", "").strip()
    parts = urlsplit(url)
    if not model or parts.scheme not in {"https", "http"} or not parts.hostname or parts.username or parts.query or parts.fragment:
        raise JobError("Renseignez le fournisseur IA et le modèle dans les paramètres.")
    return {
        **DEFAULTS, "ai_url": url, "ai_model": model,
        "ai_api_key": configured("STACKPORTAL_AI_API_KEY", ""),
        "ai_chunk_tokens": configured("STACKPORTAL_AI_CHUNK_TOKENS", "2000"),
        "embedding_model": configured("RAG_EMBEDDING_MODEL"),
        "embedding_url": configured("RAG_EMBEDDING_URL"),
        "embedding_key": configured("RAG_EMBEDDING_API_KEY"),
    }
