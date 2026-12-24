"""Zero-cost deterministic NLP intelligence (AI Phases 2-6).

Engine label: ``local-deterministic-nlp``. No neural model, no external
service, no API key. Recommendations are explainable rankings over the
student's authorised records; heuristics never create verified
proficiency — the deterministic gap engine remains authoritative.
"""

import uuid
from collections import Counter

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.entities import StudentProfile, User
from app.models.platform import (
    AssessmentAttempt,
    Interview,
    Project,
    Resume,
    Roadmap,
    RoadmapTask,
    StudentProject,
)
from app.services.catalogue import skill_gap_report, student_evidence
from app.services.rag import retrieve_citations

ENGINE = "local-deterministic-nlp"

MENTOR_DISCLAIMER = (
    "Guidance only, based on your SkillBridge records: this does not "
    "guarantee a job, placement, interview, internship or admission, and "
    "coverage/readiness figures are preparation indicators, not "
    "employment probabilities."
)


def _profile(db: Session, user_id: uuid.UUID) -> StudentProfile | None:
    return db.scalar(select(StudentProfile).where(StudentProfile.user_id == user_id))


def _blocked_ids(db: Session, user_id: uuid.UUID) -> set:
    """Users blocked in either direction — hidden from each other everywhere."""
    from app.models.ecosystem import Block

    blocked = set()
    for r in db.scalars(select(Block).where((Block.blocker_id == user_id) | (Block.blocked_id == user_id))):
        blocked.add(r.blocked_id if r.blocker_id == user_id else r.blocker_id)
    return blocked


def target_role(db: Session, user_id: uuid.UUID) -> str:
    profile = _profile(db, user_id)
    if profile:
        if profile.primary_target_role:
            return profile.primary_target_role
        if profile.target_roles:
            return profile.target_roles[0]
    return "Software Developer"


def mentor_context(db: Session, user: User) -> dict:
    """Authorised facts about one student, provenance-labelled."""
    profile = _profile(db, user.id)
    role = target_role(db, user.id)
    evidence = student_evidence(db, user.id)
    verified = {
        name: e["verified_proficiency"]
        for name, e in evidence.items()
        if e.get("verified_proficiency") is not None
    }
    mentioned = sorted(
        name for name, e in evidence.items() if any(ev["type"] == "RESUME_MENTIONED" for ev in e["evidence"])
    )
    report = skill_gap_report(db, user.id, role, evidence=evidence)
    attempts = db.scalars(
        select(AssessmentAttempt)
        .where(AssessmentAttempt.user_id == user.id, AssessmentAttempt.status == "completed")
        .order_by(AssessmentAttempt.completed_at.desc())
        .limit(10)
    ).all()
    interviews = db.scalars(
        select(Interview)
        .where(Interview.user_id == user.id, Interview.overall_score.is_not(None))
        .order_by(Interview.completed_at.desc())
        .limit(10)
    ).all()
    roadmap = db.scalar(
        select(Roadmap)
        .where(Roadmap.user_id == user.id, Roadmap.status == "active")
        .order_by(Roadmap.created_at.desc())
    )
    tasks = (
        db.scalars(select(RoadmapTask).where(RoadmapTask.roadmap_id == roadmap.id)).all() if roadmap else []
    )
    resume = db.scalar(
        select(Resume)
        .where(Resume.user_id == user.id, Resume.is_active.is_(True))
        .order_by(Resume.created_at.desc())
    )
    return {
        "engine": ENGINE,
        "target_role": role,
        "weekly_hours": (profile.weekly_study_hours if profile else None) or 6,
        "verified_facts": {
            "verified_skills": verified,
            "coverage_percent": (report or {}).get("weighted_coverage_percent"),
            "assessments_completed": len(attempts),
            "latest_assessment_score": attempts[0].score_percent if attempts else None,
            "interviews_completed": len(interviews),
            "latest_interview_score": interviews[0].overall_score if interviews else None,
            "roadmap_tasks_done": sum(1 for t in tasks if t.status == "completed"),
            "roadmap_tasks_total": len(tasks),
        },
        "resume_mentioned_skills": mentioned,
        "has_resume": resume is not None,
        "priority_gaps": (report or {}).get("priority_gaps", [])[:6],
        "strengths": (report or {}).get("strengths", []),
        "provenance_note": "Verified facts come from assessments; resume-mentioned "
        "skills are unverified; recommendations are inferences from those records.",
    }


def _project_recommendations(db: Session, user_id: uuid.UUID, gaps: list[dict], limit: int = 3):
    gap_skills = {g["skill"]: g["priority_score"] for g in gaps}
    done = {
        sp.project_id
        for sp in db.scalars(
            select(StudentProject).where(
                StudentProject.user_id == user_id, StudentProject.status == "completed"
            )
        )
    }
    scored = []
    for project in db.scalars(select(Project)):
        overlap = [s for s in (project.required_skills or []) if s in gap_skills]
        score = sum(gap_skills[s] for s in overlap)
        if score > 0 and project.id not in done:
            scored.append((score, project, overlap))
    scored.sort(key=lambda x: -x[0])
    return [
        {
            "id": str(p.id),
            "title": p.title,
            "difficulty": p.difficulty,
            "gap_skills_addressed": overlap,
            "reason": f"Practises your {', '.join(overlap)} gap(s); completion records "
            "project evidence, not verified proficiency.",
        }
        for _s, p, overlap in scored[:limit]
    ]


