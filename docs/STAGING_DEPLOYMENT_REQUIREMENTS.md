# SkillBridge AI — Final Staging Deployment Requirements

Prepared 21 Dec 2026 from the actual repository configuration. No application
code was modified for this document. **No infrastructure integration has been
live-tested yet** — SMTP, S3, ClamAV, Redis rate limiting and CSRF are
unit-tested with fakes; PostgreSQL/Redis/Docker runtime are unverified.

Current stack (from `docker-compose.yml`): `db` (pgvector/pgvector:pg16),
`redis` (redis:7-alpine, AOF persistence), `backend` (FastAPI, runs
`alembic upgrade head` on start), `worker` (Celery), `frontend` (nginx serving
the SPA and proxying `/api/` to backend:8000), optional `clamav` profile.
Volumes: `pgdata`, `redisdata`, `resume_storage`.

## 1. Minimum recommended staging-host specifications
- **2 vCPU, 4 GB RAM, 40 GB NVMe SSD, 1 TB+ transfer** — minimum viable.
  Rough memory budget: PostgreSQL ~512 MB, backend ~512 MB, Celery worker
  ~512 MB, Redis ~128 MB, frontend nginx ~64 MB, OS + Docker ~512 MB,
  sandbox child processes up to 256 MB each (rlimit-capped).
- **Recommended: 2–4 vCPU, 8 GB RAM, 80 GB NVMe** if ClamAV is enabled
  (clamd alone needs ~1.5–2 GB RAM with signatures loaded) or if several
  students will test concurrently.
- Ubuntu 24.04 LTS (or Debian 12), Docker Engine + Compose v2, SSH key access,
  host firewall allowing only 22/80/443. The sandbox uses Linux user/net/mount
  namespaces, so a real Linux VM is required — not a restricted PaaS container.
- Region: Singapore (closest low-latency region for India on budget VPS
  providers) or Mumbai if the provider offers it.

## 2. Cheapest sensible hosting architecture
Single VPS running the existing Docker Compose stack, fronted by a host-level
Caddy reverse proxy for automatic HTTPS (Caddy is deployment tooling, not an
app-code change; Compose currently publishes frontend on 8080 and backend on
8000, which the firewall should keep private behind Caddy on 443).
Plus: Cloudflare free DNS, Resend free-tier SMTP, local `resume_storage`
volume, nightly `scripts/backup.sh` output copied off-host (e.g. Cloudflare R2
free tier). One bill, one machine to patch, data stays in one place.

## 3. Docker hosting vs managed PostgreSQL + Redis
**Docker all-in-one is more suitable for staging.** Reasons specific to this
repo: the Celery worker polls Redis constantly, which is free on a local Redis
but billed per command on serverless Redis; the sandbox needs host namespace
control that only a VM gives; pgvector is already in the Compose image; and a
single host is the cheapest option that exercises the exact production-shaped
stack. Managed PostgreSQL (e.g. Neon) + managed Redis (e.g. Upstash) becomes
attractive at production time for automated backups/HA, and the app already
supports it via `DATABASE_URL`/`REDIS_URL` — but you would still need a VM for
backend + worker + sandbox, so it adds cost and latency now without removing
the host. Revisit managed data services when promoting beyond staging.

