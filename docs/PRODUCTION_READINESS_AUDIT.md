# SkillBridge AI — Production-Readiness Audit (21 Dec 2026)

Independent internal audit. No new features added; confirmed defects fixed and retested.
This is not an independent security certification.

## Verdict: **Staging Ready** (not Production Ready)

The product is functionally complete and tested locally. It is ready to deploy to a
staging environment with real PostgreSQL/Redis for infrastructure verification.
It is **not** production ready until the blockers below are cleared and verified live.

## Feature inventory (verified present)
- Phase 1: auth (Argon2id, rotating refresh, sessions), RBAC (4 roles), tenant
  isolation, profiles, institutions/departments/join codes, export/deletion.
- Phase 2: resume upload/extraction/analysis, JD parsing, resume–JD comparison.
- Phase 3: 48-skill taxonomy, 11 careers, evidence model, adaptive assessments
  (MCQ/coding/SQL/concept/scenario), deterministic skill-gap engine + charts.
- Phase 4: gap-driven roadmaps with progress tracking.
- Phase 5: 13-category interview simulator with rubrics + sandbox coding.
- Phase 6: project recommendations with save/start/complete evidence.
- Phase 7: owner-scoped RAG assistant with citations and conversations.
- Phase 8: tenant-scoped analytics, CSV/PDF exports, platform-admin console.
- Phase 9: Docker Compose (frontend/backend/worker/Redis/PostgreSQL), deployment,
  security and testing documentation.
- API: 66 paths. Frontend: 21 routes, all nav targets resolve; no placeholder
  screens, dead buttons, or mock data presented as real (grep-verified).

## Test results (exact commands, actually executed)
```bash
cd backend && .venv/bin/ruff check app tests scripts migrations/env.py
# All checks passed!
.venv/bin/ruff format --check app tests scripts
# 46 files already formatted
.venv/bin/python -m pytest tests -q
# 30 passed, 1 warning in 145.07s   (22 Phase 1 + 3 platform + 5 sandbox security)
cd ../frontend && npm test
# Test Files 3 passed (3); Tests 5 passed (5)
npm run typecheck   # clean
npm run build       # ✓ built; route-split chunks, charts lazy-loaded
# Migration cycle (fresh DB): upgrade head -> downgrade -1 -> upgrade head: OK
# Live smoke: /health ok, register ok, 11 careers, student->/admin/users = 403
```

## Security findings and fixes
1. **CRITICAL (fixed): sandbox escape.** Student code ran with full builtins;
   `import os` and filesystem reads were possible (proven: listed `/home`).
   Fixed with defence in depth, all verified by new tests:
   - user+net+mount namespace isolation via `unshare` when available (probed;
     tmpfs over `/home` and `/root`, no network, system Python only);
   - audit hook blocking file writes/reads outside `/tmp`+system paths, sockets,
     subprocesses, `os.system`/exec/fork/spawn, ctypes — including
     `__subclasses__` escapes (proven blocked);
   - restricted builtins (no `open`/`eval`/`exec`) and import allow-list;
   - CPU/memory/file-size/open-file/stack rlimits, wall-clock timeout,
     student stdout discarded, output size capped.
   Residual risk: hosts forbidding user namespaces fall back to in-process
   controls only. Production must run the sandbox in a dedicated
   container/VM pool — see blockers.
2. **Upload memory DoS (fixed):** resume upload read the whole body before the
   size check. Now streamed with a hard cap.
3. **DOCX zip bomb / PDF page flood (fixed):** uncompressed-size and entry-count
   caps for DOCX; 30-page cap for PDF.
4. **SQL sandbox (hardened):** single-SELECT enforcement plus SQLite authorizer
   denying ATTACH/DETACH/PRAGMA/`load_extension`; row cap.
5. **API validation (fixed):** admin `role` filter validated (invalid enum could
   500 on PostgreSQL); `limit`/`offset`/`days` clamped.
6. Reviewed with no change needed: Argon2id + timing-equalised login, refresh
   rotation/reuse detection, RBAC + tenant scoping (404 on cross-tenant access),
   magic-byte upload validation, private storage + traversal guard, ORM-only
   queries (no string-built SQL), React escaping (no `dangerouslySetInnerHTML`),
   secrets absent from repo, production config fail-fast, security headers.

## Performance findings and fixes
- Frontend bundle: route-level lazy loading + vendor/charts/forms chunks.
  Initial JS ≈ index 75 kB + vendor 208 kB + forms 91 kB; Recharts (520 kB)
  now loads only on chart pages. Warning resolved by splitting, not hiding.
- Analytics: per-student evidence queries replaced with one bulk query.
- RAG: knowledge refresh cached per user (60 s TTL) instead of rewriting on
  every chat message.
- Remaining: analytics still computes a gap report per student (CPU-bound,
  fine at college scale; snapshot/cache for very large institutions);
  resume processing is synchronous without Celery enabled.

## Database review
3 migrations, 57 indexed columns, 30 unique/check constraints, FK cascades for
account deletion, tenant columns indexed. Migration cycle verified on SQLite.
PostgreSQL-specific behaviour (enum handling, pgvector) is **not** verified.

## Documentation accuracy
Docs distinguish tested vs not-live-tested consistently (README, PROGRESS,
SECURITY, DEPLOYMENT, TESTING). No deployment/certification claims found.
Stale phase copy in staff UI fixed during this audit.

## Remaining production blockers
1. No live verification: PostgreSQL, Redis/Celery, Docker Compose runtime.
2. Email provider not connected — verification/reset delivery unproven.
3. OpenAI integration not live-tested (no key); local engines are the tested path.
4. Sandbox must move to a dedicated container/VM pool; namespace fallback is
   weaker where user namespaces are forbidden.
5. Rate limiting in-memory; resume storage local filesystem; no upload AV scan;
   no CSRF token (SameSite=Lax only); TF-IDF embeddings (pgvector upgrade path).
6. No load testing, backup/restore drill, or independent security assessment.

## Infrastructure requirements for staging
Managed PostgreSQL 16+, Redis 7+, Docker host (or Vercel + container host),
HTTPS domain, email provider credentials, optional OpenAI API key,
S3-compatible private storage for multi-instance scale.

## Run locally (exact)
```bash
# Backend
cd skillbridge-ai/backend
python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
DATABASE_URL=sqlite:///./dev.db ENVIRONMENT=development EXPOSE_DEV_TOKENS=true \
  .venv/bin/alembic upgrade head
DATABASE_URL=sqlite:///./dev.db ENVIRONMENT=development EXPOSE_DEV_TOKENS=true \
  .venv/bin/uvicorn app.main:app --reload --port 8000
# Frontend (new terminal)
cd skillbridge-ai/frontend
npm install && npm run dev    # http://localhost:5173
# Optional platform admin seed (backend terminal, env vars set)
SEED_ADMIN_EMAIL=admin@example.com SEED_ADMIN_PASSWORD='<strong password>' \
SEED_ADMIN_NAME='Platform Admin' DATABASE_URL=sqlite:///./dev.db \
  .venv/bin/python -m scripts.seed_admin
# Or full stack with Docker (unverified in this environment)
POSTGRES_PASSWORD=... JWT_SECRET=... docker compose up --build
```
