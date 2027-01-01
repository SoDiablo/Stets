#!/bin/sh
# STETS demo start script (used by the Railway image).
#
#   1. bring the database schema up to date
#   2. create the demo users and categories
#   3. load the demo data (a second run adds nothing)
#   4. start uvicorn on the PORT Railway injects
#
# The scheduler (overdue assignments, maintenance warnings) runs inside this single uvicorn
# process, so the service must run with exactly one worker.
#
# Set APP_ENV=development for the online demo: app.seed and app.demo refuse to run when
# APP_ENV=production.
#
# DEMO_BASE_DATE (optional, YYYY-MM-DD): the day the demo dates are relative to, instead of today.

set -e

cd /app

echo "[stets] applying database migrations..."
python -m alembic upgrade head

echo "[stets] creating demo users and categories..."
python -m app.seed

echo "[stets] loading demo data..."
# app.demo exits 0 when the demo data is already there (every step skips what exists), so a
# restart never duplicates data. Only that "already loaded" case is tolerated: any other failure
# stops the container, because a demo without data would be misleading.
if [ -n "${DEMO_BASE_DATE:-}" ]; then
    echo "[stets] demo base date: $DEMO_BASE_DATE"
    set -- --base-date "$DEMO_BASE_DATE"
fi
if ! python -m app.demo "$@"; then
    echo "[stets] app.demo failed; retrying once (the data may already be loaded)."
    if ! python -m app.demo "$@"; then
        echo "[stets] ERROR: the demo data could not be loaded."
        exit 1
    fi
fi

echo "[stets] starting the API on port ${PORT:-8000}..."
exec python -m uvicorn app.main:app \
    --host 0.0.0.0 \
    --port "${PORT:-8000}" \
    --proxy-headers \
    --forwarded-allow-ips="*"
