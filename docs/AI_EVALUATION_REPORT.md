# AI Evaluation Report

Realistic positive/negative cases (automated, not mock-only):
- Semantic resume/JD (Phase 1 verification): strong 100%/83%, partial
  45%, unrelated 0%/0% (no false positives), synonym 40%/27%,
  missing evidence 0%; required/preferred never conflated.
- Interview coach: synonym-rich answer matched all concepts (score>=7);
  vague answer missed all, produced follow-ups + suggestions; rubric
  note states concept presence is not proof of understanding.
- Teammate matching: complementary verified Python student recommended
  with reasons; private-profile student with same skill excluded; no
  email/private data in payload.
- Adaptive learning: 40% Python attempt -> revise-next Python, overdue
  spaced-repetition entry; history/proficiency never modified.
- Community: near-identical SQL question flagged as possible duplicate;
  synonym tags suggested; placement indicator labelled not a probability.
- Mentor: intent routing, provenance labels, student-only (401/403),
  cross-account isolation asserted.

Full regression results recorded in PROGRESS.md after final run.

## Option B remediation evaluation (23 Dec 2026)

- Interview anti-gaming (concepts caching/database/scalability/
  authentication): genuine strong answer 9.6/10; keyword-stuffed
  (concepts+structure words ×30) 0.7/10 with repetition flagged and no
  concepts credited; negated answer 2.2/10, all four concepts recorded
  as negated, none credited; weak answer 1.1/10. Audit before-fix
  scores on comparable cases: strong 9.2, stuffed 9.7, negated 8.9,
  weak 0.9.
- Resume negation: "No experience with Python. Never used Docker or
  SQL. Currently learning React. Interested in learning Kubernetes.
  Built web apps with JavaScript and HTML." evidences only JavaScript
  and HTML; exact and semantic required coverage vs Python/Docker/SQL/
  JavaScript JD = 25% (was 100% for a fully negated resume).
- Community privacy adversarial tests: blocked author hidden from
  unanswered + duplicates in both block directions; answerers exclude
  skills-hidden, blocked and inactive students; team recommendations
  owner-only (404 for others).
- Rate limiting: limit 3/min in test — 4th mentor request 429, another
  student unaffected; oversized mentor history item 422.
- Frontend: mentor Q&A and community answerers/projects covered by
  component tests calling the real API clients (8 frontend tests).
