"""Allow-list HTML before storage/preview/publication. No active content or remote images."""
import re
import bleach
from bleach.css_sanitizer import CSSSanitizer
from bs4 import BeautifulSoup
from services.sanitize import clean_html as legacy_clean

TAGS = set(bleach.sanitizer.ALLOWED_TAGS) | {
    "p", "div", "span", "h1", "h2", "h3", "h4", "h5", "h6", "hr", "br",
    "table", "thead", "tbody", "tfoot", "tr", "th", "td", "caption", "colgroup", "col",
    "img", "pre", "code", "section", "details", "summary", "sub", "sup", "s", "u", "del",
    "figure", "figcaption", "dl", "dt", "dd", "mark"
}
DATA_IMAGE = re.compile(r"^data:image/(?:png|jpeg|jpg|gif|webp);base64,[A-Za-z0-9+/=\s]+$", re.I)

def allowed_attr(tag, name, value):
    if name == "src":
        return tag == "img" and bool(DATA_IMAGE.fullmatch(value))
    if name == "href":
        return tag == "a" and not value.strip().lower().startswith("data:")
    return name in {"alt", "title", "width", "height", "colspan", "rowspan", "style", "open", "data-page", "data-source"}

def clean_html(value):
    soup = BeautifulSoup(legacy_clean(value), "html.parser")
    for element in soup.find_all(["style", "svg", "math", "template"]):
        element.decompose()
    return bleach.clean(str(soup), tags=TAGS, attributes=allowed_attr, protocols=["http", "https", "mailto", "data"],
        css_sanitizer=CSSSanitizer(), strip=True, strip_comments=True)
