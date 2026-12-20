"""Django-native views; conversion, BookStack and AI remain independent services."""
import base64
import hashlib
import hmac
import html
import io
import json
import os
import secrets
import shutil
import tempfile
import time
import zipfile
from functools import wraps
from pathlib import Path, PurePosixPath

import requests
from authlib.integrations.requests_client import OAuth2Session
from authlib.jose import JsonWebToken
from django.contrib import messages
from django.contrib.auth import authenticate, get_user_model, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.password_validation import validate_password
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.db import transaction
from django.http import FileResponse, Http404, JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_GET, require_POST, require_http_methods
from config import MAX_UPLOAD_MB, OCR_LANG
from services import bookstack, settings
from services.ai import improve, models
from services.converter import convert, SUPPORTED
from services.runtime import logger, LOG_DIR
from version import APP_NAME, APP_DESCRIPTION, APP_VERSION
from .models import Document, ImportEvent
from .access import can_access, feature_access
from .context import logo_path
from .middleware import oidc_admin_claims
from . import retention
from .sanitize import clean_html

def error(message, status=400, **extra):
    return JsonResponse({"success": False, "message": message, **extra}, status=status)

def body(request):
    result = json.loads(request.body or b"{}")
    if not isinstance(result, dict):
        raise ValueError("Objet JSON attendu")
    return result

def csrf_failure(request, reason=""):
    return error("Session ou jeton de sécurité invalide. Rechargez la page.", 403)

