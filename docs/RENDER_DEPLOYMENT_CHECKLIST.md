# SkillBridge AI — Render Free Deployment Checklist (beginner)

Prepared 22 Dec 2026 from the code on `main`. Nothing is deployed yet.
Credentials are entered only in Render's Environment settings — never in
chat, git, or docs.

## Verified infrastructure status before Render

- GitHub: private repo, `main` branch, CI green.
- Neon PostgreSQL: migrated to head `b74d8d6fa272`, 29 tables verified.
- Supabase Storage: private `resumes` bucket, live upload/download/delete
  test passed (GitHub Actions run 50969871531).
- Upstash Redis: database created; `REDIS_URL` secret exists in GitHub;
  app-level Redis use is **not live-tested yet**.
- Brevo email: values still to obtain (below); SMTP delivery not live-tested.

## 1. Exact Render service settings

In Render: **New → Web Service**, connect the GitHub repo
`EswarbabuEttaligalla/skillbridge-ai`, then set:

| Setting | Exact value |
|---|---|
| Name | `skillbridge-ai-api` (matches the placeholder already in `frontend/vercel.json`; if taken, pick another name and tell Muse the final `*.onrender.com` hostname so `vercel.json` can be updated) |
| Region | Singapore (closest to Neon/Supabase) if offered |
| Branch | `main` |
| Root Directory | `backend` |
| Runtime / Language | Docker |
| Dockerfile Path | `./Dockerfile` (relative to Root Directory; full repo path `backend/Dockerfile`) |
| Docker Build Context | `backend` (implied by Root Directory; the Dockerfile copies `requirements.txt`, `app/`, `migrations/`, `scripts/`) |
| Docker Command / Start Command | **Leave blank** — the Dockerfile `CMD` runs `alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}` |
| Instance Type | **Free** ($0) |
| Health Check Path | `/health` |
| Auto-Deploy | Off for the first deploy (deploy manually after env vars are set); can enable later |

Notes:
- Render injects `PORT` (default 10000). The Dockerfile now binds
  `${PORT:-8000}`; do **not** set `PORT` yourself.
- `/health` returns 200 only when the database answers `SELECT 1`, else
  503 — correct for Render health checks. `/ready` is a richer manual
  check (database/storage/Redis/email/OpenAI status); do not use it as
  the Render health-check path, or a Redis/email hiccup would mark the
  whole service unhealthy.
- `alembic upgrade head` runs on every start. Neon is already at head, so
  it is a no-op; it uses the pooled `DATABASE_URL`. If migration locking
  errors ever appear in Render logs, tell Muse before changing anything.
- Free tier reality: 512 MB RAM, 0.1 CPU, sleeps after ~15 idle minutes,
  ~1 minute wake, ephemeral filesystem (hence Supabase for resumes),
  outbound SMTP ports 25/465/587 blocked (hence Brevo port 2525).

## 2. Required environment variables (Render → Environment)

Enter every one of these before the first deploy. The app refuses to
start in production if `JWT_SECRET`, `DATABASE_URL`, `COOKIE_SECURE`, or
`EXPOSE_DEV_TOKENS` are unsafe (fail-fast in `backend/app/core/config.py`).

### Fixed values (type exactly)

| Variable | Value |
|---|---|
| `ENVIRONMENT` | `production` |
| `COOKIE_SECURE` | `true` |
| `EXPOSE_DEV_TOKENS` | `false` |
| `SANDBOX_MODE` | `disabled` |
| `CELERY_ENABLED` | `false` |
| `STORAGE_BACKEND` | `s3` |
| `S3_BUCKET` | `resumes` |
| `RATE_LIMIT_BACKEND` | `redis` |
| `EMAIL_PROVIDER` | `smtp` |
| `SMTP_HOST` | `smtp-relay.brevo.com` |
| `SMTP_PORT` | `2525` |
| `SMTP_USE_TLS` | `true` |

### Values you obtain from providers (paste only into Render)

