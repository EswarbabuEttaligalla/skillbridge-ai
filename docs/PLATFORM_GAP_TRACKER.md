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
