"""Zero-cost local semantic matching for resume/JD intelligence (Phase 1).

Engine: ``local-semantic-tfidf`` — enhanced TF-IDF (word unigrams/bigrams +
character 3-5 grams) over section-aware resume evidence units, plus a
curated synonym-phrase table and a related-skill graph over the 48-skill
taxonomy. No external service, no API key, no neural model in the
production process (see docs/AI_PHASE0_FEASIBILITY.md for the measured
reason all-MiniLM-L6-v2 is not run on Render Free).

The ``SemanticMatcher`` interface is the plug-in point: a future embedding
backend can implement ``match_requirements`` without API changes. Match
strengths are evidence indicators only — they never verify proficiency;
the deterministic skill-gap engine remains the authority.
"""

import math
import re
from collections import Counter

ENGINE = "local-semantic-tfidf"

# Paraphrase phrases that imply a taxonomy skill without naming it.
# Kept conservative to avoid false matches.
SYNONYM_PHRASES: dict[str, str] = {
    "web services": "REST APIs",
    "http apis": "REST APIs",
    "api endpoints": "REST APIs",
    "backend services": "REST APIs",
    "relational database": "SQL",
    "relational databases": "SQL",
    "database queries": "SQL",
    "query optimisation": "SQL",
    "query optimization": "SQL",
    "front end development": "JavaScript",
    "frontend development": "JavaScript",
    "user interfaces": "HTML",
    "responsive design": "CSS",
    "machine learning models": "Machine Learning",
    "predictive models": "Machine Learning",
    "neural network": "Deep Learning",
    "image classification": "Computer Vision",
    "text classification": "NLP",
    "chatbot": "NLP",
    "vector search": "RAG",
    "semantic search": "RAG",
    "cloud deployment": "AWS",
    "containerised": "Docker",
    "containerized": "Docker",
    "automated testing": "Testing",
    "test automation": "Testing",
    "data visualisation": "Data Analysis",
    "data visualization": "Data Analysis",
    # Bare "dashboard(s)" is NOT Data Analysis evidence: frontend/admin/
    # monitoring dashboards are ordinary UI work (JD false positive,
    # QA 2026-12-24). Only analytics-qualified dashboard phrases imply it.
    "analytics dashboards": "Data Analysis",
    "analytics dashboard": "Data Analysis",
    "data dashboards": "Data Analysis",
    "data dashboard": "Data Analysis",
    "reporting dashboards": "Data Analysis",
    "reporting dashboard": "Data Analysis",
    "business intelligence dashboards": "Data Analysis",
    "business intelligence dashboard": "Data Analysis",
    "caching": "Redis",
    "in-memory cache": "Redis",
    "document database": "MongoDB",
    "nosql": "MongoDB",
    "version control": "Git",
    "continuous integration": "CI/CD",
    "continuous deployment": "CI/CD",
}

