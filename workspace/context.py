from pathlib import Path

from django.conf import settings as django_settings

from services import settings
from version import APP_DESCRIPTION, APP_NAME, APP_VERSION

from .access import CORE, MODULES, can_access

LOGO_NAME = "brand-logo.png"


def logo_path():
    return Path(django_settings.DATA_DIR) / LOGO_NAME


def identity(request):
    cfg = settings.load()
    return {
        "enabled_modules": {module for module in MODULES if can_access(request.user, module, cfg)},
        "enabled_core": {feature for feature in CORE if can_access(request.user, feature, cfg)},
        "app_name": cfg.get("instance_name") or APP_NAME,
        "app_description": APP_DESCRIPTION,
        "app_version": APP_VERSION,
        "app_has_logo": logo_path().is_file(),
        "current_user": request.user if request.user.is_authenticated else None,
        "local_fallback": request.session.get("local_fallback", False),
        "bookstack_configured": bool(cfg["bookstack_url"] and cfg["token_id"] and cfg["token_secret"]),
        "ai_configured": bool(cfg["ai_url"] and cfg["ai_model"]),
        "retain_documents": cfg.get("retain_documents", True),
    }
