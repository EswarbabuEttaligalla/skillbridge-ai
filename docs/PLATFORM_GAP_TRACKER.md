# Platform Gap Tracker

Status key: FIXED (implemented+tested) · OPEN (with reason) · MANUAL (Eswar action)

| ID | Severity | Gap | Status |
|---|---|---|---|
| G1 | CRITICAL | No admin UI for college approval/reports/affiliations | FIXED — /admin tabs |
| G2 | CRITICAL | Admin bootstrap false-success/unlimited/no recovery | FIXED — hardened script + workflow + guide |
| G3 | CRITICAL | Production platform_admin existence unverified | MANUAL — bootstrap per guide |
| G4 | HIGH | No rejection reasons (college/affiliation/report) | FIXED |
| G5 | HIGH | Duplicate college detection weak | FIXED — normalised key + approval re-check |
| G6 | HIGH | No user suspension/reactivation | FIXED |
| G7 | HIGH | Existing user cannot be assigned staff role | FIXED — staff/assign |
| G8 | HIGH | No announcements | FIXED |
| G9 | HIGH | No email delivery monitoring; SMTP failure breaks auth flows | FIXED — delivery log + failure-safe |
| G10 | HIGH | Verification-request UI orphaned | FIXED — Colleges page banner/button |
| G11 | HIGH | Affiliation decide downgrade risk | FIXED — guards |
| G12 | HIGH | Reports unvalidated/duplicate/no outcome notice | FIXED |
| G13 | MEDIUM | Audit log UI/API limited | FIXED — filters/pagination/actor |
| G14 | MEDIUM | Admin dashboard no queues/states | FIXED |
| G15 | MEDIUM | Notifications student-only route | FIXED — all roles |
| G16 | MEDIUM | CORS missing X-CSRF-Token | FIXED |
| G17 | MEDIUM | College website URL unvalidated | FIXED |
| G18 | MEDIUM | Critical notifications mutable | FIXED — bypass mute |
| G19 | MEDIUM | Admin-created staff email unverified | FIXED |
| G20 | MEDIUM | Event moderation no admin UI | FIXED — events tab verify/remove |
| G21 | LOW | Staff temp password no forced change | FIXED — must_change_password enforced (Fix Phase 1 `dbb9e5f`) |
| G22 | LOW | Profile photos URL-only | OPEN — free-tier; Supabase upload future |
| G23 | LOW | Polling not realtime | OPEN — free-tier honest equivalent |
| G24 | LOW | Discovery bounded candidate set (500) | OPEN — scale path documented |
| G25 | LOW | No automated content moderation | OPEN — reports + removal |
| G26 | MEDIUM | Brevo delivery not yet proven by real email | FIXED — prod admin UI verified SMTP Yes, 5 sent (23 Dec 2026) |
| G27 | MEDIUM | Redis secret prefix in GitHub (test workflow) | MANUAL — remove REDIS_URL= prefix |
| H1 | HIGH | Assessment-verified proficiency farmable (finish after 1 answer, explanations leaked) | FIXED — ≥80% to finish, score over total, explanations withheld, inactive questions never served |
| H2 | HIGH | Join code 32-bit, unthrottled, public-code fallback | FIXED — 64-bit codes, rate-limited join, fallback removed |
| H3 | HIGH | Unverified claimants in staff lists/analytics/CSV | FIXED — verified-only filters |
| H4 | HIGH | Sandbox could run in production if env lost | FIXED — production fail-fast requires SANDBOX_MODE=disabled; CORS * rejected |
| H5 | HIGH | ProfilePage hooks-order crash on direct load | FIXED |
| H6 | MEDIUM | CSV formula injection in staff export | FIXED — cell escaping |
| M1 | MEDIUM | Private study-group invite dead end; private content visibility; block enforcement gaps; DM history cap | FIXED — accept-invite endpoint, members-only detail, block removes follows/hides conversations/blocks comment+upvote+bookmark, DM limit/offset pagination with has_more, comment moderation endpoint, auth-token invalidation on reissue, interview answer locking |
| M2 | MEDIUM | Assessment/interview resume UI; silent frontend error states | PARTIAL — resume buttons; unblock/invite/accept-invite/bookmarks/moderation UIs wired in Fix Phase 2; systematic error-state pass remains |

## Zero-cost AI audit remediation (23 Dec 2026, Option B)

| ID | Severity | Gap | Status |
|---|---|---|---|
| AI-H1 | HIGH | Interview scoring gameable (stuffed 9.7 > strong 9.2, negated 8.9) | FIXED b5935ab — stuffed 0.7, negated 2.2, strong 9.6; adversarial tests |
| AI-H2 | HIGH | Phase 6 ignored blocks/skills-visibility/is_active | FIXED 14ad162 — adversarial privacy tests |
| AI-H3 | HIGH | Live frontend/backend mismatch (Vercel Phase 2-6 panels, Render 404) | OPEN — resolves only when Eswar authorises Render deployment |
| AI-M1 | MEDIUM | Mentor ask could invoke paid OpenAI under local label | FIXED e24d8e9 — local citations only |
| AI-M2 | MEDIUM | Disconnected UI (mentor Q&A, suggest-tags, answerers/projects, team recs) | FIXED 89f4805 — wired + component tests |
| AI-M3 | MEDIUM | No AI rate limiting; uncapped mentor history | FIXED 9055282 — per-user limiter + caps |
| AI-M4 | MEDIUM | Negated/aspirational resume false positives (100%) | FIXED 40936ce — 25% on mixed case, provenance preserved |
| AI-M5 | MEDIUM | Duplicate-detection paraphrase false negatives (0.312 < 0.45) | OPEN — threshold trade-off documented |
| AI-L1 | LOW | interview_average is latest score; unverified college label in teammates; unordered 500-candidate bound; unbounded loads | OPEN — documented limitations |

