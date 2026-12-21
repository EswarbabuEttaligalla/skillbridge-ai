#!/usr/bin/env bash
# Backup SkillBridge AI. PostgreSQL via pg_dump when DATABASE_URL is set to a
# postgres URL; otherwise backs up the SQLite file given as $1.
# Usage: DATABASE_URL=postgresql://... scripts/backup.sh [output-dir]
set -euo pipefail
OUT_DIR="${1:-./backups}"
mkdir -p "$OUT_DIR"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
if [[ "${DATABASE_URL:-}" == postgres* ]]; then
  pg_dump "$DATABASE_URL" | gzip > "$OUT_DIR/skillbridge-$STAMP.sql.gz"
  echo "PostgreSQL backup: $OUT_DIR/skillbridge-$STAMP.sql.gz"
elif [[ -n "${2:-}" && -f "$2" ]]; then
  cp "$2" "$OUT_DIR/skillbridge-$STAMP.db"
  echo "SQLite backup: $OUT_DIR/skillbridge-$STAMP.db"
else
  echo "Set DATABASE_URL (postgres) or pass a SQLite file as second argument" >&2
  exit 1
fi
