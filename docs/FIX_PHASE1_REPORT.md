# Fix Phase 1 Report (backend hardening)

Base: `40ee562`. Thirteen separate commits, no deployment, no production
data or secret changes, zero-cost AI preserved. Every item was reproduced
with a failing regression test before fixing.

| # | Item | Commit | Regression tests |
|---|------|--------|------------------|
| 1 | Stored-XSS URL validation (collab/student project `github_url`, study resources, `meeting_url`, event `external_url`, college website) + read-side sanitisation of legacy rows + CSP/security headers (backend, `vercel.json`, nginx) | `82b9daf` | `test_fixphase1_urls.py` (7) |
| 2 | `create_staff` college_admin = platform_admin only; assign rejects deactivated/other-institution/existing-staff (non-platform) accounts; refresh tokens revoked on role change | `d011b68` | `test_fixphase1_staff.py` (3) |
| 3 | `must_change_password` column + migration `f1a2b001`, set for staff/admin-created accounts, enforced (only `/auth/me`, `/auth/change-password`, login/logout; 403 code `must_change_password`), frontend redirect to Settings | `dbb9e5f` | `test_fixphase1_must_change.py` (3) |
| 4 | Assessment: answers bound to served questions (`assessment_served_questions`, migration `f1a2b002`), retake limit 3/category/24h, concept scoring negation+anti-stuffing parity with interview rubric, `total_questions` clamped to servable pool, proficiency ceiling `5+difficulty` (perfect @ difficulty 3 = 8/10) | `b7ac1dd` | `test_fixphase1_assessment.py` (5) |
| 5 | Evidence provenance only overwritten on improvement/equal-newer; `RESUME_MENTIONED` revoked on resume delete/deactivate unless another resume evidences the skill (provenance repointed) | `d757c74` | `test_fixphase1_evidence.py` (4) |
| 6 | CSV formula escaping on **all** cells incl. department/role/gaps and leading whitespace | `a5ac602` | `test_fixphase1_csv.py` (2) |
| 7 | Interview scorer word-boundary synonyms (plurals allowed) | `5442335` | `test_fixphase1_interview.py` (3) |
| 8 | Adaptive learning scale separation (topic 0–10 normalised to %, category % not double-counted) | `2206594` | `test_fixphase1_adaptive.py` (2) |
| 11 | `interview_average` → `latest_interview_percent` (deprecated alias kept) | `ed654c1` | `test_fixphase1_indicator.py` (1) |
| 10 | Block filters (bookmarks, community-intelligence events, event register/save); community/event `institution_id` = own verified institution or null; event date validation; whitespace-only message rejected | `7e21b63` | `test_fixphase1_blocks.py` (5) |
| 9 | Migration drift `f1a2b003`: 12 named unique constraints, 4 unique indexes, missing index, NOT NULL JSON + backfill, dedupe-first (earliest wins, children repointed); CI runs `alembic check` | `505ab45` | `test_fixphase1_migrations.py` (2) |
| 12 | docker-compose safe defaults (SANDBOX_MODE disabled, FRONTEND_URL/CORS → :8080, dev environment default), OpenAI removed from compose/`.env.example`, `restore.sh` no longer echoes `DATABASE_URL` | `2743055` | `test_fixphase1_deploy_config.py` (3) |
| 13 | Per-account failed-login throttle (10/min, hashed key, cleared on success); verify/reset 10/min per IP, change-password 10/min per account, refresh 60/min per IP | `01dc786` | `test_fixphase1_rate_limit.py` (3) |

## Verification (actual runs)

- Backend: `pytest tests -q` (SQLite on tmpfs) — **165 passed**
  (baseline 122 + 43 new). Ruff clean on `app`, `tests`, new migrations.
- Frontend: `npm run typecheck` clean, `npm test` — **19 passed**,
  `npm run build` succeeds.
- Migrations on disposable SQLite: upgrade head → `alembic check`
  "No new upgrade operations detected" → downgrade 3 → upgrade head →
  check clean again. Head: `f1a2b003`.
- Secret scan of the full diff: no credentials (only code references).

## Notes / intentional behaviour changes

- Existing test helpers `make_staff`/`_staff_headers` now complete the
  forced temporary-password change; one lifecycle test logs in with the
  post-change password; the adaptive-learning fixture was corrected from
  percent values to the real 0–10 proficiency scale.
- Bootstrap platform admin (password chosen by the owner via secret) is
  **not** forced to change; only accounts created by someone else are.
- Drift finding: ecosystem migrations had created equivalent *unnamed*
  unique constraints, so duplicates were already impossible in migrated
  databases. `f1a2b003` adds the named constraints/indexes the models
  declare and still dedupes first (protects any environment lacking
  them). PostgreSQL was not available locally; CI runs `alembic check`
  against PostgreSQL — that result is not yet verified here.
- Not deployed. Production still needs: run migrations
  (`f1a2b001`–`f1a2b003`) via the existing Neon workflow, redeploy
  backend (Render) and frontend (Vercel) to pick up CSP headers and the
  must-change redirect, then authenticated smoke tests.
