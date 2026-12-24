"""Retrieval-augmented career assistant.

Embeddings are TF-IDF vectors (sparse dicts) by default — deterministic,
dependency-light and testable. The KnowledgeChunk.embedding column can hold
dense vectors from Sentence Transformers / pgvector in production without
changing the retrieval interface. Retrieval is strictly owner-scoped:
shared curated chunks (owner_id null) plus the requesting student's own.
Retrieved text is treated as data, never as instructions.
"""

import math
import re
import uuid
from collections import Counter

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models.entities import StudentProfile
from app.models.platform import (
    AssessmentAttempt,
    Interview,
    KnowledgeChunk,
    Project,
    Roadmap,
    StudentProject,
)
from app.services.catalogue import ensure_catalogue, skill_gap_report, student_evidence
from app.services.seed_data import CAREER_ROLES, TAXONOMY

STOP = {
    "the",
    "a",
    "an",
    "and",
    "or",
    "to",
    "of",
    "in",
    "for",
    "is",
    "are",
    "i",
    "my",
    "me",
    "what",
    "how",
    "should",
    "which",
    "with",
    "on",
    "do",
    "does",
    "can",
}


def tokenise(text: str) -> list[str]:
    return [t for t in re.findall(r"[a-z0-9+#.]+", text.lower()) if t not in STOP and len(t) > 1]


def embed(text: str) -> dict[str, float]:
    counts = Counter(tokenise(text))
    total = sum(counts.values()) or 1
    return {term: round(count / total, 6) for term, count in counts.items()}


def _cosine(a: dict, b: dict) -> float:
    if not a or not b:
        return 0.0
    dot = sum(v * b.get(k, 0.0) for k, v in a.items())
    norm = math.sqrt(sum(v * v for v in a.values())) * math.sqrt(sum(v * v for v in b.values()))
    return dot / norm if norm else 0.0


def _upsert_chunk(db: Session, owner_id, source_type: str, source_ref: str, title: str, content: str) -> None:
    chunk = db.scalar(
        select(KnowledgeChunk).where(
            KnowledgeChunk.owner_id == owner_id,
            KnowledgeChunk.source_type == source_type,
            KnowledgeChunk.source_ref == source_ref,
        )
    )
    if chunk is None:
        chunk = KnowledgeChunk(
            owner_id=owner_id, source_type=source_type, source_ref=source_ref, title=title, content=content
        )
        db.add(chunk)
    chunk.title, chunk.content, chunk.embedding = title, content, embed(title + " " + content)


_refresh_cache: dict[uuid.UUID, float] = {}
_REFRESH_TTL_SECONDS = 60.0


