"""Phase 4 roadmaps, Phase 5 interviews, Phase 6 projects."""

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.permissions import ai_rate_limit, require_roles
from app.core.urls import safe_http_url
from app.db.session import get_db
from app.models.entities import Role, StudentProfile, User
from app.models.platform import (
    EvidenceType,
    Interview,
    InterviewQuestion,
    Project,
    Roadmap,
    RoadmapTask,
    StudentProject,
)
from app.schemas.platform import (
    InterviewAnswerIn,
    RoadmapIn,
    StartInterviewIn,
    StudentProjectIn,
    TaskStatusIn,
)
from app.services import core as svc
from app.services.catalogue import ensure_catalogue, record_evidence, skill_gap_report, student_evidence
from app.services.sandbox import SANDBOX_DISABLED_MESSAGE, evaluate_python, sandbox_enabled
from app.services.seed_data import CODING_TESTS, INTERVIEW_BANK

router = APIRouter(tags=["learning"])
student_only = require_roles(Role.student)

DAY_LABELS = ["Day 1-2", "Day 3-4", "Day 5-6", "Day 7"]


# ------------------------------------------------------------------ roadmap
def roadmap_out(db: Session, roadmap: Roadmap) -> dict:
    tasks = db.scalars(
        select(RoadmapTask)
        .where(RoadmapTask.roadmap_id == roadmap.id)
        .order_by(RoadmapTask.week, RoadmapTask.created_at)
    ).all()
    completed = sum(1 for t in tasks if t.status == "completed")
    weeks: dict[int, list] = {}
    for task in tasks:
        weeks.setdefault(task.week, []).append(
            {
                "id": str(task.id),
                "day_label": task.day_label,
                "title": task.title,
                "skill": task.skill_name,
                "task_type": task.task_type,
                "estimated_hours": task.estimated_hours,
                "resource_title": task.resource_title,
                "resource_url": task.resource_url,
                "status": task.status,
            }
        )
    return {
        "id": str(roadmap.id),
        "career_role": roadmap.career_role,
        "weekly_hours": roadmap.weekly_hours,
        "status": roadmap.status,
        "summary": roadmap.summary,
        "progress_percent": round(100 * completed / len(tasks)) if tasks else 0,
        "completed_tasks": completed,
        "total_tasks": len(tasks),
        "weeks": [{"week": week, "tasks": weeks[week]} for week in sorted(weeks)],
        "created_at": roadmap.created_at.isoformat() if roadmap.created_at else None,
    }


@router.post("/roadmaps/generate", status_code=status.HTTP_201_CREATED)
def generate_roadmap(payload: RoadmapIn, user: User = Depends(student_only), db: Session = Depends(get_db)):
    ensure_catalogue(db)
    profile = db.scalar(select(StudentProfile).where(StudentProfile.user_id == user.id))
    role = payload.career_role or (profile.primary_target_role if profile else None) or "Software Developer"
    weekly_hours = payload.weekly_hours or (profile.weekly_study_hours if profile else None) or 8
    report = skill_gap_report(db, user.id, role)
    if report is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Career role not found")
    gaps = [i for i in report["priority_gaps"] if i["gap"] > 0]
    if not gaps:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "No verified gaps to plan against yet — take an assessment first, "
            "or you already meet this role's verified requirements.",
        )
    for old in db.scalars(select(Roadmap).where(Roadmap.user_id == user.id, Roadmap.status == "active")):
        old.status = "superseded"
    roadmap = Roadmap(
        user_id=user.id,
        career_role=role,
        weekly_hours=weekly_hours,
        summary={
            "based_on": "skill-gap report",
            "gap_count": len(gaps),
            "weighted_coverage_percent": report["weighted_coverage_percent"],
        },
    )
    db.add(roadmap)
    db.flush()
    # One focus skill per week, sized to declared hours. The week's task
    # hours must sum to at most weekly_hours: fixed minimums plus an
    # extra 0.5h assessment previously overran every budget (5.0h planned
    # for a 2h/week student, 8.5h for 8h/week — QA 2026-12-24).
    week = 1
    for item in gaps[:12]:
        skill = item["skill"]
        practise_hours = round(weekly_hours * 0.30, 1)
        project_hours = round(weekly_hours * 0.20, 1)
        assess_hours = round(weekly_hours * 0.10, 1)
        learn_hours = round(weekly_hours - practise_hours - project_hours - assess_hours, 1)
        assessable = item.get("assessment_available", True)
        tasks = [
            (
                "learn",
                f"Learn {skill} fundamentals toward {item['required_proficiency']:g}/10",
                learn_hours,
                DAY_LABELS[0],
            ),
            (
                "practise",
                f"Practise {skill} with exercises and note weak subtopics",
                practise_hours,
                DAY_LABELS[1],
            ),
            (
                "project",
                f"Apply {skill} in a small project or extend an existing one",
                project_hours,
                DAY_LABELS[2],
            ),
            (
                "assess" if assessable else "review",
                f"Reassess {skill} to verify progress"
                if assessable
                else f"Review {skill} progress (no SkillBridge {skill} assessment available yet)",
                assess_hours,
                DAY_LABELS[3],
            ),
        ]
        for task_type, title, hours, day in tasks:
            db.add(
                RoadmapTask(
                    roadmap_id=roadmap.id,
                    week=week,
                    day_label=day,
                    title=title,
                    skill_name=skill,
                    task_type=task_type,
                    estimated_hours=hours,
                    resource_title=item["resource_title"] if task_type == "learn" else None,
                    resource_url=item["resource_url"] if task_type == "learn" else None,
                )
            )
        week += 1
    svc.audit(db, user.id, "roadmap.generate", str(roadmap.id), role=role, weeks=week - 1)
    db.commit()
    db.refresh(roadmap)
    return roadmap_out(db, roadmap)


