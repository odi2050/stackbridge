"""Public installation metadata; no user-specific information or credentials."""
from hashlib import sha256
from io import BytesIO

from django.conf import settings as django_settings
from django.http import FileResponse, Http404, HttpResponse, JsonResponse
from django.urls import reverse
from django.views.decorators.http import require_safe
from PIL import Image, ImageDraw, ImageOps

from services import settings
from version import APP_NAME
from .context import logo_path

SIZES = (192, 512)
BACKGROUND = "#2447a5"


def logo_bytes():
    try:
        return logo_path().read_bytes()
    except OSError:
        return b""


@require_safe
def manifest(request):
    name = settings.load().get("instance_name") or APP_NAME
    root = reverse("home")
    revision = sha256(logo_bytes()).hexdigest()[:16]
    return JsonResponse({
        "id": root,
        "name": name,
        "short_name": name[:30],
        "lang": "fr",
        "start_url": root,
        "scope": root,
        "display": "standalone",
        "theme_color": BACKGROUND,
        "background_color": "#ffffff",
        "prefer_related_applications": False,
        "icons": [
            {"src": f"{reverse('pwa_icon', args=[size])}?v={revision}",
             "sizes": f"{size}x{size}", "type": "image/png", "purpose": "any"}
            for size in SIZES
        ],
    }, content_type="application/manifest+json")


def default_icon(size):
    icon = Image.new("RGB", (size, size), BACKGROUND)
    draw = ImageDraw.Draw(icon)
    # A bridge between two stacks, drawn locally at the target resolution.
    def point(x, y):
        return (round(x * size / 100), round(y * size / 100))
    for x in (20, 66):
        for y in (28, 48, 68):
            draw.rounded_rectangle([point(x, y), point(x + 14, y + 10)],
                                   radius=max(1, size // 40), fill="white")
    draw.line([point(34, 53), point(45, 40), point(55, 40), point(66, 53)],
              fill="white", width=max(2, size // 20), joint="curve")
    return icon


@require_safe
def icon(request, size):
    if size not in SIZES:
        raise Http404
    image = default_icon(size)
    data = logo_bytes()
    if data:
        try:
            with Image.open(BytesIO(data), formats=["PNG"]) as logo:
                if logo.width * logo.height > 8_000_000:
                    raise ValueError("Invalid logo dimensions")
                logo = ImageOps.contain(logo.convert("RGBA"), (size, size),
                                        Image.Resampling.LANCZOS)
                image = Image.new("RGB", (size, size), "white")
                image.paste(logo, ((size - logo.width) // 2, (size - logo.height) // 2), logo)
        except (OSError, ValueError, Image.DecompressionBombError):
            pass
    output = BytesIO()
    image.save(output, format="PNG")
    return HttpResponse(output.getvalue(), content_type="image/png")


@require_safe
def service_worker(request):
    # The worker must be served from the application root, not /static/.
    return FileResponse((getattr(django_settings, "STACKBRIDGE_ASSET_DIR", django_settings.BASE_DIR / "static") / "pwa-worker.js").open("rb"),
                        content_type="application/javascript",
                        headers={"Service-Worker-Allowed": reverse("home")})
