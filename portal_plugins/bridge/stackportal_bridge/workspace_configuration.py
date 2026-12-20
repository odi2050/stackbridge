"""Use portal values as defaults until the original StackBridge panel saves them."""
from stackportal.configuration import configured

KEYS = {
    "bookstack_url": "STACKPORTAL_BOOKSTACK_URL",
    "token_id": "STACKPORTAL_BOOKSTACK_WRITE_TOKEN_ID",
    "token_secret": "STACKPORTAL_BOOKSTACK_WRITE_TOKEN_SECRET",
    "module_token_id": "STACKPORTAL_BOOKSTACK_READ_TOKEN_ID",
    "module_token_secret": "STACKPORTAL_BOOKSTACK_READ_TOKEN_SECRET",
    "ai_url": "STACKPORTAL_AI_URL",
    "ai_model": "STACKPORTAL_AI_MODEL",
    "ai_api_key": "STACKPORTAL_AI_API_KEY",
    "ai_chunk_tokens": "STACKPORTAL_AI_CHUNK_TOKENS",
}


def defaults():
    return {key: configured(variable, "2000" if key == "ai_chunk_tokens" else "") for key, variable in KEYS.items()}
