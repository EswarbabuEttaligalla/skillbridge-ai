# SkillBridge AI — Final Full Project Audit (Fix Phases 1–2)

Date: 23 Dec 2026. Base for Fix Phase 1: `40ee562`. Fix Phase 1 head: `fa59b9f`
(see `docs/FIX_PHASE1_REPORT.md`). Fix Phase 2: frontend wiring + docs on top of
`fa59b9f` (commits listed below). No deployment, production-data, secret or
infrastructure change was made in either phase. AI remains strictly zero-cost
(local deterministic engines; no paid APIs/keys).

## Verdict: READY WITH LIMITATIONS

Ready to deploy (with owner approval) and use for real student/staff workflows,
but **not** "production-ready" without qualification, because:

1. Fix Phase 1–2 code and migrations `f1a2b001`–`f1a2b003` are **not yet
   deployed** — production still runs the earlier build (`40ee562`, Render
   deploy `dep-dcloueifngtc73daue0g`, Vercel ready, `/health`+`/ready` OK).
2. No CRITICAL or HIGH **code** defect is known open after Fix Phases 1–2, but
   MEDIUM limitations remain (below), notably email verification not enforced
   and no MFA.
3. Staff/college-admin live journeys, responsive layout and browser-console
   cleanliness in production are **NOT TESTED**.

## Completion: 77%

Calculation over the 32 feature rows in the table below:
PASS = 1, PARTIAL = 0.5, FAIL / NOT TESTED = 0.
22 PASS + 5 PARTIAL + 2 FAIL + 3 NOT TESTED →
(22 + 2.5) / 32 = 24.5/32 = **76.6% ≈ 77%**.
Excluding the 3 NOT TESTED rows, implemented-and-verified completion is
24.5/29 = 84%. The conservative 77% is the headline because unverified is
not done.

## Feature table (evidence labelled local vs production)

Production evidence known at audit time: backend `40ee562` live on Render
(deploy `dep-dcloueifngtc73daue0g`), Vercel frontend ready, `/health` and
`/ready` OK, platform-admin UI verified live (greeting, AI engine card, email
SMTP "Yes", 5 sent), student journeys verified live earlier. Everything from
Fix Phases 1–2 is local-only evidence until deployed.

