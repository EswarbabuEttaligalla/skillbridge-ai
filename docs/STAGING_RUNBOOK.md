# SkillBridge AI — Staging Runbook

Purpose: clear the remaining production blockers with live verification.
Nothing here has been executed against real infrastructure yet.

## 1. Provision
- Docker host (2+ vCPU, 4 GB RAM) **or** managed PostgreSQL 16 + Redis 7.
- Domain with HTTPS (reverse proxy / platform TLS). Set `COOKIE_SECURE=true`,
  `CORS_ORIGINS=https://<frontend-domain>`, `FRONTEND_URL=https://<frontend-domain>`.
- Secrets via host secret manager / `.env` on the host only — never in git:
  `POSTGRES_PASSWORD`, `JWT_SECRET` (32+ random chars), SMTP credentials,
  optional `OPENAI_API_KEY`, S3 credentials (standard AWS env chain).

## 2. Deploy
```bash
export POSTGRES_PASSWORD=... JWT_SECRET=... CORS_ORIGINS=https://...
docker compose up --build -d
docker compose ps            # db/redis/backend healthy, worker/frontend up
curl -s https://<api-domain>/ready
```
Optional antivirus: `docker compose --profile av up -d clamav` and set
`CLAMAV_HOST=clamav`, `CLAMAV_REQUIRED=true` on the backend.

## 3. Verify each integration live (record results in PROGRESS.md)
1. PostgreSQL: migrations applied (`alembic current`), register/login/profile flow.
2. Redis/Celery: upload a resume; confirm worker logs process it and status
   becomes `processed`; confirm rate limiting returns 429 under burst.
3. Email: register a real inbox; verification and reset emails arrive and links work.
4. OpenAI (if key set): resume extraction + assistant answer use the provider;
   remove the key and confirm deterministic fallback still works.
5. S3 (if configured): upload/download/delete a resume; object exists in bucket,
   bucket is private (direct URL must 403).
6. ClamAV (if enabled): upload the EICAR test file in a resume wrapper; expect 422.
7. Sandbox: submit coding answers including escape attempts; expect failures
   for escapes and passes for legitimate solutions.
8. Load: `python scripts/load_test.py https://<api-domain> 500 25` plus a
   realistic journey load test before production.
9. Backup/restore drill: `scripts/backup.sh`, restore into a disposable
   database, verify row counts. Never drill against production data.
10. pgvector (optional upgrade): `CREATE EXTENSION IF NOT EXISTS vector;`
    then migrate `knowledge_chunks.embedding` to a `vector` column in a new
    Alembic revision with a Sentence-Transformers embedding provider.

## 4. Promote to production only when
All staging checks pass, backups are automated and restore-tested, monitoring
(`/ready`, logs, optional Sentry DSN) is wired, and an independent security
review has been completed.
