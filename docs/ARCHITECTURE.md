# SkillBridge AI — Architecture (Phase 0)

Tagline: “Your skills today. Your career tomorrow.”

## Repository inspection (21 Dec 2026)
The workspace was empty: no existing frontend, backend, database, or Git repository to preserve. Phase 1 therefore creates a new monorepo at `skillbridge-ai/` without overwriting any working feature.

## Product boundary and MVP
The full product is 12 modules across 9 phases (see `IMPLEMENTATION_PLAN.md`). The minimum viable product that is genuinely useful — not a demo shell — is Phases 1–4:

1. Accounts, roles, institution isolation, student profile (Phase 1, this delivery).
2. Resume upload/parsing/analysis with evidence-labelled skills (Phase 2).
3. Career-role requirements, assessments, explainable skill-gap engine (Phase 3).
4. Personalised roadmap generated from measured gaps, with task tracking (Phase 4).

Interview simulation, project recommendations, RAG assistant and college analytics build on that evidence base. Building them before the evidence model exists would produce exactly the fake-AI product the brief forbids.

## System shape
```
React + TypeScript (Vite, Tailwind, Router, TanStack Query, RHF + Zod)
        │  HTTPS, Bearer access JWT (15 min), httpOnly refresh cookie (rotating, hashed at rest)
FastAPI (modular routers → services → SQLAlchemy repositories/models)
        │
PostgreSQL (+ pgvector from Phase 7)   Redis (rate limits/cache; Celery broker from Phase 2)
Object storage for resumes (Phase 2; signed, access-checked downloads only)
AI providers behind service interfaces (Phase 2+; mocked in tests, never in production paths)
```

## Key design decisions
- **Evidence before scores.** A skill has provenance: self-reported, resume-mentioned, project-evidenced, or assessment-verified, each with a confidence weight. Only verified proficiency feeds `Gap = max(0, Required − Verified)`. LLM output never sets a score by itself.
- **Tenant isolation in the service layer**, not just the UI: every student-record access checks role *and* shared institution membership. Platform admin is the only cross-tenant role.
- **Public registration creates students only.** Staff/admin accounts are created by an authorised admin, preventing privilege escalation by self-registration.
- **Refresh tokens are opaque, hashed (SHA-256) at rest, rotated on every use, and revoked on logout/password reset.** Reuse of a revoked token revokes the user's whole token family.
- **Passwords hashed with Argon2id.** Verification/reset tokens are single-use, expiring, and stored hashed. Email delivery is an interface; Phase 1 logs the event and only exposes the raw token when `EXPOSE_DEV_TOKENS=true` in development.
- **No fake data.** Dashboards show only values computed from the user's real records; future modules are labelled with their phase instead of showing invented statistics.

## Phase 1 data model (implemented)
| Table | Purpose |
|---|---|
| `users` | UUID PK, unique email, Argon2 hash, role enum, active/verified flags, timestamps |
| `institutions` | Tenant root: name, unique code, city/state, active flag |
| `departments` | Belongs to institution; unique `(institution_id, code)` |
| `institution_memberships` | User ↔ institution (+ optional department), role-in-institution, unique `(user_id, institution_id)` |
| `student_profiles` | 1:1 with student user: education, graduation year, target roles (JSON), weekly study hours, links |
| `refresh_tokens` | Hashed token, expiry, revocation, replaced-by chain |
| `auth_tokens` | Hashed single-use email-verification / password-reset tokens with expiry |
| `audit_logs` | Actor, action, target, metadata JSON, timestamp |

Later phases add (per brief): skills/skill_categories/student_skills, career_roles/role_skill_requirements, resumes/resume_analysis, assessments/questions/attempts/answers/evidence, roadmaps/tasks/resources, interviews/questions/feedback, projects/student_projects, conversations/messages, notifications. All UUID PKs, FKs, unique constraints, indexes on tenant/lookup columns, `created_at`/`updated_at`.

## Security posture (Phase 1)
Argon2id hashing; short-lived JWTs; rotating hashed refresh tokens in httpOnly cookies; RBAC + tenant checks on every protected route; Pydantic validation on all inputs; CORS allow-list from env; auth rate limiting (in-memory in Phase 1 — move to Redis before multi-instance deployment); generic forgot-password responses (no account enumeration); audit logging for auth/profile/admin actions; secrets only via environment; account export and password-confirmed deletion.