def refresh_knowledge(db: Session, user_id: uuid.UUID, force: bool = False) -> None:
    """(Re)index shared catalogue content and this student's own records.

    Cached per user for a short TTL so chat messages do not rewrite the
    knowledge base on every request.
    """
    import time

    now = time.monotonic()
    if not force and now - _refresh_cache.get(user_id, 0.0) < _REFRESH_TTL_SECONDS:
        return
    _refresh_cache[user_id] = now
    ensure_catalogue(db)
    if not db.scalar(select(KnowledgeChunk.id).where(KnowledgeChunk.owner_id.is_(None)).limit(1)):
        for role, (description, requirements, fundamentals) in CAREER_ROLES.items():
            skills_text = ", ".join(
                f"{s} (required {r:g}/10{' preferred' if pref else ''})" for s, r, pref, _w in requirements
            )
            _upsert_chunk(
                db,
                None,
                "career_role",
                role,
                f"{role} requirements",
                f"{role}: {description} Required skills: {skills_text}. "
                f"Fundamentals: {', '.join(fundamentals)}. These are editable "
                f"platform defaults, not universal hiring standards.",
            )
        for category, entries in TAXONOMY.items():
            for name, _aliases, title, url in entries:
                _upsert_chunk(
                    db,
                    None,
                    "learning_resource",
                    name,
                    f"{name} learning resource",
                    f"To learn {name} ({category}), start with the official resource "
                    f"'{title}' at {url}. Practise with exercises and verify progress "
                    f"with a SkillBridge assessment.",
                )
    profile = db.scalar(select(StudentProfile).where(StudentProfile.user_id == user_id))
    if profile:
        _upsert_chunk(
            db,
            user_id,
            "student_profile",
            "profile",
            "Your profile",
            f"Target role: {profile.primary_target_role}. Secondary roles: "
            f"{', '.join(profile.secondary_target_roles or [])}. Degree: {profile.degree}, "
            f"graduation {profile.graduation_year}. Weekly study hours: "
            f"{profile.weekly_study_hours}. Preferred domains: "
            f"{', '.join(profile.preferred_domains or [])}. Goals: {profile.preparation_goals}.",
        )
        role = profile.primary_target_role or "Software Developer"
        report = skill_gap_report(db, user_id, role)
        if report:
            gaps = "; ".join(i["explanation"] for i in report["priority_gaps"][:8])
            _upsert_chunk(
                db,
                user_id,
                "skill_gap",
                role,
                f"Your {role} skill-gap report",
                f"Verified coverage {report['weighted_coverage_percent']}%. {gaps}",
            )
    evidence = student_evidence(db, user_id)
    if evidence:
        lines = []
        for name, entry in sorted(evidence.items()):
            types = ", ".join(f"{e['type']} {e['proficiency']:g}/10" for e in entry["evidence"])
            lines.append(f"{name}: {types}")
        _upsert_chunk(
            db,
            user_id,
            "skill_evidence",
            "evidence",
            "Your skill evidence",
            "Skill evidence on record. " + "; ".join(lines),
        )
    attempts = db.scalars(
        select(AssessmentAttempt).where(
            AssessmentAttempt.user_id == user_id, AssessmentAttempt.status == "completed"
        )
    ).all()
    if attempts:
        lines = [f"{a.category}: {a.score_percent}% topic scores {a.topic_scores}" for a in attempts]
        _upsert_chunk(
            db,
            user_id,
            "assessments",
            "attempts",
            "Your assessment results",
            "Completed assessments. " + "; ".join(lines),
        )
    roadmap = db.scalar(select(Roadmap).where(Roadmap.user_id == user_id, Roadmap.status == "active"))
    if roadmap:
        _upsert_chunk(
            db,
            user_id,
            "roadmap",
            str(roadmap.id),
            "Your learning roadmap",
            f"Active roadmap for {roadmap.career_role} at {roadmap.weekly_hours} "
            f"hours/week. Summary: {roadmap.summary}",
        )
    interviews = db.scalars(
        select(Interview).where(Interview.user_id == user_id, Interview.status == "completed")
    ).all()
    if interviews:
        lines = [f"{i.category} ({i.difficulty}): {i.overall_score}/10" for i in interviews]
        _upsert_chunk(
            db,
            user_id,
            "interviews",
            "history",
            "Your interview history",
            "Completed mock interviews. " + "; ".join(lines),
        )
    projects = db.execute(
        select(StudentProject, Project)
        .join(Project, Project.id == StudentProject.project_id)
        .where(StudentProject.user_id == user_id)
    ).all()
    if projects:
        lines = [f"{p.title}: {sp.status} {sp.progress_percent}%" for sp, p in projects]
        _upsert_chunk(
            db, user_id, "projects", "mine", "Your projects", "Project activity. " + "; ".join(lines)
        )
    db.commit()


# Citations below this cosine relevance are noise (a single generic word
# such as "learn" matching every learning-resource chunk), not evidence.
MIN_RELEVANCE = 0.05