@router.get("/roadmaps/current")
def current_roadmap(user: User = Depends(student_only), db: Session = Depends(get_db)):
    roadmap = db.scalar(
        select(Roadmap)
        .where(Roadmap.user_id == user.id, Roadmap.status == "active")
        .order_by(Roadmap.created_at.desc())
    )
    if not roadmap:
        return None
    return roadmap_out(db, roadmap)


@router.patch("/roadmaps/tasks/{task_id}")
def update_task(
    task_id: uuid.UUID,
    payload: TaskStatusIn,
    user: User = Depends(student_only),
    db: Session = Depends(get_db),
):
    task = db.get(RoadmapTask, task_id)
    roadmap = db.get(Roadmap, task.roadmap_id) if task else None
    if not task or not roadmap or roadmap.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Roadmap task not found")
    if roadmap.status != "active":
        # Superseded roadmaps are history; mutating their tasks rewrites
        # progress the current roadmap no longer reflects.
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "This roadmap has been superseded; only tasks on the active roadmap can be updated",
        )
    task.status = payload.status
    task.completed_at = datetime.now(UTC) if payload.status == "completed" else None
    db.commit()
    return roadmap_out(db, roadmap)


# ---------------------------------------------------------------- interviews
def interview_out(db: Session, interview: Interview, include_questions: bool = True) -> dict:
    data = {
        "id": str(interview.id),
        "category": interview.category,
        "career_role": interview.career_role,
        "difficulty": interview.difficulty,
        "status": interview.status,
        "overall_score": interview.overall_score,
        "feedback": interview.feedback,
        "created_at": interview.created_at.isoformat() if interview.created_at else None,
        "completed_at": interview.completed_at.isoformat() if interview.completed_at else None,
    }
    if include_questions:
        questions = db.scalars(
            select(InterviewQuestion)
            .where(InterviewQuestion.interview_id == interview.id)
            .order_by(InterviewQuestion.position)
        ).all()
        data["questions"] = [
            {
                "id": str(q.id),
                "position": q.position,
                "prompt": q.prompt,
                "question_type": q.question_type,
                "answer": q.answer,
                "evaluation": q.evaluation,
                "score": q.score,
            }
            for q in questions
        ]
    return data


@router.get("/interviews/categories")
def interview_categories(user: User = Depends(student_only)):
    return {"categories": sorted(INTERVIEW_BANK.keys())}


def select_interview_questions(bank: list[dict], count: int, seen_prompts: list[str]) -> list[dict]:
    """Rotate through the bank instead of always serving bank[:count].

    Unseen questions come first; when the (small) bank is exhausted the
    order rotates by how many questions the student has already seen, so
    consecutive sessions are not identical repeats.
    """
    seen = set(seen_prompts)
    unseen = [item for item in bank if item["prompt"] not in seen]
    if len(unseen) >= count:
        return unseen[:count]
    offset = len(seen_prompts) % len(bank) if bank else 0
    rotated = bank[offset:] + bank[:offset]
    chosen = list(unseen)
    for item in rotated:
        if len(chosen) >= count:
            break
        if item not in chosen:
            chosen.append(item)
    return chosen[:count]