## 4. Exact environment variables, grouped by service
### Host / Compose interpolation (set in host `.env`, never committed)
`POSTGRES_PASSWORD` (required), `JWT_SECRET` (required, 32+ random chars),
`CORS_ORIGINS`, `FRONTEND_URL`, `EMAIL_PROVIDER`, `EMAIL_FROM`, `SMTP_HOST`,
`SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `OPENAI_API_KEY`, `CLAMAV_HOST`.
### db service
`POSTGRES_DB=skillbridge`, `POSTGRES_USER=skillbridge`, `POSTGRES_PASSWORD`.
### backend + worker (set by Compose; verify values)
`ENVIRONMENT=production`, `DATABASE_URL=postgresql+psycopg://skillbridge:<pw>@db:5432/skillbridge`,
`JWT_SECRET`, `CORS_ORIGINS`, `COOKIE_SECURE=true`, `EXPOSE_DEV_TOKENS=false`,
`CELERY_ENABLED=true`, `RATE_LIMIT_BACKEND=redis` (backend),
`REDIS_URL=redis://redis:6379/0`, `STORAGE_DIR=/app/private_storage`,
`EMAIL_PROVIDER`, `EMAIL_FROM`, `FRONTEND_URL`, `SMTP_HOST`, `SMTP_PORT`,
`SMTP_USERNAME`, `SMTP_PASSWORD`, `OPENAI_API_KEY`, `CLAMAV_HOST`.
### Optional app settings (supported in config; note Compose does not pass
these through yet — supply via a `docker-compose.override.yml` at deploy time)
`OPENAI_MODEL`, `MAX_RESUME_MB`, `STORAGE_BACKEND` + `S3_BUCKET` +
`S3_ENDPOINT_URL` + `S3_REGION` (+ AWS credential chain env vars),
`CLAMAV_PORT`, `CLAMAV_REQUIRED`, `SANDBOX_MODE`, `SENTRY_DSN`,
`ACCESS_TOKEN_MINUTES`, `REFRESH_TOKEN_DAYS`, `AUTH_RATE_LIMIT_PER_MINUTE`,
`CELERY_BROKER_URL`, `EMBEDDING_PROVIDER`, `SMTP_USE_TLS`.
### frontend build-time
`VITE_API_URL=/api/v1` (already the Dockerfile default; same-origin via nginx
proxy, so no CORS preflight in the deployed topology).

## 5. Mandatory vs optional services
Mandatory: frontend, backend, worker, PostgreSQL, Redis, HTTPS reverse proxy,
domain + DNS, SMTP email provider (verification/reset are unusable without
it), off-host backups.
Optional: ClamAV profile, OpenAI API key (deterministic local engines are the
tested default), S3/R2 object storage (local volume is fine single-host),
Sentry, pgvector dense embeddings (TF-IDF is current), managed DB/Redis.

