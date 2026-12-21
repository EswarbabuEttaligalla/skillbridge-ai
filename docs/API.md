# SkillBridge AI — API (Phase 1, refined)

Base: `/api/v1`. Interactive docs at `/docs` in development only (disabled in production).
Auth: `Authorization: Bearer <access JWT>` (15 min); refresh via httpOnly cookie
(or `refresh_token` in body for non-browser clients). Errors: `{detail: string}` with
400/401/403/404/409/422/429; every response carries `X-Request-ID` and security headers.

## Health
- `GET /health` → `{status, service, environment, database}`; 503 if the DB is unreachable.

## Auth
- `POST /auth/register` — public; creates a **student** only. `email, password, full_name`,
  optional `institution_code` (the institution **join code**). Password policy: 10+ chars,
  letter + number, not common, not containing your name/email name. → 201 + tokens.
- `POST /auth/login` — generic 401 for unknown email or wrong password (timing-equalised).
- `POST /auth/refresh` — rotates the refresh token; reuse revokes the whole token family.
- `POST /auth/logout` — revokes the refresh token, clears the cookie. → 204
- `GET /auth/me` — current user.
- `POST /auth/verify-email` — `{token}`, single-use, 48h expiry.
- `POST /auth/resend-verification` — authenticated, rate-limited → 202.
- `POST /auth/forgot-password` — always generic 202 (no account enumeration).
- `POST /auth/reset-password` — `{token, new_password}`, single-use, 2h; revokes all sessions.
- `POST /auth/change-password` — authenticated; new password must differ and meet policy;
  revokes all sessions.
- `GET /auth/sessions` — active sessions (`id, created_at, expires_at, is_current`).
- `DELETE /auth/sessions/{id}` / `DELETE /auth/sessions` — revoke one / all sessions.

Email delivery goes through a provider-independent service; the console provider in
development does not deliver mail. Dev tokens appear in responses only when
`ENVIRONMENT=development` and `EXPOSE_DEV_TOKENS=true`.

## Student profile
- `GET /students/me/profile`, `PUT /students/me/profile` — own profile (students).
  Fields include education (degree, specialisation, academic year/semester, graduation
  year), career preferences (primary/secondary target roles validated against the
  11-role catalogue, preferred domains, interests), learning preferences (weekly hours,
  format, goals, target months), links (http/https only) and department (must belong to
  the student's institution). `profile_completeness` counts genuinely filled fields.
- `GET /students/{user_id}/profile` — self, platform admin, or same-institution staff;
  otherwise 404.
- `GET /students` — staff/platform only, tenant-scoped. Query: `institution_id`
  (platform, or own), `department_id`, `search`, `sort=full_name|graduation_year|created_at`,
  `limit`, `offset` → `{items, total, limit, offset}`.

## Institutions
- `POST /institutions` — platform admin; generates a private student `join_code`.
- `GET /institutions` — platform admin sees all; others see their memberships.
  `join_code` is included only for institution managers.
- `PATCH /institutions/{id}` — platform admin or its college admin (activation: platform only).
- `POST /institutions/{id}/rotate-join-code` — managers; old code stops working immediately.
- `POST /institutions/join` — student links their account with `{join_code}`.
- `POST/GET /institutions/{id}/departments`, `PATCH /institutions/{id}/departments/{dept_id}`
  — department names and codes are unique within an institution.
- `GET/POST /institutions/{id}/staff` — managers list/create placement officers and
  college admins. `DELETE /institutions/{id}/staff/{user_id}` removes access (account
  deactivated only if no other membership; student data untouched; college admins cannot
  remove peer college admins or themselves).
- `POST /admin/users` — platform admin creates any role.

## Account
- `GET /users/me/export` — JSON export of account + profile + memberships.
- `DELETE /users/me` — `{password}` confirmation; cascades profile/memberships/tokens.

## Phase 2 — Resume intelligence (students)
- `POST /resumes` (multipart PDF/DOCX ≤5MB, magic-byte validated) → processed resume
  with extraction + analysis. `GET /resumes`, `GET /resumes/{id}`,
  `GET /resumes/{id}/download` (owner only), `POST /resumes/{id}/activate|reprocess`,
  `DELETE /resumes/{id}`.
- `POST/GET/PUT/DELETE /job-descriptions[/{id}]` — parsed required/preferred skills.
- `POST/GET /resume-comparisons` — explainable coverage report (not a hiring probability).

## Phase 3 — Skills, careers, assessments
- `GET /skills/taxonomy`, `GET /careers`, `PUT /careers/{role}/requirements` (platform admin),
  `GET /careers/compare?roles=A,B` (coverage + transferable skills).
- `GET /students/me/skills`, `POST /students/me/skills/self-reported`,
  `GET /students/me/skill-gap?role=` — deterministic gap report with evidence + explanations.
- `GET /assessments/categories`, `POST /assessments/attempts`,
  `GET /assessments/attempts/{id}/next` (adaptive), `POST .../answers` (sandboxed
  coding/SQL, rubric concept scoring), `POST .../finish`, `GET /assessments/attempts`.

## Phases 4-6 — Roadmap, interviews, projects
- `POST /roadmaps/generate`, `GET /roadmaps/current`, `PATCH /roadmaps/tasks/{id}`.
- `GET /interviews/categories`, `POST /interviews`, `POST /interviews/{id}/answers`,
  `GET /interviews` (history + trend), `GET /interviews/{id}`.
- `GET /projects/recommendations`, `PUT /projects/{id}/mine`, `GET /projects/mine`.

## Phase 7 — AI assistant (RAG)
- `POST/GET /assistant/conversations`, `GET/DELETE /assistant/conversations/{id}`,
  `POST /assistant/conversations/{id}/messages` — grounded answer + citations,
  owner-scoped retrieval only.

## Phase 8 — Analytics & admin (staff / platform admin)
- `GET /analytics/overview?institution_id&department_id&days`,
  `GET /analytics/report.csv`, `GET /analytics/report.pdf` — tenant-scoped.
- `GET /admin/overview`, `GET /admin/users`, `GET /admin/audit-logs`,
  `GET /admin/configuration` (platform admin; no secrets returned).