@router.post("/interviews", status_code=status.HTTP_201_CREATED)
def start_interview(
    payload: StartInterviewIn, user: User = Depends(student_only), db: Session = Depends(get_db)
):
    bank = INTERVIEW_BANK.get(payload.category)
    if bank and not sandbox_enabled():
        bank = [item for item in bank if item.get("type", "concept") != "coding"]
    if not bank:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Unknown interview category")
    count = {"easy": 2, "medium": 3, "hard": 4}[payload.difficulty]
    prior_ids = db.scalars(
        select(Interview.id).where(Interview.user_id == user.id, Interview.category == payload.category)
    ).all()
    seen_prompts = (
        db.scalars(
            select(InterviewQuestion.prompt).where(InterviewQuestion.interview_id.in_(prior_ids))
        ).all()
        if prior_ids
        else []
    )
    selected = select_interview_questions(bank, count, list(seen_prompts))
    interview = Interview(
        user_id=user.id,
        category=payload.category,
        career_role=payload.career_role,
        difficulty=payload.difficulty,
    )
    db.add(interview)
    db.flush()
    for position, item in enumerate(selected):
        db.add(
            InterviewQuestion(
                interview_id=interview.id,
                position=position + 1,
                prompt=item["prompt"],
                question_type=item.get("type", "concept"),
                rubric={"concepts": item.get("concepts", [])},
            )
        )
    svc.audit(db, user.id, "interview.start", str(interview.id), category=payload.category)
    db.commit()
    db.refresh(interview)
    return interview_out(db, interview)


def _evaluate_interview_answer(question: InterviewQuestion, answer: str) -> tuple[float, dict]:
    if question.question_type == "coding" and not sandbox_enabled():
        return 0.0, {
            "technical_correctness": 0.0,
            "sandbox_disabled": True,
            "feedback": SANDBOX_DISABLED_MESSAGE,
            "next_steps": "Practise the concept explanation instead.",
        }
    if question.question_type == "coding":
        tests = []
        for prefix, fixture in CODING_TESTS.items():
            if question.prompt.startswith(prefix):
                tests = fixture
        outcome = evaluate_python(answer, tests)
        score = round(10 * outcome["passed"] / outcome["total"], 1) if outcome["total"] else 0.0
        return score, {
            "technical_correctness": score,
            "sandbox": outcome,
            "feedback": f"Passed {outcome['passed']}/{outcome['total']} test cases.",
            "next_steps": "Review failing cases and edge conditions." if score < 10 else "All tests pass.",
        }
    from app.services.intelligence import evaluate_answer_semantic

    evaluation = evaluate_answer_semantic(question.rubric.get("concepts", []), answer)
    return evaluation.pop("overall"), evaluation


@router.post("/interviews/{interview_id}/answers")
def answer_interview(
    interview_id: uuid.UUID,
    payload: InterviewAnswerIn,
    user: User = Depends(student_only),
    db: Session = Depends(get_db),
):
    interview = db.get(Interview, interview_id)
    if not interview or interview.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Interview not found")
    if interview.status != "in_progress":
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Interview already completed")
    question = db.get(InterviewQuestion, payload.question_id)
    if not question or question.interview_id != interview.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Question not found in this interview")
    if question.answer:
        raise HTTPException(status.HTTP_409_CONFLICT, "Question already answered")
    score, evaluation = _evaluate_interview_answer(question, payload.answer)
    question.answer = payload.answer
    question.score = score
    question.evaluation = evaluation
    db.flush()
    questions = db.scalars(
        select(InterviewQuestion).where(InterviewQuestion.interview_id == interview.id)
    ).all()
    if all(q.answer for q in questions):
        interview.status = "completed"
        interview.completed_at = datetime.now(UTC)
        interview.overall_score = round(sum(q.score or 0 for q in questions) / len(questions), 1)
        weak = [q.prompt[:80] for q in questions if (q.score or 0) < 6]
        interview.feedback = {
            "overall_score": interview.overall_score,
            "weak_topics": weak,
            "recommended_revision": [f"Revise: {w}" for w in weak]
            or ["Keep practising at higher difficulty."],
            "note": "Scores use explicit rubrics and test cases where applicable.",
        }
        skill_name = {
            "Backend Development": "REST APIs",
            "Frontend Development": "React",
            "Full Stack Development": "System Design",
            "HR Interviews": None,
            "Project Explanation": None,
        }.get(interview.category, interview.category)
        if skill_name:
            record_evidence(
                db,
                user.id,
                skill_name,
                EvidenceType.interview_evidenced,
                proficiency=interview.overall_score,
                source_ref=f"interview:{interview.id}",
            )
        svc.audit(db, user.id, "interview.complete", str(interview.id), score=interview.overall_score)
    db.commit()
    db.refresh(interview)
    return interview_out(db, interview)


@router.get("/interviews/coach", dependencies=[Depends(ai_rate_limit)])
def interview_coach_plan(user: User = Depends(student_only), db: Session = Depends(get_db)):
    from app.services.intelligence import interview_coach

    return interview_coach(db, user)


@router.get("/interviews")
def list_interviews(user: User = Depends(student_only), db: Session = Depends(get_db)):
    rows = db.scalars(
        select(Interview).where(Interview.user_id == user.id).order_by(Interview.created_at.desc())
    ).all()
    completed = [r for r in rows if r.overall_score is not None]
    trend = [
        {
            "date": r.completed_at.isoformat() if r.completed_at else None,
            "category": r.category,
            "score": r.overall_score,
        }
        for r in reversed(completed)
    ]
    return {"interviews": [interview_out(db, r, include_questions=False) for r in rows], "trend": trend}