## 6. Estimated monthly costs (INR)
Assumptions: ₹88 = US$1, ₹95 = €1, staging traffic (tens of testers, <3,000
emails/month, <10 GB stored files), prices checked Dec 2026 and subject to
change; GST/VAT and card forex fees excluded.
| Item | Estimate |
|---|---|
| VPS 2 vCPU / 4 GB / 40 GB (e.g. Hetzner CX22-class, ~€3.79–5.99 + IPv4) | ₹450–650 |
| VPS upgrade to 8 GB (if ClamAV/concurrent testers) | ₹900–1,300 |
| Domain (.in/.com, amortised) | ₹60–100 |
| DNS + HTTPS (Cloudflare free + Let's Encrypt via Caddy) | ₹0 |
| Email (Resend free: 3,000/mo, 100/day; or SES ~$0.10–0.16/1,000) | ₹0–15 |
| Backup storage (R2 free tier 10 GB; then ~$0.015/GB-mo) | ₹0–50 |
| OpenAI (optional; staging usage with gpt-4o-mini) | ₹0–450 |
| **Total, minimum sensible staging** | **≈ ₹550–800/month** |
| **Total, comfortable (8 GB + OpenAI)** | **≈ ₹1,100–1,900/month** |
Managed alternative for comparison: Neon free tier (100 CU-hours, 1 GB) and
Upstash free tier (500K commands) can be ₹0 at staging scale, but a VM is
still required for backend/worker/sandbox, so total cost is not lower.

## 7. Domain, HTTPS and email requirements
- One domain; subdomains: `staging.<domain>` (app + API same origin via nginx
  proxy — simplest, avoids CORS/cookie cross-site issues). Optional
  `api.<domain>` only if splitting later; then set `CORS_ORIGINS` and cookie
  settings accordingly.
- HTTPS mandatory: `COOKIE_SECURE=true` is already set in Compose; refresh
  cookies will not work over plain HTTP in production mode. Caddy +
  Let's Encrypt or Cloudflare proxy both satisfy this.
- Email: a provider with SMTP + STARTTLS on port 587 (Resend
  `smtp.resend.com`, username `resend`, API key as password; or SES SMTP).
  Verify the sending domain with SPF, DKIM and DMARC DNS records before
  testing; use a real `EMAIL_FROM` on that domain. Note Resend free tier caps
  at 100 emails/day; SES new accounts start sandboxed (verified recipients
  only) until production access is granted.

## 8. Step-by-step deployment
1. Provision the VPS (Ubuntu 24.04, Singapore/Mumbai), add SSH key, disable
   password SSH, enable firewall (22/80/443 only).
2. Install Docker Engine + Compose v2 and Caddy.
3. Clone the repository to the host; create host `.env` (chmod 600) with the
   variables in section 4. Generate secrets on the host
   (`openssl rand -hex 32` for `JWT_SECRET` and the DB password).
4. Point DNS A record `staging.<domain>` at the VPS; configure Caddy to
   reverse-proxy `staging.<domain>` → `localhost:8080` (automatic HTTPS).
5. Verify the email domain (SPF/DKIM/DMARC) with the provider.
6. `docker compose up --build -d` (add `--profile av` and `CLAMAV_HOST=clamav`
   if using antivirus). Backend runs migrations on start.
7. `docker compose ps` — db/redis/backend healthy; check worker logs.
8. `curl https://staging.<domain>/api/v1/../ready` equivalent: check `/ready`
   via the proxy path and confirm checks report honestly.
9. Seed the platform admin with `scripts.seed_admin` using env-provided
   credentials; immediately store them in a password manager.
10. Schedule nightly backups (`scripts/backup.sh` + off-host copy) and test a
    restore into a disposable database before inviting testers.
11. Run the verification checklist (section 10); record results in PROGRESS.md.

## 9. Secure method for providing credentials
- Never paste secrets into chat, git, or documents. Generate host secrets on
  the host itself where possible (DB password, JWT secret).
- For provider credentials (SMTP, OpenAI, S3): enter them through Muse's
  secure credential entry when asked, or place them directly into the host
  `.env` over SSH (chmod 600, owned by the deploy user). Share only the
  non-secret identifiers (host IP, domain, provider names) in chat.
- Use least-privilege keys (S3 bucket-scoped, email send-only), separate
  staging credentials from production, and rotate anything ever shared.

## 10. Staging verification checklist (all nine phases)
- Phase 1: register → verification email arrives → verify → login → refresh
  rotation + CSRF header enforced → logout; forgot/reset email works;
  role boundaries (student gets 403 on admin), tenant isolation between two
  institutions, session revoke, account export/deletion.
- Phase 2: upload real PDF + DOCX resumes (worker processes asynchronously;
  check worker logs), scanned PDF flagged needs-OCR, quality report sane,
  JD create + comparison, download/delete ownership checks, EICAR file
  rejected if ClamAV enabled.
- Phase 3: skill-gap report for a target role, self-report vs verified
  evidence labels, adaptive assessment (MCQ + coding + SQL), sandbox escape
  attempts fail, verified proficiency updates after assessment.
- Phase 4: roadmap generated from gaps, task completion updates progress,
  regeneration supersedes previous roadmap.
- Phase 5: interview in two categories incl. coding question, rubric feedback,
  history/trend and weak-topic revision appear.
- Phase 6: project recommendations reflect gaps, save/start/complete records
  project evidence (not verified proficiency).
- Phase 7: assistant answers grounded in the student's own data with
  citations; a second student's data never appears; conversation persistence.
- Phase 8: placement-officer analytics scoped to own institution, department
  filter, CSV + PDF export download; platform-admin overview/users/audit.
- Phase 9: `/health` and `/ready` green, HTTPS + secure cookies, rate limit
  429 under burst, backup taken and restore drilled, load check
  (`scripts/load_test.py`) recorded, logs free of secrets.
Record pass/fail per item in PROGRESS.md; staging is verified only when every
mandatory item passes against the live stack.
