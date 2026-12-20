#!/bin/sh
set -eu
cd -- "$(dirname -- "$0")"

if [ "$#" -lt 1 ] || [ "$#" -gt 2 ]; then
    echo "Usage : $0 <identifiant-module> [image-locale]" >&2
    exit 2
fi
slug=$1
case "$slug" in
    ''|[!a-z]*|*[!a-z0-9-]*) echo "Identifiant de module invalide." >&2; exit 2 ;;
esac
image=${2:-stackportal/$slug:dev}
mkdir -p installed-modules
destination="installed-modules/$slug"
if [ -e "$destination" ]; then
    echo "Le module $slug existe déjà. Déplacez-le avant de le remplacer." >&2
    exit 1
fi
docker image inspect "$image" >/dev/null
staging=$(mktemp -d installed-modules/.install.XXXXXXXX)
container=
cleanup() {
    if [ -n "$container" ]; then docker rm -f "$container" >/dev/null 2>&1 || true; fi
    if [ -d "$staging" ]; then rm -rf -- "$staging"; fi
}
trap cleanup EXIT
container=$(docker create "$image" /unused)
docker cp "$container:/module/." "$staging"
python3 - "$slug" "$staging" <<'PY'
import json
import re
import sys
from pathlib import Path

slug, folder = sys.argv[1:]
directory = Path(folder)
manifest = json.loads((directory / "plugin.json").read_text())
package = manifest.get("package", "")
if (manifest.get("slug") != slug or manifest.get("api") != 1
        or not re.fullmatch(r"[a-z][a-z0-9_]{0,79}", package)
        or not (directory / package / "urls.py").is_file()):
    raise SystemExit("Le manifeste du module ne correspond pas à StackPortal.")
PY
mv -T -- "$staging" "$destination"
echo "$slug installé. Redémarrez le portail et le processus de fond."