# Evidence skill -> {requirement skill: strength}. Related, not identical:
# strength < 1 so exact evidence always outranks related evidence.
RELATED: dict[str, dict[str, float]] = {
    "FastAPI": {"REST APIs": 0.85, "Python": 0.7},
    "Django": {"REST APIs": 0.8, "Python": 0.7, "SQL": 0.5},
    "Flask": {"REST APIs": 0.8, "Python": 0.7},
    "Express": {"REST APIs": 0.85, "Node.js": 0.8, "JavaScript": 0.7},
    "Node.js": {"JavaScript": 0.75, "REST APIs": 0.6},
    "Next.js": {"React": 0.85, "JavaScript": 0.7, "TypeScript": 0.5},
    "React": {"JavaScript": 0.7, "HTML": 0.5, "CSS": 0.5},
    "TypeScript": {"JavaScript": 0.8},
    "JavaScript": {"TypeScript": 0.5, "HTML": 0.4},
    "Tailwind CSS": {"CSS": 0.85},
    "PostgreSQL": {"SQL": 0.9, "DBMS": 0.7},
    "MySQL": {"SQL": 0.9, "DBMS": 0.7},
    "SQLite": {"SQL": 0.85, "DBMS": 0.6},
    "MongoDB": {"DBMS": 0.6},
    "SQL": {"DBMS": 0.7, "PostgreSQL": 0.5, "MySQL": 0.5},
    "PyTorch": {"Deep Learning": 0.85, "Machine Learning": 0.7, "Python": 0.6},
    "TensorFlow": {"Deep Learning": 0.85, "Machine Learning": 0.7, "Python": 0.6},
    "Deep Learning": {"Machine Learning": 0.75},
    "Machine Learning": {"Statistics": 0.5, "Data Analysis": 0.5, "Python": 0.5},
    "NLP": {"Machine Learning": 0.6, "LLMs": 0.5},
    "LLMs": {"NLP": 0.6, "RAG": 0.5},
    "RAG": {"LLMs": 0.6, "NLP": 0.5},
    "Computer Vision": {"Deep Learning": 0.6, "Machine Learning": 0.5},
    "Data Analysis": {"Statistics": 0.6, "SQL": 0.4, "Python": 0.5},
    "Docker": {"CI/CD": 0.5, "Linux": 0.5, "Kubernetes": 0.5},
    "Kubernetes": {"Docker": 0.7, "CI/CD": 0.5},
    "AWS": {"Linux": 0.4, "Docker": 0.4},
    "Azure": {"Linux": 0.4, "Docker": 0.4},
    "Git": {"CI/CD": 0.4},
    "Java": {"OOP": 0.6},
    "C++": {"DSA": 0.5, "OOP": 0.5},
    "Python": {"DSA": 0.4},
}

_STOP = set(
    "the and for with using used use worked work experience years year "
    "developed development building built build strong knowledge skills "
    "team project projects application applications".split()
)


# --- Mention-context classification (negation / aspiration / learning) ---
# A skill or concept named only in a negated, aspirational or
# learning-in-progress statement is NOT evidence of experience:
# "No experience with Python", "Never used Docker",
# "Interested in learning Kubernetes", "Currently learning SQL".
_NEGATION_CUES = (
    "no experience",
    "no knowledge",
    "zero experience",
    "never",
    "without",
    "unfamiliar",
    "inexperienced",
    "lack of",
    "lacking",
    "don't know",
    "do not know",
    "haven't",
    "have not used",
    "not familiar",
    "not used",
    "no exposure",
    "yet to learn",
    "not yet",
    "no hands-on",
    "no practical experience",
    "no working knowledge",
    "cannot use",
    "can't use",
    "never worked with",
    "only theoretical",
    "theoretical knowledge only",
)
_NEGATION_WORDS = {"no", "not", "never", "without", "lacking", "unfamiliar"}
_ASPIRATIONAL_CUES = (
    "interested in learning",
    "aspire",
    "aspiring",
    "want to learn",
    "wish to learn",
    "plan to learn",
    "planning to learn",
    "hope to learn",
    "hoping to learn",
    "looking to learn",
    "eager to learn",
    "would like to learn",
    "goal is to learn",
    "aim to learn",
    "interested in",
    "keen to learn",
)
_LEARNING_CUES = (
    "currently learning",
    "currently studying",
    "learning",
    "studying",
    "taking a course in",
    "course in",
    "in the process of learning",
)
_POSITIVE_RESET = re.compile(
    r",\s*(?:but\s+)?(built|developed|implemented|designed|created|deployed|"
    r"automated|shipped|delivered|led)\b"
)


