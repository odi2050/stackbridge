"""Generate a fresh Django configuration. Never replace an existing deployment's keys."""
import argparse
import os
import secrets
from pathlib import Path
from cryptography.fernet import Fernet

parser = argparse.ArgumentParser(description="Crée une configuration StackBridge Django.")
parser.add_argument("--output", default=".env", help="Fichier .env à créer")
args = parser.parse_args()
output = Path(args.output)
content = f"""# StackBridge 2 — conservez ce fichier et ses clés.
APP_VERSION=latest
SECRET_KEY={secrets.token_hex(32)}
SETTINGS_ENCRYPTION_KEY={Fernet.generate_key().decode()}
DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1
DJANGO_CSRF_TRUSTED_ORIGINS=
SESSION_COOKIE_SECURE=false
TRUST_PROXY_HEADERS=false
STACKBRIDGE_URL_PREFIX=
STACKBRIDGE_MODULES=flow,ai,collab,learn
OIDC_FALLBACK_WINDOW_SECONDS=600
"""
output.parent.mkdir(parents=True, exist_ok=True)
try:
    fd = os.open(output, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
except FileExistsError:
    raise SystemExit(f"{output} existe déjà. Conservez ses clés et modifiez-le manuellement.")
with os.fdopen(fd, "w", encoding="utf-8") as file:
    file.write(content)
print(f"Configuration créée dans {output}. Ajoutez vos hôtes et créez un superutilisateur Django après le démarrage.")
