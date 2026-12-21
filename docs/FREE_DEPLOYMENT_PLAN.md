# SkillBridge AI — Completely FREE (₹0) Deployment Plan

Prepared 21 Dec 2026. Budget constraint: ₹0, no VPS/domain/paid API, no
credit-card-required services. Free-tier limits below were checked against
current provider documentation summaries in Dec 2026; re-verify at signup,
as free tiers change. Nothing here has been deployed or live-tested yet. Update 21 Dec 2026: GitHub repo (EswarbabuEttaligalla/skillbridge-ai) and Neon Free project `skillbridge-ai` (Singapore, branch `production`) created; Neon configuration prepared in `docs/NEON_INTEGRATION.md`, connection untested.

## Architecture (₹0)
```
Browser ──HTTPS──> Vercel Hobby (React SPA, *.vercel.app)
                     │  /api/* rewrite (same-origin proxy)
                     ▼
                   Render Free Web Service (FastAPI Docker, *.onrender.com)
                     ├── Neon Free PostgreSQL (pooled connection, pgvector available)
                     ├── Upstash Free Redis (rate limiting only)
                     ├── Supabase Free Storage (S3-compatible, private resume bucket)
                     └── Brevo Free email (SMTP port 2525, single verified sender)
```
Why the Vercel rewrite matters for this repo: refresh/CSRF cookies are
`SameSite=Lax` (backend/app/api/v1/auth.py). A cross-site Vercel→Render POST
would not send them. Proxying `/api/*` through Vercel makes the API
same-origin, preserving cookies, CSRF origin checks and architecture with no
auth changes.

## Service-by-service reality check
### Vercel Hobby (frontend) — free, no card
100 GB transfer, 1M CDN requests/month, free HTTPS + `*.vercel.app` subdomain.
**Caveat:** Hobby is personal/non-commercial use only — fine for staging/demo,
not for a commercial launch. Exceeding a cap pauses the feature (~30 days);
there is no overage billing, so ₹0 is guaranteed.

### Render Free (backend) — free, no card
512 MB RAM, 0.1 CPU, 750 instance-hours/month per workspace. **Sleeps after
15 minutes idle; wake takes ~1 minute.** Filesystem is ephemeral (lost on
sleep/restart/redeploy; no persistent disk). **Outbound SMTP ports
25/465/587 are blocked.** No shell/one-off jobs on free. One instance only.
This fits one backend service; it does not fit a separate always-on Celery
worker, so `CELERY_ENABLED=false` and resume processing uses the existing
synchronous fallback in the upload request.

### Neon Free (PostgreSQL) — free, no card
1 GB storage/project, 100 CU-hours/month, 5 GB egress, scales to zero after
5 idle minutes (wakes in a few hundred ms; cannot be disabled on Free).
**pgvector is available on Free** (`CREATE EXTENSION vector;`) — not needed
yet since embeddings are TF-IDF JSON, but the upgrade path is unblocked.
Connection pooling via PgBouncer (up to 10,000 pooled connections): use the
**pooled** connection string for the app, the **direct** string for
migrations/`pg_dump`. Exceeding CU-hours/egress suspends compute until next
month rather than billing — ₹0 preserved, availability is the trade-off.
Restore history on Free is only ~6 hours/1 manual snapshot: take manual
`pg_dump` backups (scripts/backup.sh) before demos.

### Upstash Free (Redis) — free, no card, compatible with limits
250 MB, 500K commands/month, 10 GB bandwidth, TLS `rediss://` URL works with
the existing redis-py rate limiter (`RATE_LIMIT_BACKEND=redis`). **Do not use
it as the Celery broker**: worker polling burns per-command quota even when
idle. Rate limiting only; if quota is ever exhausted the limiter falls back
to in-memory (already implemented, never fails open).

### Supabase Free (resume file storage only) — free, no card
1 GB file storage, S3-compatible protocol, works with the existing
`STORAGE_BACKEND=s3` backend (private bucket). **Caveat:** free projects
pause after ~7 days of inactivity and need a dashboard resume; regular demo
use avoids this. Alternative if S3 keys are unavailable in your dashboard:
accept ephemeral Render storage and warn testers resumes must be re-uploaded
after sleep — data-loss behaviour must be stated, not hidden.

### Brevo Free (email) — free, no card, no domain needed
300 emails/day. A single sender address can be verified by confirmation link
without owning a domain (Resend without a domain only delivers to the account
owner, so it does not work here). Use SMTP `smtp-relay.brevo.com` **port
2525** because Render Free blocks 587; verify this live at deploy time. If
2525 is also blocked, the fallback is a small Brevo HTTPS-API email provider
behind the existing EmailService interface (code change, listed below).
Free emails carry Brevo branding; deliverability from a free-mail sender is
weaker than a verified domain — check spam folders during verification.

## Security decisions (nothing silently disabled)
- **Code-execution sandbox must NOT run publicly on Render Free.** Namespace
  isolation is unlikely to be available inside Render's container, leaving
  only in-process controls on a 512 MB shared instance. **Implemented
  21 Dec 2026:** `SANDBOX_MODE=disabled` gating in
  `backend/app/services/sandbox.py`, `backend/app/api/v1/skills.py` and
  `learning.py` excludes coding/SQL assessment questions and coding
  interview questions, and any such question that is nevertheless submitted
  returns a clear unavailable message without executing untrusted code.
  MCQ/concept/scenario assessments and text interview rubrics keep working.
  Regression tests: `backend/tests/test_sandbox_disabled.py`.