def mention_context(text: str, start: int, end: int) -> str:
    """Classify a mention at [start, end) in ``text``.

    Returns "negated", "aspirational", "learning" or "positive" based on
    the clause preceding the mention (and a short suffix such as
    "Docker: none"). Conservative: only clear cues exclude a mention.
    """
    lowered = text.lower()
    clause_start = max(lowered.rfind(c, 0, start) for c in ".\n;!?") + 1
    prefix = lowered[clause_start:start]
    for sep in (" but ", " however "):
        if sep in prefix:
            prefix = prefix.rsplit(sep, 1)[1]
    suffix = lowered[end : end + 40]
    if re.match(r"\s*[-:(]?\s*(none|no experience|not yet|nil)\b", suffix):
        return "negated"
    if re.match(r"\s*[-:(]\s*(learning|in progress|beginner|basic|basics only|novice)\b", suffix):
        return "learning"

    def cue_present(cues) -> bool:
        for cue in cues:
            idx = prefix.rfind(cue)
            if idx == -1:
                continue
            tail = prefix[idx + len(cue) :]
            # "No Python, built React apps": a later positive clause resets.
            if _POSITIVE_RESET.search(tail):
                continue
            if cue == "not" and tail.strip().startswith("only"):
                continue
            return True
        return False

    if cue_present(_NEGATION_CUES):
        return "negated"
    words = re.findall(r"[a-z']+", prefix)
    if words and any(w in _NEGATION_WORDS for w in words[-8:]):
        tail_words = words[-8:]
        if not ("not" in tail_words and "only" in tail_words) and not _POSITIVE_RESET.search(prefix):
            return "negated"
    if cue_present(_ASPIRATIONAL_CUES):
        return "aspirational"
    # Learning-in-progress only when the cue directly precedes the mention
    # (so "machine learning models with Python" stays positive for Python).
    tail = " ".join(words[-4:])
    if any(tail.endswith(cue) for cue in _LEARNING_CUES):
        return "learning"
    return "positive"


def positive_evidence_text(text: str) -> str:
    """Drop negated/aspirational/learning clauses from evidence text."""
    kept = []
    for clause in re.split(r"(?<=[.;!?])\s+|\n+", text):
        lowered = clause.lower()
        if any(cue in lowered for cue in _NEGATION_CUES + _ASPIRATIONAL_CUES) and not (
            _POSITIVE_RESET.search(lowered)
        ):
            continue
        if re.search(r"\bcurrently (learning|studying)\b", lowered):
            continue
        kept.append(clause)
    return " ".join(kept).strip()


def _tokens(text: str) -> list[str]:
    return [t for t in re.findall(r"[a-z0-9+#.]+", text.lower()) if t not in _STOP and len(t) > 1]


def _features(text: str) -> Counter:
    toks = _tokens(text)
    feats: Counter = Counter(toks)
    feats.update(f"{a} {b}" for a, b in zip(toks, toks[1:], strict=False))
    for tok in toks:
        padded = f"#{tok}#"
        for n in (3, 4, 5):
            feats.update(padded[i : i + n] for i in range(len(padded) - n + 1))
    return feats


def _tfidf_vectors(docs: list[str]) -> list[dict[str, float]]:
    counters = [_features(d) for d in docs]
    df: Counter = Counter()
    for c in counters:
        df.update(c.keys())
    n = len(docs)
    vectors = []
    for c in counters:
        vec = {
            term: (1 + math.log(count)) * (math.log((n + 1) / (df[term] + 1)) + 1)
            for term, count in c.items()
        }
        norm = math.sqrt(sum(v * v for v in vec.values())) or 1.0
        vectors.append({k: v / norm for k, v in vec.items()})
    return vectors


def _cosine(a: dict[str, float], b: dict[str, float]) -> float:
    if len(a) > len(b):
        a, b = b, a
    return sum(v * b.get(k, 0.0) for k, v in a.items())


def evidence_units(parsed: dict) -> list[dict]:
    """Section-aware evidence units (lines/bullets) from a parsed resume."""
    units = []
    for section in (
        "experience",
        "internships",
        "projects",
        "summary",
        "achievements",
        "certifications",
        "education",
    ):
        text = parsed.get(section) or ""
        for line in text.splitlines():
            line = positive_evidence_text(line.strip(" •-*–\t"))
            if len(line.split()) >= 3:
                units.append({"section": section, "text": line[:300]})
    for skill in parsed.get("skills", []):
        units.append({"section": "skills", "text": skill.get("evidence_snippet", skill["skill"])})
    return units[:120]


def find_synonym_skills(text: str) -> dict[str, str]:
    """skill -> phrase that implied it, for paraphrases in free text."""
    lowered = text.lower()
    return {skill: phrase for phrase, skill in SYNONYM_PHRASES.items() if phrase in lowered}


