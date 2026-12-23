# SkillBridge AI

**Your skills today. Your career tomorrow.**

AI-powered student skill-gap analysis and career-readiness platform. Built phase by phase;
see `docs/IMPLEMENTATION_PLAN.md` for the roadmap and `docs/PROGRESS.md` for current status.

**Current state (v0.9.0): core platform, cross-college ecosystem, zero-cost local AI,
platform administration and Fix Phases 1–2 are implemented and tested locally; an earlier
build is live on free tiers (Vercel + Render + Neon). See `docs/FINAL_FULL_PROJECT_AUDIT.md`
for the evidence-labelled verdict — READY WITH LIMITATIONS, not production-ready — and
`docs/PROGRESS.md` for history. AI is strictly zero-cost: local deterministic engines only,
no paid APIs or model keys anywhere.**
Working today: accounts/RBAC/tenant isolation, college directory with affiliation
verification, resume intelligence with JD comparison, evidence-based skill profiles,
adaptive assessments, explainable skill-gap analysis with charts, personalised roadmaps,
rubric-scored mock interviews, project recommendations, a local career assistant,
discovery/connections/communities/study groups/events/messaging, college analytics with
CSV/PDF exports, and a platform-admin console. The cycle is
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
- Email delivery (verification/reset/college decisions) runs in the background via the
  configured SMTP provider and is delivery-logged; dev tokens are surfaced only in
  development with `EXPOSE_DEV_TOKENS=true`. Email verification is not yet enforced as a
  login/feature gate.
- Free-tier production has no Celery worker/ClamAV and the code sandbox stays disabled
  (`SANDBOX_MODE=disabled`) until secure container isolation exists; expect cold starts.

## Docs
- `docs/ARCHITECTURE.md` — system design, data model, security, risks
- `docs/IMPLEMENTATION_PLAN.md` — phase checklist and acceptance criteria
- `docs/API.md` — API contract
- `docs/FINAL_FULL_PROJECT_AUDIT.md` — final audit, completion %, limitations, verdict
- `docs/PROGRESS.md` — what is done, test results, known issues
- `docs/DEMO_GUIDE.md` — live demonstration script
- `docs/HANDOVER.md` — closure status, limitations, pilot next action