| # | Feature | Status | Evidence |
|---|---|---|---|
| 1 | Auth: register/login/refresh rotation/logout/sessions | PASS | Local tests; prod student journeys verified earlier |
| 2 | Email verification + password reset delivery | PARTIAL | Local tests; prod SMTP verified (5 sent). Verification **not enforced** as a gate |
| 3 | RBAC + tenant isolation | PASS | Local tests; prod staff isolation NOT TESTED |
| 4 | Student profile + public profile/visibility | PASS | Local tests |
| 5 | College directory, select, request missing college | PASS | Local tests; prod student verified earlier |
| 6 | Affiliation verification (student request + staff queue approve/reject) | PASS | Local: backend + new staff UI test (Fix Phase 2). Prod NOT TESTED |
| 7 | Institution join code (64-bit, rotate, rate-limited) | PASS | Local tests |
| 8 | Institutions/departments/staff create, assign existing, remove, dept edit | PASS | Local tests incl. new assign/dept-edit UI. Prod NOT TESTED |
| 9 | Resume upload/analysis, JD comparison | PASS | Local tests; prod student verified earlier |
| 10 | Skill evidence provenance + explainable skill gap | PASS | Local tests (resume never auto-verified) |
| 11 | Adaptive assessments | PARTIAL | Local tests; sandboxed coding/SQL disabled in prod (no isolation) |
| 12 | Learning roadmap + adaptive learning | PASS | Local tests |
| 13 | Mock interviews + coach | PARTIAL | Local tests; nonsense-answer resistance improved, not complete |
| 14 | Project recommendations + collaboration marketplace | PASS | Local tests |
| 15 | AI assistant / career mentor (zero-cost local) | PARTIAL | Local tests; citations are decorative grounding labels, not verified sources |
| 16 | Discover, connections, follows, block/unblock, reports | PASS | Local tests incl. new blocked-list UI |
| 17 | Communities, posts, comments, bookmarks, moderation | PASS | Local tests incl. saved-posts + remove/delete UI |
| 18 | Study groups, invite + accept invite, checkins/sessions | PASS | Local tests incl. new invite/accept UI |
| 19 | Events & opportunities + admin verify/remove | PASS | Local tests |
| 20 | Direct messaging (block-aware, paginated) | PASS | Local tests |
| 21 | Accountability, notifications, announcements (incl. admin deactivate, view-all) | PASS | Local tests incl. Fix Phase 2 UI |
| 22 | Staff analytics + CSV/PDF export | PASS | Local tests; prod staff NOT TESTED |
| 23 | Platform admin: overview/users/reports/events/college requests/system/audit | PASS | Local tests; prod admin UI verified (greeting/AI/email) |
| 24 | Career requirements edit (platform admin) | PASS | Local tests incl. new UI |
| 25 | Account data export + self-deletion | PASS | Local tests |
| 26 | Security headers/CSP, rate limits, forced temp-password change | PASS | Local tests; not yet live (awaiting deploy) |
| 27 | Responsive layout (mobile/tablet) | NOT TESTED | No device/viewport verification performed |
| 28 | Browser console cleanliness in production | NOT TESTED | No live console capture performed |
| 29 | Staff / college-admin live journeys in production | NOT TESTED | Only platform-admin + student prod evidence exists |
| 30 | MFA / two-factor authentication | FAIL | Absent |
| 31 | Sandboxed code execution in production | FAIL | Disabled by design until container isolation exists |
| 32 | Realtime updates | PARTIAL | Polling/refresh only; no websockets (free-tier) |

## Security findings by severity and fix status

### CRITICAL
- None known open. (Historical CRITICALs — admin bootstrap, college approval
  UI, assessment farming — fixed in earlier phases; see PLATFORM_GAP_TRACKER.)

### HIGH — fixed in Fix Phase 1 (local, awaiting deploy)
- Stored-XSS via user URLs (project/study/event/college links) — scheme
  validation + read-side sanitisation + CSP/security headers (`82b9daf`).
- College admin could mint peer college admins; staff assign could conscript
  other-institution/deactivated accounts — restricted + session revocation
  (`d011b68`).
- Temporary staff passwords never forced to change — `must_change_password`
  enforced end-to-end (`dbb9e5f`).
- Assessment answers not bound to served questions; retake farming; concept
  scoring negation/stuffing — served-question binding, 3/category/24h limit,
  rubric parity, proficiency ceiling (`b7ac1dd`).
- Evidence provenance overwrite / resume-delete left stale `RESUME_MENTIONED`
  (`d757c74`); CSV formula injection on all cells (`a5ac602`); block-filter
  and institution-scoping gaps (`7e21b63`).
- Affiliation verification had **no staff UI** (backend-only) — fixed in Fix
  Phase 2 (`a49f13d`).

### HIGH — open (operational)
- Fix Phase 1–2 fixes are not live: production runs `40ee562` without the
  above. Resolves only on approved deployment + migrations.

### MEDIUM — fixed
- Interview synonym substring false positives (`5442335`); adaptive-learning
  scale mixing (`2206594`); migration drift/unnamed constraints (`505ab45`);
  unsafe docker-compose defaults + OpenAI remnants + restore.sh secret echo
  (`2743055`); per-account login throttling + sensitive-endpoint limits
  (`01dc786`); announcement admin list/deactivate, college-request
  detail/pagination, unblock/bookmarks/moderation/invite UIs, staff assign,
  department/career-requirement edit, 404 page (Fix Phase 2 commits below).

### MEDIUM — open limitations
- Email verification is delivered but **not enforced** (unverified accounts
  can use the platform).
- No MFA.
- Duplicate-account/college enumeration signals remain in places (generic
  auth errors exist, but registration/college-request conflicts disclose
  existence).