def mentor_plan(db: Session, user: User) -> dict:
    ctx = mentor_context(db, user)
    gaps = ctx["priority_gaps"]
    hours = max(2, min(20, ctx["weekly_hours"]))
    plan = []
    for i, gap in enumerate(gaps[:3]):
        plan.append(
            {
                "day": ["Mon-Tue", "Wed-Thu", "Fri-Sat"][i],
                "focus_skill": gap["skill"],
                "hours": round(hours / 3, 1),
                "action": (
                    f"Study {gap['skill']} ({gap['resource_title']}), then take a "
                    f"{gap['skill']} assessment to verify progress."
                    if gap["status"] == "not_verified" and gap.get("assessment_available", True)
                    else f"Study {gap['skill']} ({gap['resource_title']}). No "
                    f"{gap['skill']} assessment is available on SkillBridge yet, "
                    "so it cannot be assessment-verified for now."
                    if gap["status"] == "not_verified"
                    else f"Close the {gap['gap']:g}-point {gap['skill']} gap, then reassess."
                ),
                "why": gap["explanation"],
            }
        )
    if not plan:
        plan.append(
            {
                "day": "This week",
                "focus_skill": None,
                "hours": hours,
                "action": "No priority gaps for your target role — do a mock interview "
                "and a portfolio project to consolidate.",
                "why": "Verified coverage meets current requirements.",
            }
        )
    return {
        **ctx,
        "weekly_plan": plan,
        "project_recommendations": _project_recommendations(db, user.id, gaps),
        "next_actions": [p["action"] for p in plan],
        "disclaimer": MENTOR_DISCLAIMER,
    }


_INTENTS = [
    ("guarantee", ("guarantee", "guaranteed", "promise", "promised", "assured", "surely get")),
    ("gap", ("missing", "gap", "gaps", "weak", "lacking", "improve", "learn next", "study next")),
    ("project", ("project", "projects", "build", "portfolio")),
    ("plan", ("plan", "weekly", "week", "schedule", "routine")),
    ("interview", ("interview", "interviews", "mock")),
    ("career", ("career", "role", "path", "job", "placement", "placed")),
    ("resume", ("resume", "cv")),
]


def _detect_intent(q: str) -> str:
    """Word-boundary, scored intent detection.

    Substring matching misrouted questions ("next" inside "Next.js"
    triggered the weekly plan; "build" inside unrelated words triggered
    projects). Intents are scored by matched keyword count; declaration
    order breaks ties, with guarantee questions always answered first.
    """
    import re

    best, best_score = "general", 0
    for name, words in _INTENTS:
        score = sum(1 for w in words if re.search(rf"(?<![a-z0-9]){re.escape(w)}(?![a-z0-9])", q))
        if name == "guarantee" and score:
            return "guarantee"
        if score > best_score:
            best, best_score = name, score
    return best


