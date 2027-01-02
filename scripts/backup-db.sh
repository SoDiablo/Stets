#!/usr/bin/env bash
# STETS - back up the app database (Linux, macOS, Git Bash).
# Usage: scripts/backup-db.sh
# Writes backups/stets-YYYYMMDD-HHMM.sql.gz and keeps the newest 14. MySQL must be running
# (docker compose up -d). User and password come from .env through the mysql container; they are
# never printed.
set -euo pipefail
cd "$(dirname "$0")/.."

prefix="${1:-stets}" # restore-db.sh uses its own name, so the rotation never removes that copy
keep=14
file="backups/$prefix-$(date +%Y%m%d-%H%M).sql.gz"

mkdir -p backups
trap 'rm -f "$file.part"' EXIT
docker compose exec -T mysql bash -c 'set -o pipefail; MYSQL_PWD=$MYSQL_PASSWORD mysqldump --single-transaction --no-tablespaces -u$MYSQL_USER $MYSQL_DATABASE | gzip' > "$file.part"
mv "$file.part" "$file"
echo "Backup written: $file"

if [ "$prefix" = stets ]; then
  # The names sort by date.
  ls -1 backups/stets-*.sql.gz | sort -r | tail -n "+$((keep + 1))" | while IFS= read -r old; do
    rm -f "$old"
    echo "Old backup removed: $old"
  done
fi
