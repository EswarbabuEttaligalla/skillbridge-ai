import random
import uuid
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.core.permissions import ai_rate_limit, get_current_user, require_roles
from app.db.session import get_db
from app.models.entities import Role, StudentProfile, User
from app.models.platform import (
    AssessmentAnswer,
    AssessmentAttempt,
    AssessmentQuestion,
    AssessmentServedQuestion,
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
from app.services.seed_data import (
    ASSESSMENT_CATEGORIES,
    CODING_TESTS,
    QUESTIONS,
    SQL_FIXTURES,
    TAXONOMY,
)

router = APIRouter(tags=["skills"])
student_only = require_roles(Role.student)

# --- Assessment integrity ---------------------------------------------------
# Retake limit (server-side, any status: abandoned/expired starts still
# exposed questions, so they count).
MAX_ATTEMPTS_PER_CATEGORY_24H = 3
# Verified proficiency is computed ONLY from questions the student had never
# been served in any earlier attempt ("novel" evidence). Repeat questions
# still count toward the attempt score, but contribute nothing to verified
# proficiency, so memorising a bank and retaking cannot inflate it.
# A skill needs at least this many distinct novel questions in one attempt
# before any verified proficiency is recorded for it, and the recorded
# proficiency is capped by how much distinct novel evidence backs it:
# 2 questions -> at most 6/10, 3 -> 8/10, 4 -> 9/10, 5+ -> 10/10.
MIN_DISTINCT_NOVEL_QUESTIONS = 2
_PROFICIENCY_CAP_BY_DISTINCT_NOVEL = {2: 6.0, 3: 8.0, 4: 9.0}


def _proficiency_cap(distinct_novel: int) -> float:
    if distinct_novel >= 5:
        return 10.0
    return _PROFICIENCY_CAP_BY_DISTINCT_NOVEL.get(distinct_novel, 0.0)


def _evidence_confidence(distinct_novel: int) -> float:
    if distinct_novel >= 5:
        return 0.95
    return {2: 0.7, 3: 0.8, 4: 0.9}.get(distinct_novel, 0.0)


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
        # Stored value: a lower re-report does not overwrite stronger
        # existing evidence or its provenance.
        "proficiency": row.proficiency,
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


def _expire_attempt_if_needed(db: Session, attempt: AssessmentAttempt) -> bool:
    """Mark an in-progress attempt expired once expires_at has passed.

    Returns True when the attempt is (now) expired, so callers must not
    serve further questions or complete it for verified proficiency.
    """
    if attempt.status != "in_progress" or attempt.expires_at is None:
        return attempt.status == "expired"
    expires_at = attempt.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=UTC)
    if expires_at >= datetime.now(UTC):
        return False
    attempt.status = "expired"
    db.commit()
    return True


@router.get("/learning/adaptive", dependencies=[Depends(ai_rate_limit)])
def adaptive(user: User = Depends(student_only), db: Session = Depends(get_db)):
    from app.services.intelligence import adaptive_learning

    return adaptive_learning(db, user)


@router.get("/assessments/categories")
def assessment_categories(user: User = Depends(student_only), db: Session = Depends(get_db)):
    ensure_catalogue(db)
    return {"categories": ASSESSMENT_CATEGORIES}


def _available_pool(db: Session, category: str) -> list[AssessmentQuestion]:
    """Active questions that can be served in this deployment."""
    return [
        q
        for q in db.scalars(
            select(AssessmentQuestion).where(
                AssessmentQuestion.category == category,
                AssessmentQuestion.is_active.is_(True),
            )
        )
        if sandbox_enabled() or q.question_type not in ("coding", "sql")
    ]