def mentor_answer(db: Session, user: User, question: str, history: list[str] | None = None) -> dict:
    """Intent-routed, fact-grounded answer; RAG citations appended."""
    ctx = mentor_context(db, user)
    q = question.lower()
    # Context awareness: follow-ups inherit the last intent-bearing turn.
    if len(q.split()) <= 4 and history:
        q = (history[-1] + " " + q).lower()
    intent = _detect_intent(q)
    gaps = ctx["priority_gaps"]
    facts = ctx["verified_facts"]
    # Skill-specific questions ("How do I learn Python?") get a
    # skill-specific answer from the student's own gap/verified records
    # instead of the generic summary.
    import re as _re

    known_skills = (
        [g["skill"] for g in gaps]
        + [s["skill"] for s in ctx["strengths"]]
        + sorted(facts["verified_skills"])
        + ctx["resume_mentioned_skills"]
    )
    focus_skill = next(
        (
            s
            for s in dict.fromkeys(known_skills)
            if _re.search(rf"(?<![a-z0-9+#.]){_re.escape(s.lower())}(?![a-z0-9+#])", q)
        ),
        None,
    )
    if intent == "guarantee":
        answer = (
            "No — SkillBridge cannot guarantee a job, placement, interview, "
            "internship or admission, and no score here is an employment "
            f"probability. For {ctx['target_role']}, your verified coverage is "
            f"{facts['coverage_percent']}% (a preparation indicator). Closing "
            "your priority gaps and verifying skills with assessments is the "
            "honest progress available; hiring decisions are made by employers."
        )
    elif focus_skill and intent in ("general", "gap", "career"):
        gap = next((g for g in gaps if g["skill"] == focus_skill), None)
        verified = facts["verified_skills"].get(focus_skill)
        if gap:
            answer = f"{focus_skill} for {ctx['target_role']}: {gap['explanation']}"
            if gap.get("resource_title"):
                answer += f" Start with: {gap['resource_title']}."
        elif verified is not None:
            answer = (
                f"{focus_skill} is assessment-verified at {verified:g}/10 and "
                f"meets your {ctx['target_role']} requirement. Keep it fresh "
                "with a project or mock interview."
            )
        else:
            answer = (
                f"{focus_skill} is mentioned in your records but not "
                "assessment-verified; mentioned is not verified. Verify it "
                "with an assessment if one is available for that skill."
            )
        intent = "skill"
    elif intent == "gap" and gaps:
        lines = [f"For {ctx['target_role']}, your top verified-evidence gaps are:"]
        lines += [f"- {g['skill']}: {g['explanation']}" for g in gaps[:4]]
        if ctx["resume_mentioned_skills"]:
            lines.append(
                "Your resume mentions "
                + ", ".join(ctx["resume_mentioned_skills"][:6])
                + " — mentioned is not verified; assessments verify proficiency."
            )
        answer = "\n".join(lines)
    elif intent == "project":
        recs = _project_recommendations(db, user.id, gaps)
        answer = (
            "Projects matched to your gaps:\n" + "\n".join(f"- {r['title']}: {r['reason']}" for r in recs)
            if recs
            else "No catalogue project matches your current gaps; pick a collaboration "
            "project needing your verified skills instead."
        )
    elif intent == "plan":
        plan = mentor_plan(db, user)["weekly_plan"]
        answer = f"A {ctx['weekly_hours']}h/week plan for {ctx['target_role']}:\n" + "\n".join(
            f"- {p['day']} ({p['hours']}h): {p['action']}" for p in plan
        )
    elif intent == "interview":
        score = facts["latest_interview_score"]
        focus = gaps[0]["skill"] if gaps else "your strongest verified skill"
        answer = (
            f"You have completed {facts['interviews_completed']} scored interview(s)"
            + (f", latest {score:g}/10. " if score is not None else ". ")
            + f"Next, practise {focus} questions and explain trade-offs aloud; "
            "interview evidence is recorded separately and never verifies proficiency."
        )
    elif intent == "resume":
        answer = (
            "Your active resume mentions: "
            + (", ".join(ctx["resume_mentioned_skills"]) or "no taxonomy skills yet")
            + ". Verified skills: "
            + (", ".join(sorted(facts["verified_skills"])) or "none yet")
            + ". Align resume bullets to your target role and verify claimed skills "
            "with assessments."
            if ctx["has_resume"]
            else "No active resume yet — upload one so I can compare mentioned skills "
            "against your verified evidence."
        )
    elif intent == "career":
        answer = (
            f"Target role: {ctx['target_role']}. Verified coverage is "
            f"{facts['coverage_percent']}% (preparation indicator, not a job "
            "probability). Strengths: "
            + (", ".join(s["skill"] for s in ctx["strengths"]) or "none verified yet")
            + ". Closing the priority gaps below is the fastest honest progress."
        )
    else:
        answer = (
            f"Based on your records for {ctx['target_role']}: verified coverage "
            f"{facts['coverage_percent']}%, {facts['assessments_completed']} assessment(s), "
            f"{facts['roadmap_tasks_done']}/{facts['roadmap_tasks_total']} roadmap tasks done. "
            "Ask me about gaps, projects, a weekly plan, interviews or your resume."
        )
    # Strict zero-cost: local owner-scoped retrieval for citations only;
    # no external inference call, no student context leaves the process.
    citations = retrieve_citations(db, user.id, question, limit=3)
    return {
        "answer": f"{answer}\n\n{MENTOR_DISCLAIMER}",
        "intent": intent,
        "engine": ENGINE,
        "citations": citations,
        "verified_facts": facts,
        "resume_mentioned_skills": ctx["resume_mentioned_skills"],
        "priority_gaps": gaps[:4],
        "note": ctx["provenance_note"],
        "disclaimer": MENTOR_DISCLAIMER,
    }


# --------------------------------------------------------------- Phase 3
_CONCEPT_SYNONYMS = {
    "caching": ["cache", "redis", "in-memory"],
    "scalability": ["scale", "horizontal", "load balancer", "sharding"],
    "database": ["sql", "postgres", "mysql", "table", "index"],
    "authentication": ["login", "jwt", "token", "session"],
    "complexity": ["big o", "time complexity", "o(n", "log n"],
    "testing": ["unit test", "integration test", "test case"],
    "api": ["endpoint", "rest", "http"],
    "state": ["usestate", "redux", "context"],
    "performance": ["optimise", "optimize", "latency", "profiling"],
    "security": ["encryption", "hashing", "xss", "csrf", "injection"],
}


_STOPWORDS = {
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
    "we",
    "you",
    "it",
    "this",
    "that",
    "with",
    "on",
    "as",
    "at",
    "by",
    "be",
    "so",
    "if",
    "then",
    "first",
    "because",
    "example",
    "instance",
    "would",
    "use",
    "using",
    "used",
}


