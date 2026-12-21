# SkillBridge AI — Infrastructure-Readiness Checklist

Created 21 Dec 2026. Note: the 14 objectives below are reconstructed from the
production-readiness audit blockers and deployment requirements, because the
task message referenced "the 14 objectives" without enumerating them. If a
different list was intended, this mapping should be reconciled against it.

## Environment inspected (21 Dec 2026)
- Tools: docker, podman, psql, postgres, redis-server, redis-cli, celery, nginx
  — **none found** in this environment.
- Relevant env vars present: none (only `AWS_CA_BUNDLE`, a system CA path).
  No credentials are available here, and none are recorded in this repo.
- Compose services defined: `db` (pgvector PostgreSQL), `redis`, `backend`,
  `worker` (Celery), `frontend` (nginx), volumes `pgdata`, `resume_storage`.
- Current test baseline: backend 30 passed, frontend 5 passed (audit run).

## The 14 objectives mapped to implementation
| # | Objective | Existing implementation | Status after this milestone | Blocked on |
|---|---|---|---|---|
| 1 | PostgreSQL live verification | SQLAlchemy + Alembic (3 migrations), pgvector Compose service | Migrations verified on SQLite only | PostgreSQL instance |
| 2 | Redis + Celery live verification | Celery app/task, sync fallback, `CELERY_ENABLED` flag | Code complete, not live-tested | Redis instance |
| 3 | Docker Compose runtime | Compose + 3 Dockerfiles + nginx config | Statically validated, healthchecks added | Docker host |
| 4 | Email delivery | Console provider + auth flows | **SMTP provider implemented + unit-tested** | SMTP credentials + sender domain |
| 5 | OpenAI live integration | Validated structured calls with local fallback | Code complete, not live-tested | OpenAI API key |
| 6 | Sandbox container pool | Namespace isolation + audit hook + allow-list | Sandbox Dockerfile + mode config added | Docker host |
| 7 | Redis-backed rate limiting | In-memory limiter | **Redis limiter with fallback implemented + unit-tested** | Redis for live verification |
| 8 | S3-compatible resume storage | Local private storage, same interface | **S3 backend implemented + unit-tested with fake client** | Bucket + credentials |
| 9 | Upload antivirus scanning | Magic-byte/size/zip-bomb checks | **ClamAV INSTREAM hook implemented + unit-tested** | ClamAV service |
| 10 | CSRF protection | SameSite=Lax refresh cookie | **Origin check + double-submit token implemented + tested** | — (done) |
| 11 | pgvector / dense embeddings | TF-IDF embeddings, JSON vector column | Optional pgvector SQL prepared in docs | PostgreSQL + pgvector |
| 12 | Load testing | None | **Load script added; small local run executed** | Staging environment for realistic load |
| 13 | Backup / restore | Docs only | **Backup/restore scripts added; SQLite drill executed** | PostgreSQL for pg_dump drill |
| 14 | CI + observability + staging runbook | Structured logs, request IDs, /health | **CI workflow, /ready endpoint, optional Sentry, staging runbook added** | Git host CI + Sentry DSN (optional) |

## Credential/access asks (only when genuinely required)
To clear the remaining blockers, provide any of:
1. A staging host with Docker, **or** managed PostgreSQL + Redis connection strings.
2. SMTP credentials (host, port, username, password, verified sender) — via secure entry, never chat files.
3. OpenAI API key (optional; local engines remain the tested default).
4. S3-compatible bucket + access keys (optional; local storage works single-host).
5. A domain + HTTPS termination for staging.

Until then: no integration above is claimed live-verified. Unit tests with
fakes/mocks prove code paths only.