class SemanticMatcher:
    """Plug-in interface; this local implementation needs no model/key."""

    engine = ENGINE
    # TF-IDF cosine at/above this counts as weak textual evidence.
    text_threshold = 0.30

    def match_requirements(self, parsed: dict, required: list[str], preferred: list[str]) -> dict:
        resume_skills = {s["skill"]: s for s in parsed.get("skills", [])}
        units = evidence_units(parsed)
        full_text = " ".join(u["text"] for u in units)
        synonym_hits = find_synonym_skills(full_text)

        def descriptor(skill: str) -> str:
            related = " ".join(RELATED.get(skill, {}))
            phrases = " ".join(p for p, s in SYNONYM_PHRASES.items() if s == skill)
            return f"{skill} {related} {phrases}"

        explanations = []
        all_skills = list(dict.fromkeys([*required, *preferred]))
        vectors = (
            _tfidf_vectors([descriptor(s) for s in all_skills] + [u["text"] for u in units]) if units else []
        )
        skill_vector = {s: vectors[i] for i, s in enumerate(all_skills)}
        unit_vectors = vectors[len(all_skills) :]

        def evaluate(skill: str, kind: str) -> float:
            best = {"strength": 0.0, "match_type": "missing", "evidence": None, "section": None, "via": None}
            if skill in resume_skills:
                s = resume_skills[skill]
                best = {
                    "strength": 1.0,
                    "match_type": "exact",
                    "evidence": s.get("evidence_snippet"),
                    "section": "skills",
                    "via": s.get("matched_as"),
                }
            else:
                for ev_skill, targets in RELATED.items():
                    if ev_skill in resume_skills and skill in targets:
                        strength = targets[skill]
                        if strength > best["strength"]:
                            best = {
                                "strength": strength,
                                "match_type": "related_skill",
                                "evidence": resume_skills[ev_skill].get("evidence_snippet"),
                                "section": "skills",
                                "via": ev_skill,
                            }
                if skill in synonym_hits and 0.8 > best["strength"]:
                    phrase = synonym_hits[skill]
                    unit = next((u for u in units if phrase in u["text"].lower()), None)
                    best = {
                        "strength": 0.8,
                        "match_type": "synonym_phrase",
                        "evidence": unit["text"] if unit else phrase,
                        "section": unit["section"] if unit else None,
                        "via": phrase,
                    }
                if best["strength"] < 0.8 and units:
                    scores = [_cosine(skill_vector[skill], v) for v in unit_vectors]
                    idx = max(range(len(scores)), key=lambda i: scores[i])
                    if scores[idx] >= self.text_threshold:
                        strength = round(min(0.75, scores[idx]), 2)
                        if strength > best["strength"]:
                            best = {
                                "strength": strength,
                                "match_type": "text_similarity",
                                "evidence": units[idx]["text"],
                                "section": units[idx]["section"],
                                "via": f"tfidf {scores[idx]:.2f}",
                            }
            explanations.append({"skill": skill, "kind": kind, **best, "explanation": _explain(skill, best)})
            return best["strength"]

        def coverage(skills: list[str], kind: str) -> int:
            if not skills:
                return 100
            return round(100 * sum(evaluate(s, kind) for s in skills) / len(skills))

        return {
            "engine": self.engine,
            "semantic_required_coverage_percent": coverage(required, "required"),
            "semantic_preferred_coverage_percent": coverage(preferred, "preferred"),
            "match_explanations": explanations,
            "semantic_note": "Semantic coverage credits exact, related-skill, synonym and "
            "text-similarity evidence from your resume. It is an evidence indicator, "
            "not verified proficiency and not an employment probability.",
        }


def _explain(skill: str, best: dict) -> str:
    kind = best["match_type"]
    if kind == "exact":
        return f"{skill} is mentioned directly in your resume."
    if kind == "related_skill":
        return f"No direct {skill} mention, but related {best['via']} experience is evidenced."
    if kind == "synonym_phrase":
        return f"Your resume describes this as “{best['via']}”, which maps to {skill}."
    if kind == "text_similarity":
        return f"Resume text in {best['section']} is semantically similar to {skill}."
    return f"No resume evidence found for {skill}."
