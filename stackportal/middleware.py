from django.conf import settings
from django.http import HttpResponse


def upload_limit(get_response):
    def wrapped(request):
        size = request.META.get("CONTENT_LENGTH")
        if size and (not size.isascii() or not size.isdecimal() or len(size) > 10
                     or int(size) > settings.UPLOAD_LIMIT + 1024 * 1024):
            return HttpResponse("Fichier trop volumineux.", status=413)
        return get_response(request)
    return wrapped


def response_security(get_response):
    def wrapped(request):
        response = get_response(request)
        response["Cache-Control"] = "no-store"
        response["Referrer-Policy"] = "same-origin"
        if not request.path.startswith("/gestion/"):
            response["Content-Security-Policy"] = (
                "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
                "base-uri 'self'; object-src 'none'; frame-src 'self'; frame-ancestors 'self'; form-action 'self'"
            )
        return response
    return wrapped