## Option A remediation (23 Dec 2026, base 8c154dc, not deployed)

| ID | Severity | Gap | Status |
|---|---|---|---|
| OA-1 | HIGH | Account self-deletion 409 after normal activity (refresh-token rotation self-FK, no ondelete) | FIXED b1fce03 — explicit dependency closure, anonymise nullable refs, resume-file + email-log PII removal, migration e1a2b001; audit test accounts NOT deleted (needs deployment + Eswar go-ahead) |
| OA-2 | MEDIUM | Residual config-gated OpenAI path in resume/RAG (paid API if key set) | FIXED 64d4980 — services/ai.py deleted, config removed (stray env ignored), /ready ai=local-deterministic |
| OA-3 | MEDIUM | College-decision email synchronous in admin request | FIXED ab72cd9 — BackgroundTask, delivery-logged |
| OA-4 | LOW | React Query cache shared across accounts (stale Profile name); shared-key audit | FIXED 94192b1 — exact shared keys all same queryFn/shape; cache cleared on login/register/logout |

## Admin status/profile fixes (23 Dec 2026, base b67f490, not deployed)

| ID | Severity | Gap | Status |
|---|---|---|---|
| AS-1 | MEDIUM | Admin email panel raw keys, no accurate SMTP indicator (production /ready email=smtp but panel read as not configured) | FIXED 9a6ae4f — boolean-only smtp_configured (provider+host+username+password+from), last_email_sent_at, human-labelled panel, no credential leakage tests |
| AS-2 | LOW | Stale AI provider/model status seen in production; no explicit engine card | FIXED 9a19f10 — AI engine card from /admin/configuration (local-deterministic-nlp, external calls No); no OpenAI/provider/latency wording (taxonomy seed content only) |
| AS-3 | LOW | Empty SEED_ADMIN_NAME secret created admin with full_name="" ("Welcome,."); institution-only wording for platform admin | FIXED 1042b67 — seed empty/whitespace fallback, frontend displayName role fallback, role-aware greeting/platform-wide wording; existing production admin name NOT changed |

## Fix Phases 1–2 (23 Dec 2026, base 40ee562, not deployed)

| ID | Severity | Gap | Status |
|---|---|---|---|
| F1-1 | HIGH | Stored-XSS user URLs; missing CSP/headers | FIXED 82b9daf |
| F1-2 | HIGH | Peer college-admin minting; staff assign conscription | FIXED d011b68 |
| F1-3 | HIGH | Temp passwords never forced to change | FIXED dbb9e5f (migration f1a2b001) |
| F1-4 | HIGH | Assessment unbound answers/retake farming/scoring | FIXED b7ac1dd (f1a2b002) |
| F1-5 | HIGH | Evidence provenance overwrite; stale resume evidence | FIXED d757c74 |
| F1-6 | MEDIUM | CSV formula injection (partial cells) | FIXED a5ac602 |
| F1-7 | MEDIUM | Interview substring synonyms; adaptive scale mixing; indicator mislabel | FIXED 5442335 / 2206594 / ed654c1 |
| F1-8 | HIGH | Block-filter + institution-scoping gaps | FIXED 7e21b63 |
| F1-9 | MEDIUM | Migration drift (unnamed constraints, nullable JSON) | FIXED 505ab45 (f1a2b003) |
| F1-10 | MEDIUM | Unsafe compose defaults; OpenAI remnants; restore.sh secret echo | FIXED 2743055 |
| F1-11 | MEDIUM | No per-account login throttle | FIXED 01dc786 |
| F2-1 | HIGH | Affiliation verification had no staff UI | FIXED a49f13d |
| F2-2 | MEDIUM | Announcements: no admin list/deactivate, slice-only student view, none on staff dashboard | FIXED 959b04a + a358d10 |
| F2-3 | MEDIUM | College requests: no detail view, capped at 50 | FIXED 5e5251c |
| F2-4 | MEDIUM | No unblock/bookmarks/removePost/comment-delete/study-invite UI | FIXED 959b04a + a157d1a |
| F2-5 | MEDIUM | No staff-assign/department-edit/career-requirement-edit UI | FIXED b759cd6 |
| F2-6 | LOW | Unknown routes silently redirected home | FIXED ebeae68 (404 page) |
| F2-7 | HIGH | Fix Phase 1–2 not deployed (prod on 40ee562) | MANUAL — owner approval: migrations f1a2b001–f1a2b003, Render, Vercel, smoke tests |
| F2-8 | MEDIUM | Email verification not enforced; no MFA | OPEN — documented limitation |
| F2-9 | MEDIUM | Staff live journeys / responsive / console NOT TESTED in prod | OPEN — verify after deployment |