- Access-token expiry window: a revoked/deactivated account's access JWT
  stays valid until expiry (15 min) — refresh revocation does not kill it.
- Institution join code is shared by all students of a college (one leak =
  anyone can verify affiliation until rotated).
- Bounded candidate loads / N+1 patterns only partially addressed (discovery
  500-candidate bound; some list endpoints load-then-filter).

### LOW — open limitations
- Duplicate-post detection paraphrase false negatives (threshold trade-off).
- Resume negation/aspirational-mention edge cases remain (improved, not exact).
- Interview nonsense resistance is partial (deterministic rubric).
- Mentor citations are decorative labels, not verified external sources.
- Free-tier realities: Render cold starts, no Celery worker/ClamAV, sandbox
  disabled, polling instead of realtime, profile photos URL-only.

## Test results

| Run | Backend | Frontend |
|---|---|---|
| Baseline (pre-Fix-Phase-1, `40ee562`) | 122 passed | 19 passed |
| Fix Phase 1 (`fa59b9f`) | 165 passed (+43) | 19 passed, typecheck + build clean |
| Fix Phase 2 (this audit) | 167 passed (+2 list-endpoint tests) in 1345s, Ruff check clean (format check: 7 pre-existing files unformatted, none from Fix Phase 2) | 30 passed (+11), typecheck + build clean |

Migrations: head `f1a2b003`; upgrade → `alembic check` clean → downgrade 3 →
upgrade → clean on disposable SQLite (Fix Phase 1). PostgreSQL `alembic check`
runs in CI; that result was not verified in this environment.

## Bugs fixed in Fix Phase 2 (commits)

| Commit | Fix |
|---|---|
| `959b04a` | API: `GET /blocks` (own blocks) + `GET /admin/announcements` (all/inactive) — list endpoints the unblock/admin UIs required; 2 backend tests |
| `a49f13d` | Staff affiliation verification queue (approve/reject with reason), route + nav, UI test |
| `a358d10` | Announcements: admin list + deactivate, view-all page, staff-dashboard announcements |
| `5e5251c` | College requests: detail view (institution_type, reviewed_by, institution_id, …) + pagination beyond 50 |
| `a157d1a` | Unblock UI, saved-posts (bookmarks) page, post removal + comment delete (author/moderator), study-group invite + accept-invite |
| `b759cd6` | Assign existing user as staff, department edit, career-requirements edit (platform admin); peer-admin option hidden from college admins |
| `ebeae68` | Real 404 page instead of silent redirect (authenticated + unauthenticated) |
| (docs) | README/API/DEPLOYMENT/TESTING/.env.example refreshed, versions → 0.9.0, this audit, PROGRESS + gap tracker |

Deferred: nothing from the Fix Phase 2 list. All requested UIs were feasible;
the only backend additions were the two list endpoints above (no existing
endpoint could list own blocks, and the public announcement list hides
inactive/other-audience items from admins).

## Actions requiring owner approval

1. **Deploy**: run migrations `f1a2b001`–`f1a2b003` on Neon, redeploy Render
   backend, redeploy Vercel frontend; then authenticated smoke tests
   (student, placement officer, college admin, platform admin) incl.
   affiliation queue and forced password change.
2. **Production test-account deletion**: audit/test accounts in production are
   untouched; deleting them needs explicit go-ahead.
3. **`REDIS_URL` GitHub secret prefix**: remove the literal `REDIS_URL=`
   prefix from the secret value before re-running the Redis test workflow
   (value-only `rediss://` form; never paste the secret in chat).

## Remaining limitations (summary)

Email verification not enforced; MFA absent; duplicate enumeration signals;
15-minute access-token revocation window; shared institution join code;
bounded loads/N+1 partial; duplicate-paraphrase false negatives; resume
negation edge cases; interview nonsense resistance partial; mentor citations
decorative; free-tier cold starts, sandbox disabled, no worker/ClamAV;
responsive + console + staff live journeys NOT TESTED.