def _ensure_question_bank(db: Session, category: str) -> None:
    """Insert seed questions for `category` that are missing from the DB.

    ensure_catalogue() seeds only into an empty catalogue, so expanding the
    seed bank alone would never reach an existing deployment's database.
    Prompt text is the identity of a seed question; existing rows (including
    any a migration inserted) are left untouched. On PostgreSQL a
    transaction-scoped advisory lock serialises concurrent first-starts in
    the same category so two requests cannot both see a question as missing
    and insert duplicates (there is no unique constraint on prompt; adding
    one would need a dedupe migration, deliberately not done here). The
    lock is released by the commit below / transaction end. SQLite (dev and
    tests, single writer) needs no lock.
    """
    if db.bind is not None and db.bind.dialect.name == "postgresql":
        db.execute(
            text("SELECT pg_advisory_xact_lock(hashtext(:key))"),
            {"key": f"skillbridge-question-bank:{category}"},
        )
    existing = set(
        db.scalars(
            select(AssessmentQuestion.prompt).where(AssessmentQuestion.category == category)
        )
    )
    missing = [q for q in QUESTIONS if q[0] == category and q[4] not in existing]
    for _category, skill_name, qtype, difficulty, prompt, options, correct, explanation in missing:
        test_cases: list = []
        if qtype == "coding":
            for prefix, tests in CODING_TESTS.items():
                if prompt.startswith(prefix):
                    test_cases = tests
        if qtype == "sql":
            for key, fixture in SQL_FIXTURES.items():
                if key in prompt:
                    test_cases = [fixture]
        db.add(
            AssessmentQuestion(
                category=category,
                skill_name=skill_name,
                question_type=qtype,
                difficulty=difficulty,
                prompt=prompt,
                options=list(options),
                correct_answer=correct,
                explanation=explanation,
                test_cases=test_cases,
            )
        )
    if missing:
        db.commit()


def _seen_question_ids(db: Session, user_id: uuid.UUID, exclude_attempt_id: uuid.UUID) -> set:
    """Questions already exposed to this user in any other attempt.

    Served counts, not just answered: an abandoned attempt still showed the
    question, so it can no longer provide first-exposure evidence.
    """
    served = db.scalars(
        select(AssessmentServedQuestion.question_id)
        .join(
            AssessmentAttempt,
            AssessmentAttempt.id == AssessmentServedQuestion.attempt_id,
        )
        .where(
            AssessmentAttempt.user_id == user_id,
            AssessmentAttempt.id != exclude_attempt_id,
        )
    )
    answered = db.scalars(
        select(AssessmentAnswer.question_id)
        .join(AssessmentAttempt, AssessmentAttempt.id == AssessmentAnswer.attempt_id)
        .where(
            AssessmentAttempt.user_id == user_id,
            AssessmentAttempt.id != exclude_attempt_id,
        )
    )
    return set(served) | set(answered)


@router.post("/assessments/attempts", status_code=status.HTTP_201_CREATED)
def start_attempt(
    payload: StartAssessmentIn, user: User = Depends(student_only), db: Session = Depends(get_db)
):
    ensure_catalogue(db)
    if payload.category not in ASSESSMENT_CATEGORIES:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Unknown assessment category")
    # Retake limit: at most 3 attempts per category per rolling 24h
    # (any status; abandoned starts still exposed questions).
    since = datetime.now(UTC) - timedelta(hours=24)
    recent = (
        db.scalar(
            select(func.count())
            .select_from(AssessmentAttempt)
            .where(
                AssessmentAttempt.user_id == user.id,
                AssessmentAttempt.category == payload.category,
                AssessmentAttempt.created_at >= since,
            )
        )
        or 0
    )
    if recent >= MAX_ATTEMPTS_PER_CATEGORY_24H:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "Assessment limit reached: at most 3 attempts per category per "
            "24 hours. Revise and try again tomorrow.",
        )
    _ensure_question_bank(db, payload.category)
    # Clamp to the pool that can actually be served (sandbox-disabled
    # deployments exclude coding/SQL), so completion is always reachable.
    pool = _available_pool(db, payload.category)
    if not pool:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "No questions available in this category"
        )
    total = min(payload.total_questions, len(pool))
    attempt = AssessmentAttempt(
        user_id=user.id,
        category=payload.category,
        total_questions=total,
        current_difficulty=3,
        expires_at=datetime.now(UTC) + timedelta(minutes=total * 3),
    )
    db.add(attempt)
    db.commit()
    db.refresh(attempt)
    return _attempt_out(db, attempt)


