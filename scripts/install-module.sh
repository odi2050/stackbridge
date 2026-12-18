#!/bin/sh
set -eu

if [ "$#" -ne 2 ]; then
    printf 'Usage: %s flow|ai|collab|learn VERSION\n' "$0" >&2
    exit 2
fi
module=$1
version=$2
case "$module" in
    flow|ai|collab|learn) ;;
    *) printf 'Module inconnu: %s\n' "$module" >&2; exit 2 ;;
esac
repo=${STACKBRIDGE_IMAGE_REPOSITORY:-odi2050/stackbridge}
image="$repo:$module-$version"
root="${STACKBRIDGE_MODULE_PATH:-./modules}/stackbridge_addons"
destination="$root/$module"
if [ -f "$destination/VERSION" ] && [ "$(cat "$destination/VERSION")" = "$version" ]; then
    printf 'StackBridge %s %s est déjà installé.\n' "$module" "$version"
    exit 0
fi
mkdir -p "$root"
staging=$(mktemp -d "$root/.$module.XXXXXX")
container=
backup="$staging.previous"
cleanup() {
    if [ -n "$container" ]; then docker rm "$container" >/dev/null 2>&1 || true; fi
    if [ -e "$backup" ] && [ ! -e "$destination" ]; then mv "$backup" "$destination"; fi
    rm -rf "$staging" "$backup"
}
trap cleanup EXIT
trap 'exit 1' HUP INT TERM
docker image inspect "$image" >/dev/null 2>&1 || docker pull "$image"
container=$(docker create "$image" /module)
docker cp "$container:/module/." "$staging"
test "$(cat "$staging/VERSION")" = "$version"
test -f "$staging/__init__.py"
chmod 0755 "$staging"
if [ -e "$destination" ]; then mv "$destination" "$backup"; fi
mv "$staging" "$destination"
printf 'StackBridge %s %s installé dans %s.\n' "$module" "$version" "$destination"
