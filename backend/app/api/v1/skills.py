import random
import uuid
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.permissions import ai_rate_limit, get_current_user, require_roles
from app.db.session import get_db
from app.models.entities import Role, StudentProfile, User
from app.models.platform import (
    AssessmentAnswer,
    AssessmentAttempt,
    AssessmentQuestion,
    CareerRole,
    EvidenceType,
    RoleSkillRequirement,
    Skill,
)
from app.schemas.platform import AnswerIn, RoleRequirementIn, SelfReportedSkillIn, StartAssessmentIn
from app.services import core as svc
from app.services.catalogue import (
    ensure_catalogue,
    record_evidence,
    skill_gap_report,
    student_evidence,
)
from app.services.sandbox import (
    SANDBOX_DISABLED_MESSAGE,
    evaluate_python,
    evaluate_sql,
    sandbox_enabled,
)
from app.services.seed_data import ASSESSMENT_CATEGORIES, TAXONOMY

router = APIRouter(tags=["skills"])
student_only = require_roles(Role.student)


@router.get("/skills/taxonomy")
def taxonomy(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    ensure_catalogue(db)
    return [
        {
            "category": category,
            "skills": [
                {"name": name, "aliases": aliases, "resource_title": title, "resource_url": url}
                for name, aliases, title, url in entries
            ],
        }
        for category, entries in TAXONOMY.items()
    ]


@router.get("/careers")
def careers(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    ensure_catalogue(db)
    result = []
    for role in db.scalars(select(CareerRole).order_by(CareerRole.name)):
        reqs = db.execute(
            select(RoleSkillRequirement, Skill)
            .join(Skill, Skill.id == RoleSkillRequirement.skill_id)
            .where(RoleSkillRequirement.career_role_id == role.id)
        ).all()
        result.append(
            {
                "id": str(role.id),
                "name": role.name,
                "description": role.description,
                "fundamentals": role.fundamentals,
                "assessment_topics": role.assessment_topics,
                "requirements": [
                    {
                        "skill": s.name,
                        "required_proficiency": r.required_proficiency,
                        "is_preferred": r.is_preferred,
                        "weight": r.weight,
                    }
                    for r, s in sorted(reqs, key=lambda x: -x[0].weight)
                ],
            }
        )
    return result


@router.put("/careers/{role_name}/requirements")
def update_requirement(
    role_name: str,
    payload: RoleRequirementIn,
    admin: User = Depends(require_roles(Role.platform_admin)),
    db: Session = Depends(get_db),
):
    ensure_catalogue(db)
    role = db.scalar(select(CareerRole).where(CareerRole.name == role_name))
    skill = db.scalar(select(Skill).where(Skill.name == payload.skill))
    if not role or not skill:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Career role or skill not found")
    req = db.scalar(
        select(RoleSkillRequirement).where(
            RoleSkillRequirement.career_role_id == role.id, RoleSkillRequirement.skill_id == skill.id
        )
    )
    if req is None:
        req = RoleSkillRequirement(
            career_role_id=role.id, skill_id=skill.id, required_proficiency=payload.required_proficiency
        )
        db.add(req)
    req.required_proficiency = payload.required_proficiency
    req.is_preferred = payload.is_preferred
    req.weight = payload.weight
    svc.audit(db, admin.id, "career.requirement_update", role_name, skill=payload.skill)
    db.commit()
    return {
        "career_role": role_name,
        "skill": payload.skill,
        "required_proficiency": payload.required_proficiency,
        "is_preferred": payload.is_preferred,
        "weight": payload.weight,
    }


@router.get("/students/me/skills")
def my_skills(user: User = Depends(student_only), db: Session = Depends(get_db)):
    ensure_catalogue(db)
    return {
        "skills": sorted(student_evidence(db, user.id).values(), key=lambda e: e["skill"]),
        "note": "Only ASSESSMENT_VERIFIED evidence determines verified proficiency.",
    }


@router.post("/students/me/skills/self-reported")
def self_report(
    payload: SelfReportedSkillIn, user: User = Depends(student_only), db: Session = Depends(get_db)
):
    ensure_catalogue(db)
    row = record_evidence(
        db,
        user.id,
        payload.skill,
        EvidenceType.self_reported,
        payload.proficiency,
        source_ref="self-reported",
    )
    if row is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Unknown skill")
    db.commit()
    return {
        "skill": payload.skill,
        "evidence_type": "SELF_REPORTED",
        "proficiency": payload.proficiency,
        "note": "Self-reported skills are not verified; take an assessment to verify.",
    }


@router.get("/students/me/skill-gap")
def my_skill_gap(role: str | None = None, user: User = Depends(student_only), db: Session = Depends(get_db)):
    ensure_catalogue(db)
    if not role:
        profile = db.scalar(select(StudentProfile).where(StudentProfile.user_id == user.id))
        role = (profile.primary_target_role if profile else None) or "Software Developer"
    report = skill_gap_report(db, user.id, role)
    if report is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Career role not found")
    return report


@router.get("/careers/compare")
def compare_careers(roles: str, user: User = Depends(student_only), db: Session = Depends(get_db)):
    ensure_catalogue(db)
    names = [r.strip() for r in roles.split(",") if r.strip()][:4]
    reports = []
    skill_sets = []
    for name in names:
        report = skill_gap_report(db, user.id, name)
        if report is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, f"Career role not found: {name}")
        reports.append(
            {
                "career_role": name,
                "weighted_coverage_percent": report["weighted_coverage_percent"],
                "verified_skill_count": report["verified_skill_count"],
                "top_gaps": [i["skill"] for i in report["priority_gaps"][:5]],
            }
        )
        skill_sets.append({i["skill"] for i in report["items"]})
    transferable = sorted(set.intersection(*skill_sets)) if len(skill_sets) > 1 else []
    return {"roles": reports, "transferable_skills": transferable}


# ------------------------------------------------------------- assessments
def _attempt_out(db: Session, attempt: AssessmentAttempt) -> dict:
    answers = db.scalars(select(AssessmentAnswer).where(AssessmentAnswer.attempt_id == attempt.id)).all()
    return {
        "id": str(attempt.id),
        "category": attempt.category,
        "status": attempt.status,
        "total_questions": attempt.total_questions,
        "answered": len(answers),
        "current_difficulty": attempt.current_difficulty,
        "score_percent": attempt.score_percent,
        "topic_scores": attempt.topic_scores,
        "started_at": attempt.started_at.isoformat() if attempt.started_at else None,
        "expires_at": attempt.expires_at.isoformat() if attempt.expires_at else None,
        "completed_at": attempt.completed_at.isoformat() if attempt.completed_at else None,
    }


def _own_attempt(db: Session, user: User, attempt_id: uuid.UUID) -> AssessmentAttempt:
    attempt = db.get(AssessmentAttempt, attempt_id)
    if not attempt or attempt.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Assessment attempt not found")
    return attempt


@router.get("/learning/adaptive", dependencies=[Depends(ai_rate_limit)])
def adaptive(user: User = Depends(student_only), db: Session = Depends(get_db)):
    from app.services.intelligence import adaptive_learning

    return adaptive_learning(db, user)


@router.get("/assessments/categories")
def assessment_categories(user: User = Depends(student_only), db: Session = Depends(get_db)):
    ensure_catalogue(db)
    return {"categories": ASSESSMENT_CATEGORIES}


@router.post("/assessments/attempts", status_code=status.HTTP_201_CREATED)
def start_attempt(
    payload: StartAssessmentIn, user: User = Depends(student_only), db: Session = Depends(get_db)
):
    ensure_catalogue(db)
    if payload.category not in ASSESSMENT_CATEGORIES:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Unknown assessment category")
    attempt = AssessmentAttempt(
        user_id=user.id,
        category=payload.category,
        total_questions=payload.total_questions,
        current_difficulty=3,
        expires_at=datetime.now(UTC) + timedelta(minutes=payload.total_questions * 3),
    )
    db.add(attempt)
    db.commit()
    db.refresh(attempt)
    return _attempt_out(db, attempt)


@router.get("/assessments/attempts/{attempt_id}/next")
def next_question(attempt_id: uuid.UUID, user: User = Depends(student_only), db: Session = Depends(get_db)):
    attempt = _own_attempt(db, user, attempt_id)
    if attempt.status != "in_progress":
        return {"attempt": _attempt_out(db, attempt), "question": None}
    answered_ids = {
        a.question_id
        for a in db.scalars(select(AssessmentAnswer).where(AssessmentAnswer.attempt_id == attempt.id))
    }
    if len(answered_ids) >= attempt.total_questions:
        return {"attempt": _attempt_out(db, attempt), "question": None}
    # Avoid re-testing mastered questions: skip questions answered correctly
    # in earlier attempts at the same or higher difficulty.
    mastered = set()
    prior = db.execute(
        select(AssessmentAnswer, AssessmentQuestion)
        .join(AssessmentQuestion, AssessmentQuestion.id == AssessmentAnswer.question_id)
        .join(AssessmentAttempt, AssessmentAttempt.id == AssessmentAnswer.attempt_id)
        .where(
            AssessmentAttempt.user_id == user.id,
            AssessmentAnswer.is_correct.is_(True),
            AssessmentAttempt.id != attempt.id,
        )
    ).all()
    for answer, question in prior:
        if question.difficulty >= attempt.current_difficulty:
            mastered.add(answer.question_id)
    pool = [
        q
        for q in db.scalars(
            select(AssessmentQuestion).where(
                AssessmentQuestion.category == attempt.category, AssessmentQuestion.is_active.is_(True)
            )
        )
        if q.id not in answered_ids
        and q.id not in mastered
        and (sandbox_enabled() or q.question_type not in ("coding", "sql"))
    ]
    if not pool:
        pool = [
            q
            for q in db.scalars(
                select(AssessmentQuestion).where(
                    AssessmentQuestion.category == attempt.category,
                    AssessmentQuestion.is_active.is_(True),
                )
            )
            if q.id not in answered_ids and (sandbox_enabled() or q.question_type not in ("coding", "sql"))
        ]
    if not pool:
        return {"attempt": _attempt_out(db, attempt), "question": None}
    pool.sort(key=lambda q: (abs(q.difficulty - attempt.current_difficulty), q.difficulty))
    closest = [
        q
        for q in pool
        if abs(q.difficulty - attempt.current_difficulty)
        == abs(pool[0].difficulty - attempt.current_difficulty)
    ]
    question = random.Random(str(attempt.id) + str(len(answered_ids))).choice(closest)
    return {
        "attempt": _attempt_out(db, attempt),
        "question": {
            "id": str(question.id),
            "category": question.category,
            "skill": question.skill_name,
            "question_type": question.question_type,
            "difficulty": question.difficulty,
            "prompt": question.prompt,
            "options": question.options,
        },
    }


def _evaluate(question: AssessmentQuestion, answer: str) -> tuple[bool, float, dict]:
    if question.question_type == "mcq":
        correct = answer.strip().lower() == question.correct_answer.strip().lower()
        return correct, 1.0 if correct else 0.0, {"explanation": question.explanation}
    if question.question_type in ("coding", "sql") and not sandbox_enabled():
        return False, 0.0, {"sandbox_disabled": True, "explanation": SANDBOX_DISABLED_MESSAGE}
    if question.question_type == "coding":
        outcome = evaluate_python(answer, question.test_cases)
        score = outcome["passed"] / outcome["total"] if outcome["total"] else 0.0
        return score == 1.0, score, {"sandbox": outcome, "explanation": question.explanation}
    if question.question_type == "sql":
        fixture = question.test_cases[0] if question.test_cases else {"setup": [], "expected_rows": []}
        outcome = evaluate_sql(answer, fixture)
        return (
            outcome["passed"],
            1.0 if outcome["passed"] else 0.0,
            {"sandbox": outcome, "explanation": question.explanation},
        )
    # concept / scenario: rubric keyword coverage, transparently reported
    keywords = [k.strip() for k in question.correct_answer.lower().split(",") if k.strip()]
    # correct_answer holds the lead concept; explanation holds the rest
    concepts = set(keywords)
    for word in (
        "hash",
        "index",
        "queue",
        "stack",
        "cache",
        "lock",
        "thread",
        "process",
        "dns",
        "tls",
        "tcp",
        "interface",
        "polymorphism",
        "atomicity",
        "collision",
        "heap",
        "event loop",
        "refresh",
        "jwt",
        "immutable",
        "interface",
    ):
        if word in question.explanation.lower() or word in question.prompt.lower():
            concepts.add(word)
    lowered = answer.lower()
    matched = sorted(c for c in concepts if c in lowered)
    length_ok = len(answer.split()) >= 25
    coverage = len(matched) / len(concepts) if concepts else 0.0
    score = round(min(1.0, coverage * 0.8 + (0.2 if length_ok else 0.0)), 2)
    return (
        score >= 0.6,
        score,
        {
            "matched_concepts": matched,
            "expected_concepts": sorted(concepts),
            "explanation": question.explanation,
            "note": "Concept answers are scored by transparent rubric coverage; "
            "review the explanation for the full expected answer.",
        },
    )


@router.post("/assessments/attempts/{attempt_id}/answers")
def submit_answer(
    attempt_id: uuid.UUID,
    payload: AnswerIn,
    user: User = Depends(student_only),
    db: Session = Depends(get_db),
):
    attempt = _own_attempt(db, user, attempt_id)
    if attempt.status != "in_progress":
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Attempt already completed")
    if attempt.expires_at and attempt.expires_at.replace(tzinfo=UTC) < datetime.now(UTC):
        attempt.status = "expired"
        db.commit()
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Assessment time expired")
    question = db.get(AssessmentQuestion, payload.question_id)
    if not question or question.category != attempt.category:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Question not found in this assessment")
    existing = db.scalar(
        select(AssessmentAnswer).where(
            AssessmentAnswer.attempt_id == attempt.id, AssessmentAnswer.question_id == question.id
        )
    )
    if existing:
        raise HTTPException(status.HTTP_409_CONFLICT, "Question already answered")
    correct, score, feedback = _evaluate(question, payload.answer)
    db.add(
        AssessmentAnswer(
            attempt_id=attempt.id,
            question_id=question.id,
            answer=payload.answer,
            is_correct=correct,
            score=score,
            feedback=feedback,
        )
    )
    # Adaptive difficulty: up on success, down on struggle, bounded 1-5.
    if score >= 0.8:
        attempt.current_difficulty = min(5, attempt.current_difficulty + 1)
    elif score < 0.4:
        attempt.current_difficulty = max(1, attempt.current_difficulty - 1)
    db.flush()
    answered = db.scalars(select(AssessmentAnswer).where(AssessmentAnswer.attempt_id == attempt.id)).all()
    completed = len(answered) >= attempt.total_questions
    if completed:
        _complete_attempt(db, attempt, answered)
    db.commit()
    db.refresh(attempt)
    if not completed:
        feedback = {k: v for k, v in feedback.items() if k not in ("explanation", "expected_concepts")}
        feedback["note"] = "Explanations are shown after the attempt is complete."
    return {
        "correct": correct,
        "score": score,
        "feedback": feedback,
        "attempt": _attempt_out(db, attempt),
        "completed": completed,
    }


def _complete_attempt(db: Session, attempt: AssessmentAttempt, answers: list) -> None:
    questions = {
        q.id: q
        for q in db.scalars(
            select(AssessmentQuestion).where(AssessmentQuestion.id.in_([a.question_id for a in answers]))
        )
    }
    total_score = sum(a.score for a in answers)
    attempt.score_percent = round(100 * total_score / max(1, attempt.total_questions), 1)
    attempt.status = "completed"
    attempt.completed_at = datetime.now(UTC)
    by_skill: dict[str, list[float]] = {}
    for answer in answers:
        question = questions[answer.question_id]
        # Difficulty-weighted: harder questions evidence higher proficiency.
        by_skill.setdefault(question.skill_name, []).append(answer.score * (question.difficulty / 5) * 10)
    topic_scores = {}
    for skill_name, values in by_skill.items():
        proficiency = round(sum(values) / len(values), 2)
        topic_scores[skill_name] = proficiency
        record_evidence(
            db,
            attempt.user_id,
            skill_name,
            EvidenceType.assessment_verified,
            proficiency=proficiency,
            source_ref=f"assessment:{attempt.id}",
            evidence={
                "category": attempt.category,
                "questions": len(values),
                "attempt_score_percent": attempt.score_percent,
            },
            confidence=0.95 if len(values) >= 3 else 0.8,
        )
    attempt.topic_scores = topic_scores
    svc.audit(
        db,
        attempt.user_id,
        "assessment.complete",
        str(attempt.id),
        category=attempt.category,
        score=attempt.score_percent,
    )


@router.post("/assessments/attempts/{attempt_id}/finish")
def finish_attempt(attempt_id: uuid.UUID, user: User = Depends(student_only), db: Session = Depends(get_db)):
    attempt = _own_attempt(db, user, attempt_id)
    if attempt.status == "in_progress":
        answers = db.scalars(select(AssessmentAnswer).where(AssessmentAnswer.attempt_id == attempt.id)).all()
        minimum = -(-attempt.total_questions * 4 // 5)  # ceil(80%)
        if len(answers) < minimum:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                f"Answer at least {minimum} of {attempt.total_questions} questions "
                "before finishing; verified proficiency requires a complete attempt",
            )
        _complete_attempt(db, attempt, list(answers))
        db.commit()
        db.refresh(attempt)
    return _attempt_out(db, attempt)


@router.get("/assessments/attempts")
def list_attempts(user: User = Depends(student_only), db: Session = Depends(get_db)):
    rows = db.scalars(
        select(AssessmentAttempt)
        .where(AssessmentAttempt.user_id == user.id)
        .order_by(AssessmentAttempt.created_at.desc())
    )
    return [_attempt_out(db, r) for r in rows]