def _question_out(question: AssessmentQuestion, attempt_id: uuid.UUID | None = None) -> dict:
    # Never expose correct_answer, explanation or test_cases before the
    # attempt is complete. Option order is shuffled server-side per attempt
    # (stable within an attempt, so re-fetching the current question does
    # not reshuffle it): the seed bank's stored order puts the correct
    # option in a predictable position, and a memorised position must not
    # transfer between attempts. Answers are submitted by option text, so
    # shuffling does not affect scoring.
    options = list(question.options or [])
    if len(options) > 1:
        seed = f"options:{attempt_id}:{question.id}" if attempt_id else None
        rng = random.Random(seed) if seed else random.SystemRandom()
        rng.shuffle(options)
    return {
        "id": str(question.id),
        "category": question.category,
        "skill": question.skill_name,
        "question_type": question.question_type,
        "difficulty": question.difficulty,
        "prompt": question.prompt,
        "options": options,
    }


@router.get("/assessments/attempts/{attempt_id}/next")
def next_question(attempt_id: uuid.UUID, user: User = Depends(student_only), db: Session = Depends(get_db)):
    attempt = _own_attempt(db, user, attempt_id)
    if attempt.status != "in_progress" or _expire_attempt_if_needed(db, attempt):
        return {"attempt": _attempt_out(db, attempt), "question": None}
    answered_ids = {
        a.question_id
        for a in db.scalars(select(AssessmentAnswer).where(AssessmentAnswer.attempt_id == attempt.id))
    }
    if len(answered_ids) >= attempt.total_questions:
        return {"attempt": _attempt_out(db, attempt), "question": None}
    # An already-served but unanswered question stays the current question:
    # answers are bound to served questions, so re-fetching must not rotate.
    served_unanswered = [
        row
        for row in db.scalars(
            select(AssessmentServedQuestion)
            .where(AssessmentServedQuestion.attempt_id == attempt.id)
            .order_by(AssessmentServedQuestion.created_at)
        )
        if row.question_id not in answered_ids
    ]
    if served_unanswered:
        question = db.get(AssessmentQuestion, served_unanswered[0].question_id)
        if question is not None:
            return {
                "attempt": _attempt_out(db, attempt),
                "question": _question_out(question, attempt.id),
            }
    _ensure_question_bank(db, attempt.category)
    pool = [q for q in _available_pool(db, attempt.category) if q.id not in answered_ids]
    if not pool:
        return {"attempt": _attempt_out(db, attempt), "question": None}
    # Exposure tiers, strictest first: never-served questions always win
    # over repeats, whatever their difficulty. (The previous logic only
    # skipped previously-correct questions at >= current difficulty and
    # fell back to the full pool when that emptied, so a retake of a small
    # bank re-served memorised questions.) Seen-but-not-yet-correct comes
    # before seen-and-correct, which is served only when nothing else is
    # left; repeats never raise verified proficiency (see
    # _complete_attempt).
    seen_ids = _seen_question_ids(db, user.id, attempt.id)
    prior_correct_ids = set(
        db.scalars(
            select(AssessmentAnswer.question_id)
            .join(AssessmentAttempt, AssessmentAttempt.id == AssessmentAnswer.attempt_id)
            .where(
                AssessmentAttempt.user_id == user.id,
                AssessmentAttempt.id != attempt.id,
                AssessmentAnswer.is_correct.is_(True),
            )
        )
    )
    candidates = [q for q in pool if q.id not in seen_ids]
    if not candidates:
        candidates = [q for q in pool if q.id not in prior_correct_ids]
    if not candidates:
        candidates = pool
    # Balance skills within the attempt (multi-skill categories such as
    # Backend/Frontend): prefer skills with the fewest questions already
    # served in this attempt, so evidence is spread across skills instead
    # of concentrating on whichever skill random choice favours.
    served_ids = {
        row.question_id
        for row in db.scalars(
            select(AssessmentServedQuestion).where(
                AssessmentServedQuestion.attempt_id == attempt.id
            )
        )
    }
    in_attempt = {
        q.id: q
        for q in db.scalars(
            select(AssessmentQuestion).where(
                AssessmentQuestion.id.in_(answered_ids | served_ids)
            )
        )
    } if (answered_ids | served_ids) else {}
    skill_counts: dict[str, int] = {}
    for q in in_attempt.values():
        skill_counts[q.skill_name] = skill_counts.get(q.skill_name, 0) + 1
    fewest = min(skill_counts.get(q.skill_name, 0) for q in candidates)
    candidates = [q for q in candidates if skill_counts.get(q.skill_name, 0) == fewest]
    # Type diversity: an attempt of pure MCQs is guessable (25% per item).
    # Once two answers are in, keep at least ~40% non-MCQ questions when
    # the candidate pool offers them.
    answered_types = [in_attempt[qid].question_type for qid in answered_ids if qid in in_attempt]
    if len(answered_types) >= 2:
        non_mcq_share = sum(1 for t in answered_types if t != "mcq") / len(answered_types)
        non_mcq = [q for q in candidates if q.question_type != "mcq"]
        if non_mcq_share < 0.4 and non_mcq:
            candidates = non_mcq
    # Adaptive difficulty with real randomisation: keep questions within
    # one step of the closest available difficulty, then choose with the
    # system RNG. (The previous seed, attempt id + answer count, was
    # computable by the client, which knows its own attempt id.)
    closest_distance = min(abs(q.difficulty - attempt.current_difficulty) for q in candidates)
    candidates = [
        q
        for q in candidates
        if abs(q.difficulty - attempt.current_difficulty) <= closest_distance + 1
    ]
    question = random.SystemRandom().choice(candidates)
    db.add(AssessmentServedQuestion(attempt_id=attempt.id, question_id=question.id))
    db.commit()
    return {"attempt": _attempt_out(db, attempt), "question": _question_out(question, attempt.id)}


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
    # Concept / scenario: same anti-gaming rubric as the interview coach
    # (negated mentions and keyword stuffing earn no credit; concepts must
    # be explained in a positive clause). See evaluate_answer_semantic.
    import re as _re

    from app.services.intelligence import evaluate_answer_semantic

    keywords = [k.strip() for k in question.correct_answer.lower().split(",") if k.strip()]
    # correct_answer holds the lead concept; explanation holds the rest.
    concepts = set(keywords)
    haystack = f"{question.explanation} {question.prompt}".lower()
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
    ):
        if _re.search(rf"(?<![a-z0-9]){_re.escape(word)}(?![a-z0-9])", haystack):
            concepts.add(word)
    result = evaluate_answer_semantic(sorted(concepts), answer)
    score = round(result["overall"] / 10, 2)
    return (
        score >= 0.6,
        score,
        {
            "matched_concepts": result["matched_concepts"],
            "missing_concepts": result["missing_concepts"],
            "negated_concepts": result["negated_concepts"],
            "repetition_detected": result["repetition_detected"],
            "expected_concepts": sorted(concepts),
            "explanation": question.explanation,
            "note": "Concept answers are scored by transparent rubric coverage; "
            "negated or repeated keywords earn no credit. Review the "
            "explanation for the full expected answer.",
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
    if _expire_attempt_if_needed(db, attempt):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Assessment time expired")
    question = db.get(AssessmentQuestion, payload.question_id)
    if not question or question.category != attempt.category:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Question not found in this assessment")
    served = db.scalar(
        select(AssessmentServedQuestion).where(
            AssessmentServedQuestion.attempt_id == attempt.id,
            AssessmentServedQuestion.question_id == question.id,
        )
    )
    if served is None:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "That question was not served in this attempt",
        )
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
        # Withhold correctness, score and all feedback until the attempt
        # is complete. Per-answer feedback is an oracle: it previously
        # returned correct/score plus matched rubric concepts (and, for
        # SQL/coding, sandbox results including expected rows), teaching
        # the answers for a retake of the same small bank.
        return {
            "correct": None,
            "score": None,
            "feedback": {
                "note": "Answers, scores and explanations are shown after "
                "the attempt is complete."
            },
            "attempt": _attempt_out(db, attempt),
            "completed": False,
        }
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
    # Verified proficiency from novel evidence only: a question the student
    # was already served in another attempt (answered or not) is excluded,
    # however well it is answered now. Previously every answered question
    # averaged in and record_evidence kept the maximum, so retaking a
    # 3-6 question bank after seeing feedback ratcheted verified
    # proficiency from near-zero to near-perfect with no new evidence.
    seen_ids = _seen_question_ids(db, attempt.user_id, attempt.id)
    by_skill: dict[str, list[float]] = {}
    novel_ids_by_skill: dict[str, set] = {}
    repeat_by_skill: dict[str, int] = {}
    for answer in answers:
        question = questions[answer.question_id]
        if answer.question_id in seen_ids:
            repeat_by_skill[question.skill_name] = repeat_by_skill.get(question.skill_name, 0) + 1
            continue
        # Difficulty ceiling 6-10 (5 + difficulty): a perfect score at the
        # starting difficulty 3 evidences 8/10, so verified proficiency is
        # never capped below the maximum role requirement (8) by formula.
        ceiling = 5 + max(1, min(5, question.difficulty))
        by_skill.setdefault(question.skill_name, []).append(answer.score * ceiling)
        novel_ids_by_skill.setdefault(question.skill_name, set()).add(answer.question_id)
    topic_scores = {}
    for skill_name, values in by_skill.items():
        distinct_novel = len(novel_ids_by_skill[skill_name])
        if distinct_novel < MIN_DISTINCT_NOVEL_QUESTIONS:
            # Too little distinct first-exposure evidence to verify a
            # skill (previously a single MCQ could record 8/10 verified).
            continue
        proficiency = round(
            min(sum(values) / len(values), _proficiency_cap(distinct_novel)), 2
        )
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
                "questions": len(values) + repeat_by_skill.get(skill_name, 0),
                "distinct_novel_questions": distinct_novel,
                "repeat_questions_excluded": repeat_by_skill.get(skill_name, 0),
                "proficiency_cap": _proficiency_cap(distinct_novel),
                "rule": "Verified proficiency uses only questions never "
                "served in an earlier attempt, requires at least "
                f"{MIN_DISTINCT_NOVEL_QUESTIONS} distinct such questions "
                "per skill, and is capped by that distinct count.",
                "attempt_score_percent": attempt.score_percent,
            },
            confidence=_evidence_confidence(distinct_novel),
        )
    attempt.topic_scores = topic_scores
    svc.audit(
        db,
        attempt.user_id,
        "assessment.complete",
        str(attempt.id),
        category=attempt.category,
        score=attempt.score_percent,
        distinct_novel_questions=sum(len(v) for v in novel_ids_by_skill.values()),
        repeat_questions_excluded=sum(repeat_by_skill.values()),
    )


@router.post("/assessments/attempts/{attempt_id}/finish")
def finish_attempt(attempt_id: uuid.UUID, user: User = Depends(student_only), db: Session = Depends(get_db)):
    attempt = _own_attempt(db, user, attempt_id)
    if attempt.status == "in_progress" and _expire_attempt_if_needed(db, attempt):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Assessment time expired")
    if attempt.status == "in_progress":
        answers = db.scalars(select(AssessmentAnswer).where(AssessmentAnswer.attempt_id == attempt.id)).all()
        # All requested questions must be answered (unless the pool is
        # exhausted): finishing at 80% let students cherry-pick which
        # questions/skills count toward verified proficiency, since
        # per-skill proficiency averages only answered questions.
        minimum = attempt.total_questions
        answered_ids = {a.question_id for a in answers}
        pool_exhausted = not [
            q for q in _available_pool(db, attempt.category) if q.id not in answered_ids
        ]
        if len(answers) < minimum and not (pool_exhausted and answers):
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