| Variable | Where the value comes from |
|---|---|
| `DATABASE_URL` | **Neon** → project `skillbridge-ai` → Connect → **Pooled** connection string, with the scheme changed to `postgresql+psycopg://` (keep `?sslmode=require&channel_binding=require`). Pooled for the running app; the direct string stays for migrations only. |
| `JWT_SECRET` | Generate yourself (password manager, ≥32 random characters). Never reuse another password. |
| `REDIS_URL` | **Upstash** → your Redis database → `rediss://` connection URL (TLS). Used for rate limiting only — not as a Celery broker. |
| `S3_ENDPOINT_URL` | **Supabase** → Storage → S3 configuration → Endpoint (same value as the GitHub secret that passed the live test). |
| `S3_REGION` | **Supabase** → same page → Region. |
| `AWS_ACCESS_KEY_ID` | **Supabase** S3 access key ID (same as GitHub secret). |
| `AWS_SECRET_ACCESS_KEY` | **Supabase** S3 secret access key (same as GitHub secret). |
| `SMTP_USERNAME` | **Brevo** → SMTP & API → SMTP login (usually your Brevo account email). |
| `SMTP_PASSWORD` | **Brevo** → SMTP key (not your Brevo account password). |
| `EMAIL_FROM` | The single sender address you verify in **Brevo** (Senders → add/verify by confirmation link; no domain needed on Free). |
| `CORS_ORIGINS` | Exact Vercel frontend URL, e.g. `https://<app>.vercel.app` — set after Vercel deploy, then redeploy. Until then use your Render URL as a placeholder. |
| `FRONTEND_URL` | Same Vercel URL (verification/reset email links are built from it). Placeholder until Vercel exists, then update + redeploy. |

## 3. Optional variables (safe defaults; do not set unless needed)

| Variable | Default | Meaning |
|---|---|---|
| `ACCESS_TOKEN_MINUTES` | `15` | JWT access-token lifetime |
| `REFRESH_TOKEN_DAYS` | `14` | Refresh-token lifetime |
| `AUTH_RATE_LIMIT_PER_MINUTE` | `30` | Auth endpoint rate limit |
| `MAX_RESUME_MB` | `5` | Resume upload size cap |
| `OPENAI_API_KEY` | unset | Deterministic local AI engines run without it; no paid API in the ₹0 plan |
| `OPENAI_MODEL` | `gpt-4o-mini` | Only used if a key is set |
| `EMBEDDING_PROVIDER` | `local-tfidf` | Keep as-is |
| `SENTRY_DSN` | unset | Optional error tracking |
| `CLAMAV_HOST` / `CLAMAV_PORT` / `CLAMAV_REQUIRED` | unset / `3310` / `false` | No free ClamAV host; leave unset (upload validation still applies) |
| `STORAGE_DIR` | `./private_storage` | Local-storage only; irrelevant with `STORAGE_BACKEND=s3` |
| `CELERY_BROKER_URL` | unset | Leave unset while `CELERY_ENABLED=false` |
| `APP_NAME`, `JWT_ALGORITHM` | built-in | Leave unset |

Do **not** set: `PORT` (Render injects it), any `PG*` variables (the app
reads only `DATABASE_URL`), Supabase anon/service-role keys (the app uses
S3 keys only).

## 4. Confirmed code support

- `CELERY_ENABLED=false`: resume processing runs synchronously in the
  upload request (`backend/app/api/v1/resumes.py`); no worker needed.
- `SANDBOX_MODE=disabled`: coding/SQL assessments and coding interviews
  are excluded and return a clear unavailable message without executing
  code (7 regression tests, `backend/tests/test_sandbox_disabled.py`).
- PostgreSQL + psycopg 3: `psycopg[binary]` in `requirements.txt`;
  `DATABASE_URL` must use the `postgresql+psycopg://` scheme. The pooled
  Neon string is correct for Render runtime; migrations already applied
  via the direct string.
- Render-specific fix applied 22 Dec 2026: Dockerfile binds
  `${PORT:-8000}` and `backend/.dockerignore` prevents local venv, test
  databases, `.env`, and private storage being baked into the image.

## 5. First-deploy sequence

1. Create the Render service with the settings in section 1, but do not
   deploy yet (or let the first build fail harmlessly before env vars).
2. Add every required variable from section 2.
3. Manual Deploy → Deploy latest commit. Watch logs for:
   `alembic upgrade head` completing, then Uvicorn startup.
4. Open `https://<service>.onrender.com/health` — expect
   `{"status":"ok","database":"ok",...}` (first hit may take ~1 minute
   while the free instance wakes).
5. Open `/ready` — expect database `ok`, storage `s3-configured`,
   redis `ok`, email `smtp`, openai `not-configured`. Report the exact
   output to Muse (it contains no secrets).
6. Tell Muse the final Render hostname so `frontend/vercel.json` can be
   updated from its placeholder before the Vercel deploy.
7. After Vercel: update `CORS_ORIGINS` + `FRONTEND_URL` to the exact
   Vercel URL and redeploy the backend.

## 6. Known limits on Render Free (state these to testers)

- Sleeps after ~15 idle minutes; first request waits ~1 minute.
- Coding/SQL assessments and coding interviews unavailable
  (`SANDBOX_MODE=disabled`) until secure container isolation exists.
- No background worker, no antivirus scanning, no OpenAI.
- Brevo free email: 300/day, Brevo branding, check spam folders.
- Supabase free project pauses after ~1 week idle; resume in dashboard.
