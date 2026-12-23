# SkillBridge AI — Controlled Student Pilot Plan (10–20 students)

Status: **plan only. No student feedback exists yet; none is invented here.**

## Cohort & setup
- 10–20 volunteer students, ideally 2–3 target careers, mixed years; informed consent,
  free account, own resume only, can delete account/data anytime.
- Before invite: wake Render (free-tier cold start), confirm Supabase not paused,
  `/health` + `/ready` 200, one labelled test-account smoke run, then delete it.
- Give students only the URL + instructions below — no feature tour, so confusion is visible.

## Student instructions (send as-is)
1. Register at https://skillbridge-ai-flax-zeta.vercel.app and verify your email.
2. On the dashboard, follow **Your career journey** in order: complete profile → upload
   resume → choose target career → take one assessment → view skill gaps → generate roadmap.
3. Note: resume/self-reported skills are evidence, **not verified**. Only assessments
   create verified proficiency. Gap = max(0, Required − Verified).
4. Practise one interview. Explore one community/event only if time permits.
5. First session target: 30–45 minutes. Stop and note anything confusing rather than guessing.

## First-session success criteria (observe, don't prompt)
Registers unaided · reaches dashboard journey · completes profile core fields · uploads
resume · selects career · completes ≥1 assessment · can explain in own words what
"verified" means and why their top gap exists · generates roadmap · names their next action.

## Usability questionnaire (after session 1, 5-point + free text)
1. I understood what SkillBridge AI does. 2. I knew what to do next at each step.
3. I understand verified vs resume/self-reported skills. 4. My skill gaps made sense.
5. The roadmap felt realistic for my study hours. 6. Navigation was easy on my device.
7. What confused you most? 8. What would you use weekly? 9. What felt useless/duplicated?
10. Would you recommend it to a classmate? Why/why not?

## Weekly process (4 weeks)
- Week 0: recruit, consent, baseline (career goal, current prep method).
- Weeks 1–4: one 20-min check-in/student/week; students follow roadmap tasks, reassess
  one skill in week 3–4. Collect questionnaire week 1 and week 4.
- Admin reviews `/admin` product funnel weekly (aggregate only); log issues in backlog
  with severity + exact page/step; fix blockers only during pilot, batch the rest.
- End: compare verified coverage change (preparation indicator, never job probability),
  retention (active students/week), qualitative themes. Report drop-off honestly.

## Success metrics (targets are hypotheses, not results)
Activation: ≥70% complete profile+resume+career+1 assessment in session 1.
Comprehension: ≥80% explain verified correctly. Retention: ≥50% active in week 3.
Roadmap: ≥40% complete ≥25% tasks. Satisfaction: median ≥4/5 on Q1–Q6.
Identify unused features via adoption counts + Q8/Q9; confusing steps via funnel
drop-off stage + Q7 themes (≥3 students = priority fix).

## Prioritised backlog (pre-pilot)
1. Landing explanation of evidence model. 2. Staff-role live verification.
3. Mobile/tablet device pass. 4. Events empty-state guidance.
5. Roadmap task verification. 6. Email-verification gating + MFA.
Reprioritise only from real pilot evidence.
