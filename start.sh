#!/usr/bin/env bash
# Create venv (if needed), install deps, migrate/seed, runserver.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"

PYTHON="${PYTHON:-python3}"

if [[ ! -d .venv ]]; then
  echo "==> Creating virtualenv (.venv)"
  "$PYTHON" -m venv .venv
fi

# shellcheck disable=SC1091
source .venv/bin/activate

echo "==> Installing dependencies"
pip install -q -r requirements.txt

echo "==> Migrating (includes seed data)"
python manage.py migrate

echo "==> Starting server at http://127.0.0.1:8000/"
exec python manage.py runserver "$@"