Known Phase 1 limits, tracked for Phase 9: no email provider wired yet, in-memory rate limiter, no CSRF token (refresh cookie is `SameSite=Lax`; add CSRF defence when cookie-authenticated mutations expand), SQLite allowed only for local dev/tests — production must use PostgreSQL.

## Risks and mitigations
| Risk | Mitigation |
|---|---|
| LLM hallucinating skills/resources/scores | Deterministic scoring engine; LLM only explains; citations required in RAG; mocked AI in tests |
| Resume files carrying malicious content / prompt injection | Type+size validation, sandboxed parsing, treat extracted text as untrusted, never as instructions (Phase 2) |
| Student code execution escaping | Separate sandboxed runner with timeouts/limits; never in API process (Phase 3) |
| Cross-tenant data leak | Service-layer isolation checks + dedicated isolation tests every phase |
| Unrealistic roadmaps | Bounded by student's declared weekly hours; gap-prioritised, recalculated on new evidence (Phase 4) |
| Overclaiming readiness | Readiness is an explainable preparation indicator; no employment guarantees anywhere in copy |

## Phase 1 refinement (21 Dec 2026)
See `PHASE1_AUDIT.md` for the full audit. Key additions:
- **Authentication flow**: register → verification token (single-use, hashed, 48h) via the
  provider-independent `EmailService` (`app/services/email.py`; console provider in dev,
  real provider in Phase 9 — delivery is not claimed until then) → login (timing-equalised
  for unknown emails, Argon2id OWASP parameters with rehash-on-login, password policy:
  10+ chars, letter + number, no common/personal passwords) → 15-min JWT + rotating
  httpOnly refresh cookie → sessions listable/revocable in Settings.
- **Permission model**: public registration = student only; placement officers read their
  institution's students; college admins manage their own institution (departments, staff
  creation/removal, join-code rotation) but cannot remove peer college admins or deactivate
  the institution; platform admins manage institutions and any account. All checks are
  server-side in the service layer.
- **Tenant isolation**: student records resolve through institution memberships; the student
  list constrains its membership join to allowed institutions (no cross-tenant rows, no
  duplicates) and returns pagination metadata. Unauthorised profile lookups return 404.
- **Join codes**: institutions have a public `code` (identifier) and a private, rotatable
  `join_code` (secret students use to link, at registration or later from the dashboard).
  The join code is only returned to institution managers.
- **Profile**: expanded education/career/learning fields with DB check constraints and
  catalogue-validated target roles (primary + secondary, synced to `target_roles`).
  Completeness counts genuinely filled fields; self-reported data is never verified skill.
- **Platform hardening**: production config fails fast on unsafe defaults; security headers,
  request IDs and secret-free structured logging; global error handlers that never leak
  internals; DB-aware `/health`; API docs disabled in production.

## Phases 2-9 (21 Dec 2026)
- **Resume intelligence**: private storage, PyMuPDF/python-docx extraction, section-aware
  deterministic parsing + optional OpenAI structured extraction (validated), alias-aware
  skill detection with evidence snippets, transparent quality checks, JD parsing and
  explainable coverage comparison. Celery worker with synchronous fallback (same function).
- **Skill intelligence**: seeded taxonomy (48 skills), 11 career roles with editable
  weighted requirements, five evidence types with confidence, adaptive assessments
  (MCQ/coding/SQL/concept/scenario) with sandboxed execution, deterministic gap engine.
- **Roadmap**: gap-prioritised weekly plans bounded by declared study hours, official-doc
  resources, task tracking, regeneration on new evidence.
- **Interviews**: 13 categories, explicit concept rubrics, coding judged by sandbox tests,
  history/trends, interview evidence recorded separately from verified proficiency.
- **Projects**: 15-project catalogue ranked by gap overlap + existing evidence; completion
  records project evidence (never verified proficiency).
- **Assistant/RAG**: TF-IDF embeddings over shared catalogue + owner-scoped student records,
  cosine retrieval, grounded answers with citations; OpenAI generation optional and
  context-constrained; pgvector/Sentence-Transformers are drop-in upgrades.
- **Analytics/admin**: tenant-scoped aggregates, department comparison, CSV/PDF exports,
  platform overview/users/audit/configuration.
- **Hardening**: see SECURITY.md and DEPLOYMENT.md. No production deployment performed.
