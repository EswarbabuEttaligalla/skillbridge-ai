# AI Architecture — Zero-Cost (Phases 0-6)

Engine labels are honest: `local-semantic-tfidf` (Phase 1 resume/JD) and
`local-deterministic-nlp` (Phases 2-6). No neural model inference runs in
production; all-MiniLM-L6-v2 was measured unsafe on Render Free
(377MB peak RSS + 78MB app vs 512MB) — see AI_PHASE0_FEASIBILITY.md.
No paid APIs, no mandatory keys. Optional OpenAI path remains off by
default and never sets scores.

Modules:
- `backend/app/services/semantic.py` — SemanticMatcher interface,
  TF-IDF word/char n-grams, synonym phrases, related-skill graph.
- `backend/app/services/intelligence.py` — mentor (P2), interview coach
  (P3), teammate matching (P4), adaptive learning (P5), community
  intelligence (P6). Pure deterministic NLP/ranking over authorised
  records; ownership/tenant checks at API layer; bounded candidate sets
  (300-500) and result limits for Render Free CPU/RAM.
- Deterministic gap engine remains authoritative:
  Gap = max(0, Required - Verified); heuristics never create
  assessment-verified proficiency. Placement indicator is a transparent
  weighted preparation score, never a job probability.

Endpoints: GET/POST /assistant/mentor(+/ask), GET /interviews/coach,
GET /discover/teammates, GET /learning/adaptive,
POST /communities/suggest-tags, GET /community-intelligence.
No new migrations or environment variables in Phases 2-6.
