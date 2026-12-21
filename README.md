# SkillBridge AI

**Your skills today. Your career tomorrow.**

AI-powered student skill-gap analysis and career-readiness platform. Built phase by phase;
see `docs/IMPLEMENTATION_PLAN.md` for the roadmap and `docs/PROGRESS.md` for current status.

**Current state: Phases 1-9 implemented and tested locally (see `docs/PROGRESS.md`). Production deployment and live OpenAI/email verification remain outstanding.**
Working today: accounts/RBAC/tenant isolation, resume intelligence with JD comparison,
evidence-based skill profiles, adaptive assessments with sandboxed coding/SQL evaluation,
explainable skill-gap analysis with charts, personalised roadmaps, rubric-scored mock
interviews, project recommendations, a citation-grounded RAG career assistant, college
analytics with CSV/PDF exports, and a platform-admin console. The cycle is
assess → analyse → identify gaps → recommend → learn → practise → reassess → improve.

## Quick start (local)

Backend (Python 3.12):
```bash
cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
cp .env.example .env            # SQLite by default for zero-setup local dev
.venv/bin/alembic upgrade head
SEED_ADMIN_EMAIL=admin@example.com SEED_ADMIN_PASSWORD='ChooseARealOne123!' \
  .venv/bin/python -m scripts.seed_admin
.venv/bin/uvicorn app.main:app --reload --port 8000   # API docs at /docs
```

Frontend (Node 20+):
```bash
cd frontend
npm install
cp .env.example .env
npm run dev                     # http://localhost:5173
```

Then: sign in as the platform admin → create an institution (note its private student
join code) → students register with that join code, or add it later from their dashboard
→ college/platform admins manage departments and staff in the Institutions screen.

## Tests
```bash
cd backend && .venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m pytest tests -q                   # auth, RBAC, isolation, profile, refinement
.venv/bin/ruff check app tests scripts && .venv/bin/ruff format --check app tests scripts
cd frontend && npm test                               # Vitest component tests
npm run build                                         # typecheck + production build
```

## Production notes
- Set `DATABASE_URL` to PostgreSQL (`postgresql+psycopg://…`); SQLite is dev/test only.
- Set a long random `JWT_SECRET`, `ENVIRONMENT=production`, `COOKIE_SECURE=true`,
  `EXPOSE_DEV_TOKENS=false`, and restrict `CORS_ORIGINS`.
- `docker-compose.yml` runs PostgreSQL, Redis and the backend for a production-like stack.
- Email delivery for verification/reset links is wired in Phase 9; until then those tokens
  are only surfaced in development with `EXPOSE_DEV_TOKENS=true`.

## Docs
- `docs/ARCHITECTURE.md` — system design, data model, security, risks
- `docs/IMPLEMENTATION_PLAN.md` — phase checklist and acceptance criteria
- `docs/API.md` — Phase 1 API contract
- `docs/PROGRESS.md` — what is done, test results, known issues
