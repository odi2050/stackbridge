#!/bin/sh
set -eu
if [ -d /usr/local/share/ca-certificates/stackportal ] &&
   find /usr/local/share/ca-certificates/stackportal -name '*.crt' -type f -print -quit | grep -q .; then
    update-ca-certificates
fi
if [ "${1:-}" = "waitress-serve" ]; then
    python manage_portal.py migrate --noinput
    python manage_portal.py collectstatic --noinput
fi
exec "$@"
