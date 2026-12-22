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