@router.get("/interviews/{interview_id}")
def get_interview(interview_id: uuid.UUID, user: User = Depends(student_only), db: Session = Depends(get_db)):
    interview = db.get(Interview, interview_id)
    if not interview or interview.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Interview not found")
    return interview_out(db, interview)


# ------------------------------------------------------------------ projects
def project_out(
    project: Project, student_project: StudentProject | None = None, recommendation: dict | None = None
) -> dict:
    data = {
        "id": str(project.id),
        "title": project.title,
        "category": project.category,
        "difficulty": project.difficulty,
        "problem_statement": project.problem_statement,
        "use_case": project.use_case,
        "technologies": project.technologies,
        "required_skills": project.required_skills,
        "milestones": project.milestones,
        "deliverables": project.deliverables,
        "learning_objectives": project.learning_objectives,
        "student_status": student_project.status if student_project else None,
        "progress_percent": student_project.progress_percent if student_project else 0,
        "github_url": safe_http_url(student_project.github_url) if student_project else None,
        "description": student_project.description if student_project else None,
    }
    if recommendation:
        data["recommendation"] = recommendation
    return data


@router.get("/projects/recommendations")
def recommend_projects(user: User = Depends(student_only), db: Session = Depends(get_db)):
    ensure_catalogue(db)
    profile = db.scalar(select(StudentProfile).where(StudentProfile.user_id == user.id))
    role = (profile.primary_target_role if profile else None) or "Software Developer"
    report = skill_gap_report(db, user.id, role)
    gap_skills = {i["skill"]: i["priority_score"] for i in (report or {}).get("priority_gaps", [])}
    evidence = student_evidence(db, user.id)
    known = {name for name, e in evidence.items() if e["evidence"]}
    mine = {
        sp.project_id: sp
        for sp in db.scalars(select(StudentProject).where(StudentProject.user_id == user.id))
    }
    scored = []
    for project in db.scalars(select(Project)):
        gap_overlap = [s for s in project.required_skills if s in gap_skills]
        known_overlap = [s for s in project.required_skills if s in known]
        score = round(sum(gap_skills[s] for s in gap_overlap) + 0.5 * len(known_overlap), 2)
        completed = mine.get(project.id) and mine[project.id].status == "completed"
        scored.append(
            (
                score,
                project,
                {
                    "score": score,
                    "target_role": role,
                    "gap_skills_addressed": gap_overlap,
                    "skills_you_already_have_evidence_for": known_overlap,
                    "reason": (
                        f"Addresses your {', '.join(gap_overlap)} gap(s) for {role}."
                        if gap_overlap
                        else f"Builds breadth for {role}."
                    ),
                    "already_completed": bool(completed),
                },
            )
        )
    scored.sort(key=lambda x: -x[0])
    return {"target_role": role, "projects": [project_out(p, mine.get(p.id), rec) for _s, p, rec in scored]}


@router.put("/projects/{project_id}/mine")
def upsert_my_project(
    project_id: uuid.UUID,
    payload: StudentProjectIn,
    user: User = Depends(student_only),
    db: Session = Depends(get_db),
):
    ensure_catalogue(db)
    project = db.get(Project, project_id)
    if not project:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Project not found")
    # github_url scheme/host validated by StudentProjectIn (stored-XSS guard).
    row = db.scalar(
        select(StudentProject).where(
            StudentProject.user_id == user.id, StudentProject.project_id == project.id
        )
    )
    if row is None:
        row = StudentProject(user_id=user.id, project_id=project.id)
        db.add(row)
    data = payload.model_dump(exclude_unset=True)
    for field, value in data.items():
        setattr(row, field, value)
    if row.status == "completed":
        row.progress_percent = 100
        row.completed_at = datetime.now(UTC)
        for skill_name in project.required_skills:
            record_evidence(
                db,
                user.id,
                skill_name,
                EvidenceType.project_evidenced,
                proficiency=6.0,
                source_ref=f"project:{project.id}",
                evidence={"project": project.title, "github_url": row.github_url},
            )
    svc.audit(db, user.id, "project.update", str(project.id), status=row.status)
    db.commit()
    db.refresh(row)
    return project_out(project, row)


@router.get("/projects/mine")
def my_projects(user: User = Depends(student_only), db: Session = Depends(get_db)):
    rows = db.execute(
        select(StudentProject, Project)
        .join(Project, Project.id == StudentProject.project_id)
        .where(StudentProject.user_id == user.id)
        .order_by(StudentProject.updated_at.desc())
    ).all()
    return [project_out(project, sp) for sp, project in rows]
