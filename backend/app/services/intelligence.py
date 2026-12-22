"""Zero-cost deterministic NLP intelligence (AI Phases 2-6).

Engine label: ``local-deterministic-nlp``. No neural model, no external
service, no API key. Recommendations are explainable rankings over the
student's authorised records; heuristics never create verified
proficiency — the deterministic gap engine remains authoritative.
"""

import uuid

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
from app.services.rag import answer_question

ENGINE = "local-deterministic-nlp"


def _profile(db: Session, user_id: uuid.UUID) -> StudentProfile | None:
    return db.scalar(select(StudentProfile).where(StudentProfile.user_id == user_id))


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
    }


_INTENTS = [
    ("gap", ("missing", "gap", "weak", "lacking", "improve")),
    ("project", ("project", "build", "portfolio")),
    ("plan", ("plan", "week", "schedule", "routine", "next")),
    ("interview", ("interview",)),
    ("career", ("career", "role", "path", "job")),
    ("resume", ("resume", "cv")),
]


def mentor_answer(db: Session, user: User, question: str, history: list[str] | None = None) -> dict:
    """Intent-routed, fact-grounded answer; RAG citations appended."""
    ctx = mentor_context(db, user)
    q = question.lower()
    # Context awareness: follow-ups inherit the last intent-bearing turn.
    if len(q.split()) <= 4 and history:
        q = (history[-1] + " " + q).lower()
    intent = next((name for name, words in _INTENTS if any(w in q for w in words)), "general")
    gaps = ctx["priority_gaps"]
    facts = ctx["verified_facts"]
    if intent == "gap" and gaps:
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
    rag = answer_question(db, user.id, question)
    return {
        "answer": answer,
        "intent": intent,
        "engine": ENGINE,
        "citations": rag.get("citations", []),
        "verified_facts": facts,
        "resume_mentioned_skills": ctx["resume_mentioned_skills"],
        "priority_gaps": gaps[:4],
        "note": ctx["provenance_note"],
    }
