# SkillBridge AI — Testing Guide

## Backend (22 Phase 1 + 3 platform journey tests at last full run; see PROGRESS.md)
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
college analytics CSV/PDF with tenant isolation, platform admin.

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
retrieval) — no network, no keys, reproducible. Live OpenAI integration is exercised
only when `OPENAI_API_KEY` is configured; it has not been live-tested in this
environment and must be verified with real credentials before relying on it.
