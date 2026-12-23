# SkillBridge AI — Deployment Guide

> Status: an earlier build is live on free tiers — Vercel frontend, Render backend
> (Docker), Neon PostgreSQL, Supabase private resume bucket, Upstash Redis, Brevo SMTP.
> Fix Phase 1–2 changes (incl. migrations `f1a2b001`–`f1a2b003`) are committed locally
> and NOT yet deployed; deploying them needs the owner's approval (migrations first,
> then backend, then frontend). See `docs/FINAL_FULL_PROJECT_AUDIT.md`.

## Architecture in production
- Frontend: static Vite build (Vercel, or the included nginx Docker image).
- Backend: Dockerised FastAPI (Uvicorn) behind HTTPS.
- Worker: Celery worker (same image) for resume processing; Redis broker. The free-tier
  production deployment runs NO worker — resume processing is synchronous in-request.
- Database: managed PostgreSQL (pgvector image in Compose for future dense embeddings).
- Storage: private volume locally; swap `app/services/storage.py` for S3-compatible
  storage with the same interface for multi-instance deployments.

## Docker Compose (single-host)
```bash
export POSTGRES_PASSWORD='<strong password>'
export JWT_SECRET='<at least 32 random characters>'
export CORS_ORIGINS='https://your-frontend-domain'
docker compose up --build -d
# frontend http://localhost:8080, API http://localhost:8000 (docs disabled in production)
docker compose exec backend python -m scripts.seed_admin   # with SEED_ADMIN_* env set
```
Services: `db` (pgvector PostgreSQL), `redis`, `backend` (runs `alembic upgrade head`
then Uvicorn), `worker` (Celery), `frontend` (nginx serving the SPA and proxying `/api/`).

## Environment variables
Backend: `ENVIRONMENT=production`, `DATABASE_URL=postgresql+psycopg://…`, `JWT_SECRET`,
`CORS_ORIGINS`, `COOKIE_SECURE=true`, `EXPOSE_DEV_TOKENS=false`, `CELERY_ENABLED=true`,
`REDIS_URL`, `STORAGE_DIR`, `EMAIL_PROVIDER`/`EMAIL_FROM` (+ `SMTP_*` when
`EMAIL_PROVIDER=smtp`), `FRONTEND_URL`, `MAX_RESUME_MB`, `SANDBOX_MODE=disabled`.
AI is zero-cost/local only — there is no OpenAI (or any paid AI) configuration.
Production startup fails fast on unsafe defaults (dev secret, SQLite, insecure cookies,
dev-token exposure). Frontend: `VITE_API_URL` (build-time).

## Managed hosting notes
- Vercel: set root directory `frontend`, build `npm run build`, output `dist`,
  `VITE_API_URL=/api/v1` with `frontend/vercel.json` rewriting `/api/*` to the Render
  backend (current production setup; also carries CSP/security headers).
- Backend host (Render/Railway/Fly/VM): run migrations on release, then Uvicorn;
  run the Celery worker as a separate process with the same environment.
- Backups: enable managed PostgreSQL automated backups + PITR; back up resume storage
  separately; test restores quarterly. Retention: delete resumes/accounts on user request
  (implemented); purge audit logs per institutional policy.
- Monitoring: `/health` checks DB connectivity; structured logs carry request IDs;
  wire error tracking (e.g. Sentry) via environment in the host platform.
- Scaling: move rate limiting to Redis, storage to S3, embeddings to pgvector, and the
  code sandbox to an isolated container pool before multi-instance scale-out.
