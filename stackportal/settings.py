import os
from importlib.util import find_spec
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

from .registry import discover

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.getenv("STACKPORTAL_DATA_DIR", BASE_DIR / "portal-data"))
DATA_DIR.mkdir(mode=0o700, parents=True, exist_ok=True)
os.environ.setdefault("STACKBRIDGE_DATA_DIR", str(DATA_DIR))

DEBUG = os.getenv("STACKPORTAL_DEBUG") == "true"
SECRET_KEY = os.getenv("STACKPORTAL_SECRET_KEY", "")
if DEBUG and not SECRET_KEY:
    SECRET_KEY = "local-stackportal-development-only-do-not-use-in-production"
if len(SECRET_KEY) < 32:
    raise ImproperlyConfigured("Définissez STACKPORTAL_SECRET_KEY (32 caractères minimum).")


def csv_env(key, default=""):
    return [value.strip() for value in os.getenv(key, default).split(",") if value.strip()]


ALLOWED_HOSTS = csv_env("STACKPORTAL_ALLOWED_HOSTS", "localhost,127.0.0.1")
CSRF_TRUSTED_ORIGINS = csv_env("STACKPORTAL_CSRF_TRUSTED_ORIGINS")
SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = os.getenv("STACKPORTAL_SECURE_COOKIES") == "true"
SESSION_COOKIE_NAME = "stackportal_session"
CSRF_COOKIE_NAME = "stackportal_csrf"
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"
if os.getenv("STACKPORTAL_TRUST_PROXY") == "true":
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

MODULES = discover(os.getenv("STACKPORTAL_MODULE_DIR", DATA_DIR / "modules"))
EXTENSIONS = tuple(extension for module in MODULES.values() if (extension := module.extension()))
for extension in EXTENSIONS:
    globals().update(extension.OPTIONS)

INSTALLED_APPS = [
    "django.contrib.admin", "django.contrib.auth", "django.contrib.contenttypes",
    "django.contrib.sessions", "django.contrib.messages", "django.contrib.staticfiles", "stackportal",
    *(["portal_integrations"] if MODULES and find_spec("portal_integrations") else []),
    *(module.package for module in MODULES.values()),
    *(app for extension in EXTENSIONS for app in extension.APPS),
]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware", "whitenoise.middleware.WhiteNoiseMiddleware",
    "stackportal.middleware.response_security", "stackportal.middleware.upload_limit",
    "django.contrib.sessions.middleware.SessionMiddleware", "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware", "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware", "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
ROOT_URLCONF = "stackportal.urls"
TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates", "APP_DIRS": True,
    "DIRS": [folder for extension in EXTENSIONS for folder in extension.TEMPLATES], "OPTIONS": {
        "context_processors": [
            "django.template.context_processors.request", "django.contrib.auth.context_processors.auth",
            "django.contrib.messages.context_processors.messages", "stackportal.views.navigation",
            *(processor for extension in EXTENSIONS for processor in extension.CONTEXT),
        ],
    },
}]
DATABASES = {"default": {
    "ENGINE": "django.db.backends.sqlite3", "NAME": DATA_DIR / "portal.sqlite3",
    "OPTIONS": {"timeout": 20, "init_command": "PRAGMA journal_mode=WAL;"},
}}
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": f"django.contrib.auth.password_validation.{validator}"}
    for validator in ("UserAttributeSimilarityValidator", "MinimumLengthValidator",
                      "CommonPasswordValidator", "NumericPasswordValidator")
]
LOGIN_URL = "portal-login"
LOGIN_REDIRECT_URL = "portal-start"
LOGOUT_REDIRECT_URL = "portal-login"
LANGUAGE_CODE = "fr-fr"
TIME_ZONE = "Europe/Paris"
USE_TZ = True
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
STATIC_URL = "/static/"
STATICFILES_DIRS = [folder for extension in EXTENSIONS for folder in extension.STATIC]
STATIC_ROOT = Path(os.getenv("STACKPORTAL_STATIC_ROOT", DATA_DIR / "staticfiles"))
DATA_UPLOAD_MAX_MEMORY_SIZE = 4 * 1024 * 1024
DATA_UPLOAD_MAX_NUMBER_FILES = 2000 if EXTENSIONS else 100
FILE_UPLOAD_MAX_MEMORY_SIZE = 1024 * 1024
UPLOAD_LIMIT = 100 * 1024 * 1024
