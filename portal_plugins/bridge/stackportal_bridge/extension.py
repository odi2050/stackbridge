"""Mount the original StackBridge workspace with its own templates and assets."""
from pathlib import Path

package = Path(__file__).resolve().parent
assets = package.parent / "v2"
if not assets.is_dir():
    assets = package.parents[2]

APPS = ("workspace",)
MAINTENANCE = ("maintain_documents",)
MOUNTS = (("stackbridge/", "stackportal_bridge.workspace_routes"),)
TEMPLATES = (assets / "templates" / "django",)
STATIC = (assets / "static",)
CONTEXT = ("stackportal_bridge.workspace_routes.identity",)
OPTIONS = {
    "STACKBRIDGE_MODULES": frozenset(),
    "STACKBRIDGE_LEGACY_TOOLS": False,
    "STACKBRIDGE_DEFAULTS_PROVIDER": "stackportal_bridge.workspace_configuration.defaults",
    "STACKBRIDGE_ASSET_DIR": assets / "static",
}
