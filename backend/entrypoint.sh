#!/bin/sh
# ContextForge API entrypoint: migrate, then serve.
set -e

echo "ContextForge API | env=${CONTEXTFORGE_ENV:-development} | db=${CONTEXTFORGE_DATABASE_URL:-default}"

if [ "${CONTEXTFORGE_RUN_MIGRATIONS:-1}" = "1" ]; then
  echo "Applying database migrations (alembic upgrade head)…"
  alembic upgrade head || {
    echo "WARNING: migrations failed — falling back to app startup schema creation." >&2
  }
fi

exec uvicorn app.main:app \
  --host 0.0.0.0 \
  --port "${PORT:-8000}" \
  --workers "${CONTEXTFORGE_WORKERS:-1}"
