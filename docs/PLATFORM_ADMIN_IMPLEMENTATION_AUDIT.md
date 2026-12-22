# Platform Admin Implementation Audit

Audited at commit `903d2a7` (22 Dec 2026), then remediated.

## What already existed
- Four roles with server-side RBAC; public registration always student.
- College-request model, submit/list endpoints, platform-admin
  approve/reject API, in-app notification on decision, audit entry.
- Affiliation selected→pending→verified + join-code path.
- Reports model + admin list/decide API; post removal; event verify API.
- Admin overview/users/audit/configuration APIs; read-only `/admin` page.
- Institution/staff management UI; audit log model (~40 call sites).
- `seed_admin.py` env-based bootstrap script.

## What was missing / broken (fixed in this remediation)
| # | Gap | Severity | Fix |
|---|---|---|---|
| 1 | No admin UI for college requests/reports/affiliations — approval impossible from product UI | CRITICAL | Full `/admin` tabs: college requests, users, reports, events, announcements, system, audit |
| 2 | Bootstrap false-success (existing email → "already exists"), unlimited extra admins, no recovery doc, no tests | CRITICAL | Hardened script + GitHub Actions bootstrap workflow + guide + tests |
| 3 | No rejection reason / reviewed-at for college, affiliation, report decisions | HIGH | Reason required on reject, stored, shown, notified |
| 4 | Duplicate detection exact-name only; duplicate pending requests; approval could duplicate | HIGH | Normalised key, pending-duplicate 409, approval re-check + link existing, website host check |
| 5 | No user suspension/reactivation | HIGH | PATCH status with reason, token revocation, last-admin/self guards |
| 6 | Existing user could not be assigned as staff | HIGH | `staff/assign` endpoint with role guards |
| 7 | No announcements | HIGH | Model, admin publish, audience targeting, dashboard display |
| 8 | No email delivery monitoring; SMTP failure broke registration/forgot flows | HIGH | `email_deliveries` log, admin system tab, failure-safe auth email |
| 9 | Student verification-request button orphaned (client existed, no UI) | HIGH | Colleges page affiliation banner + request button |
| 10 | Affiliation decide could downgrade verified/staff memberships | HIGH | Guards + reason |
| 11 | Reports: no target validation, duplicates, no reporter notification/audit, re-decidable | HIGH | All fixed |
| 12 | Audit UI 15 items, no actor/filters/pagination | MEDIUM | API filters/pagination/actor; UI table |
| 13 | Admin dashboard no operational queues; blank loading/error states | MEDIUM | Queue counts in overview; states in UI |
| 14 | Notifications route student-only (admin/staff locked out) | MEDIUM | All authenticated roles; nav added |
| 15 | CORS allow-headers missing X-CSRF-Token (cross-origin refresh would fail) | MEDIUM | Header allowed |
| 16 | College website URL unvalidated, rendered as href | MEDIUM | http(s) validation server-side |
| 17 | Admin-created staff unverified email, no path | MEDIUM | Marked verified (admin-set password) |
| 18 | Critical notifications could be muted away | MEDIUM | Critical kinds bypass mute |

## Production admin existence
UNVERIFIED. No evidence a production `platform_admin` was ever seeded;
the ecosystem build is live (`/api/v1/colleges` 200) but admin endpoints
require credentials we do not hold. Bootstrap is Eswar's manual step —
see `ADMIN_BOOTSTRAP_GUIDE.md`. No admin account was invented.
