"""HTTP client for the BookStack instance configured by the operator."""
import json
from dataclasses import dataclass
from urllib.parse import urlsplit

import requests
from django.conf import settings
from django.contrib import messages
from django.shortcuts import redirect

from stackportal.configuration import configured
from stackportal.jobs import JobError, cipher


class BookStackError(JobError):
    def __init__(self, message, *, definitive=False):
        super().__init__(message)
        self.definitive = definitive


def base_url():
    if getattr(settings, "STACKBRIDGE_DEFAULTS_PROVIDER", None):
        from services.settings import load
        value = load()["bookstack_url"].rstrip("/")
    else:
        value = configured("STACKPORTAL_BOOKSTACK_URL").rstrip("/")
    parts = urlsplit(value)
    if parts.scheme not in {"https", "http"} or not parts.hostname or parts.username or parts.query or parts.fragment:
        raise JobError("Renseignez l’adresse de BookStack dans les paramètres.")
    return value


def positive_id(value):
    try:
        identifier = int(value)
        if 0 < identifier <= 2**63 - 1:
            return identifier
    except (ValueError, TypeError):
        pass
    raise JobError("Identifiant BookStack invalide.")


@dataclass(frozen=True)
class BookStack:
    token_id: str
    token_secret: str
    instance: str | None = None
    verify: str | bool | None = None

    def request(self, method, endpoint, **options):
        target = base_url()
        if self.instance and self.instance != target:
            raise BookStackError("L’adresse BookStack a changé. Reconnectez le jeton et relancez l’opération.",
                                 definitive=True)
        try:
            with requests.request(
                method, f"{target}/api/{endpoint}", allow_redirects=False, timeout=(5, 45), verify=self.verify,
                headers={"Authorization": f"Token {self.token_id}:{self.token_secret}", "Accept": "application/json"},
                **options,
            ) as response:
                status = response.status_code
                if not 200 <= status < 300:
                    details = {
                        401: "Jeton BookStack refusé ou expiré.",
                        403: "Droits BookStack insuffisants pour cette opération.",
                        404: "Ressource ou API BookStack introuvable.",
                        413: "Taille maximale acceptée par BookStack ou son proxy dépassée.",
                        422: "BookStack a refusé les champs ou le format du fichier.",
                        429: "Limite de requêtes BookStack atteinte.",
                    }
                    raise BookStackError(
                        details.get(status, f"BookStack a répondu avec le statut HTTP {status}."),
                        definitive=400 <= status < 500 and status not in {408, 429},
                    )
                data = response.json()
                if not isinstance(data, dict):
                    raise ValueError("Invalid response")
                return data
        except BookStackError:
            raise
        except (requests.RequestException, ValueError) as exc:
            raise BookStackError("La requête BookStack a échoué ou sa réponse est inexploitable.") from exc

    def page(self, identifier):
        return self.request("GET", f"pages/{positive_id(identifier)}")

    def catalog(self, kind, query="", offset=0):
        params = {"count": 25, "offset": offset, "sort": "+name"}
        if query:
            params["filter[name:like]"] = f"%{query}%"
        data = self.request("GET", kind, params=params)
        return data.get("data", []), data.get("total", 0)

    def upload_image(self, page, index, filename, content, mime):
        return self.request("POST", "image-gallery",
                            data={"type": "gallery", "uploaded_to": str(page), "name": f"Image {index}"},
                            files={"image": (filename, content, mime)})


def credentials(request, purpose):
    personal = request.session.get("portal_bookstack")
    if personal:
        try:
            token_id, secret, instance = json.loads(cipher().decrypt(personal.encode(), ttl=8 * 60 * 60))
        except (ValueError, TypeError) as exc:
            raise JobError("Reconnectez votre jeton personnel BookStack.") from exc
        return [token_id, secret, instance]
    prefix = f"STACKPORTAL_BOOKSTACK_{purpose.upper()}"
    pair = [configured(prefix + "_TOKEN_ID", ""), configured(prefix + "_TOKEN_SECRET", "")]
    if getattr(settings, "STACKBRIDGE_DEFAULTS_PROVIDER", None):
        from services.settings import load
        config = load()
        pair = ([config["module_token_id"], config["module_token_secret"]] if purpose == "read"
                else [config["token_id"], config["token_secret"]])
    if all(pair):
        return [*pair, base_url()]
    raise JobError("Ajoutez un jeton BookStack personnel pour accéder à cette source.")


def session_credentials(request, purpose):
    from cryptography.fernet import InvalidToken
    try:
        return credentials(request, purpose)
    except InvalidToken as exc:
        raise JobError("Le jeton de session a expiré. Reconnectez votre jeton BookStack.") from exc


def connection_action(request):
    action = request.POST.get("action")
    if action not in {"connect", "forget"}:
        return None
    if action == "forget":
        request.session.pop("portal_bookstack", None)
    else:
        token_id = request.POST.get("token_id", "").strip()
        secret = request.POST.get("token_secret", "").strip()
        try:
            if not all(0 < len(value) <= 255 and value.isascii() and value.isprintable()
                       for value in (token_id, secret)):
                raise JobError("Renseignez un Token ID et un Token Secret valides.")
            instance = base_url()
            BookStack(token_id, secret, instance).request("GET", "books", params={"count": 1})
            payload = json.dumps([token_id, secret, instance]).encode()
            request.session["portal_bookstack"] = cipher().encrypt(payload).decode()
            messages.success(request, "Jeton BookStack connecté pour cette session.")
        except JobError as exc:
            messages.error(request, str(exc))
    return redirect(request.path)


def catalog_context(request, kind, purpose):
    query = request.GET.get("q", "").strip()[:100]
    try:
        offset = max(0, min(1_000_000, int(request.GET.get("offset", "0"))))
    except ValueError:
        offset = 0
    context = {"catalog_query": query, "personal": bool(request.session.get("portal_bookstack"))}
    try:
        if "q" not in request.GET and "offset" not in request.GET:
            return context
        rows, total = BookStack(*session_credentials(request, purpose)).catalog(kind, query, offset)
        context.update(catalog_rows=rows, catalog_total=total, catalog_searched=True,
                       catalog_next=offset + 25 if offset + 25 < total else None,
                       catalog_previous=max(0, offset - 25) if offset else None)
    except JobError as exc:
        context["catalog_error"] = str(exc)
    return context
