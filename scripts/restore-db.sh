#!/usr/bin/env bash
# STETS - restore the app database from a backup (Linux, macOS, Git Bash).
# Usage: scripts/restore-db.sh backups/stets-YYYYMMDD-HHMM.sql.gz
# WARNING: replaces ALL data of the app database. Asks first, and keeps a copy of the current data
# in backups/before-restore-*.sql.gz. Stop the backend before you run it.
set -euo pipefail

if [ $# -ne 1 ] || [ ! -f "$1" ]; then
  echo "Usage: scripts/restore-db.sh backups/stets-YYYYMMDD-HHMM.sql.gz" >&2
  exit 1
fi
file="$(cd "$(dirname "$1")" && pwd)/$(basename "$1")"
cd "$(dirname "$0")/.."

docker compose exec -T mysql gzip -t < "$file" # a damaged file stops here

echo "This replaces ALL data of the STETS database with: $file"
read -r -p "Type RESTORE to continue: " answer
if [ "$answer" != RESTORE ]; then
  echo "Cancelled. No data was changed."
  exit 1
fi

scripts/backup-db.sh before-restore
docker compose exec -T mysql bash -c 'set -eo pipefail; export MYSQL_PWD=$MYSQL_PASSWORD; mysql -u$MYSQL_USER -e "DROP DATABASE $MYSQL_DATABASE; CREATE DATABASE $MYSQL_DATABASE"; gunzip | mysql -u$MYSQL_USER $MYSQL_DATABASE' < "$file"
echo "Restored. Run 'python -m alembic upgrade head' in backend/ before you start the app."
