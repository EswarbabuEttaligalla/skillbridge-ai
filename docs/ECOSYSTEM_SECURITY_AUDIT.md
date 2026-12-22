# Ecosystem Security & Privacy Audit — 22 Dec 2026

Scope: Phases 1-9 cross-college ecosystem on top of the existing
auth/RBAC/tenant-isolation system (unchanged).

## Verified controls
- Authentication required for every ecosystem endpoint except public
  college-directory search (directory data only, rate-limited, join
  codes never exposed).
- College affiliation: selecting a college creates `selected`, never
  `verified`; verification requires staff/platform approval or the
  secret join code. Staff private-record visibility requires a verified
  affiliation; selected/pending students appear only in the
  verification queue for their college's staff/platform admin.
- Public profiles never expose email, phone, assessment scores or
  private career data. Skills show evidence provenance; only
  ASSESSMENT_VERIFIED is labelled verified. Gap formula unchanged:
  max(0, Required - Verified). Project completion records
  PROJECT_EVIDENCED only.
- Privacy: `is_public` toggle + per-section visibility; private
  profiles 404 in discovery/direct view. Blocks hide profiles, remove
  connections, and block messaging/discovery both ways.
- Messaging is connection-only (spam protection), rate-limited sends,
  block/report available. Reports go to platform-admin review.
- Communities: posting/commenting requires membership; removal by
  author, community admin/moderator, or platform admin; audit-logged.
- Events: listings are user/organiser-submitted only, never fabricated;
  `official` requires staff-of-institution or platform-admin
  verification; community listings are labelled in API and UI.
- All write inputs validated with Pydantic (lengths, enums, patterns);
  ownership checks return 404/403 without leaking existence where
  appropriate. Existing CSRF, rate limiting, Argon2id, JWT rotation,
  tenant isolation and SANDBOX_MODE=disabled are untouched.
- Migrations c1e5a001-c1e5a009 are additive (new tables/columns with
  safe defaults); full SQLite upgrade->downgrade base->upgrade cycle
  verified; PostgreSQL verified by CI. Existing production data is
  preserved; Render applies `alembic upgrade head` at startup.

## Known limitations (honest, free-tier)
- No websockets/push: messaging and notifications use polling
  (8-15s) and in-app notifications; event reminders are in-app.
- College directory starts from existing institutions and grows via
  reviewed requests; no scraped/fabricated college data.
- Profile photos remain URL-based (existing limitation).
- Discovery candidate set is bounded (500) before in-memory filters;
  adequate at current scale, index-backed filtering is the scale path.
- Community moderation is removal + reports; no automated content
  filtering (no paid services).
