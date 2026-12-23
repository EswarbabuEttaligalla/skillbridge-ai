# AI Implementation Report (Phases 0-6)

| Phase | Commit | Implemented | Technology | Model inference? |
|---|---|---|---|---|
| 0 Feasibility | e4b5579 | MiniLM benchmark, verdict unsafe on Render Free | ONNX measurement | Measured only, not shipped |
| 1 Semantic resume/JD | e4b5579, e6f31f1 | Synonyms, related graph, evidence explanations, fallback | TF-IDF + graph | No — deterministic NLP |
| 2 Career mentor | e47b51d | Provenance-labelled facts, weekly plan, intent Q&A + RAG citations, project recs | Deterministic NLP + TF-IDF RAG | No |
| 3 Interview coach | 318d145 | Synonym-aware rubric eval, follow-ups, suggestions, weak-topic prep plan | Rubric NLP | No |
| 4 Teammate matching | 74426e1 | Complementary verified skills, interests, availability, rotation, block/privacy/connection exclusion | Deterministic ranking | No |
| 5 Adaptive learning | 416bc96 | Weak topics, spaced repetition, neglected goals, roadmap adaptation, improvement | Deterministic rules | No |
| 6 Community intelligence | 9b6aa80 | Tag suggestions, duplicate detection, unanswered, answerers, communities/events/projects, placement indicator | TF-IDF similarity + ranking | No |

Frontend integration: Assistant mentor panel, interview coach plan +
follow-ups, Discover complementary teammates, Skill-gap adaptive panel,
Communities "For you" panel. Honest engine labels, loading/error states
via existing query patterns. Performance: interview eval 0.008ms/call,
tag suggestion 0.59ms/call, semantic compare ~10ms/call (Phase 1
benchmark) — safe on Render Free. Limitations: lexical/graph semantics,
curated constants, English only, bounded candidate sets.

## Option B remediation (23 Dec 2026, base e21c4cc)

| Item | Commit | Fix |
|---|---|---|
| HIGH interview anti-gaming | b5935ab | Concepts credited only when explained in a positive clause; keyword stuffing/repetition discounted (lexical diversity), negated concepts earn no credit, explanation quality from distinct content + reasoning markers (not word count), coverage counted once. Interview evidence never creates verified proficiency. |
| HIGH community privacy | 14ad162 | Blocked authors (both directions) hidden from unanswered questions, duplicate candidates and project opportunities; knowledgeable answerers exclude blocked, inactive and skills-visibility-off students. |
| MEDIUM zero-cost mentor | e24d8e9 | Mentor ask uses local owner-scoped TF-IDF citations only (`retrieve_citations`); no external inference call in the mentor path regardless of provider configuration; engine label accurate. |
| MEDIUM AI rate limiting | 9055282 | Per-user Redis-backed limiter (in-memory fallback, never fails open) on mentor, assistant chat, coach, teammates, adaptive, suggest-tags, community-intelligence and resume comparisons; mentor history capped at 6 items × 1000 chars. |
| MEDIUM frontend integration | 89f4805 | Mentor Q&A wired into Assistant page; suggest-tags + duplicate warnings in community post form; knowledgeable answerers and project opportunities rendered in Communities "For you"; project team recommendations endpoint (owner-only) + UI on project detail. Loading/empty/error/success states throughout. |
| MEDIUM negated resume | 40936ce | Negated/aspirational/learning-in-progress mentions are not evidenced skills in parsing or semantic matching; excluded mentions reported as `skills_not_evidenced` with context. JD/topic detection unchanged. |

No migrations, no mandatory env vars (optional `AI_RATE_LIMIT_PER_MINUTE`,
default 60), no paid APIs, no heavy models. Not deployed — deployment
remains Eswar's separate authorisation; the live frontend/backend
mismatch persists until Render is deployed.
