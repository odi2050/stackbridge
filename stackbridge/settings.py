"""Small, offline-ready Django deployment. No separate frontend or queue."""
import os
import sys
from pathlib import Path
from dotenv import load_dotenv
from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")
DATA_DIR = Path(os.getenv("STACKBRIDGE_DATA_DIR", BASE_DIR / "data"))
DATA_DIR.mkdir(parents=True, exist_ok=True)
DEBUG = os.getenv("DJANGO_DEBUG", "false").lower() == "true"
SECRET_KEY = os.getenv("SECRET_KEY", "")
if len(SECRET_KEY) < 32 or SECRET_KEY in {"stackbridge-change-me", "REMPLACEZ_MOI"}:
    if DEBUG:
        SECRET_KEY = "local-development-only-not-for-production-12345"
    else:
        raise ImproperlyConfigured("Définissez SECRET_KEY (32 caractères minimum) avant de démarrer.")
ALLOWED_HOSTS = [x.strip() for x in os.getenv("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",") if x.strip()]
CSRF_TRUSTED_ORIGINS = [x.strip() for x in os.getenv("DJANGO_CSRF_TRUSTED_ORIGINS", "").split(",") if x.strip()]
FORCE_SCRIPT_NAME = os.getenv("STACKBRIDGE_URL_PREFIX", "").rstrip("/") or None
TRUST_PROXY = os.getenv("TRUST_PROXY_HEADERS", "false").lower() == "true"
if TRUST_PROXY:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    USE_X_FORWARDED_HOST = True
SESSION_COOKIE_SECURE = os.getenv("SESSION_COOKIE_SECURE", "false").lower() == "true"
CSRF_COOKIE_SECURE = SESSION_COOKIE_SECURE
SESSION_COOKIE_NAME = os.getenv("SESSION_COOKIE_NAME", "stackbridge_django_session")
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_HTTPONLY = True
SESSION_COOKIE_PATH = (FORCE_SCRIPT_NAME or "") + "/"
CSRF_COOKIE_PATH = SESSION_COOKIE_PATH
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
X_FRAME_OPTIONS = "DENY"
INSTALLED_APPS = [
    "django.contrib.admin", "django.contrib.auth", "django.contrib.contenttypes",
    "django.contrib.sessions", "django.contrib.messages", "django.contrib.staticfiles", "workspace",
]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware", "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware", "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware", "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware", "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "workspace.middleware.AdministrationMiddleware", "workspace.middleware.SecurityMiddleware",
]
ROOT_URLCONF = "stackbridge.urls"
WSGI_APPLICATION = "stackbridge.wsgi.application"
TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates",
    "DIRS": [BASE_DIR / "templates" / "django"], "APP_DIRS": True,
    "OPTIONS": {"context_processors": [
        "django.template.context_processors.request", "django.contrib.auth.context_processors.auth",
        "django.contrib.messages.context_processors.messages", "workspace.context.identity",
    ]},
}]
DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": DATA_DIR / "stackbridge.sqlite3", "OPTIONS": {"timeout": 30}}}
CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 12}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]
LOGIN_URL = "user_login"
LOGIN_REDIRECT_URL = "home"
LANGUAGE_CODE = "fr-fr"
TIME_ZONE = "Europe/Paris"
USE_I18N = True
USE_TZ = True
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
STATIC_URL = (FORCE_SCRIPT_NAME or "") + "/static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"
STORAGES = {"default": {"BACKEND": "django.core.files.storage.FileSystemStorage"}, "staticfiles": {"BACKEND": "whitenoise.storage.CompressedStaticFilesStorage"}}
DATA_UPLOAD_MAX_MEMORY_SIZE = 8 * 1024 * 1024
DATA_UPLOAD_MAX_NUMBER_FILES = 2000
FILE_UPLOAD_MAX_MEMORY_SIZE = 2 * 1024 * 1024
CSRF_FAILURE_VIEW = "workspace.views.csrf_failure"

STACKBRIDGE_LEGACY_TOOLS = os.getenv("STACKBRIDGE_LEGACY_TOOLS", "false").lower() == "true"
MODULE_DIRECTORY = Path(os.getenv("STACKBRIDGE_MODULE_DIR", "/opt/stackbridge/modules"))
sys.path.append(str(MODULE_DIRECTORY))
requested_modules = frozenset(os.getenv("STACKBRIDGE_MODULES", "flow,ai,collab,learn").lower().replace(" ", "").split(","))
installed_modules = set()
version = (BASE_DIR / "VERSION").read_text().strip()
for module in ("flow", "ai", "collab", "learn"):
    packaged = MODULE_DIRECTORY / "stackbridge_addons" / module / "VERSION"
    bundled = BASE_DIR / "stackbridge_addons" / module / "__init__.py"
    if module in requested_modules and (bundled.is_file() or (packaged.is_file() and packaged.read_text().strip() == version)):
        INSTALLED_APPS.append(f"stackbridge_addons.{module}")
        installed_modules.add(module)
STACKBRIDGE_MODULES = frozenset(installed_modules)
