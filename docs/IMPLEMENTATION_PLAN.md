# SkillBridge AI — Implementation Plan & Phase Checklist

Rule: one phase at a time, tests green, report delivered, approval received before the next phase.

## Phase 0 — Research & architecture ✅ (this delivery)
- [x] Inspect repository (empty workspace confirmed)
- [x] Architecture, MVP definition, DB schema, API contracts, risks (`ARCHITECTURE.md`, `API.md`)
- [x] Acceptance criteria per phase (below)

## Phase 1 — Foundation ✅ (this delivery, awaiting approval)
- [x] Monorepo: FastAPI backend + React/TypeScript/Vite/Tailwind frontend
- [x] PostgreSQL-ready config (SQLite only for local dev/tests), Alembic migration
- [x] Auth: register (student), login, refresh rotation, logout, email verification, forgot/reset password
- [x] RBAC: student / placement officer / college admin / platform admin
- [x] Institution + department + membership model with tenant isolation
- [x] Student profile create/read/update; staff-scoped student listing
- [x] Account data export + password-confirmed deletion
- [x] Role-aware app layout, auth screens, profile screen, honest empty states for later modules
- [x] Backend tests (auth, RBAC, isolation, profile) + frontend typecheck/build
Acceptance: a student can register, log in, complete a profile; staff see only their institution's students; no user can read another student's profile without authorisation.

## Phase 2 — Resume intelligence
Upload (PDF/DOCX, validated, object storage), PyMuPDF/python-docx extraction, structured parsing, evidence-labelled skill extraction, resume analysis, job-description comparison. Acceptance: parsed fields traceable to source text; nothing fabricated; malicious-file tests pass.

## Phase 3 — Career & skill intelligence
Skill taxonomy, 11 career roles with editable requirements, assessment engine (MCQ/SQL/concept/scenario first; sandboxed coding runner), adaptive selection, explainable skill-gap engine + charts. Acceptance: every proficiency value shows its evidence and confidence.

## Phase 4 — Personalised roadmaps
Gap-prioritised weekly/daily plan bounded by declared study hours, resources with verified links, task tracking, recalculation on new evidence.

## Phase 5 — AI interview simulator
Role/difficulty sessions, rubric-based evaluation, code judged by test cases, history and trend feedback.

## Phase 6 — Project recommendations
Catalogue mapped to gaps/roles, milestones, student project tracking.

## Phase 7 — AI career assistant (RAG)
Embeddings + pgvector, grounded answers with citations, conversation persistence, retrieval evaluation, private-data filtering.

## Phase 8 — College analytics
Institution onboarding flows, aggregated dashboards, department analytics, CSV/PDF exports, consent-aware student-level access.

## Phase 9 — Production hardening
Security review, Redis rate limiting, email provider, performance, accessibility, Docker/deploy, monitoring, full docs.

## Phase 1 refinement ✅ (21 Dec 2026, awaiting approval for Phase 2)
- [x] Full audit (`docs/PHASE1_AUDIT.md`) with prioritised fixes
- [x] Auth hardening: password policy, timing-safe login, email service interface,
      resend verification, session management, reset/verify frontend pages
- [x] Expanded validated student profile + migration `42838e7d042a`
- [x] Institution join codes (rotatable), join-after-registration, staff list/removal,
      institution/department editing, department-name uniqueness
- [x] Paginated student listing, security headers, request IDs, error handling, health check
- [x] Frontend: mobile navigation, header/profile menu, staff workflows, accessible dialogs
- [x] 22 backend tests, 5 frontend tests, Ruff lint/format, migration cycle, smoke tests

Phase 2 prerequisites now in place: verified accounts, tenant isolation, evidence-ready
profile fields, email abstraction, and a tested foundation. Phase 2 must not begin
without explicit approval.

## Phases 2-9 ✅ implemented 21 Dec 2026 (see PROGRESS.md for verification)
- [x] Phase 2 resume intelligence + JD comparison
- [x] Phase 3 taxonomy, careers, adaptive assessments, gap engine
- [x] Phase 4 personalised roadmaps
- [x] Phase 5 interview simulator
- [x] Phase 6 project recommendations
- [x] Phase 7 RAG career assistant
- [x] Phase 8 college analytics + CSV/PDF reports
- [x] Phase 9 hardening, Docker/worker/frontend config, deployment/security/testing docs
- [ ] Live OpenAI/email/PostgreSQL/Redis verification (needs credentials/infrastructure)
- [ ] Production deployment (not performed)
