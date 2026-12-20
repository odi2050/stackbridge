from stackportal.configuration import Field

BOOKSTACK = ("bookstack", "Connexion BookStack", (
    Field("STACKPORTAL_BOOKSTACK_URL", "Adresse de BookStack", "url"),
))
WRITE = ("bookstack-write", "Publication BookStack", (
    Field("STACKPORTAL_BOOKSTACK_WRITE_TOKEN_ID", "Identifiant du jeton de publication", "secret"),
    Field("STACKPORTAL_BOOKSTACK_WRITE_TOKEN_SECRET", "Secret du jeton de publication", "secret"),
))
READ = ("bookstack-read", "Lecture des pages BookStack", (
    Field("STACKPORTAL_BOOKSTACK_READ_TOKEN_ID", "Identifiant du jeton partagé de lecture", "secret"),
    Field("STACKPORTAL_BOOKSTACK_READ_TOKEN_SECRET", "Secret du jeton partagé de lecture", "secret"),
))
AI = ("provider", "Fournisseur IA", (
    Field("STACKPORTAL_AI_URL", "Adresse de l’API compatible OpenAI (avec /v1)", "url"),
    Field("STACKPORTAL_AI_MODEL", "Modèle"),
    Field("STACKPORTAL_AI_API_KEY", "Clé API", "secret"),
    Field("STACKPORTAL_AI_CHUNK_TOKENS", "Taille des segments (tokens)", "tokens", "2000", True),
))