def api_access(fn):
    @wraps(fn)
    def wrapped(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return error("Connectez-vous pour continuer.", 401)
        return fn(request, *args, **kwargs)
    return wrapped

def staff_access(fn):
    @wraps(fn)
    def wrapped(request, *args, **kwargs):
        if not request.user.is_authenticated or not request.user.is_staff:
            if request.path_info.startswith("/api/"):
                return error("Accès administrateur requis.", 403)
            return redirect(reverse("user_login") + "?next=" + reverse("admin"))
        return fn(request, *args, **kwargs)
    return wrapped

def safe_next(request, value):
    if not value or not value.startswith("/") or value.startswith("//") or not url_has_allowed_host_and_scheme(value, {request.get_host()}, require_https=request.is_secure()):
        return reverse("home")
    return value

def tls_verify_value(enabled=None):
    if enabled is None:
        enabled = settings.load().get("verify_tls", True)
    if enabled is not True and str(enabled).lower() != "true":
        return False
    return os.getenv("REQUESTS_CA_BUNDLE") or os.getenv("SSL_CERT_FILE") or True

def oidc_discovery(issuer, verify=None):
    issuer = (issuer or "").strip().rstrip("/")
    if not issuer.startswith("https://") and os.getenv("OIDC_ALLOW_HTTP", "false").lower() != "true":
        raise ValueError("L'issuer OIDC doit utiliser HTTPS.")
    response = requests.get(issuer + "/.well-known/openid-configuration", timeout=15, verify=tls_verify_value() if verify is None else verify)
    response.raise_for_status()
    meta = response.json()
    if meta.get("issuer", "").rstrip("/") != issuer:
        raise ValueError("Issuer OIDC incohérent.")
    for field in ("authorization_endpoint", "token_endpoint", "jwks_uri"):
        if not meta.get(field):
            raise ValueError("Métadonnée OIDC manquante : " + field)
        if issuer.startswith("https://") and not str(meta[field]).startswith("https://"):
            raise ValueError("Endpoint OIDC non sécurisé.")
    return meta

def fallback_available(request, cfg):
    return bool(cfg.get("oidc_local_fallback")) and time.time() - request.session.get("oidc_failure_at", 0) <= max(60, int(os.getenv("OIDC_FALLBACK_WINDOW_SECONDS", "600")))

@require_http_methods(["GET", "POST"])
def user_login(request):
    if request.user.is_authenticated:
        return redirect("home")
    cfg = settings.load()
    if request.GET.get("next"):
        request.session["login_next"] = safe_next(request, request.GET["next"])
    failure = None
    local_available = not cfg.get("oidc_enabled") or fallback_available(request, cfg)
    if request.method == "POST":
        username = request.POST.get("username", "")[:150]
        rate_key = "login:" + hashlib.sha256((request.META.get("REMOTE_ADDR", "") + ":" + username.casefold()).encode()).hexdigest()
        if cache.get(rate_key, 0) >= 5:
            failure = "Trop de tentatives. Réessayez dans 15 minutes."
        else:
            user = authenticate(request, username=username, password=request.POST.get("password"))
            # Staff accounts remain available for administration recovery; regular accounts
            # require a configured fallback and a recent OIDC failure when SSO is enabled.
            if user and (local_available or user.is_staff or user.has_perm("workspace.administer_stackbridge")):
                target = safe_next(request, request.session.pop("login_next", reverse("home")))
                login(request, user)
                request.session["local_fallback"] = bool(cfg.get("oidc_enabled"))
                logger.info("Local authentication actor=%s fallback=%s", user.pk, request.session["local_fallback"])
                cache.delete(rate_key)
                return redirect(target)
            cache.set(rate_key, cache.get(rate_key, 0) + 1, 900)
            failure = "Connexion locale refusée ou identifiants incorrects."
    return render(request, "login.html", {"error": failure or ("Connexion SSO impossible. Réessayez." if request.GET.get("error") else ""), "oidc": cfg.get("oidc_enabled"), "oidc_name": cfg.get("oidc_display_name") or "SSO", "fallback": local_available})

@require_GET
def oidc_login(request):
    cfg = settings.load()
    if request.user.is_authenticated:
        return redirect("home")
    if not cfg.get("oidc_enabled"):
        return redirect("user_login")
    try:
        verify = tls_verify_value()
        meta = oidc_discovery(cfg["oidc_issuer"], verify)
        verifier = secrets.token_urlsafe(64)
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
        state, nonce = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
        request.session["oidc_flow"] = {"state": state, "nonce": nonce, "verifier": verifier, "time": time.time()}
        client = OAuth2Session(cfg["oidc_client_id"], cfg["oidc_client_secret"], scope=cfg["oidc_scopes"], redirect_uri=request.build_absolute_uri(reverse("oidc_callback")), code_challenge_method="S256")
        uri, _ = client.create_authorization_url(meta["authorization_endpoint"], state=state, nonce=nonce, code_challenge=challenge, code_challenge_method="S256")
        return redirect(uri)
    except Exception:
        logger.exception("OIDC initialization failed")
        request.session["oidc_failure_at"] = time.time()
        return redirect(reverse("user_login") + "?error=oidc")

@require_GET
def oidc_callback(request):
    cfg = settings.load()
    flow = request.session.pop("oidc_flow", {})
    if not cfg.get("oidc_enabled") or not flow or time.time() - flow.get("time", 0) > 600 or not hmac.compare_digest(str(flow.get("state", "")), request.GET.get("state", "")):
        return error("État OIDC invalide ou expiré.", 403)
    try:
        verify = tls_verify_value()
        meta = oidc_discovery(cfg["oidc_issuer"], verify)
        client = OAuth2Session(cfg["oidc_client_id"], cfg["oidc_client_secret"], redirect_uri=request.build_absolute_uri(reverse("oidc_callback")), code_challenge_method="S256")
        token = client.fetch_token(meta["token_endpoint"], authorization_response=request.build_absolute_uri(), code_verifier=flow["verifier"], timeout=15, verify=verify)
        response = requests.get(meta["jwks_uri"], timeout=15, verify=verify)
        response.raise_for_status()
        claims = JsonWebToken(["RS256", "RS384", "RS512", "ES256", "ES384", "ES512"]).decode(token["id_token"], response.json(), claims_options={
            "iss": {"essential": True, "value": meta["issuer"]},
            "aud": {"essential": True, "value": cfg["oidc_client_id"]},
            "exp": {"essential": True}, "iat": {"essential": True},
            "sub": {"essential": True}, "nonce": {"essential": True, "value": flow["nonce"]},
        })
        claims.validate(leeway=30)
        audience = claims.get("aud")
        if (isinstance(audience, list) and len(audience) > 1 or claims.get("azp")) and claims.get("azp") != cfg["oidc_client_id"]:
            raise ValueError("Audience OIDC invalide.")
        user_id = "oidc_" + hashlib.sha256((claims["iss"] + "\0" + claims["sub"]).encode()).hexdigest()
        user, created = get_user_model().objects.get_or_create(username=user_id, defaults={"first_name": str(claims.get("name") or claims.get("preferred_username") or "")[:150], "email": str(claims.get("email") or "")[:254]})
        if created:
            user.set_unusable_password()
            user.save(update_fields=["password"])
        if not user.is_active:
            return error("Compte désactivé.", 403)
        target = safe_next(request, request.session.pop("login_next", reverse("home")))
        login(request, user, backend="django.contrib.auth.backends.ModelBackend")
        request.session["verified_oidc"] = {
            "issuer": claims["iss"], "client": cfg["oidc_client_id"],
            "roles": oidc_admin_claims(claims, cfg["oidc_client_id"]),
        }
        request.session.pop("oidc_failure_at", None)
        request.session["local_fallback"] = False
        return redirect(target)
    except Exception:
        logger.exception("OIDC callback failed")
        request.session["oidc_failure_at"] = time.time()
        return redirect(reverse("user_login") + "?error=oidc")

@require_POST
def user_logout(request):
    if request.user.is_authenticated:
        owned(request).filter(expires_at__isnull=False, import_session=import_session(request)).delete()
        from .bookstack_source import forget_credentials
        forget_credentials(request)
    logout(request)
    return redirect("user_login")

def owned(request):
    return Document.objects.filter(owner=request.user)

def import_session(request):
    return hashlib.sha256((request.session.session_key or "").encode()).hexdigest()


def get_doc(request, key):
    from django.db.models import Q
    if not can_access(request.user, "import"):
        return None
    cfg = settings.load()
    archives = retention.archived(cfg)
    current = Q(import_session=import_session(request))
    work = current & Q(expires_at__gt=timezone.now())
    visible_archive = archives if can_access(request.user, "archive", cfg) else archives & current
    return owned(request).filter(visible_archive | work, pk=key).first()

def doc_info(doc):
    return {"id": str(doc.pk), "title": doc.title, "file": doc.source_name, "chapter": doc.chapter or None,
        "meta": doc.metadata, "ai": bool(doc.ai_html), "version": doc.preferred_version, "revisions": doc.revisions}

@login_required
@require_GET
def home(request):
    cfg = settings.load()
    if not can_access(request.user, "import", cfg):
        return render(request, "welcome.html")
    recent = owned(request).filter(retention.archived(cfg)).defer("original_html", "ai_html", "revisions")[:5] if can_access(request.user, "archive", cfg) else []
    return render(request, "home.html", {"recent": recent})

@feature_access("archive")
@require_GET
def documents(request):
    from django.core.paginator import Paginator
    query = request.GET.get("q", "")[:200]
    items = owned(request).filter(retention.archived(settings.load()))
    if query:
        items = items.filter(title__icontains=query)
    return render(request, "documents.html", {"page": Paginator(items.defer("original_html", "ai_html", "revisions"), 25).get_page(request.GET.get("page")), "query": query})

@feature_access("history")
@require_GET
def history(request):
    from django.core.paginator import Paginator
    items = ImportEvent.objects.filter(owner=request.user)
    status = request.GET.get("status", "")
    if status in {"success", "failed", "pending"}:
        items = items.filter(status=status)
    return render(request, "history.html", {"page": Paginator(items, 25).get_page(request.GET.get("page")), "status": status})

@api_access
@require_GET
def document_list(request):
    requested = request.GET.get("id")
    if requested:
        try:
            doc = get_doc(request, requested)
        except ValidationError:
            doc = None
        return JsonResponse({"success": True, "items": [doc_info(doc)]}) if doc else error("Document introuvable.", 404)
    if not can_access(request.user, "archive"):
        return error("Accès aux documents conservés requis.", 403)
    return JsonResponse({"success": True, "items": [doc_info(d) for d in owned(request).filter(retention.archived(settings.load()))[:50]]})

@feature_access("archive")
@require_POST
def delete_document(request, key):
    owned(request).filter(retention.archived(settings.load()), pk=key).delete()
    return redirect("documents")

@require_GET
def health(request):
    from django.db import connection
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1")
    return JsonResponse({"status": "ok", "name": APP_NAME, "version": APP_VERSION})

@require_GET
def version_info(request):
    return JsonResponse({"name": settings.load().get("instance_name") or APP_NAME, "description": APP_DESCRIPTION, "version": APP_VERSION})

@api_access
@require_GET
def public_settings(request):
    cfg = settings.load()
    return JsonResponse({"success": True, "configured": {"bookstack": bool(cfg["bookstack_url"] and cfg["token_id"] and cfg["token_secret"]), "ai": bool(cfg["ai_url"] and cfg["ai_model"]), "oidc": bool(cfg.get("oidc_enabled"))}})

@require_GET
def brand_logo(request):
    try:
        return FileResponse(logo_path().open("rb"), content_type="image/png",
                            headers={"Cache-Control": "no-store"})
    except FileNotFoundError as exc:
        raise Http404 from exc


@staff_access
@require_POST
def update_logo(request):
    from PIL import Image, ImageOps

    if request.POST.get("action") == "remove":
        logo_path().unlink(missing_ok=True)
        messages.success(request, "Logo retiré.")
        return redirect("admin")
    image = request.FILES.get("logo")
    if image is None or image.size > 2 * 1024 * 1024:
        messages.error(request, "Choisissez une image PNG, JPEG ou WebP de 2 Mo maximum.")
        return redirect("admin")
    try:
        with Image.open(image, formats=["PNG", "JPEG", "WEBP"]) as opened:
            if opened.width * opened.height > 8_000_000:
                raise ValueError("Dimensions trop importantes.")
            normalized = ImageOps.exif_transpose(opened).convert("RGBA")
            normalized.thumbnail((512, 512))
            normalized.info.clear()
            with tempfile.NamedTemporaryFile(dir=logo_path().parent, delete=False) as temporary:
                temp_path = Path(temporary.name)
                try:
                    normalized.save(temporary, format="PNG")
                    temporary.close()
                    temp_path.replace(logo_path())
                finally:
                    temp_path.unlink(missing_ok=True)
        messages.success(request, "Logo mis à jour.")
    except (OSError, ValueError, Image.DecompressionBombError):
        messages.error(request, "Image invalide. Vérifiez le format et les dimensions.")
    return redirect("admin")


@staff_access
@require_GET
def admin(request):
    return render(request, "technical.html", {"settings": settings.public(), "oidc_callback_url": request.build_absolute_uri(reverse("oidc_callback"))})

@staff_access
@require_POST
def save_settings(request):
    try:
        settings.save(body(request))
        logger.info("Settings updated actor=%s", request.user.pk)
        return JsonResponse({"success": True, "settings": settings.public()})
    except Exception:
        logger.exception("Settings save failed")
        return error("Impossible d'enregistrer les paramètres.")

@staff_access
@require_POST
def test_oidc(request):
    try:
        data, saved = body(request), settings.load()
        meta = oidc_discovery(data.get("issuer") or saved.get("oidc_issuer"), tls_verify_value(data.get("verify_tls", saved["verify_tls"])))
        return JsonResponse({"success": True, **{k: meta[k] for k in ("issuer", "authorization_endpoint", "token_endpoint")}})
    except Exception:
        logger.exception("OIDC discovery failed")
        return error("Échec de la vérification OIDC (voir les journaux).")

@staff_access
@require_POST
def available_models(request):
    try:
        data, saved = body(request), settings.load()
        return JsonResponse({"success": True, "models": models(data.get("ai_url") or saved["ai_url"], data.get("ai_api_key") or saved["ai_api_key"])})
    except Exception:
        logger.exception("AI model discovery failed")
        return error("Impossible de charger les modèles.")

@staff_access
@require_POST
def change_admin_password(request):
    try:
        data = body(request)
        if not request.user.check_password(data.get("current_password", "")):
            return error("Mot de passe actuel incorrect.")
        if data.get("new_password") != data.get("confirm_password"):
            return error("Les nouveaux mots de passe ne correspondent pas.")
        validate_password(data.get("new_password", ""), request.user)
        request.user.set_password(data["new_password"])
        request.user.save(update_fields=["password"])
        logout(request)
        return JsonResponse({"success": True, "message": "Mot de passe modifié. Reconnectez-vous."})
    except ValidationError as exc:
        return error(" ".join(exc.messages))

@staff_access
@require_GET
def admin_logs(request):
    path = Path(LOG_DIR) / "app.log"
    if request.GET.get("download") == "1" and path.exists():
        return FileResponse(path.open("rb"), as_attachment=True, filename="stackbridge.log")
    return JsonResponse({"success": True, "logs": "\n".join(path.read_text(encoding="utf-8", errors="replace").splitlines()[-500:]) if path.exists() else ""})

@api_access
@require_POST
def books(request):
    if not can_access(request.user, "import"):
        return error("Droit d’import requis.", 403)
    try:
        d = settings.resolve(body(request))
        return JsonResponse({"success": True, "books": bookstack.books(d["url"], d["token_id"], d["token_secret"])})
    except Exception:
        logger.exception("BookStack books failed")
        return error("Impossible de charger les livres BookStack.")

def safe_source(name):
    name = str(name).replace("\\", "/")
    path = PurePosixPath(name)
    if path.is_absolute() or ".." in path.parts or not path.name or len(name) > 1024:
        raise ValueError("Nom de fichier invalide.")
    return str(path)

def chapter_name(name, mode):
    parts = PurePosixPath(name).parts[:-1]
    parts = parts[1:] if len(parts) > 1 else []
    return ((parts[-1] if mode == "last" else " - ".join(parts)) if parts else "")[:255]

@api_access
@require_POST
def analyze(request):
    if not can_access(request.user, "import"):
        return error("Droit d’import requis.", 403)
    limit = MAX_UPLOAD_MB * 1024 * 1024
    if int(request.META.get("CONTENT_LENGTH") or 0) > limit + 4 * 1024 * 1024:
        return error("Transfert trop volumineux.", 413)
    files = request.FILES.getlist("files")
    paths = request.POST.getlist("relative_paths")
    if not files or len(files) > 2000 or sum(f.size for f in files) > limit:
        return error("Aucun fichier ou limite d'import dépassée.", 413)
    created = []
    expires_at = retention.temporary_expiry(settings.load())
    remaining = limit
    try:
        def convert_stream(name, stream, size):
            nonlocal remaining
            name = safe_source(name)
            extension = Path(name).suffix.lower()
            if extension not in SUPPORTED:
                return
            remaining -= size
            if remaining < 0 or len(created) >= 2000:
                raise ValueError("Limite de taille ou nombre de documents dépassée.")
            with tempfile.NamedTemporaryFile(suffix=extension) as temp:
                shutil.copyfileobj(stream, temp)
                temp.flush()
                bridge_convert = getattr(request, "bridge_convert", None)
                html_content, meta = bridge_convert(temp.name) if bridge_convert else convert(temp.name, OCR_LANG)
            created.append(Document(owner=request.user, expires_at=expires_at, import_session=import_session(request), title=Path(name).stem[:255], source_name=name, size_bytes=size,
                chapter=chapter_name(name, request.POST.get("structure_mode")) if request.POST.get("structure") == "true" else "",
                original_html=clean_html(html_content), metadata=meta))
        for index, file in enumerate(files):
            name = safe_source(paths[index] if len(paths) == len(files) else file.name)
            if Path(name).suffix.lower() == ".zip":
                with zipfile.ZipFile(file) as archive:
                    members = [x for x in archive.infolist() if not x.is_dir() and Path(x.filename).suffix.lower() in SUPPORTED]
                    if len(members) > 2000 or sum(x.file_size for x in members) > remaining:
                        raise ValueError("Archive trop volumineuse.")
                    for member in members:
                        if member.flag_bits & 1:
                            raise ValueError("Archive chiffrée non prise en charge.")
                        with archive.open(member) as stream:
                            convert_stream(member.filename, stream, member.file_size)
            else:
                convert_stream(name, file, file.size)
        if not created:
            return error("Aucun document compatible.")
        with transaction.atomic():
            Document.objects.bulk_create(created)
        return JsonResponse({"success": True, "temporary": expires_at is not None, "items": [doc_info(d) for d in created]})
    except (ValueError, zipfile.BadZipFile):
        return error("Archive ou fichier invalide, ou limite d'import dépassée.")
    except Exception:
        logger.exception("Conversion failed")
        return error("Conversion impossible. Vérifiez le format du document.")

@api_access
@require_GET
def preview(request, key):
    doc = get_doc(request, key)
    if not doc:
        return error("Document introuvable.", 404)
    return JsonResponse({"success": True, "html": doc.ai_html if request.GET.get("version") == "ai" and doc.ai_html else doc.original_html, "has_ai": bool(doc.ai_html), "revisions": doc.revisions})

def improve_document(source, level="structure", feedback=""):
    cfg = settings.load()
    if not cfg["ai_url"] or not cfg["ai_model"]:
        raise ValueError("IA non configurée.")
    level = level if level in {"light", "structure", "enrich"} else "structure"
    return clean_html(improve(source, cfg["ai_url"], cfg["ai_model"], cfg["ai_api_key"], level,
        cfg["send_images_to_ai"], cfg["ai_custom_enabled"], cfg["ai_endpoint"], cfg["ai_request_json"],
        cfg["ai_response_path"], cfg["ai_chunk_tokens"], cfg["ai_parallel_chunks"], feedback=feedback))

@api_access
@require_POST
def ai(request, key):
    return ai_action(request, key, False)

@api_access
@require_POST
def revise_ai(request, key):
    return ai_action(request, key, True)

def ai_action(request, key, revision):
    doc = get_doc(request, key)
    if not doc:
        return error("Document introuvable.", 404)
    try:
        data = body(request)
        comments = str(data.get("comments") or "").strip()
        if revision and (not doc.ai_html or not comments or len(comments) > 4000):
            return error("Une version IA et un commentaire de 1 à 4 000 caractères sont requis.")
        result = improve_document(doc.ai_html if revision else doc.original_html, data.get("level", "structure"), comments if revision else "")
        revisions = doc.revisions + [{"role": "user", "message": comments}, {"role": "assistant", "message": "Révision IA générée."}] if revision else [{"role": "assistant", "message": "Version IA initiale générée."}]
        if not owned(request).filter(pk=key, updated_at=doc.updated_at).update(ai_html=result, revisions=revisions, preferred_version="ai", updated_at=timezone.now()):
            return error("Document modifié simultanément. Rechargez-le.", 409)
        return JsonResponse({"success": True, "revisions": revisions})
    except Exception:
        logger.exception("AI improvement failed document=%s", key)
        return error("L'amélioration IA a échoué. Vérifiez les paramètres.")

@api_access
@require_GET
def download_document(request, key):
    doc = get_doc(request, key)
    if not doc:
        return error("Document introuvable.", 404)
    version = request.GET.get("version", "original")
    if version == "ai" and not doc.ai_html:
        return error("Aucune version IA disponible.", 409)
    content = doc.ai_html if version == "ai" else doc.original_html
    result = f'<!doctype html><html lang="fr"><head><meta charset="utf-8"><title>{html.escape(doc.title)}</title></head><body>{content}</body></html>'
    return FileResponse(io.BytesIO(result.encode()), content_type="text/html; charset=utf-8", as_attachment=True, filename=f"{doc.title}-{version if version in ('ai','original') else 'original'}.html")

@api_access
@require_POST
def publish(request):
    if not can_access(request.user, "import"):
        return error("Droit d’import requis.", 403)
    results = []
    try:
        d = settings.resolve(body(request))
        book_id = int(d.get("book_id"))
        if book_id <= 0:
            return error("Livre de destination invalide.")
        selected = [q for q in d.get("items", []) if q.get("selected")]
        if not selected or len(selected) > 2000:
            return error("Sélectionnez des documents.")
        resolved = []
        seen = set()
        for item in selected:
            doc = get_doc(request, item.get("id"))
            version = item.get("version") or "original"
            if not doc or doc.pk in seen or version not in {"original", "ai"} or (version == "ai" and not doc.ai_html):
                return error("Document ou version invalide.")
            seen.add(doc.pk)
            resolved.append((doc, version))
        chapters = bookstack.chapters(d["url"], d["token_id"], d["token_secret"], book_id)
        for doc, version in resolved:
            # One pending audit row per remote operation; do not retry an uncertain POST automatically.
            event = ImportEvent.objects.create(owner=request.user, document=doc, title=doc.title, book_id=book_id, version=version, status="pending")
            try:
                chapter_id = None
                if doc.chapter:
                    chapter_id = chapters.get(doc.chapter.lower())
                    if not chapter_id:
                        chapter_id = bookstack.create_chapter(d["url"], d["token_id"], d["token_secret"], book_id, doc.chapter)
                        chapters[doc.chapter.lower()] = chapter_id
                content = doc.ai_html if version == "ai" else doc.original_html
                if bridge_publish := getattr(request, "bridge_publish", None):
                    page = bridge_publish(d, doc, content, book_id, chapter_id, event, request.bridge_phase)
                else:
                    page = bookstack.create_page(d["url"], d["token_id"], d["token_secret"], doc.title,
                        content, book_id=book_id if not chapter_id else None, chapter_id=chapter_id)
                event.page_id = str(page.get("id") or "")
                event.status = "success"
                event.save(update_fields=["page_id", "status"])
                if doc.expires_at:
                    Document.objects.filter(pk=doc.pk).delete()
                else:
                    Document.objects.filter(pk=doc.pk).update(preferred_version=version, updated_at=timezone.now())
                results.append({"id": str(event.document_id), "file": doc.source_name, "page": page, "version": version,
                                "temporary": doc.expires_at is not None})
            except Exception:
                event.status = "failed"
                event.save(update_fields=["status"])
                raise
        return JsonResponse({"success": True, "results": results})
    except Exception:
        logger.exception("BookStack publishing failed actor=%s", request.user.pk)
        return error("Import interrompu. Consultez l'historique avant de réessayer : les pages déjà publiées ne sont pas annulées.", results=results)