def retrieve(db: Session, user_id: uuid.UUID, query: str, limit: int = 5) -> list[dict]:
    refresh_knowledge(db, user_id)
    chunks = db.scalars(
        select(KnowledgeChunk).where(
            or_(KnowledgeChunk.owner_id.is_(None), KnowledgeChunk.owner_id == user_id)
        )
    ).all()
    # IDF weighting: terms present in most chunks ("learn", "resource",
    # "assessment", "verify") carry almost no signal about which chunk is
    # relevant; without IDF they produced arbitrary, noisy citations.
    doc_freq: Counter = Counter()
    for chunk in chunks:
        doc_freq.update((chunk.embedding or {}).keys())
    total = len(chunks)

    def idf(term: str) -> float:
        return math.log((total + 1) / (doc_freq.get(term, 0) + 1)) + 1

    query_vector = {term: value * idf(term) for term, value in embed(query).items()}
    scored = []
    for chunk in chunks:
        chunk_vector = {term: value * idf(term) for term, value in (chunk.embedding or {}).items()}
        score = _cosine(query_vector, chunk_vector)
        # Small boost for the student's own records on personal questions.
        if chunk.owner_id == user_id and any(
            w in query.lower() for w in ("my", "i ", "me", "next", "why", "missing")
        ):
            score *= 1.25
        if score >= MIN_RELEVANCE:
            scored.append((score, chunk))
    scored.sort(key=lambda x: -x[0])
    if scored:
        # Prune the weak tail relative to the best match, and never cite
        # the same source twice.
        floor = max(MIN_RELEVANCE, 0.35 * scored[0][0])
        seen: set = set()
        pruned = []
        for score, chunk in scored:
            key = (chunk.source_type, chunk.source_ref, chunk.title)
            if score >= floor and key not in seen:
                seen.add(key)
                pruned.append((score, chunk))
        scored = pruned
    return [
        {
            "title": c.title,
            "source_type": c.source_type,
            "source_ref": c.source_ref,
            "content": c.content,
            "relevance": round(score, 4),
            "personal": c.owner_id is not None,
        }
        for score, c in scored[:limit]
    ]


def answer_question(db: Session, user_id: uuid.UUID, question: str) -> dict:
    """Grounded answer composed deterministically from retrieved records,
    with citations. Local engine only — no external AI calls."""

    sources = retrieve(db, user_id, question)
    if not sources:
        return {
            "answer": "I could not find relevant information in your records or the "
            "career catalogue for that question. Try asking about your target "
            "role, skill gaps, assessments, roadmap or projects.",
            "citations": [],
            "grounded": False,
        }
    personal = [s for s in sources if s["personal"]]
    shared = [s for s in sources if not s["personal"]]
    parts = []
    if personal:
        parts.append(
            "From your own records: "
            + " ".join(f"{s['content']} [{sources.index(s) + 1}]" for s in personal[:2])
        )
    if shared:
        parts.append(
            "From the career catalogue: "
            + " ".join(f"{s['content']} [{sources.index(s) + 1}]" for s in shared[:2])
        )
    answer = "\n\n".join(parts)
    engine = "local-grounded-retrieval"
    return {
        "answer": answer,
        "citations": [
            {
                "index": i + 1,
                "title": s["title"],
                "source_type": s["source_type"],
                "source_ref": s["source_ref"],
                "relevance": s["relevance"],
                "personal": s["personal"],
            }
            for i, s in enumerate(sources)
        ],
        "grounded": True,
        "engine": engine,
        "note": "Personal citations come from your records; catalogue citations are "
        "general guidance. No other student's data is ever retrieved. Guidance "
        "only: nothing here guarantees a job, placement, interview, internship "
        "or admission.",
    }


def retrieve_citations(db: Session, user_id: uuid.UUID, question: str, limit: int = 5) -> list[dict]:
    """Owner-scoped local TF-IDF citations only.

    No external inference call is made and no student context leaves the
    process; used by the Career Mentor to keep its strict zero-cost
    guarantee regardless of any optional provider configuration.
    """
    return [
        {
            "index": i + 1,
            "title": s["title"],
            "source_type": s["source_type"],
            "source_ref": s["source_ref"],
            "relevance": s["relevance"],
            "personal": s["personal"],
        }
        for i, s in enumerate(retrieve(db, user_id, question, limit=limit))
    ]
