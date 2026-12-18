#!/bin/bash
set -euo pipefail
tmp=$(mktemp -d)
export STACKBRIDGE_BROWSER_TEST=1 STACKBRIDGE_LEGACY_TOOLS=true STACKBRIDGE_DATA_DIR="$tmp" DJANGO_DEBUG=true DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1 PYTHONPATH="$PWD"
export SECRET_KEY="$(python -c 'import secrets;print(secrets.token_hex(32))')"
python scripts/browser_smoke_server.py > "$tmp/server.log" 2>&1 &
pid=$!
trap 'kill "$pid" 2>/dev/null || true; cat "$tmp/server.log"; rm -rf "$tmp"' EXIT
for i in $(seq 1 40); do
  if curl -fsS http://127.0.0.1:15050/api/health >/dev/null; then
    node scripts/test_advanced_browser.js
    exit 0
  fi
  sleep 1
done
exit 1
