# SkillBridge AI — Progress

## 21 Dec 2026 — Phase 0 + Phase 1 delivered, awaiting approval for Phase 2

Repository inspection: workspace was empty; new monorepo created at `skillbridge-ai/`.

### Implemented (Phase 1)

- FastAPI backend: auth (register/login/refresh-rotation/logout, email verification,
  forgot/reset/change password), Argon2id hashing, JWT access tokens, hashed rotating
  refresh tokens in httpOnly cookies, auth rate limiting, audit logging.
- RBAC for student / placement officer / college admin / platform admin; public
  registration creates students only; staff created by authorised admins.
- Institutions, departments, memberships; tenant isolation enforced in the service layer
  (staff see only their institution's students; unauthorised student lookups return 404).
- Student profile (education, graduation year, target roles, study hours, links,
  department) with completeness computed from real fields; staff student listing with search.
- Account data export (JSON) and password-confirmed deletion.
- Alembic initial migration (`ca849506bf22`); PostgreSQL-ready config, SQLite dev/test only;
  Docker Compose with pgvector PostgreSQL + Redis + backend; platform-admin seed script.
- React/TypeScript/Vite/Tailwind frontend: login/register/forgot-password, role-aware
  layout and navigation, student dashboard (real profile data only), profile editor with
  target-role picker, staff students table, institution/department management, settings
  (export/change password/delete), honest phase-labelled empty states for later modules.

### Tests actually executed

- Backend: `pytest tests -q` → **13 passed** (auth flows, verification/reset single-use,
  refresh rotation/logout, RBAC, cross-institution isolation, profile validation,
  export/delete). Two deprecation warnings from Starlette/FastAPI, no failures.
- Frontend: `npm run build` (TypeScript + Vite) → **passed**.
- Live smoke test: migrated a fresh DB, booted Uvicorn, `GET /health` OK, registered a
  student and fetched their profile successfully.

### Known issues / deliberate Phase 1 limits

- No email provider yet: verification/reset tokens are issued and stored hashed, and only
  surfaced in API responses in development with `EXPOSE_DEV_TOKENS=true` (Phase 9 wires email).
- Auth rate limiting is in-memory per process; move to Redis before multi-instance deploy.
- Students cannot link to an institution after registering without a code; institution
  onboarding/invite flow is Phase 8 (admins can already create staff; students join with a code).
- No PostgreSQL/Docker available in the build environment, so the migration was verified
  against SQLite; the same migration targets PostgreSQL via `DATABASE_URL` in production.
- Frontend component tests not yet added; backend API tests + typechecked build cover Phase 1.

### Next step (needs approval)

Phase 2 — Resume intelligence: validated PDF/DOCX upload to object storage, PyMuPDF/docx
extraction, structured parsing, evidence-labelled skills, resume analysis, JD comparison.

## 21 Dec 2026 — Phase 1 refinement & hardening (Phase 2 not started)

Full audit in `docs/PHASE1_AUDIT.md`. Baseline before changes: 13 backend tests,
TypeScript check and production build all passing.

### Fixed / added

- Auth: password policy (length, letter+number, common/personal rejection, confirmation
  in UI), timing-equalised login, Argon2id OWASP parameters + rehash-on-login,
  provider-independent email service (console provider; no delivery claimed),
  resend-verification endpoint, session list/revoke/revoke-all, reset-password and
  verify-email frontend pages, password-visibility controls.
- Security/platform: production config fails fast on unsafe defaults (dev JWT secret,
  SQLite, insecure cookies, dev tokens), security headers, request IDs, secret-free
  structured logging, global error handlers, DB-aware health check, API docs off in prod.
- Profile: specialisation, academic year/semester, primary/secondary target roles
  (catalogue-validated), preferred domains/interests, learning format/goals/duration,
  photo URL; URL/phone validation; DB check constraints; unsaved-changes handling.
- Institutions: private rotatable join codes (hidden from non-managers), students can
  join after registration, institution/department editing, department-name uniqueness,
  staff list/create/remove with deactivation rules and audit entries.
- API: paginated student listing with total/sort/department filter; duplicate-row fix.
- Frontend: mobile drawer navigation, header + profile menu, verification banner,
  student detail page for staff, pagination + department filter, staff management UI,
  accessible modal dialogs (delete account, remove staff), error boundary, typed API
  service layer, focus indicators, skip link, reduced-motion support.

### Verification (actually executed)

- Backend: `pytest` → **22 passed** (13 original + 9 refinement tests).
- Ruff lint → all checks passed; Ruff format check → 28 files formatted.
- Frontend: Vitest → **5 passed** (auth forms, layout/role nav/mobile menu, dashboard);
  TypeScript check passed; production build passed.
- Migration `42838e7d042a`: upgrade → downgrade → upgrade cycle OK on a fresh DB.
- Live smoke test: health (with DB status), registration, expanded profile update,
  sessions endpoint — all OK.

### Remaining limitations

- Email provider not yet connected (console only); verification/reset links are only
  surfaced in development. Real provider + delivery verification is Phase 9.
- Auth rate limiting remains in-memory per process; Redis before multi-instance deploy.
- Registration duplicate-email 409 enumerates accounts (rate-limited, documented
  trade-off; login/forgot-password are generic).
- Migration verified on SQLite; no PostgreSQL/Docker in this environment.
- No independent security assessment has been performed; this is an internal review.

## 21 Dec 2026 — Phases 2-9 implemented end-to-end

Authorised by Eswar to proceed through all remaining phases without inter-phase approval.
Phase 1 functionality preserved; baseline re-verified (22 backend tests) before changes.

### Implemented

- Phase 2: private resume storage, PDF/DOCX upload validation, PyMuPDF/python-docx
  extraction, section-aware parsing, alias-aware skill evidence, quality analysis,
  job descriptions, explainable resume-JD comparison, Celery worker + sync fallback.
- Phase 3: 48-skill taxonomy, 11 career roles with weighted editable requirements,
  five evidence types, adaptive assessments (MCQ/coding/SQL/concept/scenario) with
  sandboxed execution, deterministic explainable skill-gap engine, radar/bar charts.
- Phase 4: gap-driven roadmaps bounded by weekly hours, official-doc resources,
  daily/weekly tasks, progress tracking, regeneration.
- Phase 5: 13-category interview simulator, explicit rubrics, sandbox-judged coding,
  history and trend chart.
- Phase 6: 15-project catalogue ranked by gap overlap, save/start/complete with
  GitHub evidence, project-evidenced skills.
- Phase 7: TF-IDF RAG over catalogue + owner-scoped student records, grounded answers
  with citations, persistent conversations; OpenAI generation optional when configured.
- Phase 8: tenant-scoped college analytics, department comparison, CSV/PDF exports,
  platform-admin overview/users/audit/configuration.
- Phase 9: Docker Compose with frontend/worker/Redis/PostgreSQL, deployment, security
  and testing documentation.

### Verification (actually executed)

- Backend: **25 tests passed** (22 Phase 1 + 3 platform journey tests).
- Frontend: **5 Vitest tests passed**, TypeScript strict check passed, production
  build passed (chunk-size warning only).
- Ruff lint and format checks passed. Migration upgrade/downgrade/upgrade cycle passed.
- Live smoke test: health, registration, 11 careers, skill-gap report, 15 project
  recommendations — all OK.

### Not live-tested / not done

- OpenAI integration (no API key), email delivery (console provider), PostgreSQL,
  Redis/Celery broker, Docker Compose runtime, and production deployment — none were
  available in this environment. Configuration and code paths are in place; each needs
  verification with real infrastructure/credentials before production reliance.
- Embeddings are TF-IDF by default; Sentence Transformers/pgvector are drop-in upgrades.
- Code sandbox is process-level isolation; container pool recommended at scale.

## 21 Dec 2026 — Production-readiness audit

Full report: `docs/PRODUCTION_READINESS_AUDIT.md`. Verdict: **Staging Ready**.
Critical sandbox escape found and fixed (namespace isolation + audit hook +
restricted builtins/import allow-list, 5 new security tests); upload streaming
cap, DOCX/PDF decompression caps, SQL authorizer, API parameter validation,
frontend route code-splitting, analytics bulk-evidence query, RAG refresh cache.
Final verification: backend 30 tests passed, frontend 5 tests passed, typecheck
and production build passed, Ruff clean, migration cycle and live smoke passed.

## 21 Dec 2026 — Infrastructure-readiness milestone

Checklist: `docs/INFRASTRUCTURE_CHECKLIST.md` (14 objectives reconstructed from
audit blockers; the task message did not enumerate them). Environment inspected:
no Docker/Podman/PostgreSQL/Redis/Celery/nginx binaries and no relevant
credentials present, so live infrastructure verification remains blocked.

### Implemented in this milestone

- CSRF protection (Origin check + double-submit token) on refresh/logout,
  frontend sends X-CSRF-Token. Tested end-to-end via API tests.
- Redis-backed sliding-window rate limiting with in-memory fallback
  (unit-tested with a fake Redis client; not live-verified).
- SMTP email provider with STARTTLS + login (unit-tested with fake SMTP;
  delivery not live-verified).
- S3-compatible resume storage backend (unit-tested with fake client;
  not live-verified). Local storage remains the default.
- ClamAV INSTREAM antivirus hook with fail-closed option (unit-tested with
  fake clamd socket; not live-verified).
- `/ready` readiness endpoint reporting unconfigured integrations honestly;
  optional Sentry initialisation when SENTRY\_DSN is set.
- Fixed a real defect: the Compose `worker` service was nested under
  `volumes:` and would not have run. Compose now statically validated
  (6 services), with healthchecks, restart policies, Redis persistence,
  optional ClamAV profile, and integration env pass-through.
- CI workflow (backend with PostgreSQL/Redis services + migrations, frontend),
  backup/restore scripts, load-test script, sandbox container Dockerfile,
  staging runbook (`docs/STAGING_RUNBOOK.md`).

### Actually tested

- Backend: **36 tests passed** (30 previous + 6 infrastructure tests).
- Frontend: 5 tests passed, TypeScript clean, production build passed.
- Ruff lint/format clean (48 files). Compose + CI YAML parsed and validated.
- SQLite backup/restore drill on a disposable DB: restored 29 tables.
- Local load check: 100 requests, concurrency 10, all 200, 167.5 rps,
  p50 13.4 ms (health endpoint, SQLite dev server — not staging load).
- `/ready` smoke: ready with redis/openai honestly reported not-configured.

### Still blocked (needs infrastructure/credentials)

PostgreSQL, Redis/Celery, Docker runtime, SMTP delivery, OpenAI, S3 bucket,
ClamAV service, pgvector, realistic staging load test, CI execution on a git
host. See INFRASTRUCTURE\_CHECKLIST.md for the exact credential asks.
## 21 Dec 2026 — Free-deployment preparation (sandbox gate + Vercel rewrites)

Implemented only the two changes required by `docs/FREE_DEPLOYMENT_PLAN.md`;
nothing was deployed.

### Implemented
- `SANDBOX_MODE=disabled` support (`backend/app/services/sandbox.py`:
  `sandbox_enabled()` + `SANDBOX_DISABLED_MESSAGE`). When disabled:
  coding/SQL assessment questions are excluded from the question pool and
  coding interview questions are excluded from interview creation
  (`backend/app/api/v1/skills.py`, `backend/app/api/v1/learning.py`); any
  such question nevertheless submitted returns a clear unavailable message
  with `sandbox_disabled: true` and score 0 **without executing untrusted
  code**. MCQ/concept/scenario assessments and text-rubric interviews keep
  working. Authentication, CSRF, RBAC and tenant isolation untouched.
- `frontend/vercel.json`: `/api/:path*` rewrite to the Render backend first
  (same-origin proxy preserving SameSite=Lax refresh/CSRF cookies), then the
  React SPA fallback `/(.*)` → `/index.html`. The Render hostname in it
  (`skillbridge-ai-api.onrender.com`) is a placeholder and must be replaced
  with the actual Render service hostname before deploying.
- Config comments updated (`backend/app/core/config.py`,
  `backend/.env.example`); docs updated (`docs/FREE_DEPLOYMENT_PLAN.md`,
  `docs/SECURITY.md`, this file).

### Actually tested (21 Dec 2026)
- New regression tests `backend/tests/test_sandbox_disabled.py` (7 tests):
  flag on/off, assessment pool excludes coding/SQL, interview excludes
  coding, coding/SQL evaluation and coding-interview evaluation return the
  unavailable message with the executors monkeypatched to fail if called
  (proving no execution), MCQ and concept interview still work when disabled.
- Backend: Ruff lint clean, Ruff format clean (49 files);
  `pytest tests -q` → **43 passed, 1 warning in 170.35s** (36 previous + 7 new).
- Frontend: `npm test` → 3 files, **5 tests passed**; `npm run typecheck`
  clean; `npm run build` succeeded (715 modules; charts chunk 520.44 kB
  lazy-loaded).
- `frontend/vercel.json` validated as JSON. Vercel/Render behaviour itself
  is **not** live-tested; nothing is deployed.

### Still blocked / next
Free accounts (GitHub, Neon, Upstash, Supabase, Brevo, Render, Vercel) and
live verification of the ₹0 stack, per `docs/FREE_DEPLOYMENT_PLAN.md`.

## 21 Dec 2026 — Neon integration configuration prepared (not connected)

- GitHub repository created by Eswar:
  https://github.com/EswarbabuEttaligalla/skillbridge-ai
- Neon Free project `skillbridge-ai` created by Eswar (AWS Asia Pacific 1 /
  Singapore, branch `production`). Credentials are held by Eswar only and
  will be entered directly into Render environment settings; they are not
  recorded here or anywhere in the repo.
- `docs/NEON_INTEGRATION.md` prepared from the actual code: single
  `DATABASE_URL` setting, `postgresql+psycopg://` scheme transformation,
  pooled string for Render runtime, direct string for Alembic migrations /
  admin seed / backups, exact migration and verification commands.
- Offline check only: SQLAlchemy/psycopg parse
  `sslmode=require&channel_binding=require` correctly. **No live Neon
  connection has been tested yet**; status remains untested until the
  migration + `SELECT 1` verification commands are run with real
  credentials.

## 21 Dec 2026 — GitHub upload completed and verified

- Project root: `~/workspace/skillbridge-ai/` (Muse workspace, not Eswar's
  local computer). Git initialised on `main`; remote
  https://github.com/EswarbabuEttaligalla/skillbridge-ai was checked first
  and found empty, so no remote content was overwritten.
- Secret scan before commit: no API keys/tokens/private keys/credential
  URLs in committable files; only `.env.example` templates. `.gitignore`
  hardened (env files, keys, venv, node_modules, dist, databases,
  `private_storage/`, caches). Local test DBs and uploaded-resume storage
  excluded.
- Initial commit `c555a9b110c94d6755b80342eb3fa39a1de4f2c7` (119 files)
  pushed to `origin/main` after Eswar completed GitHub device-flow login
  (including the extra `workflow` scope GitHub requires for
  `.github/workflows/ci.yml`).
- Push verified via GitHub API: remote tree has exactly 119 blobs, file
  list identical to local `git ls-files`, default branch `main`,
  repository visibility PUBLIC at time of upload.
- Neon deployment not started, per Eswar's instruction.

## 21 Dec 2026 — CI first run findings + secure Neon migration workflow

- Repository made private by Eswar; Neon password reset by Eswar after the
  earlier chat exposure (new credentials held only by Eswar).
- First CI runs: backend `alembic upgrade head` against real PostgreSQL
  **succeeded** (all 3 migrations), but downgrade -> re-upgrade failed with
  `DuplicateObject: type "evidencetype" already exists` — downgrades did not
  drop PostgreSQL enum types. Fixed in both migrations that create enums
  (`evidencetype`, `role`); SQLite upgrade/downgrade/upgrade cycle retested
  OK locally. Frontend CI job failed starting Vitest workers on Node 20
  (undici incompatibility; tests pass locally on Node 24) — CI bumped to
  Node 22 LTS, to be confirmed by the next CI run.
- Secure Neon migration path prepared: `.github/workflows/migrate-neon.yml`
  (manual `workflow_dispatch` only) reads the DIRECT connection string from
  the `NEON_DIRECT_DATABASE_URL` GitHub Actions secret, converts the scheme
  to `postgresql+psycopg://`, rejects pooled strings, aborts if unmanaged
  existing tables are found, runs only `alembic upgrade head`, then verifies
  `alembic current` and expected tables. The credential never enters chat,
  git, or workspace files. Awaiting Eswar adding the secret in GitHub UI;
  Neon connection/migration not yet executed.

## 22 Dec 2026 — Supabase S3 compatibility + live-test workflow

- Eswar completed Supabase Storage setup: private bucket `resumes`, S3
  endpoint/region/access keys created and held privately by Eswar only.
- `backend/app/services/storage.py`: boto3 client now uses botocore
  `Config(signature_version="s3v4", s3={"addressing_style": "path"})`
  (Supabase requires path-style addressing), and uploads send correct
  `ContentType` (`application/pdf` / DOCX MIME type). Resume validation,
  private-bucket access, ownership checks and opaque object keys unchanged;
  no unrelated modules touched.
- Tests: new `backend/tests/test_storage_s3.py` (5 tests: client config,
  client construction with endpoint/region/config, PDF/DOCX ContentType,
  opaque key design, download/delete round trip) and the existing fake-S3
  infrastructure test now asserts ContentType. Ruff lint/format clean;
  full backend suite **48 passed** (43 previous + 5 new).
- `.github/workflows/test-supabase-s3.yml`: manually triggered live test
  reading only GitHub Actions secrets (`S3_ENDPOINT_URL`, `S3_REGION`,
  `S3_BUCKET`, `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`), uploading one
  unique temporary object through the app's storage code, verifying the
  download by hash, deleting it and verifying deletion. No credentials or
  file contents printed. **Not yet live-run** — awaiting Eswar adding the
  five secrets; Supabase S3 remains implemented/tested, not live-tested.
- Neon status correction recorded: migration run 50789704309 succeeded
  21 Dec 2026 (PostgreSQL 18.7, head `b74d8d6fa272`, 29 tables verified);
  CI run 50788766731 fully green. A `REDIS_URL` Actions secret exists
  (value unseen, provider unconfirmed), not yet live-tested.

## 22 Dec 2026 — Supabase S3 live test passed; Render preparation

- Supabase S3 live test passed (GitHub Actions run 50969871531): upload,
  download hash-match, delete and delete-verification against the private
  `resumes` bucket. Supabase S3 is now live-tested. Upstash Redis database
  created by Eswar (app-level Redis use not yet live-tested).
- Render Free preparation: `docs/RENDER_DEPLOYMENT_CHECKLIST.md` (exact
  service settings, required vs optional env vars, provider value sources,
  first-deploy sequence). Two deployment fixes applied: Dockerfile binds
  `${PORT:-8000}` (Render injects `PORT`, default 10000) and
  `backend/.dockerignore` added so local venv/test DBs/`.env`/private
  storage cannot be baked into the image. `CELERY_ENABLED=false`
  (synchronous resume processing) and `SANDBOX_MODE=disabled` confirmed
  supported by code and tests. Nothing deployed yet; Brevo values still
  to obtain, Vercel URL still needed for `CORS_ORIGINS`/`FRONTEND_URL`.

## 22 Dec 2026 — Secure Redis live-test workflow prepared

- Backend Redis use confirmed: single `REDIS_URL` setting
  (`backend/app/core/config.py`), redis-py `Redis.from_url` with 2s
  timeouts (`backend/app/core/permissions.py`), used for rate limiting
  when `RATE_LIMIT_BACKEND=redis`; `/ready` pings it in that mode.
  Celery broker defaults to the same URL but stays disabled on free tier.
- `.github/workflows/test-redis.yml`: manual `workflow_dispatch` only,
  reads only `${{ secrets.REDIS_URL }}`, requires `rediss://` TLS,
  PING (with retries) / SET unique temporary key with 60s expiry / GET
  verify / TTL verify / DELETE / verify gone, cleanup in `finally`,
  5-minute job timeout, no credentials or URL printed.
- New `backend/tests/test_redis_config.py` asserts client construction
  from `REDIS_URL` with timeouts. Ruff clean; targeted tests passed.
- Existing `REDIS_URL` GitHub secret confirmed present (name only).

## 22 Dec 2026 — Ecosystem Phase 1: college discovery (audit in ECOSYSTEM_AUDIT_PLAN.md)

- Implemented: college directory fields (university/country/type/website/
  logo/description/directory_status), public search/autocomplete
  `GET /colleges`, detail, select college (affiliation `selected`, never
  auto-verified), request verification (`pending`), staff/platform
  approval queue, optional join code still verifies instantly,
  missing-college requests + platform-admin approval, registration college
  picker, dashboard onboarding redesign, Colleges list/detail pages.
  Staff private-record visibility now requires verified affiliation.
- Migration `c1e5a001` (additive; SQLite upgrade/downgrade/upgrade cycle
  verified; Postgres via CI/Render startup). Notifications tables included
  (used by ecosystem events).
- Tests: backend ecosystem colleges 3 passed; auth/RBAC/refinement suite
  24 passed + 1 pre-existing production-config test updated for the new
  FRONTEND_URL requirement (4 passed on rerun); Ruff clean; frontend
  typecheck clean, 5 tests passed, production build passed.
- Live-tested: not yet (deploys from main after push; verify /health).

## Ecosystem Phase 2 — public profiles & cross-college discovery
- Public profile fields (display name, headline, achievements,
  certifications, learning interests, availability, is_public, visibility),
  `GET /discover/students` (name/college/city/skill/department/year/
  interest/role/project filters), `GET /discover/recommended`
  (deterministic shared-interest matching), `GET /students/{id}/public-profile`.
  Emails/phones/scores never exposed; verified skills = assessment evidence only.
- Migration `c1e5a002` additive. Frontend: Discover page, public profile
  page, public-profile editor with privacy toggle.
- Tests: discovery/privacy backend test passed; Ruff clean; frontend
  typecheck clean, 5 tests passed.

## Ecosystem Phase 3 — connections & notifications
- Connection requests (send/accept/reject/cancel/remove), follow/unfollow,
  block/unblock (hides profiles, removes connection), reports + admin
  review, notifications list/read/preferences. Migration `c1e5a003`.
- Frontend: My Network page, Notifications page with preferences,
  connection actions on public profiles.
- Tests: connection/follow/block/report/notification backend test passed;
  Ruff clean; frontend typecheck clean, 5 tests passed.

## Ecosystem Phase 4 — project collaboration marketplace
- Publish/search/filter projects, apply/withdraw, owner review accept/
  reject with position caps, team members, tasks, progress updates,
  GitHub link, completion records PROJECT_EVIDENCED skills only.
  Migration `c1e5a004`. Frontend marketplace + project detail/team/tasks.
- Tests: marketplace flow backend test passed; Ruff clean; frontend
  typecheck clean, 5 tests passed.

## Ecosystem Phase 5 — communities & discussions
- 11 official seeded topic communities (DSA, CP, AI, ML, Web, Backend,
  Cybersecurity, Open Source, Placements, Internships, Hackathons) +
  student-created/college communities; join/leave, members, posts,
  questions/answers, comments/replies, upvotes, bookmarks, search, tags,
  trending, reporting, moderation removal. Migration `c1e5a005`.
- Frontend communities list/detail, post detail with answers.
- Tests: community flow backend test passed; Ruff clean; frontend
  typecheck clean, 5 tests passed.

## Ecosystem Phase 6 — study groups & peer learning
- Study groups (create/join/leave/invite connections, goals, weekly
  targets, resources), progress check-ins with minutes, sessions
  (study/mock interview/coding practice/peer mentorship), peer-partner
  finder by topic. Migration `c1e5a006`.
- Tests: study-group/partner backend test passed; Ruff clean; frontend
  typecheck clean, 5 tests passed.

## Ecosystem Phase 7 — events & opportunities
- User/organiser-submitted listings only (never fabricated): hackathons,
  competitions, workshops, webinars, festivals, internships, placements,
  open-source, scholarships; search/filter category/mode/location,
  registration with deadline/capacity, save, in-app reminder notification,
  official (staff/platform or admin-verified) vs community labelling.
  Migration `c1e5a007`.
- Tests: events backend test passed; Ruff clean; frontend typecheck
  clean, 5 tests passed.

## Ecosystem Phase 8 — direct messaging
- Connection-only DMs (spam protection), conversation list with unread
  counts, history with read receipts, rate-limited sends, block/report.
  Polling refresh (8-15s) instead of websockets — free-tier honest
  equivalent. Notifications/preferences shipped in Phase 3.
  Migration `c1e5a008`.
- Tests: messaging backend test passed; Ruff clean; frontend typecheck
  clean, 5 tests passed.

## Ecosystem Phase 9 — career accountability & dashboard
- Weekly goals with progress/shared flags, daily activity log (DSA
  tracker included), streaks, minutes/DSA weekly totals, accountability
  partners (connections' shared goals), ecosystem dashboard aggregate
  endpoint + dashboard widgets (requests, recommended students/projects,
  communities, events, goals, unread counts). Migration `c1e5a009`.
- Tests: accountability/dashboard backend test passed; Ruff clean;
  frontend typecheck clean, 5 tests passed, production build passed.

## Ecosystem Phase 10 — regression, security audit, production check
- Full backend suite: **63 passed** (450s). Ruff lint/format clean
  (55 files). Frontend typecheck clean, 5 tests passed, production
  build passed. Migration cycle upgrade head -> downgrade base ->
  upgrade head verified on SQLite; head `c1e5a009`. GitHub CI green on
  every ecosystem phase commit (PostgreSQL + Redis services).
- Security/privacy audit: `docs/ECOSYSTEM_SECURITY_AUDIT.md`.
- Production at audit time: frontend 200, backend /health 200,
  /ready 200 (database ok, storage s3-configured, redis ok, email
  smtp, openai not-configured). New ecosystem routes not yet live
  (`/api/v1/colleges` 404): Render is still serving the pre-ecosystem
  build. Likely blocker: the FRONTEND_URL fail-fast added in ea75d0a —
  Render must have FRONTEND_URL=https://skillbridge-ai-flax-zeta.vercel.app
  (and CORS_ORIGINS) set before the new build can start; then redeploy
  applies migrations c1e5a001-c1e5a009 at startup. Not claimed deployed
  until /api/v1/colleges returns 200 in production.

## 22 Dec 2026 — Platform gap audit + admin remediation

- Full audit: docs/COMPLETE_PLATFORM_AUDIT.md, PLATFORM_GAP_TRACKER.md,
  SECURITY_AND_PERMISSION_AUDIT.md, PLATFORM_ADMIN_IMPLEMENTATION_AUDIT.md.
- Fixed CRITICAL/HIGH gaps: admin UI (college requests/users/reports/
  events/announcements/system/audit), hardened one-time admin bootstrap
  + GitHub Actions workflow, rejection reasons, duplicate detection,
  user suspension, existing-user staff assignment, announcements,
  email delivery log + failure-safe auth email, verification-request UI,
  affiliation/report guards, critical-notification mute bypass, CORS
  CSRF header. Migration d1f2a001 (additive).
- Tests: backend 69 passed, Ruff clean, frontend typecheck clean,
  6 frontend tests passed, production build passed, migration
  upgrade/downgrade/re-upgrade verified locally.
- Production: ecosystem live (/health, /ready, /colleges 200; admin
  endpoints 401 unauthenticated). First Platform Admin existence
  UNVERIFIED — bootstrap is Eswar's manual step (ADMIN_BOOTSTRAP_GUIDE.md).
  Not declared production-ready until bootstrap + real approval verified.

## 22 Dec 2026 — Zero-cost AI Phase 0 + Phase 1 (semantic resume/JD)

- Phase 0 measured: all-MiniLM-L6-v2 ONNX is 90.4MB, RSS 197MB after
  load, 377MB peak (batch 32), 31ms/text single-core; plus app baseline
  78MB it is unsafe on Render Free 512MB/~0.1CPU. Not added to
  production. Full report: docs/AI_PHASE0_FEASIBILITY.md.
- Phase 1 implemented `local-semantic-tfidf` (services/semantic.py):
  word+char n-gram TF-IDF over section-aware evidence, synonym phrases,
  related-skill graph, per-requirement explanations, required/preferred
  preserved, exact coverage unchanged, frontend semantic panel.
  Benchmark: 9.98ms/comparison, 36MB RSS. No deployment performed.

## Zero-cost AI transformation Phases 2-6 (22 Dec 2026)
- P2 mentor e47b51d, P3 interview coach 318d145, P4 teammate matching
  74426e1, P5 adaptive learning 416bc96, P6 community intelligence
  9b6aa80. Engine local-deterministic-nlp; no paid APIs, no neural model
  in production, no migrations/env vars. Docs: AI_ARCHITECTURE.md,
  AI_IMPLEMENTATION_REPORT.md, AI_EVALUATION_REPORT.md.
- Not deployed by this work; deployment is Eswar's separate authorisation.
- Final regression 22 Dec 2026: backend 86 passed (1003.96s), Ruff
  check/format clean (63 files), frontend typecheck clean, 6 tests
  passed, production build passed. Head b7df115 + this record.

## Option B HIGH+MEDIUM remediation (23 Dec 2026, base e21c4cc)
- Negated resume 40936ce, interview anti-gaming b5935ab, community
  privacy 14ad162, zero-cost mentor e24d8e9, AI rate limiting 9055282,
  frontend integration 89f4805, Ruff format. No migrations, no
  mandatory env vars, no paid APIs/heavy models. Not deployed.
- Verification: complete backend suite 99 passed (1153.66s, 86 previous
  + 13 remediation tests), Ruff check/format clean, frontend
  TypeScript clean, 8 frontend tests passed, production build passed.
- Remaining: live frontend/backend mismatch until Render deployment
  (Eswar's authorisation); duplicate paraphrase false negatives;
  documented LOW limitations in PLATFORM_GAP_TRACKER.md.

## Production UI failure remediation (23 Dec 2026, base 8920453)
- Resume crash f2aeb2b: needs_ocr/failed resumes exposed analysis={}
  (truthy in JS) and ResumePage mapped analysis.checks (undefined).
  Backend now returns analysis=null; frontend shape-guards and shows
  status. Regression: backend short-PDF + frontend component tests.
- Auth hangs fef26cd: verification/reset email was sent synchronously
  in the register request (SMTP 15s/op). Email now runs as a
  BackgroundTask after the response; SMTP timeout 10s/op
  (SMTP_TIMEOUT_SECONDS, optional); Postgres connect_timeout=10,
  pool_timeout=10, pool_recycle=300 so DB wake/unreachable fails fast.
  Accounts are never silently verified on email failure.
- Messages crash 8f102bf: Assistant and Messages shared React Query
  key ['conversations'] with different payload shapes; cache collision
  crashed Messages after visiting Assistant. Keys split
  (assistant-conversations / message-conversations), defensive
  rendering + error state, error boundary resets per route.
- Verification: backend 108 passed (826.19s), Ruff check/format clean
  (70 files), frontend TypeScript clean, 14 Vitest passed, production
  build passed. Not deployed; awaiting Eswar's deployment authorisation.

## Option A remediation (23 Dec 2026, base 8c154dc)
- Account deletion b1fce03: refresh_tokens.replaced_by_id self-FK had no
  ondelete rule, so deleting a user with rotated tokens 409'd.
  Explicit dependency closure deletes own data, anonymises nullable
  references (audit actor etc.), removes resume files + email-delivery
  PII; migration e1a2b001 sets FK ON DELETE SET NULL.
- Zero-cost 64d4980: residual OpenAI path removed entirely
  (services/ai.py deleted; resume/RAG local-only; config keys removed,
  stray env vars ignored; /ready reports ai=local-deterministic).
- College email ab72cd9: decision email backgrounded like auth email.
- Cache 94192b1: React Query cache cleared on login/register/logout
  (cross-account stale profile); shared exact keys audited same-shape.
- Verification: backend 118 passed (877.26s, 108 + 10 new), Ruff
  check/format clean (73 files), frontend TypeScript clean, 15 Vitest
  passed, production build passed. Not deployed; audit test accounts
  in production untouched.

## Admin status/profile fixes (23 Dec 2026, base b67f490)
- Email 9a6ae4f: boolean-only smtp_configured in /admin/system
  (EMAIL_PROVIDER=smtp + SMTP_HOST/USERNAME/PASSWORD + EMAIL_FROM),
  last_email_sent_at, human-labelled System & email panel; credential
  leakage tests. Production /ready already reported email=smtp.
- AI status 9a19f10: explicit AI engine card from /admin/configuration
  (local-deterministic-nlp, external AI calls No); no stale
  provider/model/latency wording in admin UI.
- Admin profile 1042b67: seed empty/whitespace SEED_ADMIN_NAME falls
  back to "Platform Admin"; frontend displayName role fallback in
  greeting/header/sidebar/admin subtitle; platform-admin greeting is
  platform-wide, staff institution-scoped. Existing production admin
  name not modified.
- Verification: backend 122 passed (937.84s), frontend 19 Vitest
  passed, TypeScript clean, production build passed. Not deployed;
  Render/Vercel settings, secrets and production data unchanged.

## Fix Phase 1 — backend hardening (23 Dec 2026, base 40ee562, head fa59b9f)
- 13 commits: stored-XSS URL validation + CSP (`82b9daf`), staff-creation/
  assign restrictions + session revocation (`d011b68`), forced temporary-
  password change (`dbb9e5f`, migration `f1a2b001`), assessment served-
  question binding/retake limit/scoring parity (`b7ac1dd`, `f1a2b002`),
  evidence provenance (`d757c74`), CSV escaping (`a5ac602`), interview
  word-boundary synonyms (`5442335`), adaptive scale separation (`2206594`),
  `latest_interview_percent` rename (`ed654c1`), block/institution scoping
  (`7e21b63`), migration drift (`505ab45`, `f1a2b003`), safe compose
  defaults (`2743055`), per-account login throttle (`01dc786`).
- Verification: backend 165 passed (122 + 43), frontend 19 passed,
  typecheck/build clean, migrations upgrade/check/downgrade/upgrade clean
  on SQLite. Detail: `docs/FIX_PHASE1_REPORT.md`. Not deployed.

## Fix Phase 2 — frontend wiring + docs (23 Dec 2026, base fa59b9f)
- `959b04a` API list endpoints: `GET /blocks`, `GET /admin/announcements`.
- `a49f13d` staff affiliation verification queue (HIGH: backend-only before).
- `a358d10` announcements admin list/deactivate + view-all + staff dashboard.
- `5e5251c` college-request detail view + pagination.
- `a157d1a` unblock, saved posts, post/comment removal, study-group
  invite/accept-invite.
- `b759cd6` assign existing staff, department edit, career-requirements edit.
- `ebeae68` real 404 page.
- Docs refreshed (README/API/DEPLOYMENT/TESTING/.env.example), versions
  0.9.0, `docs/FINAL_FULL_PROJECT_AUDIT.md` (77% completion, verdict READY
  WITH LIMITATIONS).
- Verification: backend 167 passed (1345s), Ruff check clean; frontend 30 passed,
  typecheck + production build clean. Not deployed; deployment + migrations
  + prod smoke tests require Eswar's approval.
