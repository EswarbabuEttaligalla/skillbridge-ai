# Security and Permission Audit

Scope: auth, RBAC, tenant isolation, IDOR, privilege escalation, file
access, privacy, rate limiting, admin actions. See
`ADMIN_ROLE_AND_PERMISSION_MATRIX.md` for the role matrix.

## Verified controls (existing, preserved)
- Argon2id passwords, timing-equalised login, 15-min JWT access tokens,
  rotating hashed refresh tokens in httpOnly cookies with reuse
  detection, CSRF Origin + double-submit on refresh/logout.
- `get_current_user` rejects inactive accounts, so suspension takes
  effect immediately, including for existing access tokens.
- Public registration always creates `student`; profile update has no
  role field (self-promotion test added).
- Tenant isolation: staff private-record access requires verified
  affiliation in their institution; cross-tenant returns 403/404.
- Public payloads exclude email/phone/assessment scores; verified
  skills only from assessment evidence; Gap = max(0, Required − Verified).
- Resume upload validation (type/size/magic bytes), private S3 bucket,
  ownership-checked downloads; sandbox disabled in production.
- Rate limiting (Redis with in-memory fallback, never fail-open) on auth.
- Secrets never returned by admin configuration endpoint; production
  fail-fast config validation (incl. FRONTEND_URL).

## Findings fixed in this remediation
- Affiliation decision could downgrade verified/staff memberships → guards.
- College website URL scheme unvalidated (href injection risk) → validated.
- Report target existence/duplicates/re-decision → validated, deduped, terminal.
- Critical notifications mutable → bypass mute.
- CORS missing X-CSRF-Token → added.
- Bootstrap could create unlimited admins / false-success → hardened.
- Email failure leaked account existence / lost registrations → failure-safe.
- Suspension absent → implemented with self/last-admin guards + token revocation.

## Residual risks / limitations
- Duplicate-email registration 409 can enumerate accounts (rate-limited,
  documented trade-off).
- Access tokens remain valid until expiry after password change
  (refresh tokens are revoked; max 15 min exposure).
- Join code is a shared secret; no per-student invitations yet.
- Moderation is reports + removal; no automated content filtering.
- Discovery candidate set bounded at 500 before filters (scale path known).
- Polling instead of realtime messaging/notifications (free-tier honest).
- Staff temporary passwords do not force first-login change.

## Additional HIGH findings from deep audit (fixed)
- Assessment farming: finish after 1 answer + explanation leakage →
  ≥80% completion required, score denominator = total questions,
  explanations withheld until completion, inactive questions excluded.
- Join-code brute force: 32-bit + unthrottled + public-code fallback →
  64-bit codes, rate-limited join endpoint, fallback removed.
- Unverified claimants leaked into staff student lists/analytics/CSV →
  verified-affiliation filter everywhere except the review queue.
- Sandbox production guard missing → fail-fast requires disabled;
  CORS wildcard with credentials rejected.
- CSV formula injection → leading `=+-@` cells escaped.
- ProfilePage hooks-order crash → fixed.

## Remaining MEDIUM (documented, not blocking admin workflow)
Private study-group invite accept flow, members-only detail payloads,
block enforcement in lists/comments, DM history pagination (oldest 200),
assessment/interview resume UI, systematic frontend error-state pass,
rate-limit proxy-IP verification on Render, auth-token invalidation on
reissue, interview answer locking. These are tracked in
PLATFORM_GAP_TRACKER.md (M1/M2) for the next remediation pass.