def evaluate_answer_semantic(concepts: list[str], answer: str) -> dict:
    """Explainable rubric scoring, resistant to keyword stuffing.

    A concept is credited only when it (or a synonym) appears in a
    positive, non-negated clause with explanatory context around it —
    naming or repeating keywords is not coverage. Repetition is
    penalised via lexical diversity, explanation quality is based on
    distinct content and reasoning markers (not raw word count), and
    coverage is counted once in the overall score. Concept presence
    indicates coverage, not proof of understanding; interview evidence
    never creates assessment-verified proficiency.
    """
    import re

    from app.services.semantic import mention_context

    lowered = answer.lower()
    tokens = re.findall(r"[a-z0-9+#.]+", lowered)
    content = [t for t in tokens if t not in _STOPWORDS and len(t) > 2]
    unique_content = set(content)
    diversity = len(unique_content) / len(content) if content else 0.0
    sentences = [s for s in re.split(r"[.!?\n]+", lowered) if s.strip()]

    # Near-duplicate sentences (digits stripped, so "word1 … word2 …"
    # template stuffing collapses) count once for scoring and flag
    # repetition even when numbered filler inflates lexical diversity.
    def _normalised(sentence: str) -> str:
        return " ".join(re.sub(r"\d+", "", t) for t in re.findall(r"[a-z0-9+#.]+", sentence))

    unique_sentences = list(dict.fromkeys(_normalised(s) for s in sentences))
    duplicate_ratio = 1 - len(unique_sentences) / len(sentences) if sentences else 0.0
    repetition_detected = (len(content) >= 20 and diversity < 0.45) or (
        len(sentences) >= 4 and duplicate_ratio >= 0.5
    )
    deduped_text = ". ".join(unique_sentences)
    deduped_content = {
        re.sub(r"\d+", "", t)
        for t in re.findall(r"[a-z0-9+#.]+", deduped_text)
        if t not in _STOPWORDS and len(t) > 2
    }

    def concept_terms(concept: str) -> list[str]:
        c = concept.lower()
        return [c, *_CONCEPT_SYNONYMS.get(c, [])]

    def term_pattern(term: str) -> str:
        # Word-boundary matching: "state" inside "statement" or "api"
        # inside "rapid" is not a mention. A simple plural is allowed
        # ("indexes", "tables", "apis").
        plural = "(?:e?s)?" if term and term[-1].isalpha() else ""
        return rf"(?<![a-z0-9]){re.escape(term)}{plural}(?![a-z0-9])"

    matched, missing, negated, via = [], [], [], {}
    for concept in concepts:
        credited = None
        saw_negated = False
        for term in concept_terms(concept):
            for m in re.finditer(term_pattern(term), lowered):
                context = mention_context(answer, m.start(), m.end())
                if context == "negated":
                    saw_negated = True
                    continue
                # Explanatory context: distinct non-concept content words
                # in the same sentence. A bare keyword list earns nothing.
                sent_start = max(lowered.rfind(c, 0, m.start()) for c in ".!?\n") + 1
                sent_end_candidates = [lowered.find(c, m.end()) for c in ".!?\n"]
                sent_end = min([c for c in sent_end_candidates if c != -1], default=len(lowered))
                sentence = lowered[sent_start:sent_end]
                sent_words = {
                    t for t in re.findall(r"[a-z0-9+#.]+", sentence) if t not in _STOPWORDS and len(t) > 2
                }
                # Rubric concept names do not count as explanatory context:
                # listing every keyword in one breath earns no credit.
                # (Synonym words do count: "Redis cache", "indexed Postgres
                # tables" are genuine explanation, not name-dropping.)
                concept_words = set(re.findall(r"[a-z0-9+#.]+", " ".join(concepts)))
                # A sentence naming several rubric concepts at once must
                # explain proportionally more: >=3 distinct non-concept
                # words per concept it claims to cover, so one stuffed
                # keyword-salad sentence cannot credit the whole rubric.
                concepts_in_sentence = sum(
                    1 for c in concepts if any(re.search(term_pattern(t), sentence) for t in concept_terms(c))
                )
                if len(sent_words - concept_words) >= 3 * max(1, concepts_in_sentence):
                    credited = "exact" if term == concept.lower() else f"synonym:{term}"
                    break
            if credited:
                break
        if credited:
            matched.append(concept)
            via[concept] = credited
        else:
            missing.append(concept)
            if saw_negated:
                negated.append(concept)

    coverage = round(10 * len(matched) / len(concepts), 1) if concepts else 5.0
    # Explanation quality: distinct content, sentence development and
    # reasoning markers — repetition adds nothing.
    markers = sum(
        1
        for w in (
            "because",
            "example",
            "for instance",
            "trade-off",
            "tradeoff",
            "however",
            "therefore",
            "so that",
            "when",
            "if",
        )
        if re.search(term_pattern(w), deduped_text)
    )
    explanation = min(
        10.0,
        0.12 * len(deduped_content) + 0.8 * min(len(unique_sentences), 5) + 0.7 * min(markers, 4),
    )
    if repetition_detected:
        explanation *= min(diversity, 0.45) / 0.45
    explanation = round(explanation, 1)
    structure = 8.0 if markers >= 2 and len(unique_sentences) >= 2 else 6.0 if markers >= 1 else 4.0
    if repetition_detected:
        structure = min(structure, 3.0)
    # Stuffed/repeated answers must not show perfect subscores: coverage-
    # derived subscores are capped with the overall score (QA 2026-12-24:
    # repetition flagged yet technical_correctness/completeness were 10.0).
    subscore_coverage = min(coverage, 4.0) if repetition_detected else coverage
    # Coverage counted once.
    overall = round(0.55 * subscore_coverage + 0.25 * explanation + 0.20 * structure, 1)
    if repetition_detected:
        overall = min(overall, 4.0)
    if negated and not matched:
        overall = min(overall, 3.0)
    follow_ups = [
        f"You didn't demonstrate {m} — how would {m} change your answer in production?" for m in missing[:2]
    ] or ["Good coverage — now explain the main trade-off and when you would choose differently."]
    suggestions = []
    if missing:
        suggestions.append(f"Explain these concepts in context, not just by name: {', '.join(missing)}.")
    if negated:
        suggestions.append(
            "Negated mentions (" + ", ".join(negated) + ") earn no credit; "
            "explain when and why you would use each concept."
        )
    if repetition_detected:
        suggestions.append(
            "Repeated keywords were detected and discounted; write distinct "
            "sentences explaining how each concept works."
        )
    if len(deduped_content) < 25:
        suggestions.append("Expand with a concrete example and the reasoning behind each choice.")
    if structure < 8:
        suggestions.append("Structure: define, explain how it works, give an example, state trade-offs.")
    return {
        "engine": ENGINE,
        "overall": overall,
        "technical_correctness": subscore_coverage,
        "explanation_quality": explanation,
        "problem_solving_approach": structure,
        "communication_clarity": structure,
        "completeness": subscore_coverage,
        "matched_concepts": matched,
        "matched_via": via,
        "missing_concepts": missing,
        "negated_concepts": negated,
        "repetition_detected": repetition_detected,
        "lexical_diversity": round(diversity, 2),
        "follow_up_questions": follow_ups,
        "improvement_suggestions": suggestions,
        "feedback": (
            "Strong coverage of the expected concepts, explained in context."
            if not missing and not repetition_detected
            else f"Cover these points next time: {', '.join(missing)}."
            if missing
            else "Concepts were named but repetition was discounted; explain each one."
        ),
        "next_steps": "Practise the follow-up questions, then retry at the same difficulty.",
        "rubric_note": "Explainable rubric scoring: concepts earn credit only when "
        "explained in a positive clause; keyword repetition and negated mentions "
        "earn none. Concept presence indicates coverage, not proof of "
        "understanding. Interview evidence never creates assessment-verified "
        "proficiency.",
    }


