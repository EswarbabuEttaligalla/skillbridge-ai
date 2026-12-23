# Phase 2 — UX & Product Audit (23 Dec 2026)

Evidence key: **[PROD]** observed live at `5df6c85` (smoke tests / headers / earlier UI
audit) · **[CODE]** repository inspection · **[ASSUMPTION]** untested with real students.
No real student has tested this product yet; nothing below claims otherwise.

## Journey findings

| Stage | Finding | Severity |
|---|---|---|
| Landing/registration | Auth pages explain college linking but not what SkillBridge does or the verified-evidence model before signup [CODE]. Registration/login work fast in prod [PROD]. | Medium |
| First dashboard | Profile cards + announcements + ecosystem widgets compete; "next steps" covered profile fields only — a new student could not see resume→career→assessment→gap→roadmap order [CODE]. | **High** |
| Navigation | 24 flat student nav items, ecosystem (discover/network/communities) listed before core career features; overwhelming first session [CODE]. | **High** |
| Profile | Completeness ring is honest/computed [PROD]; many fields, purpose of each not always stated [CODE]. | Low |
| Resume | Upload/analysis/JD compare pass in prod, negated skills not credited [PROD]; needs_ocr empty state exists [PROD]. | Low |
| Career/JD | Explorer + JD semantic compare work [PROD]; role requirements labelled editable defaults, not hiring standards [CODE]. | Low |
| Assessment | Works, anti-farming binding [PROD/CODE]; students may not know this is the *only* path to verified proficiency [ASSUMPTION]. | Medium |
| Skill gap | Formula + provenance explained in subtitle, priority gaps, charts [CODE]; coverage 0% pre-assessment can look like failure rather than "not yet verified" [ASSUMPTION]. | Medium |
| Roadmap | Generates 10wk/40 tasks sized to study hours [PROD]; self-marked completion (known limitation). | Medium |
| Mentor/Interview | Mentor citations, coach plan work [PROD]; citations not claim-tied (known). Interview scoring anti-gaming verified [PROD]. | Medium |
| Discovery/communities/messaging/events | All endpoints pass [PROD]; populated messaging UI + empty-state quality only partly verified; events list often empty (0 in prod) — empty state must explain verified vs community listings. | Medium |
| Returning user | Dashboard shows coverage/top gap/roadmap %/interviews [CODE]; no explicit "what changed / do next" journey state before this phase. | **High** |
| Responsive/a11y | Sidebar→drawer <lg, skip link, aria labels, focusable controls [CODE]; tablet/mobile + console/network NOT TESTED with real devices/tooling — no screenshots claimed. | Medium |
| Analytics | Institution analytics existed; no product funnel (registration→…→interview), retention or adoption view [CODE]. | **High** |

## Implemented this phase
1. **Journey checklist** on student dashboard (`utils/onboarding.ts` + DashboardPage):
   6 ordered steps (profile→resume→career→assessment→gaps/roadmap→interview), progress
   bar (`role=progressbar`), done/next highlighting, single "Next action", plain-language
   verified-vs-resume/self-reported explanation and `Gap = max(0, Required − Verified)`.
   Derived only from real records (profile %, resumes, target role, completed attempts,
   roadmap, interviews) — no fabricated progress.
2. **Grouped navigation**: Start here / Career journey / Community / Account, core career
   flow before ecosystem; nothing removed.
3. **Product analytics**: `GET /admin/product-analytics` (platform-admin only) — aggregate
   distinct-student funnel, feature adoption, activity-retention proxy, percentages of
   registered. No PII/scores/content, no third-party/paid analytics. Admin Overview UI
   renders funnel bars + adoption + retention note.
4. Tests: onboarding logic, dashboard journey rendering, analytics RBAC + aggregate-only.

## Remaining / not verified
- Real-student usability (pilot will provide first evidence), device responsive checks,
  populated messaging, landing-page explanation redesign, roadmap completion verification,
  mentor claim-tied citations, email-verification enforcement, MFA.
- Retention proxy uses accountability activity only — labelled, not logins/page views.
