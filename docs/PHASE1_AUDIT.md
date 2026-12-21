# SkillBridge AI — Phase 1 Audit (before refinement, 21 Dec 2026)

Baseline verified before any change: backend **13 tests passed**, frontend TypeScript
check passed, production build passed. The implementation was then reviewed module by
module rather than trusted on the strength of those tests. Phase 2 was not started.

## What already works
- Student registration/login/logout, Argon2id password hashing, JWT access tokens,
  rotating hashed refresh tokens in httpOnly cookies, single-use verification/reset tokens.
- Four roles; public registration creates students only; staff created by authorised admins.
- Institution/department model; staff student listing scoped to their institution;
  unauthorised student-profile lookups return 404.
- Student profile CRUD with computed completeness; account export and deletion.
- Alembic migration; role-aware React app with honest phase-labelled empty states.

## Problems discovered (prioritised)

### P0 — correctness / security
1. **No reset-password or email-verification pages** in the frontend, although the API
   exists — those flows are unusable end-to-end. No resend-verification endpoint.
2. **No email service abstraction**; token issuance is inline in the auth router with a TODO.
3. **Weak password policy**: length only; common passwords accepted; no confirmation field.
4. **Login timing side channel**: unknown emails skip password verification, so response
   time reveals whether an account exists.
5. **Unsafe production defaults**: the app boots in production with the development JWT
   secret, SQLite, insecure cookies, or dev-token exposure — nothing fails fast.
6. **No security headers, request IDs, global error handling, or DB health check**;
   unhandled database errors surface as bare 500s; deprecated 422 constant emits warnings.
7. **Student listing can duplicate rows** for students with multiple memberships and
   returns a bare list with no total/pagination metadata; staff UI averages only page 1.
8. **Profile URL/phone/target-role fields are unvalidated** on the backend (arbitrary
   strings, including non-http URLs and invented role names).

### P1 — missing Phase 1 functionality
9. Profile lacks specialisation, academic year/semester, primary vs secondary target
   roles, preferred domains/interests, learning format, preparation goals/duration, photo.
10. Institutions cannot be edited; departments cannot be renamed; department *names*
    are not unique within an institution; there is no staff list/removal workflow and
    no UI to create staff; students who registered without a code can never join a college.
11. No session management (list/revoke) in API or Settings; delete-account uses
    `window.confirm`; no accessible dialog.
12. Mobile has **no navigation at all** (sidebar is hidden below `md`); no header or
    profile menu; staff cannot open a student's profile from the UI; no department
    filter or pagination controls.

### P2 — quality
13. No frontend tests, no lint/format tooling, no error boundary, API calls scattered
    in pages, no unsaved-changes handling in the profile editor, no password-visibility
    controls, limited focus/skip-link accessibility support.
14. Database lacks check constraints (graduation year, study hours) and a distinct,
    rotatable student join code (the public institution code doubles as the invite secret).
15. Registration returns 409 for duplicate emails, which enumerates accounts. This is a
    deliberate UX trade-off kept for Phase 1 (rate-limited; login and forgot-password are
    fully generic); revisit if abuse appears. Documented rather than silently changed,
    because a generic registration response would break the immediate-login flow.

## Refinement plan
Backend hardening (config fail-fast, password policy, timing-safe login, email service
interface, sessions API, security headers/request IDs/error handling, health check),
profile expansion + validation + migration, institution join codes/staff management/
join-after-registration, paginated student listing, frontend redesign (mobile nav,
header/profile menu, auth completion, staff workflows, settings sessions, accessible
dialogs), backend + frontend tests, lint/format, docs. No Phase 2 functionality.
