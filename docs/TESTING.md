# SkillBridge AI — Testing Guide

## Backend (167 tests at Fix Phase 2; see docs/FINAL_FULL_PROJECT_AUDIT.md for run history)
```bash
cd backend
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m pytest tests -q
.venv/bin/ruff check app tests scripts migrations/env.py
.venv/bin/ruff format --check app tests scripts
```
Coverage areas: auth flows, RBAC/tenant isolation, profile validation, resume
upload/analysis/JD comparison (real generated PDF + DOCX), adaptive assessment with
sandboxed coding/SQL evaluation, skill-gap formula, roadmap generation/progress,
interview rubric scoring, project recommendations/evidence, RAG assistant citations,
college analytics CSV/PDF with tenant isolation, platform admin, ecosystem
(colleges/affiliations/communities/study groups/blocks/announcements), zero-cost AI
engines with adversarial scoring/privacy cases, and Fix Phase 1–2 regression suites
(`test_fixphase1_*.py`, `test_fixphase2_*.py`).

## Frontend
```bash
cd frontend
npm test            # Vitest + Testing Library
npm run typecheck   # TypeScript strict
npm run build       # production build
```

## Migrations
```bash
cd backend
DATABASE_URL=sqlite:///./mig.db .venv/bin/alembic upgrade head
DATABASE_URL=sqlite:///./mig.db .venv/bin/alembic downgrade -1
DATABASE_URL=sqlite:///./mig.db .venv/bin/alembic upgrade head
```
Production uses the same migrations against PostgreSQL via `DATABASE_URL`.

## AI testing policy
Automated tests use the deterministic local engines (extraction, rubric, TF-IDF
retrieval) — no network, no keys, reproducible. There is no external AI integration:
all AI features run on `local-deterministic-nlp` / `local-semantic-tfidf` engines, so
nothing needs live provider verification. Production-only behaviours (SMTP delivery,
cold starts, responsive layout, browser console) are NOT covered by these suites —
see the NOT TESTED rows in `docs/FINAL_FULL_PROJECT_AUDIT.md`.
