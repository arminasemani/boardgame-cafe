#!/bin/sh
# Container entrypoint: migrate only when needed, seed only when needed, then serve.
set -e

cd "$(dirname "$0")"

echo "🗄️  Checking database migrations..."
python scripts/ensure_migrations.py

echo "🌱 Ensuring baseline data..."
python init_db.py

exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}"
