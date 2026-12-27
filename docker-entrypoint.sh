#!/usr/bin/env bash
set -euo pipefail

echo "[ResumeIQ] Waiting for database and applying Alembic migrations..."
ATTEMPTS=0
until flask db upgrade; do
  ATTEMPTS=$((ATTEMPTS + 1))
  if [ "$ATTEMPTS" -ge 15 ]; then
    echo "[ResumeIQ] Database migration failed after ${ATTEMPTS} attempts."
    exit 1
  fi
  echo "[ResumeIQ] Database not ready yet; retrying in 2s (${ATTEMPTS}/15)..."
  sleep 2
done

echo "[ResumeIQ] Starting WSGI server..."
exec "$@"