def interview_coach(db: Session, user: User) -> dict:
    rows = db.scalars(
        select(Interview)
        .where(Interview.user_id == user.id, Interview.overall_score.is_not(None))
        .order_by(Interview.completed_at.desc())
        .limit(20)
    ).all()
    by_cat: dict[str, list[float]] = {}
    weak: Counter = Counter()
    from app.models.platform import InterviewQuestion

    for r in rows:
        by_cat.setdefault(r.category, []).append(r.overall_score)
        for q in db.scalars(select(InterviewQuestion).where(InterviewQuestion.interview_id == r.id)):
            for m in (q.evaluation or {}).get("missing_concepts", []):
                weak[m] += 1
    topics = [
        {"category": c, "sessions": len(v), "average_score": round(sum(v) / len(v), 1), "latest_score": v[0]}
        for c, v in sorted(by_cat.items(), key=lambda kv: sum(kv[1]) / len(kv[1]))
    ]
    plan = [
        {
            "focus": t["category"],
            "action": f"Two {t['category']} mock sessions this week; average is {t['average_score']}/10.",
            "why": "Lowest-scoring interview category.",
        }
        for t in topics[:2]
    ] + [
        {
            "focus": concept,
            "action": f"Revise {concept} and answer one question aloud covering it.",
            "why": f"Missed in {count} evaluated answer(s).",
        }
        for concept, count in weak.most_common(3)
    ]
    return {
        "engine": ENGINE,
        "sessions": len(rows),
        "topic_performance": topics,
        "weak_concepts": [{"concept": c, "times_missed": n} for c, n in weak.most_common(5)],
        "preparation_plan": plan,
        "note": "Rubric-based tracking; interview scores are preparation indicators.",
    }


