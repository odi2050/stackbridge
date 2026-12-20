from portal_integrations.configuration import AI, BOOKSTACK, READ
from stackportal.configuration import Field

SECTIONS = (
    ("rag", "StackAI · Recherche RAG", (
        Field("RAG_EMBEDDING_MODEL", "Modèle d’embeddings"),
        Field("RAG_EMBEDDING_URL", "Adresse de l’API d’embeddings", "url", advanced=True),
        Field("RAG_EMBEDDING_API_KEY", "Clé API d’embeddings", "secret", advanced=True),
    )),
    BOOKSTACK, READ, AI,
)
