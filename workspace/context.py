from version import APP_NAME, APP_DESCRIPTION, APP_VERSION
from services import settings
from django.conf import settings as django_settings

def identity(request):
    cfg = settings.load()
    return {
        "enabled_modules": django_settings.STACKBRIDGE_MODULES, "app_name": APP_NAME, "app_description": APP_DESCRIPTION, "app_version": APP_VERSION,
        "current_user": request.user if request.user.is_authenticated else None,
        "local_fallback": request.session.get("local_fallback", False),
        "bookstack_configured": bool(cfg["bookstack_url"] and cfg["token_id"] and cfg["token_secret"]),
        "ai_configured": bool(cfg["ai_url"] and cfg["ai_model"]),
    }
