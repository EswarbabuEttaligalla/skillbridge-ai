# Final Launch Notes (23 Dec 2026)

Production before this change: `6f5c6e52a804162bd1ce1ecf666fdd217abdd943`
(Vercel `2z8uf52ePwYGHJXZTwMVKsve7Fu5`, Render `dep-dclr64tbedkc738i2oig`,
`/health` + `/ready` PASS, onboarding/nav PASS, student smoke PASS,
product-analytics unauthenticated 401 / student 403).

## Final gap closures in this change
- Auth/landing pages explain the journey, assessment-verified evidence model and
  `Gap = max(0, Required − Verified)` before signup; 0% coverage framed as a
  starting point. Skill-gap page repeats the baseline explanation at 0 verified.
- Empty states: events (Official vs Community-submitted, never invented),
  notifications, communities.
- Mentor/assistant citations labelled "Sources consulted" with explicit note that
  not every sentence is claim-tied; "your record" = grounded, recommendations =
  guidance, not verified facts.
- Responsive safeguards (code-verified only; no device screenshots claimed):
  media max-width, card word-wrap, input min-width, small-screen card padding,
  fixed-width inputs become fluid below `sm`.
- Resume negation edges: "no hands-on / no practical experience / only
  theoretical / never worked with" and "(beginner)", "- basics only" suffixes are
  not evidenced skills. Positive mentions unaffected (regression tests).
- Roadmap task logic regression-tested: owner-only (404 for others), progress
  recomputed, idempotent completion, reversible, invalid status 422.
  Completion remains self-marked by design — it never changes verified proficiency.

## Email verification — recommendation (not enforced, deliberately)
Verification emails are sent and delivery is logged, but unverified accounts can
currently use the platform. Enforcing now would lock out existing/pilot accounts
whose inbox delivery is unproven. Safe rollout: (1) confirm inbox arrival with a
pilot cohort, (2) add a non-blocking "verify your email" banner + resend,
(3) after a grace period, gate only sensitive actions (password change already
requires current password; consider gating staff assignment/announcements),
(4) never gate login itself without a recovery path. No breaking change made here.

## Intentionally deferred (documented, not claimed)
- MFA for staff/admin (forced temporary-password change is implemented).
- Sandboxed code execution (`SANDBOX_MODE=disabled` in production; MCQ/concept
  assessments and text interviews work).
- Claim-tied mentor citations, roadmap completion verification, duplicate-paraphrase
  detection limits, device-level responsive verification.
- Paid AI/analytics/infrastructure — zero-cost architecture preserved.

## Four-role verification status
- Student: production smoke PASS at `6f5c6e5` + local API suite.
- Placement Officer / College Administrator / Platform Administrator: covered by
  local API/RBAC/tenant-isolation tests; **live production sessions NOT TESTED**
  in this final pass (no authorised admin session available; not faked).
  Admin UI was verified live earlier at `40ee562`; product-analytics endpoint
  verified live for 401/403 only.

## Pilot readiness
`docs/PILOT_PLAN.md` is send-ready: 10–20 students, first-session journey,
10-question questionnaire, 4-week feedback loop, hypothesis metrics, backlog.
No pilot has happened and no student feedback is claimed.
