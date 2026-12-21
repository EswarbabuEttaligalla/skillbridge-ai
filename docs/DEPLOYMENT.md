# SkillBridge AI — Deployment Guide

> Status: deployment configuration is prepared and migration/build verified locally.
> No production deployment has been performed or verified from this environment
> (no Docker/PostgreSQL/Redis available here). Do not claim otherwise.

## Architecture in production
- Frontend: static Vite build (Vercel, or the included nginx Docker image).
- Backend: Dockerised FastAPI (Uvicorn) behind HTTPS.
- Worker: Celery worker (same image) for resume processing; Redis broker.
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
`REDIS_URL`, `STORAGE_DIR`, optional `OPENAI_API_KEY`/`OPENAI_MODEL`,
`EMAIL_PROVIDER`/`EMAIL_FROM`, `FRONTEND_URL`, `MAX_RESUME_MB`.
Production startup fails fast on unsafe defaults (dev secret, SQLite, insecure cookies,
dev-token exposure). Frontend: `VITE_API_URL` (build-time).

## Managed hosting notes
- Vercel: set root directory `frontend`, build `npm run build`, output `dist`,
  `VITE_API_URL=https://api.your-domain/api/v1`; add SPA rewrite to `index.html`.
- Backend host (Render/Railway/Fly/VM): run migrations on release, then Uvicorn;
  run the Celery worker as a separate process with the same environment.
- Backups: enable managed PostgreSQL automated backups + PITR; back up resume storage
  separately; test restores quarterly. Retention: delete resumes/accounts on user request
  (implemented); purge audit logs per institutional policy.
- Monitoring: `/health` checks DB connectivity; structured logs carry request IDs;
  wire error tracking (e.g. Sentry) via environment in the host platform.
- Scaling: move rate limiting to Redis, storage to S3, embeddings to pgvector, and the
  code sandbox to an isolated container pool before multi-instance scale-out.
