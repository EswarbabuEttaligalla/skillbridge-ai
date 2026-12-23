# SkillBridge AI — Handover

**Status: DEVELOPMENT COMPLETE, DEPLOYED AND HANDED OVER FOR REAL-WORLD USE.**
Development is frozen; only genuine defects, security incidents or user-reported
problems should trigger future engineering work.

- Production frontend: https://skillbridge-ai-flax-zeta.vercel.app (Vercel Ready)
- Production backend: https://skillbridge-ai-api-3yam.onrender.com (Render Live; `/health`, `/ready`)
- Repository: https://github.com/EswarbabuEttaligalla/skillbridge-ai (private, `main`)
- Stack: React/TypeScript/Vite + FastAPI/SQLAlchemy/PostgreSQL (Neon), Redis (Upstash),
  Supabase private resume bucket, Brevo SMTP — all free tier, zero-cost deterministic AI.
- Tests at closure: backend 174 passed, frontend 34 passed in CI; student production journey PASS.
- Docs: `README.md`, `docs/ARCHITECTURE.md`, `docs/API.md`, `docs/DEPLOYMENT.md`,
  `docs/SECURITY.md`, `docs/FINAL_LAUNCH.md`, `docs/PILOT_PLAN.md`, `docs/DEMO_GUIDE.md`.

## Run locally
Backend: create venv in `backend/`, `pip install -r requirements.txt`, copy
`.env.example` to `.env` (never commit real secrets), `alembic upgrade head`,
`uvicorn app.main:app --reload`. Frontend: `cd frontend && npm install && npm run dev`.
API docs at backend `/docs` in development.

## Demonstrate
Follow `docs/DEMO_GUIDE.md`; wake Render (`/health`) before demos (cold start).

## Known limitations (operational follow-ups, not development phases)
- Placement Officer, College Admin and Platform Admin **live** verification requires authorised access (locally tested; not claimed live).
- Actual student pilot feedback pending — no pilot has run yet.
- Email inbox delivery and physical-device testing not yet verified (SMTP sending verified).
- Email verification not enforced as a gate; MFA deferred; code sandbox disabled until secure isolation; mentor citations not claim-tied; roadmap completion self-marked; free-tier cold starts/idle pauses.

## Exact next action — student pilot
Fill organiser contact in pilot materials, wake Render and check `/health` + `/ready`,
then invite 10–20 students using `docs/PILOT_PLAN.md` materials; collect feedback
with the questionnaire; fix only genuine blockers.
