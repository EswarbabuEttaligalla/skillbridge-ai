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
| G21 | LOW | Staff temp password no forced change | OPEN — documented; invite flow future |
| G22 | LOW | Profile photos URL-only | OPEN — free-tier; Supabase upload future |
| G23 | LOW | Polling not realtime | OPEN — free-tier honest equivalent |
| G24 | LOW | Discovery bounded candidate set (500) | OPEN — scale path documented |
| G25 | LOW | No automated content moderation | OPEN — reports + removal |
| G26 | MEDIUM | Brevo delivery not yet proven by real email | MANUAL — first verification email |
| G27 | MEDIUM | Redis secret prefix in GitHub (test workflow) | MANUAL — remove REDIS_URL= prefix |
| H1 | HIGH | Assessment-verified proficiency farmable (finish after 1 answer, explanations leaked) | FIXED — ≥80% to finish, score over total, explanations withheld, inactive questions never served |
| H2 | HIGH | Join code 32-bit, unthrottled, public-code fallback | FIXED — 64-bit codes, rate-limited join, fallback removed |
| H3 | HIGH | Unverified claimants in staff lists/analytics/CSV | FIXED — verified-only filters |
| H4 | HIGH | Sandbox could run in production if env lost | FIXED — production fail-fast requires SANDBOX_MODE=disabled; CORS * rejected |
| H5 | HIGH | ProfilePage hooks-order crash on direct load | FIXED |
| H6 | MEDIUM | CSV formula injection in staff export | FIXED — cell escaping |
| M1 | MEDIUM | Private study-group invite dead end; private content visibility; block enforcement gaps; DM history cap | FIXED — accept-invite endpoint, members-only detail, block removes follows/hides conversations/blocks comment+upvote+bookmark, DM limit/offset pagination with has_more, comment moderation endpoint, auth-token invalidation on reissue, interview answer locking |
| M2 | MEDIUM | Assessment/interview resume UI; silent frontend error states | PARTIAL — Resume buttons for in-progress assessments/interviews; unblock/invite/accept-invite clients wired; systematic error-state pass across all ecosystem pages remains |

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
