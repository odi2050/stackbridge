"""Access live BookStack pages without creating imported documents."""
from dataclasses import dataclass
from hashlib import sha256
from urllib.parse import urlsplit

from django import forms
from django.contrib import messages
from django.core.cache import cache
from django.shortcuts import redirect
from requests import RequestException

from services import bookstack, settings
from services.runtime import request

PAGE_SIZE = 50
CREDENTIAL_TTL = 8 * 60 * 60


class SourceError(ValueError):
    pass


class CredentialForm(forms.Form):
    token_id = forms.CharField(label="Token ID", max_length=255)
    secret = forms.CharField(label="Token Secret", max_length=255, widget=forms.PasswordInput)


def credential_key(http_request):
    return f"bookstack-modules:{http_request.user.pk}:{http_request.session.session_key}"


def forget_credentials(http_request):
    cache.delete(credential_key(http_request))


@dataclass(frozen=True)
class BookStackSource:
    url: str
    token_id: str
    secret: str
    personal: bool

    @property
    def instance(self):
        return sha256(self.url.encode()).hexdigest()

    def call(self, endpoint, *, payload=None, params=None):
        try:
            with request("POST" if payload is not None else "GET", f"{self.url}/api/{endpoint}",
                         headers=bookstack.headers(self.token_id, self.secret), json=payload,
                         params=params, timeout=15, allow_redirects=False) as response:
                if response.status_code in {403, 404}:
                    raise SourceError("Page ou action inaccessible avec ce jeton BookStack.")
                if response.status_code == 401:
                    raise SourceError("Jeton BookStack refusé ou expiré.")
                if not 200 <= response.status_code < 300:
                    raise SourceError("BookStack n’a pas pu traiter la demande.")
                result = response.json()
                if not isinstance(result, dict):
                    raise SourceError("Réponse BookStack invalide.")
                return result
        except (RequestException, OSError) as exc:
            raise SourceError("Impossible de joindre BookStack.") from exc

    def books(self):
        offset, rows = 0, []
        while True:
            batch = self.call("books", params={"count": 100, "offset": offset, "sort": "+name"}).get("data", [])
            rows.extend(batch)
            if len(batch) < 100:
                return rows
            offset += 100

    def pages(self, book_id, number, search):
        params = {"count": PAGE_SIZE, "offset": (number - 1) * PAGE_SIZE, "sort": "+name"}
        if book_id:
            params["filter[book_id]"] = book_id
        if search:
            params["filter[name:like]"] = f"%{search}%"
        result = self.call("pages", params=params)
        return result.get("data", []), result.get("total", 0)

    def page(self, identifier):
        page = self.call(f"pages/{positive_id(identifier)}")
        return {**page, "url": self.link(identifier)}

    def link(self, identifier):
        return f"{self.url}/link/{positive_id(identifier)}"

    def add_comment(self, identifier, content, reply_to=None):
        if not self.personal:
            raise SourceError("Connectez votre jeton personnel pour commenter.")
        from html import escape
        text = "<p>" + "<br>".join(escape(line) for line in content.splitlines()) + "</p>"
        data = {"page_id": positive_id(identifier), "html": text}
        if reply_to:
            data["reply_to"] = positive_id(reply_to)
        return self.call("comments", payload=data)


def positive_id(value):
    try:
        identifier = int(value)
        if 0 < identifier <= 9223372036854775807:
            return identifier
    except (ValueError, TypeError):
        pass
    raise SourceError("Identifiant de page ou de livre invalide.")


def instance_url():
    url = settings.load()["bookstack_url"].rstrip("/")
    parsed = urlsplit(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username or parsed.query or parsed.fragment:
        raise SourceError("Configurez l’adresse de BookStack dans l’administration.")
    return url


def current_source(http_request):
    url = instance_url()
    cfg = settings.load()
    entry = cache.get(credential_key(http_request))
    if entry and entry[0] == url:
        return BookStackSource(url, entry[1], entry[2], True)
    if cfg["module_token_id"] and cfg["module_token_secret"]:
        return BookStackSource(url, cfg["module_token_id"], cfg["module_token_secret"], False)
    raise SourceError("Connectez votre jeton personnel BookStack pour accéder à vos pages.")


def catalog(http_request):
    result = {"credentials": CredentialForm(), "query": http_request.GET.get("q", "")[:120]}
    try:
        source = current_source(http_request)
        result["source"] = source
        book = http_request.GET.get("book")
        number = positive_id(http_request.GET.get("p", "1"))
        result["selected_book"] = positive_id(book) if book else None
        result["books"] = source.books()
        result["pages"], total = source.pages(result["selected_book"], number, result["query"])
        result["previous"] = number - 1 if number > 1 else None
        result["next"] = number + 1 if total > number * PAGE_SIZE else None
    except (SourceError, ValueError) as exc:
        result["source_error"] = str(exc)
    return result


def connection_action(http_request, route):
    action = http_request.POST.get("action")
    if action == "forget_bookstack":
        forget_credentials(http_request)
        return redirect(route)
    if action == "connect_bookstack":
        credentials = CredentialForm(http_request.POST)
        try:
            if not credentials.is_valid():
                raise SourceError("Renseignez le Token ID et le Token Secret.")
            data = credentials.cleaned_data
            source = BookStackSource(instance_url(), data["token_id"], data["secret"], True)
            source.call("books", params={"count": 1})
            cache.set(credential_key(http_request), (source.url, source.token_id, source.secret), CREDENTIAL_TTL)
        except (SourceError, ValueError) as exc:
            messages.error(http_request, str(exc))
        return redirect(route)
    return None