# --------------------------------------------------------------- Phase 4
def teammate_recommendations(
    db: Session, user: User, needed_skills: list[str] | None = None, limit: int = 10
) -> dict:
    """Complementary-skill matching over public profiles only.

    Respects blocks, private profiles and existing connections; verified
    skills only count as complementary strengths. Daily rotation avoids
    repeatedly surfacing the same people at equal scores.
    """
    import datetime
    import hashlib

    from app.models.ecosystem import Block, Connection
    from app.models.entities import Institution, InstitutionMembership, Role
    from app.services.catalogue import student_evidence_bulk

    ctx = mentor_context(db, user)
    gaps = {g["skill"] for g in ctx["priority_gaps"]}
    wanted = set(needed_skills or []) | gaps
    my_profile = _profile(db, user.id)
    my_interests = {i.lower() for i in (my_profile.learning_interests or [])} if my_profile else set()
    blocked = set()
    for r in db.scalars(select(Block).where((Block.blocker_id == user.id) | (Block.blocked_id == user.id))):
        blocked.add(r.blocked_id if r.blocker_id == user.id else r.blocker_id)
    connected = set()
    for r in db.scalars(
        select(Connection).where(
            (Connection.requester_id == user.id) | (Connection.addressee_id == user.id),
            Connection.status == "accepted",
        )
    ):
        connected.add(r.addressee_id if r.requester_id == user.id else r.requester_id)
    candidates = db.scalars(
        select(User).where(User.role == Role.student, User.id != user.id, User.is_active.is_(True)).limit(500)
    ).all()
    profiles = {
        p.user_id: p
        for p in db.scalars(
            select(StudentProfile).where(
                StudentProfile.user_id.in_([c.id for c in candidates] or [user.id]),
                StudentProfile.is_public.is_(True),
            )
        )
    }
    evidence = student_evidence_bulk(db, [c.id for c in candidates if c.id in profiles])
    day = datetime.date.today().isoformat()
    scored = []
    for cand in candidates:
        if cand.id in blocked or cand.id in connected or cand.id not in profiles:
            continue
        profile = profiles[cand.id]
        if not (profile.visibility or {}).get("skills", True):
            continue
        verified = {
            n: e["verified_proficiency"]
            for n, e in evidence.get(cand.id, {}).items()
            if e.get("verified_proficiency") is not None
        }
        complementary = sorted(set(verified) & wanted)
        shared_interests = sorted(
            {i for i in (profile.learning_interests or []) if i.lower() in my_interests}
        )
        score = 3.0 * len(complementary) + len(shared_interests)
        reasons = []
        if complementary:
            reasons.append(
                "Verified strength in " + ", ".join(complementary) + " — complementary to your gaps/needs."
            )
        if shared_interests:
            reasons.append("Shared interests: " + ", ".join(shared_interests))
        if profile.availability and "project" in profile.availability.lower():
            score += 1
            reasons.append("Open to project collaboration.")
        if ctx["target_role"] in (profile.target_roles or []):
            score += 1
            reasons.append(f"Same target role: {ctx['target_role']}.")
        if score <= 0:
            continue
        membership = db.scalar(select(InstitutionMembership).where(InstitutionMembership.user_id == cand.id))
        college = None
        if membership:
            inst = db.get(Institution, membership.institution_id)
            college = inst.name if inst else None
        jitter = int(hashlib.sha256(f"{day}:{cand.id}".encode()).hexdigest()[:4], 16) / 65535
        scored.append(
            (
                score + jitter * 0.4,
                {
                    "user_id": str(cand.id),
                    "name": profile.display_name or cand.full_name,
                    "college": college,
                    "availability": profile.availability,
                    "complementary_verified_skills": complementary,
                    "shared_interests": shared_interests,
                    "score": round(score, 1),
                    "reasons": reasons,
                },
            )
        )
    scored.sort(key=lambda x: -x[0])
    return {
        "engine": ENGINE,
        "wanted_skills": sorted(wanted),
        "teammates": [item for _s, item in scored[:limit]],
        "note": "Public profiles only; blocks, private profiles and existing "
        "connections excluded. No private data is exposed.",
    }


def project_team_recommendations(db: Session, user: User, project_id: uuid.UUID) -> dict | None:
    from app.models.ecosystem import CollabProject, ProjectMember

    project = db.get(CollabProject, project_id)
    if not project or project.owner_id != user.id:
        return None
    members = {
        m.user_id for m in db.scalars(select(ProjectMember).where(ProjectMember.project_id == project.id))
    }
    result = teammate_recommendations(db, user, needed_skills=list(project.required_skills or []), limit=20)
    result["teammates"] = [t for t in result["teammates"] if uuid.UUID(t["user_id"]) not in members][:10]
    result["project"] = {"id": str(project.id), "title": project.title, "roles_needed": project.roles_needed}
    return result


