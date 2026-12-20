"""A module declares one Django application, URL configuration and optional jobs."""
import importlib
from importlib.util import find_spec
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured


@dataclass(frozen=True)
class Module:
    slug: str
    package: str
    label: str
    description: str
    icon: str
    order: int = 100

    @property
    def routes(self):
        return f"{self.package}.urls"

    def extension(self):
        reference = f"{self.package}.extension"
        return importlib.import_module(reference) if find_spec(reference) else None

    def handler(self, action):
        return importlib.import_module(f"{self.package}.tasks").HANDLERS[action]


def discover(directory):
    modules = {}
    for location in sorted(Path(directory).glob("*/plugin.json")):
        if location.parent.name.startswith("."):
            continue
        try:
            manifest = json.loads(location.read_text(encoding="utf-8"))
            if manifest.pop("api") != 1:
                raise ValueError("version d’API incompatible")
            module = Module(**manifest)
            if not re.fullmatch(r"[a-z][a-z0-9-]{0,39}", module.slug):
                raise ValueError("identifiant invalide")
            if not re.fullmatch(r"[a-z][a-z0-9_]{0,79}", module.package):
                raise ValueError("nom de paquet invalide")
            if module.slug in modules or any(other.package == module.package for other in modules.values()):
                raise ValueError("module en double")
            if type(module.order) is not int:
                raise ValueError("ordre invalide")
            if not (location.parent / module.package / "urls.py").is_file():
                raise ValueError("paquet du module absent")
        except (ValueError, KeyError, TypeError, OSError) as exc:
            raise ImproperlyConfigured(f"Module invalide dans {location}: {exc}") from exc
        sys.path.append(str(location.parent))
        sys.path.append(str(location.parent / "deps"))
        modules[module.slug] = module
    return dict(sorted(modules.items(), key=lambda entry: (entry[1].order, entry[0])))
