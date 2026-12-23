#!/usr/bin/env bash
# Restore a backup created by backup.sh.
# DESTRUCTIVE for PostgreSQL: confirm the target is disposable or backed up first.
# Usage: DATABASE_URL=postgresql://... scripts/restore.sh backups/skillbridge-....sql.gz
set -euo pipefail
FILE="${1:?backup file required}"
if [[ "$FILE" == *.sql.gz ]]; then
  : "${DATABASE_URL:?DATABASE_URL required for PostgreSQL restore}"
  echo "Restoring into the configured PostgreSQL database — this overwrites existing data."
  read -r -p "Type RESTORE to continue: " CONFIRM
  [[ "$CONFIRM" == "RESTORE" ]] || { echo "Aborted"; exit 1; }
  gunzip -c "$FILE" | psql "$DATABASE_URL"
elif [[ "$FILE" == *.db ]]; then
  TARGET="${2:?target SQLite path required}"
  cp "$FILE" "$TARGET"
  echo "Restored SQLite database to $TARGET"
else
  echo "Unknown backup format: $FILE" >&2; exit 1
fi
