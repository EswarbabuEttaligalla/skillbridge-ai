# Cross-College Student Ecosystem — Audit & Implementation Plan

Date: 22 Dec 2026. Base commit: ea75d0a. Production: Vercel frontend,
Render backend, Neon PostgreSQL, Upstash Redis, Supabase Storage, Brevo.

## Existing system (verified by inspection)

- Backend FastAPI + SQLAlchemy 2 + Alembic (`backend/app`), routers in
  `api/v1/` (auth, students, institutions, users, resumes, skills,
  learning, assistant, analytics), models in `models/entities.py` +
  `models/platform.py` (29 tables incl. alembic_version).
- Auth: JWT access + rotating httpOnly refresh cookie, Argon2id, CSRF
  Origin+double-submit, Redis/in-memory rate limiting, 4 roles
  (student, placement_officer, college_admin, platform_admin).
- Tenant isolation: `services/core.py` — student records visible only to
  self, platform admin, or staff sharing an institution membership;
  cross-tenant access returns 404. Institution join codes are secret,
  rotatable, manager-only visible.
- Career engine: resume intelligence, skill taxonomy with evidence
  provenance (`SELF_REPORTED`, `RESUME_MENTIONED`, `PROJECT_EVIDENCED`,
  `ASSESSMENT_VERIFIED`, `INTERVIEW_EVIDENCED`), gap =
  max(0, Required − Verified), assessments, roadmaps, interviews,
  project catalogue, RAG assistant, analytics. SANDBOX_MODE=disabled in
  production. None of this is rewritten or weakened.
- Frontend React/TS/Vite/Tailwind, React Router, TanStack Query,
  `api/client.ts` (`VITE_API_URL=/api/v1`, credentials include, CSRF
  header, one refresh retry), lazy routes, shared `components/ui.tsx`.
- Deployment: Render runs `alembic upgrade head` at startup; Vercel
  rewrites `/api/*` to Render (same-origin cookies). Free tier: 512MB,
  sleeps when idle — no websockets/workers; polling + in-app
  notifications are the honest realtime equivalent.

## Gaps vs the ecosystem prompt

No college directory/search (join-code only), no public student
profiles/discovery, no connections/follows/blocks/reports, no
collaboration marketplace (existing Projects = solo catalogue), no
communities/discussions, study groups, events/opportunities, direct
messaging, notifications, or accountability tracking.

## Plan (Eswar's phase order; each phase tested + committed)

1. College discovery: directory fields on institutions, public search/
   autocomplete, select college (affiliation `selected`, never
   auto-verified), request verification (`pending`), staff/platform
   approval or optional join code (`verified`), missing-college
   requests + admin approval, registration + dashboard onboarding
   redesign, Colleges pages.
2. Public student profiles (privacy-controlled) + cross-college
   discovery with filters/recommendations; verified skills shown from
   assessment evidence only; emails/phones/scores never exposed.
3. Connections, follows, blocks, reports (+ notifications hook).
4. Project collaboration marketplace: publish/apply/accept/team/
   tasks/updates; completion records PROJECT_EVIDENCED only.
5. Communities (seeded topic communities, clearly platform-created),
   posts/questions/answers/comments/replies/votes/bookmarks/search/
   tags/trending/report/moderation.
6. Study groups: create/join/invite/goals/weekly targets/progress
   check-ins/resources/sessions (mock interviews, coding practice),
   peer mentorship via partner matching fields.
7. Events & opportunities: user/organiser-submitted only (never
   fabricated), official-vs-community verification label, registration,
   save, deadlines, in-app reminders via notifications.
8. Direct messaging (connection-based, polling) + notifications +
   preferences + spam rate limits.
9. Career accountability: weekly goals, daily activity/streaks, DSA
   tracker entries, accountability partners, dashboard summary
   integrating ecosystem + career progress.
10. Full regression, migration check, security/privacy audit doc,
    production health verification.

## Rules preserved throughout

Additive migrations only; existing data preserved; RBAC + tenant
isolation unchanged (staff analytics remain institution-scoped);
affiliation and skills never auto-verified; no fake data/opportunities;
₹0 infra; secrets never in code/logs/chat.
