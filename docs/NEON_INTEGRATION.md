# SkillBridge AI — Neon PostgreSQL Integration Configuration

Prepared 21 Dec 2026 from the actual repository. **No database connection
has been tested yet** — this document is configuration preparation only.
Connection is verified only when the migration/verification commands below
are run with real credentials and succeed.

## Deployment facts (non-secret)

- GitHub repository: https://github.com/EswarbabuEttaligalla/skillbridge-ai
- Neon project: `skillbridge-ai`, Free plan
- Region: AWS Asia Pacific 1 (Singapore) — `ap-southeast-1`
- Branch: `production`
- Database: PostgreSQL (`neondb` default database, `neondb_owner` role)

> Security: credentials belong only in a password manager and in the
> hosting provider's environment-variable settings (Render). Never paste
> connection strings into chat, git, docs, or shell history. If a password
> is ever exposed, reset it in Neon (Roles → reset password) — this
> invalidates both the pooled and direct strings, which must then be
> re-copied from the Neon dashboard.

## How the repository consumes the database

- Single setting: `DATABASE_URL` (`backend/app/core/config.py`,
  `database_url`), read from the environment / `backend/.env`.
- SQLAlchemy engine in `backend/app/db/session.py` with `pool_pre_ping=True`
  (important for Neon scale-to-zero: stale connections are detected and
  recycled instead of erroring after idle periods).
- Driver: psycopg 3 (`psycopg[binary]` in `backend/requirements.txt`), so
  the URL scheme must be **`postgresql+psycopg://`**, not the plain
  `postgresql://` Neon displays. This is the only transformation needed.
- Alembic (`backend/migrations/env.py`) reads the same `DATABASE_URL` via
  `get_settings()`; there is no separate migration URL setting.
- Production fail-fast (`ENVIRONMENT=production`) rejects SQLite URLs, so
  Neon must be configured before the backend will start in production.
- Offline-verified 21 Dec 2026: SQLAlchemy parses
  `postgresql+psycopg://…?sslmode=require&channel_binding=require`
  correctly and psycopg 3.3.10 accepts `channel_binding=require`. Keep both
  query parameters exactly as Neon provides them.

## Exact environment variables

### Render backend service (runtime — use the POOLED string)

| Variable | Value |
|---|---|
| `DATABASE_URL` | `postgresql+psycopg://<user>:<password>@<endpoint>-pooler.<region>.aws.neon.tech/neondb?sslmode=require&channel_binding=require` (Neon pooled string with `+psycopg` added) |
| `ENVIRONMENT` | `production` |
| `JWT_SECRET` | generated secret, ≥32 characters (enter directly in Render) |
| `COOKIE_SECURE` | `true` |
| `EXPOSE_DEV_TOKENS` | `false` |
| `SANDBOX_MODE` | `disabled` |
| `CELERY_ENABLED` | `false` |
| `CORS_ORIGINS` | exact Vercel URL (set after frontend deploy) |
| `FRONTEND_URL` | exact Vercel URL (set after frontend deploy) |

No other database variables exist in this codebase (no `PGHOST`/`PGUSER`
etc.). The pooled (PgBouncer) endpoint is correct for the running app:
many short-lived connections from a single Render instance, and it
tolerates Neon compute scale-to-zero.

### Local machine only (migrations / admin seed — use the DIRECT string)

Used transiently in your own terminal; never committed, never pasted in
chat. The direct (non-pooler) endpoint is required for Alembic DDL and
`pg_dump`, because PgBouncer transaction pooling does not support all
session-level operations migrations rely on.

## Migration commands (run once, from your own machine)

The `read -s` prompt keeps the credential out of shell history and off
screen. Paste the **direct** Neon string at the prompt.

```bash
cd skillbridge-ai/backend
python3 -m venv .venv            # skip if .venv already exists
.venv/bin/pip install -r requirements.txt

read -rsp "Paste DIRECT Neon connection string: " NEON_DIRECT_URL; echo
export DATABASE_URL="postgresql+psycopg://${NEON_DIRECT_URL#postgresql://}"

.venv/bin/alembic upgrade head   # applies all 3 migrations to Neon
.venv/bin/alembic current        # expect: b74d8d6fa272 (head)

unset DATABASE_URL NEON_DIRECT_URL
```

Notes:
- Do **not** set `ENVIRONMENT=production` for this local migration run
  unless you also set `JWT_SECRET`, `COOKIE_SECURE=true` and
  `EXPOSE_DEV_TOKENS=false`; production fail-fast would otherwise abort
  Alembic before it connects. Default (development) is fine for migrating.
- Expected schema after migration: 29 tables (as verified on SQLite);
  PostgreSQL-specific behaviour is confirmed only by this live run.
- pgvector is available on Neon Free (`CREATE EXTENSION vector;`) but is
  **not required** by the current code — embeddings are TF-IDF JSON.
  Do not create the extension until the embedding upgrade is implemented.

## Connection verification (only this proves connectivity)

```bash
read -rsp "Paste DIRECT Neon connection string: " NEON_DIRECT_URL; echo
export DATABASE_URL="postgresql+psycopg://${NEON_DIRECT_URL#postgresql://}"
.venv/bin/python - <<'PY'
import os
from sqlalchemy import create_engine, text
engine = create_engine(os.environ["DATABASE_URL"])
with engine.connect() as conn:
    print("SELECT 1 ->", conn.execute(text("SELECT 1")).scalar())
    print("tables ->", conn.execute(text(
        "SELECT count(*) FROM information_schema.tables "
        "WHERE table_schema='public'")).scalar())
PY
unset DATABASE_URL NEON_DIRECT_URL
```

Success = `SELECT 1 -> 1` and, after migration, `tables -> 29`
(plus Alembic's `alembic_version` table if counted separately by your
query variant — report the actual number). Until this is run, the Neon
connection status is **untested**, not working.

## Platform-admin seed (after migration, direct string)

Render Free has no shell, so seed from your machine:

```bash
read -rsp "Paste DIRECT Neon connection string: " NEON_DIRECT_URL; echo
export DATABASE_URL="postgresql+psycopg://${NEON_DIRECT_URL#postgresql://}"
SEED_ADMIN_EMAIL='<your admin email>' \
SEED_ADMIN_PASSWORD='<strong password, typed only here>' \
SEED_ADMIN_NAME='Platform Admin' \
.venv/bin/python -m scripts.seed_admin
unset DATABASE_URL NEON_DIRECT_URL
```

## Render start behaviour

`backend/Dockerfile` runs `alembic upgrade head && uvicorn …` on every
start. With the pooled `DATABASE_URL` this is a no-op once migrations are
applied. If migration locking errors ever appear in Render logs, change
the Render start command to uvicorn only and run migrations manually with
the direct string as above.

## Operational notes (Free tier)

- Compute scales to zero after ~5 idle minutes; first query after idle
  waits for wake (typically a few hundred ms), on top of Render's
  ~1-minute wake. `pool_pre_ping` already handles stale pooled connections.
- 1 GB storage, 100 CU-hours/month, 5 GB egress/month; exceeding limits
  suspends compute until the next month rather than billing.
- Restore history is short (~6 hours / 1 manual snapshot): take a manual
  backup before demos with the direct string:
  `pg_dump "$DIRECT_URL" > backup.sql` (requires local PostgreSQL client
  tools; not yet verified in this environment).