# --------------------------------------------------------------- Phase 5
def adaptive_learning(db: Session, user: User) -> dict:
    """Weak topics, spaced repetition, neglected goals, roadmap adaptation.

    Computed from history; never lowers verified proficiency or edits
    historical results.
    """
    import datetime

    from app.models.ecosystem import WeeklyGoal

    ctx = mentor_context(db, user)
    attempts = db.scalars(
        select(AssessmentAttempt)
        .where(AssessmentAttempt.user_id == user.id, AssessmentAttempt.status == "completed")
        .order_by(AssessmentAttempt.completed_at.asc())
    ).all()
    # Scale separation: topic_scores are proficiency 0-10, while the
    # category score_percent is 0-100. Topic history is normalised to
    # percent (x10); the category percent is NOT merged in (it double-
    # counted topics sharing the category name and mixed scales).
    topic_history: dict[str, list[dict]] = {}
    for a in attempts:
        topics = a.topic_scores or {}
        for topic, score in topics.items():
            try:
                percent = max(0.0, min(10.0, float(score))) * 10
            except (TypeError, ValueError):
                continue
            topic_history.setdefault(topic, []).append({"score": percent, "date": a.completed_at})
        if not topics and a.score_percent is not None:
            # Legacy attempts without topic breakdown: category percent is
            # the only signal, already on the 0-100 scale.
            topic_history.setdefault(a.category, []).append(
                {"score": float(a.score_percent), "date": a.completed_at}
            )
    today = datetime.datetime.now(datetime.UTC)
    weak, schedule = [], []
    for topic, hist in topic_history.items():
        latest = hist[-1]["score"]
        first = hist[0]["score"]
        if latest < 70:
            weak.append(
                {
                    "topic": topic,
                    "latest_score": latest,
                    "attempts": len(hist),
                    "improvement": round(latest - first, 1),
                }
            )
        # Spaced repetition: interval grows with score (1/3/7/14/30 days).
        interval = 1 if latest < 50 else 3 if latest < 70 else 7 if latest < 85 else 14 if latest < 95 else 30
        last_date = hist[-1]["date"]
        if last_date and last_date.tzinfo is None:
            last_date = last_date.replace(tzinfo=datetime.UTC)
        due = (last_date + datetime.timedelta(days=interval)) if last_date else today
        schedule.append(
            {
                "topic": topic,
                "interval_days": interval,
                "due_date": due.date().isoformat(),
                "overdue": due <= today,
                "reason": f"Latest score {latest:g}% → review in {interval} day(s) before reassessment.",
            }
        )
    weak.sort(key=lambda w: w["latest_score"])
    schedule.sort(key=lambda s: s["due_date"])
    goals = db.scalars(
        select(WeeklyGoal)
        .where(WeeklyGoal.user_id == user.id)
        .order_by(WeeklyGoal.week_start.desc())
        .limit(10)
    ).all()
    neglected = [
        {
            "title": g.title,
            "progress": f"{g.progress_count}/{g.target_count}",
            "week_start": str(g.week_start),
            "suggestion": "Break this goal into one 25-minute session today or rescope it.",
        }
        for g in goals
        if g.target_count and g.progress_count / g.target_count < 0.5
    ]
    facts = ctx["verified_facts"]
    adaptation = (
        "Roadmap pace is healthy; keep current weekly hours."
        if facts["roadmap_tasks_total"] and facts["roadmap_tasks_done"] / facts["roadmap_tasks_total"] >= 0.5
        else "Roadmap completion is behind; focus on the single top gap this week and reduce parallel topics."
        if facts["roadmap_tasks_total"]
        else "No active roadmap; generate one from your priority gaps."
    )
    return {
        "engine": ENGINE,
        "weak_topics": weak[:8],
        "revise_next": weak[0] if weak else None,
        "spaced_repetition": schedule[:10],
        "neglected_goals": neglected,
        "roadmap_adaptation": adaptation,
        "project_recommendations": _project_recommendations(db, user.id, ctx["priority_gaps"]),
        "improvement": [
            {
                "topic": t,
                "from": h[0]["score"],
                "to": h[-1]["score"],
                "change": round(h[-1]["score"] - h[0]["score"], 1),
            }
            for t, h in topic_history.items()
            if len(h) > 1
        ],
        "note": "Recommendations only; verified proficiency and history are never modified.",
    }


# --------------------------------------------------------------- Phase 6
def suggest_tags(title: str, body: str) -> list[str]:
    from app.services.resume import find_skills
    from app.services.semantic import SYNONYM_PHRASES

    text = f"{title} {body}"
    tags = [s["skill"] for s in find_skills(text, exclude_non_evidence=False)]
    lowered = text.lower()
    for phrase, skill in SYNONYM_PHRASES.items():
        if phrase in lowered and skill not in tags:
            tags.append(skill)
    return tags[:8]


def _similarity(a: str, b: str) -> float:
    from app.services.semantic import _features

    fa, fb = _features(a), _features(b)
    if not fa or not fb:
        return 0.0
    dot = sum(fa[k] * fb.get(k, 0) for k in fa)
    na = sum(v * v for v in fa.values()) ** 0.5
    nb = sum(v * v for v in fb.values()) ** 0.5
    return dot / (na * nb) if na and nb else 0.0