- CSRF, rate limiting, Argon2id, RBAC/tenant isolation, upload validation all
  stay enabled. ClamAV is unavailable (no free host for it) — uploads rely on
  magic-byte/size/zip-bomb checks; state this limitation publicly.
- `ENVIRONMENT=production`, `COOKIE_SECURE=true`, `EXPOSE_DEV_TOKENS=false`.

## Feature matrix on the ₹0 stack
| Feature | Status |
|---|---|
| Auth, profiles, institutions, RBAC | Works (email via Brevo) |
| Resume upload/analysis, JD comparison | Works synchronously (no worker); files in Supabase Storage |
| Skill gap, careers, evidence | Works |
| Assessments MCQ/concept/scenario | Works |
| Coding/SQL assessments + coding interviews | **Unavailable** until sandbox container isolation exists |
| Roadmaps, projects | Works |
| Interviews (text rubric) | Works |
| AI assistant | Works with deterministic local engine; OpenAI unavailable (no key) |
| Analytics + CSV/PDF export | Works (small cohorts; 0.1 CPU is slow) |
| Background jobs, antivirus, Sentry | Unavailable |
| Availability | Sleeps: first request after 15 idle min waits ~1 min (Render) + Neon wake |

## Exact deployment steps
1. Push the repo to a free GitHub account (personal repo; Vercel Hobby cannot
   connect org-owned repos).
2. Neon: create project (region closest to Render region), copy pooled +
   direct connection strings. Run migrations once from your machine with the
   direct string: `DATABASE_URL=<direct> alembic upgrade head`.
3. Upstash: create free Redis database, copy the `rediss://` URL.
4. Supabase: create free project, private storage bucket `resumes`, create
   S3 access keys; endpoint `https://<project-ref>.storage.supabase.co/storage/v1/s3`.
5. Brevo: create account, verify a single sender address, get SMTP login/key.
6. `frontend/vercel.json` is **already created** (21 Dec 2026) with the
   `/api/:path*` rewrite first and the React SPA fallback second. Before
   deploying, replace the placeholder Render hostname
   `skillbridge-ai-api.onrender.com` in it with the actual Render service
   hostname created in step 8, then redeploy the frontend.
7. `SANDBOX_MODE=disabled` is **already implemented and regression-tested**
   (see Security decisions above); set it in the Render environment (step 8).
8. Render: New Web Service from the repo, Docker, root directory `backend`,
   Free instance. Environment variables:
   `ENVIRONMENT=production`, `DATABASE_URL=postgresql+psycopg://<neon-pooled>?sslmode=require`,
   `JWT_SECRET=<generated>`, `CORS_ORIGINS=https://<app>.vercel.app`,
   `FRONTEND_URL=https://<app>.vercel.app`, `COOKIE_SECURE=true`,
   `EXPOSE_DEV_TOKENS=false`, `CELERY_ENABLED=false`,
   `RATE_LIMIT_BACKEND=redis`, `REDIS_URL=<upstash rediss url>`,
   `STORAGE_BACKEND=s3`, `S3_BUCKET=resumes`, `S3_ENDPOINT_URL=<supabase s3 endpoint>`,
   `S3_REGION=<supabase region>`, `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`,
   `EMAIL_PROVIDER=smtp`, `SMTP_HOST=smtp-relay.brevo.com`, `SMTP_PORT=2525`,
   `SMTP_USERNAME=<brevo login>`, `SMTP_PASSWORD=<brevo smtp key>`,
   `EMAIL_FROM=<verified sender>`, `SANDBOX_MODE=disabled`.
   Note: the backend Dockerfile runs `alembic upgrade head` on start; with the
   pooled string this is normally fine after step 2, but if migration locking
   errors appear, switch start command to uvicorn only and migrate manually.
9. Seed platform admin from your machine against Neon (Render Free has no
   shell): `DATABASE_URL=<direct> SEED_ADMIN_EMAIL=... SEED_ADMIN_PASSWORD=... SEED_ADMIN_NAME=... python -m scripts.seed_admin`.
10. Vercel: import repo, root directory `frontend`, framework Vite,
    `VITE_API_URL=/api/v1`. Deploy; note the `*.vercel.app` URL and update
    Render `CORS_ORIGINS`/`FRONTEND_URL` to match exactly, then redeploy backend.
11. Verify: register (Brevo email arrives), login/refresh/logout, resume
    upload + analysis, skill gap, MCQ assessment, roadmap, interview,
    assistant, analytics export; confirm coding questions show unavailable;
    confirm sleep/wake behaviour and `/ready` honesty.
12. Before any demo: manual `pg_dump` backup; wake the backend by opening the
    site a few minutes early.

## Required code changes before public ₹0 deploy (only these)
1. ~~`SANDBOX_MODE=disabled` gating + tests~~ — done 21 Dec 2026.
2. ~~`frontend/vercel.json` rewrites~~ — done 21 Dec 2026; replace the
   placeholder Render hostname with the real one before deploying.
3. Only if Brevo SMTP 2525 fails live: Brevo HTTPS-API email provider.
Nothing has been deployed yet.
Everything else is configuration. Architecture is preserved; the paid VPS
plan in STAGING_DEPLOYMENT_REQUIREMENTS.md remains the production path.
