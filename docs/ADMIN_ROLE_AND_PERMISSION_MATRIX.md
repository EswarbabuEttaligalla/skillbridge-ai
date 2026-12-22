# Admin Role and Permission Matrix

Roles: `student`, `placement_officer`, `college_admin`, `platform_admin`.
All rules are enforced server-side; hiding a button is never the control.

| Capability | Student | Placement Officer | College Admin | Platform Admin |
|---|---|---|---|---|
| Own profile, career tools, ecosystem features | ✅ | — | — | — |
| Select college (affiliation `selected`, unverified) | ✅ | — | — | — |
| Request missing college | ✅ | ✅ | ✅ | ✅ |
| Approve/reject college directory requests | ❌ | ❌ | ❌ | ✅ |
| Request affiliation verification | ✅ | — | — | — |
| Verify affiliations in own college | ❌ | ✅ own college | ✅ own college | ✅ any |
| Verify affiliations in another college | ❌ | ❌ | ❌ | ✅ |
| View verified students' private records (own college) | ❌ | ✅ | ✅ | ✅ any |
| Manage departments / join code (own college) | ❌ | ❌ | ✅ | ✅ |
| Create placement officers (own college) | ❌ | ❌ | ✅ | ✅ |
| Create/assign college admins | ❌ | ❌ | ❌ | ✅ |
| Remove placement officer (own college) | ❌ | ❌ | ✅ | ✅ |
| Remove college admin | ❌ | ❌ | ❌ | ✅ |
| Create institutions | ❌ | ❌ | ❌ | ✅ |
| Suspend/reactivate any account | ❌ | ❌ | ❌ | ✅ (not self/last admin) |
| Abuse reports queue & resolution | report only | ❌ | ❌ | ✅ |
| Community post removal | own posts | ❌ | ❌ | ✅ (+ community mods) |
| Verify/remove event listings | own listings | official own-college | official own-college | ✅ any |
| Platform announcements | receive | receive | receive | ✅ publish |
| Audit logs, system/email health | ❌ | ❌ | ❌ | ✅ |
| College analytics (own college) | ❌ | ✅ | ✅ | ✅ any |
| Self-promote to any staff/admin role | ❌ | ❌ | ❌ | n/a |

Tenant isolation: college-level staff can only access their own
institution's private data; cross-college access returns 403/404.
Selecting a college never verifies affiliation; skills are verified
only by assessment evidence (Gap = max(0, Required − Verified)).