def community_intelligence(db: Session, user: User) -> dict:
    import datetime

    from app.models.ecosystem import (
        CollabProject,
        Community,
        CommunityMember,
        CommunityPost,
        Event,
        PostComment,
    )
    from app.services.catalogue import student_evidence_bulk

    ctx = mentor_context(db, user)
    blocked = _blocked_ids(db, user.id)
    posts = [
        p
        for p in db.scalars(
            select(CommunityPost)
            .where(CommunityPost.is_removed.is_(False))
            .order_by(CommunityPost.created_at.desc())
            .limit(100)
        ).all()
        if p.author_id not in blocked
    ]
    answered = {c.post_id for c in db.scalars(select(PostComment).where(PostComment.is_removed.is_(False)))}
    unanswered = [p for p in posts if p.id not in answered and p.kind == "question"][:10]
    # Knowledgeable answerers: public students verified in unanswered tags.
    wanted = {t for p in unanswered for t in (p.tags or [])}
    answerers = []
    if wanted:
        from app.models.entities import Role

        cands = db.scalars(
            select(User)
            .where(User.role == Role.student, User.id != user.id, User.is_active.is_(True))
            .limit(300)
        ).all()
        profiles = {
            p.user_id: p
            for p in db.scalars(
                select(StudentProfile).where(
                    StudentProfile.user_id.in_([c.id for c in cands] or [user.id]),
                    StudentProfile.is_public.is_(True),
                )
            )
        }
        ev = student_evidence_bulk(db, [c.id for c in cands if c.id in profiles])
        for cand in cands:
            if cand.id not in profiles or cand.id in blocked:
                continue
            if not (profiles[cand.id].visibility or {}).get("skills", True):
                continue
            verified = {
                n for n, e in ev.get(cand.id, {}).items() if e.get("verified_proficiency") is not None
            }
            match = sorted(verified & wanted)
            if match:
                answerers.append(
                    {
                        "user_id": str(cand.id),
                        "name": profiles[cand.id].display_name or cand.full_name,
                        "verified_matching_skills": match,
                        "reason": "Assessment-verified in "
                        + ", ".join(match)
                        + ", needed by unanswered questions.",
                    }
                )
        answerers.sort(key=lambda a: -len(a["verified_matching_skills"]))
    my_communities = {
        m.community_id for m in db.scalars(select(CommunityMember).where(CommunityMember.user_id == user.id))
    }
    interests = (
        {i.lower() for i in (_profile(db, user.id).learning_interests or [])}
        if _profile(db, user.id)
        else set()
    )
    gap_skills = {g["skill"].lower() for g in ctx["priority_gaps"]}
    communities = []
    for c in db.scalars(select(Community).limit(100)):
        if c.id in my_communities:
            continue
        text = f"{c.name} {c.topic or ''} {c.description or ''}".lower()
        hits = [i for i in interests | gap_skills if i and i in text]
        if hits:
            communities.append(
                {
                    "id": str(c.id),
                    "name": c.name,
                    "slug": c.slug,
                    "reason": "Matches your interests/gaps: " + ", ".join(sorted(hits)),
                }
            )
    now = datetime.datetime.now(datetime.UTC)
    events = []
    for e in db.scalars(select(Event).order_by(Event.starts_at.asc()).limit(50)):
        if e.organizer_id in blocked:
            continue
        starts = e.starts_at
        if starts and starts.tzinfo is None:
            starts = starts.replace(tzinfo=datetime.UTC)
        if starts and starts >= now:
            events.append(
                {
                    "id": str(e.id),
                    "title": e.title,
                    "category": e.category,
                    "starts_at": starts.isoformat(),
                    "verification_status": e.verification_status,
                    "reason": "Upcoming on the platform; official/community label shown.",
                }
            )
    projects = []
    for p in db.scalars(
        select(CollabProject)
        .where(CollabProject.status == "open")
        .order_by(CollabProject.created_at.desc())
        .limit(50)
    ):
        if p.owner_id in blocked:
            continue
        overlap = [s for s in (p.required_skills or []) if s.lower() in gap_skills]
        verified = set(ctx["verified_facts"]["verified_skills"])
        can_help = [s for s in (p.required_skills or []) if s in verified]
        if overlap or can_help:
            projects.append(
                {
                    "id": str(p.id),
                    "title": p.title,
                    "gap_skills": overlap,
                    "you_can_contribute": can_help,
                    "reason": "Matches your gaps and/or verified strengths.",
                }
            )
    facts = ctx["verified_facts"]
    # Transparent preparation indicator: weighted, components disclosed.
    latest_interview_percent = round((facts["latest_interview_score"] or 0) * 10, 1)
    components = {
        "verified_coverage": facts["coverage_percent"] or 0,
        # Latest interview score as a percent (not an average).
        # "interview_average" is kept as a deprecated backward-compat alias.
        "latest_interview_percent": latest_interview_percent,
        "interview_average": latest_interview_percent,
        "roadmap_completion": round(100 * facts["roadmap_tasks_done"] / facts["roadmap_tasks_total"], 1)
        if facts["roadmap_tasks_total"]
        else 0,
    }
    indicator = round(
        0.6 * components["verified_coverage"]
        + 0.2 * components["latest_interview_percent"]
        + 0.2 * components["roadmap_completion"],
        1,
    )
    return {
        "engine": ENGINE,
        "unanswered_questions": [
            {
                "id": str(p.id),
                "title": p.title,
                "tags": p.tags,
                "suggested_tags": suggest_tags(p.title, p.body),
            }
            for p in unanswered
        ],
        "knowledgeable_answerers": answerers[:5],
        "relevant_communities": communities[:5],
        "upcoming_events": events[:5],
        "project_opportunities": projects[:5],
        "placement_preparation_indicator": {
            "score_percent": indicator,
            "components": components,
            "weights": {
                "verified_coverage": 0.6,
                "latest_interview_percent": 0.2,
                "interview_average": 0.2,  # deprecated alias
                "roadmap_completion": 0.2,
            },
            "note": "Preparation indicator only — not a job-selection probability.",
        },
    }


def duplicate_candidates(
    db: Session, title: str, body: str, limit: int = 5, user: User | None = None
) -> list[dict]:
    from app.models.ecosystem import CommunityPost

    blocked = _blocked_ids(db, user.id) if user else set()
    posts = [
        p
        for p in db.scalars(
            select(CommunityPost)
            .where(CommunityPost.is_removed.is_(False))
            .order_by(CommunityPost.created_at.desc())
            .limit(200)
        ).all()
        if p.author_id not in blocked
    ]
    scored = []
    for p in posts:
        sim = _similarity(f"{title} {body}", f"{p.title} {p.body}")
        if sim >= 0.45:
            scored.append((sim, p))
    scored.sort(key=lambda x: -x[0])
    return [
        {
            "id": str(p.id),
            "title": p.title,
            "similarity": round(sim, 3),
            "note": "Potentially duplicate — check before posting.",
        }
        for sim, p in scored[:limit]
    ]
