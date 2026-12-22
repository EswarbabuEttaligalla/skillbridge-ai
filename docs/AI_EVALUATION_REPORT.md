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
