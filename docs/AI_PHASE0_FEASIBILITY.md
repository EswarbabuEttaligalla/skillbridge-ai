# AI Phase 0 — Zero-Cost Feasibility Report (22 Dec 2026)

Decision: strictly zero-cost AI. No paid APIs, keys, or inference services.

## Current architecture (inspected)

- Deterministic engines are the production default: resume parsing
  (`services/resume.py`), skill-gap formula (`services/catalogue.py`),
  TF-IDF RAG (`services/rag.py`), rubric interviews, overlap ranking.
- Optional OpenAI path (`services/ai.py`, `gpt-4o-mini`) is **not
  configured in production** (`/ready`: `openai: not-configured`) and has
  never been live-tested. It remains optional and is not required.
- Baseline FastAPI app footprint measured locally: import 2.57s,
  **RSS 78.2MB** (Python 3.12, this workspace).
- Production: Render Free backend (512MB RAM, ~0.1 CPU class, cold
  starts), Neon, Upstash, Supabase, Vercel, Brevo. No worker.

## all-MiniLM-L6-v2 — measured, not assumed

Measured 22 Dec 2026 in this environment (ONNX export, onnxruntime
1.32.0, tokenizers 0.21.4, single thread):

| Metric | Measured |
|---|---|
| Model file `onnx/model.onnx` | 90,405,214 bytes (86.2 MiB) |
| Tokenizer | 466,247 bytes |
| Runtime deps venv (onnxruntime+tokenizers+numpy) | ~200MB on disk; wheels 29MB |
| RSS after model load | **197.3MB** (from 24.5MB interpreter) |
| Peak RSS, batch 32 | **376.7MB** |
| Latency, 1 thread, full core | 31.2ms/text (batch 1), 32.8ms/text (batch 32) |
| Load time | 0.45s (warm disk) |

Licence: sentence-transformers/all-MiniLM-L6-v2 is Apache-2.0; ONNX
Runtime and tokenizers are MIT/Apache-2.0. Licensing is not a blocker.

### Verdict: NOT safe in the Render Free production API process

- Memory: model process peak 376.7MB + existing app baseline ~78MB +
  request/DB/Redis buffers leaves no safe headroom under 512MB; a
  resume+JD batch risks OOM-killing the only web instance.
- CPU: Render Free is ~0.1 CPU. At 31ms/text on a full core, a modest
  50-chunk resume/JD comparison extrapolates to ~15s+ of CPU, on top of
  cold starts — unacceptable latency and timeout risk.
- Image: +90MB model + ~200MB runtime deps bloats the Docker image and
  every cold start.
- The quantized ONNX variant is not published in that repo (404 checked);
  self-quantizing would still carry the runtime and peak-memory problem.
- sentence-transformers/PyTorch would be far heavier (multi-GB) and was
  not pursued.

Therefore **no neural model was added to the production process or
requirements**. This is a measured constraint, not an assumption.

## Zero-cost alternative implemented (Phase 1)

`backend/app/services/semantic.py` — engine label `local-semantic-tfidf`:

- Enhanced TF-IDF: word unigrams/bigrams + character 3–5 grams, cosine
  similarity between requirement descriptors and section-aware resume
  evidence units (experience/projects/summary/skills lines).
- Curated synonym-phrase table (e.g. "web services" → REST APIs,
  "relational databases" → SQL, "vector search" → RAG).
- Related-skill graph over the 48-skill taxonomy (FastAPI → REST APIs
  0.85, PostgreSQL → SQL 0.9, Docker → Kubernetes 0.5, …); related
  evidence always scores below exact evidence.
- Per-requirement explanations: match type (exact / related_skill /
  synonym_phrase / text_similarity / missing), strength, evidence
  snippet and resume section.
- Required vs preferred preserved; exact coverage fields unchanged and
  still authoritative alongside new semantic coverage fields.
- `SemanticMatcher` interface is the plug-in point for a future
  embedding backend (e.g. if hosting ever provides a worker with RAM
  headroom) without API changes.

### Benchmark (measured, this environment)

- Full resume–JD comparison (60 evidence lines, 11 requirements):
  **9.98ms/call** after vector reuse optimisation (47.6ms before).
- Process RSS during benchmark: **36MB** total (no model).
- At Render Free ~0.1 CPU this extrapolates to ~100ms — safe.
- False-match check: Cybersecurity/Computer Vision/Azure against a
  backend resume → semantic coverage 0% (unit-tested).

## Limitations (honest)

- Lexical/graph semantics, not neural understanding: novel paraphrases
  outside the synonym table and related graph can still miss.
- Related-skill strengths are curated constants, not learned.
- English only.
- Semantic coverage is an evidence indicator only; it never verifies
  proficiency. Gap = max(0, Required − Verified) is unchanged.

## Phase 2 would need

A hosting tier/worker with ≥1GB RAM headroom (or a genuinely free,
terms-compliant inference option) before any neural embedding model;
an evaluation set of resume/JD pairs to compare engines; then swap the
`SemanticMatcher` implementation behind the same interface.
