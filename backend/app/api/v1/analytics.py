"""Phase 8 college analytics + platform admin. Every query is tenant-scoped."""

import csv
import io
import uuid
from collections import Counter
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.permissions import require_roles
from app.db.session import get_db
from app.models.ecosystem import (
    ActivityEntry,
    CommunityMember,
    DirectMessage,
    EmailDelivery,
    Event,
    EventRegistration,
    InstitutionRequest,
    Report,
)
from app.models.entities import (
    AuditLog,
    Department,
    Institution,
    InstitutionMembership,
    RefreshToken,
    Role,
    StudentProfile,
    User,
)
from app.models.platform import (
    AssessmentAttempt,
    Conversation,
    Interview,
    Resume,
    Roadmap,
    RoadmapTask,
    StudentProject,
    StudentSkill,
)
from app.services import core as svc
from app.services.catalogue import skill_gap_report, student_evidence_bulk

router = APIRouter(tags=["analytics"])


def csv_safe_cell(value):
    """Neutralise spreadsheet formula injection in one CSV cell.

    Strings whose first non-whitespace character is a formula trigger
    (= + - @ | %) are prefixed with an apostrophe (and leading whitespace
    dropped) so spreadsheet apps treat them as text. Numbers pass through
    unchanged so numeric columns stay numeric.
    """
    if value is None:
        return ""
    if isinstance(value, (int, float)):
        return value
    text = str(value)
    stripped = text.lstrip(" \t\r\n")
    if stripped[:1] in ("=", "+", "-", "@", "|", "%"):
        return "'" + stripped
    return text


staff_only = require_roles(Role.placement_officer, Role.college_admin, Role.platform_admin)


def _scope(db: Session, user: User, institution_id: uuid.UUID | None) -> list[uuid.UUID]:
    if user.role == Role.platform_admin:
        if institution_id:
            return [institution_id]
        return [i.id for i in db.scalars(select(Institution))]
    allowed = svc.institution_ids_of(db, user.id)
    if institution_id and institution_id not in allowed:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You do not have access to this institution")
    return [institution_id] if institution_id else sorted(allowed, key=str)


def _students(
    db: Session, institution_ids: list[uuid.UUID], department_id: uuid.UUID | None = None
) -> list[tuple]:
    stmt = (
        select(User, StudentProfile, InstitutionMembership, Department)
        .join(StudentProfile, StudentProfile.user_id == User.id)
        .join(InstitutionMembership, InstitutionMembership.user_id == User.id)
        .outerjoin(Department, Department.id == InstitutionMembership.department_id)
        .where(
            User.role == Role.student,
            InstitutionMembership.institution_id.in_(institution_ids),
            InstitutionMembership.affiliation_status == "verified",
        )
    )
    if department_id:
        stmt = stmt.where(InstitutionMembership.department_id == department_id)
    rows = db.execute(stmt).all()
    seen, unique = set(), []
    for row in rows:
        if row[0].id not in seen:
            seen.add(row[0].id)
            unique.append(row)
    return unique


def analytics_payload(
    db: Session, user: User, institution_id=None, department_id=None, days: int = 365
) -> dict:
    institution_ids = _scope(db, user, institution_id)
    students = _students(db, institution_ids, department_id)
    student_ids = [s[0].id for s in students]
    since = datetime.now(UTC) - timedelta(days=days)

    role_distribution = Counter(
        (profile.primary_target_role or "Not chosen") for _u, profile, _m, _d in students
    )
    dept_rows: dict[str, dict] = {}
    for _u, profile, _m, dept in students:
        name = dept.name if dept else "No department"
        entry = dept_rows.setdefault(name, {"department": name, "students": 0, "completeness_total": 0})
        entry["students"] += 1
        entry["completeness_total"] += svc.profile_completeness(profile, True)
    departments = [
        {
            "department": e["department"],
            "students": e["students"],
            "avg_profile_completeness": round(e["completeness_total"] / e["students"]),
        }
        for e in dept_rows.values()
    ]

    attempts, interviews, roadmaps = [], [], []
    gap_counter: Counter = Counter()
    coverage_values = []
    if student_ids:
        attempts = db.scalars(
            select(AssessmentAttempt).where(
                AssessmentAttempt.user_id.in_(student_ids),
                AssessmentAttempt.status == "completed",
                AssessmentAttempt.completed_at >= since,
            )
        ).all()
        interviews = db.scalars(
            select(Interview).where(
                Interview.user_id.in_(student_ids),
                Interview.status == "completed",
                Interview.completed_at >= since,
            )
        ).all()
        roadmaps = db.scalars(
            select(Roadmap).where(Roadmap.user_id.in_(student_ids), Roadmap.status == "active")
        ).all()
        evidence_by_user = student_evidence_bulk(db, student_ids)
        for student_user, profile, _m, _d in students:
            role = profile.primary_target_role
            if not role:
                continue
            report = skill_gap_report(
                db, student_user.id, role, evidence=evidence_by_user.get(student_user.id, {})
            )
            if report:
                coverage_values.append(report["weighted_coverage_percent"])
                for item in report["priority_gaps"]:
                    if item["gap"] > 0:
                        gap_counter[item["skill"]] += 1
    task_total = task_done = 0
    if roadmaps:
        tasks = db.scalars(
            select(RoadmapTask).where(RoadmapTask.roadmap_id.in_([r.id for r in roadmaps]))
        ).all()
        task_total = len(tasks)
        task_done = sum(1 for t in tasks if t.status == "completed")

    return {
        "institution_ids": [str(i) for i in institution_ids],
        "total_students": len(students),
        "career_role_distribution": [{"role": r, "students": c} for r, c in role_distribution.most_common()],
        "departments": departments,
        "common_skill_gaps": [{"skill": s, "students_with_gap": c} for s, c in gap_counter.most_common(10)],
        "avg_verified_coverage_percent": (
            round(sum(coverage_values) / len(coverage_values), 1) if coverage_values else None
        ),
        "assessments": {
            "completed": len(attempts),
            "avg_score_percent": (
                round(sum(a.score_percent or 0 for a in attempts) / len(attempts), 1) if attempts else None
            ),
            "by_category": [
                {"category": c, "attempts": n} for c, n in Counter(a.category for a in attempts).most_common()
            ],
        },
        "roadmaps": {
            "active": len(roadmaps),
            "tasks_total": task_total,
            "tasks_completed": task_done,
            "completion_percent": round(100 * task_done / task_total) if task_total else 0,
        },
        "interviews": {
            "completed": len(interviews),
            "avg_score": (
                round(sum(i.overall_score or 0 for i in interviews) / len(interviews), 1)
                if interviews
                else None
            ),
        },
        "note": "Aggregated from real student records in your institution only. "
        "Coverage is a preparation indicator, not an employment prediction.",
    }


@router.get("/analytics/overview")
def overview(
    institution_id: uuid.UUID | None = None,
    department_id: uuid.UUID | None = None,
    days: int = 365,
    user: User = Depends(staff_only),
    db: Session = Depends(get_db),
):
    return analytics_payload(db, user, institution_id, department_id, max(1, min(days, 3650)))


@router.get("/analytics/report.csv")
def report_csv(
    institution_id: uuid.UUID | None = None,
    department_id: uuid.UUID | None = None,
    user: User = Depends(staff_only),
    db: Session = Depends(get_db),
):
    institution_ids = _scope(db, user, institution_id)
    students = _students(db, institution_ids, department_id)
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(
        [
            "student_name",
            "email",
            "department",
            "graduation_year",
            "primary_target_role",
            "profile_completeness_percent",
            "verified_coverage_percent",
            "top_gap_skills",
        ]
    )
    for student_user, profile, _m, dept in students:
        report = (
            skill_gap_report(db, student_user.id, profile.primary_target_role)
            if profile.primary_target_role
            else None
        )
        # Every cell is escaped, including department/role/gap skills.
        writer.writerow(
            [
                csv_safe_cell(cell)
                for cell in (
                    student_user.full_name,
                    student_user.email,
                    dept.name if dept else "",
                    profile.graduation_year or "",
                    profile.primary_target_role or "",
                    svc.profile_completeness(profile, True),
                    report["weighted_coverage_percent"] if report else "",
                    "; ".join(i["skill"] for i in (report or {}).get("priority_gaps", [])[:3]),
                )
            ]
        )
    svc.audit(db, user.id, "analytics.csv_export", str(institution_ids))
    db.commit()
    return Response(
        content=buffer.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=skillbridge-report.csv"},
    )


@router.get("/analytics/report.pdf")
def report_pdf(
    institution_id: uuid.UUID | None = None,
    department_id: uuid.UUID | None = None,
    user: User = Depends(staff_only),
    db: Session = Depends(get_db),
):
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    from reportlab.pdfgen import canvas

    data = analytics_payload(db, user, institution_id, department_id)
    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=A4)
    y = 280 * mm
    pdf.setFont("Helvetica-Bold", 16)
    pdf.drawString(20 * mm, y, "SkillBridge AI — Institutional Report")
    y -= 10 * mm
    pdf.setFont("Helvetica", 11)
    lines = [
        f"Generated: {datetime.now(UTC).strftime('%Y-%m-%d %H:%M UTC')}",
        f"Total students: {data['total_students']}",
        f"Average verified coverage: {data['avg_verified_coverage_percent']}%",
        f"Assessments completed: {data['assessments']['completed']} "
        f"(avg {data['assessments']['avg_score_percent']}%)",
        f"Roadmap task completion: {data['roadmaps']['completion_percent']}%",
        f"Interviews completed: {data['interviews']['completed']} (avg {data['interviews']['avg_score']}/10)",
        "",
        "Career role distribution:",
        *[f"  {r['role']}: {r['students']}" for r in data["career_role_distribution"]],
        "",
        "Most common skill gaps:",
        *[f"  {g['skill']}: {g['students_with_gap']} students" for g in data["common_skill_gaps"]],
        "",
        "Departments:",
        *[
            f"  {d['department']}: {d['students']} students, "
            f"{d['avg_profile_completeness']}% avg profile completeness"
            for d in data["departments"]
        ],
        "",
        data["note"],
    ]
    for line in lines:
        if y < 20 * mm:
            pdf.showPage()
            y = 280 * mm
            pdf.setFont("Helvetica", 11)
        pdf.drawString(20 * mm, y, line[:110])
        y -= 7 * mm
    pdf.save()
    svc.audit(db, user.id, "analytics.pdf_export", str(data["institution_ids"]))
    db.commit()
    return Response(
        content=buffer.getvalue(),
        media_type="application/pdf",
        headers={"Content-Disposition": "attachment; filename=skillbridge-report.pdf"},
    )


# ------------------------------------------------------------ platform admin
@router.get("/admin/overview")
def admin_overview(admin: User = Depends(require_roles(Role.platform_admin)), db: Session = Depends(get_db)):
    def count(model, *conditions):
        stmt = select(func.count()).select_from(model)
        for condition in conditions:
            stmt = stmt.where(condition)
        return db.scalar(stmt) or 0

    return {
        "users": count(User),
        "students": count(User, User.role == Role.student),
        "staff": count(User, User.role.in_([Role.placement_officer, Role.college_admin])),
        "institutions": count(Institution),
        "departments": count(Department),
        "assessments_completed": count(AssessmentAttempt, AssessmentAttempt.status == "completed"),
        "interviews_completed": count(Interview, Interview.status == "completed"),
        "active_roadmaps": count(Roadmap, Roadmap.status == "active"),
        "skill_evidence_records": count(StudentSkill),
        "platform_admins": count(User, User.role == Role.platform_admin),
        "pending_college_requests": count(InstitutionRequest, InstitutionRequest.status == "pending"),
        "pending_affiliations": count(
            InstitutionMembership, InstitutionMembership.affiliation_status == "pending"
        ),
        "open_reports": count(Report, Report.status == "open"),
        "community_events_unverified": count(Event, Event.verification_status == "community"),
        "unverified_users": count(User, User.is_email_verified.is_(False)),
        "inactive_users": count(User, User.is_active.is_(False)),
        "email_failures_7d": count(
            EmailDelivery,
            EmailDelivery.status == "failed",
            EmailDelivery.created_at >= datetime.now(UTC) - timedelta(days=7),
        ),
    }


@router.get("/admin/product-analytics")
def product_analytics(
    admin: User = Depends(require_roles(Role.platform_admin)), db: Session = Depends(get_db)
):
    """Privacy-conscious product funnel: aggregate distinct-student counts only.

    Derived from existing records; no names, emails, scores or content, and no
    third-party tracking. Percentages use registered students as denominator.
    Retention proxy = students with an accountability activity entry in window
    (labelled as such; it is not a login metric).
    """
    students = db.scalar(select(func.count()).select_from(User).where(User.role == Role.student)) or 0

    def distinct_users(model, column, *conditions):
        stmt = select(func.count(func.distinct(column))).select_from(model)
        for c in conditions:
            stmt = stmt.where(c)
        return db.scalar(stmt) or 0

    def pct(n):
        return round(100 * n / students, 1) if students else 0.0

    profiles = db.scalars(select(StudentProfile)).all()
    profile_done = sum(
        1 for pr in profiles if pr.primary_target_role and pr.graduation_year and pr.weekly_study_hours
    )
    funnel = [
        ("registered", students),
        ("profile_core_complete", profile_done),
        ("resume_uploaded", distinct_users(Resume, Resume.user_id)),
        ("career_selected", sum(1 for pr in profiles if pr.primary_target_role)),
        (
            "assessment_completed",
            distinct_users(
                AssessmentAttempt, AssessmentAttempt.user_id, AssessmentAttempt.status == "completed"
            ),
        ),
        ("roadmap_created", distinct_users(Roadmap, Roadmap.user_id)),
        (
            "interview_completed",
            distinct_users(Interview, Interview.user_id, Interview.status == "completed"),
        ),
    ]
    now = datetime.now(UTC)
    adoption = {
        "communities_joined": distinct_users(CommunityMember, CommunityMember.user_id),
        "events_registered": distinct_users(EventRegistration, EventRegistration.user_id),
        "messages_sent": distinct_users(DirectMessage, DirectMessage.sender_id),
        "assistant_used": distinct_users(Conversation, Conversation.user_id),
        "projects_saved": distinct_users(StudentProject, StudentProject.user_id),
    }
    return {
        "students_registered": students,
        "funnel": [{"stage": k, "students": v, "percent_of_registered": pct(v)} for k, v in funnel],
        "feature_adoption_students": adoption,
        "activity_retention_proxy": {
            "active_7d": distinct_users(
                ActivityEntry, ActivityEntry.user_id, ActivityEntry.activity_date >= now - timedelta(days=7)
            ),
            "active_30d": distinct_users(
                ActivityEntry, ActivityEntry.user_id, ActivityEntry.activity_date >= now - timedelta(days=30)
            ),
            "note": "Accountability activity entries only; not logins or page views.",
        },
        "privacy_note": (
            "Aggregate counts only. No personal data, scores, or content; "
            "no third-party analytics."
        ),
    }


@router.get("/admin/users")
def admin_users(
    role: str | None = None,
    search: str | None = None,
    limit: int = 50,
    offset: int = 0,
    admin: User = Depends(require_roles(Role.platform_admin)),
    db: Session = Depends(get_db),
):
    if role and role not in {r.value for r in Role}:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Unknown role")
    limit = max(1, min(limit, 200))
    offset = max(0, offset)
    stmt = select(User)
    if role:
        stmt = stmt.where(User.role == role)
    if search:
        like = f"%{search}%"
        stmt = stmt.where(User.email.ilike(like) | User.full_name.ilike(like))
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.order_by(User.created_at.desc()).limit(limit).offset(offset)).all()
    return {
        "total": total,
        "items": [
            {
                "id": str(u.id),
                "email": u.email,
                "full_name": u.full_name,
                "role": u.role.value,
                "is_active": u.is_active,
                "is_email_verified": u.is_email_verified,
                "created_at": u.created_at.isoformat() if u.created_at else None,
            }
            for u in rows
        ],
    }


@router.get("/admin/audit-logs")
def audit_logs(
    action: str | None = Query(default=None, max_length=80),
    q: str = Query(default="", max_length=120),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    admin: User = Depends(require_roles(Role.platform_admin)),
    db: Session = Depends(get_db),
):
    stmt = select(AuditLog)
    if action:
        stmt = stmt.where(AuditLog.action == action)
    if q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(AuditLog.action.ilike(like) | AuditLog.target.ilike(like))
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.order_by(AuditLog.created_at.desc()).limit(limit).offset(offset)).all()
    items = []
    for r in rows:
        actor = db.get(User, r.actor_id) if r.actor_id else None
        items.append(
            {
                "id": str(r.id),
                "actor_id": str(r.actor_id) if r.actor_id else None,
                "actor_name": actor.full_name if actor else None,
                "actor_email": actor.email if actor else None,
                "action": r.action,
                "target": r.target,
                "metadata": r.metadata_json,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
        )
    return {"total": total, "items": items}


class UserStatusIn(BaseModel):
    is_active: bool
    reason: str | None = Field(default=None, max_length=1000)


@router.patch("/admin/users/{user_id}/status")
def admin_set_user_status(
    user_id: uuid.UUID,
    payload: UserStatusIn,
    admin: User = Depends(require_roles(Role.platform_admin)),
    db: Session = Depends(get_db),
):
    """Suspend/reactivate an account. Suspension blocks login, refresh and
    existing access tokens (get_current_user checks is_active) and revokes
    refresh tokens. The last active platform admin cannot be suspended."""
    target = db.get(User, user_id)
    if not target:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")
    if not payload.is_active:
        if target.id == admin.id:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "You cannot suspend your own account")
        if target.role == Role.platform_admin:
            active_admins = db.scalar(
                select(func.count())
                .select_from(User)
                .where(User.role == Role.platform_admin, User.is_active.is_(True))
            )
            if (active_admins or 0) <= 1:
                raise HTTPException(
                    status.HTTP_409_CONFLICT,
                    "Cannot suspend the last active platform administrator",
                )
        if not (payload.reason or "").strip():
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "A suspension reason is required")
    target.is_active = payload.is_active
    if not payload.is_active:
        now = datetime.now(UTC)
        for token in db.scalars(
            select(RefreshToken).where(RefreshToken.user_id == target.id, RefreshToken.revoked_at.is_(None))
        ):
            token.revoked_at = now
    svc.audit(
        db,
        admin.id,
        "admin.user_suspend" if not payload.is_active else "admin.user_reactivate",
        str(target.id),
        reason=(payload.reason or "")[:200],
    )
    db.commit()
    return {"id": str(target.id), "is_active": target.is_active}


@router.get("/admin/system")
def admin_system(admin: User = Depends(require_roles(Role.platform_admin)), db: Session = Depends(get_db)):
    """Operational health for admins: delivery failures and queue depths.
    Never returns secrets."""
    from app.core.config import get_settings

    settings = get_settings()
    since = datetime.now(UTC) - timedelta(days=7)

    def count(model, *conditions):
        stmt = select(func.count()).select_from(model)
        for c in conditions:
            stmt = stmt.where(c)
        return db.scalar(stmt) or 0

    recent_failures = db.scalars(
        select(EmailDelivery)
        .where(EmailDelivery.status == "failed")
        .order_by(EmailDelivery.created_at.desc())
        .limit(20)
    ).all()
    last_sent = db.scalar(select(func.max(EmailDelivery.created_at)).where(EmailDelivery.status == "sent"))
    return {
        "email_provider": settings.email_provider,
        "smtp_configured": settings.smtp_configured,
        "last_email_sent_at": last_sent.isoformat() if last_sent else None,
        "storage_backend": settings.storage_backend,
        "rate_limit_backend": settings.rate_limit_backend,
        "celery_enabled": settings.celery_enabled,
        "sandbox_mode": settings.sandbox_mode,
        "email_sent_7d": count(
            EmailDelivery, EmailDelivery.status == "sent", EmailDelivery.created_at >= since
        ),
        "email_failed_7d": count(
            EmailDelivery, EmailDelivery.status == "failed", EmailDelivery.created_at >= since
        ),
        "email_console_7d": count(
            EmailDelivery, EmailDelivery.status == "console", EmailDelivery.created_at >= since
        ),
        "recent_email_failures": [
            {
                "recipient": d.recipient,
                "kind": d.kind,
                "error_type": d.error_type,
                "created_at": d.created_at.isoformat() if d.created_at else None,
            }
            for d in recent_failures
        ],
        "pending_college_requests": count(InstitutionRequest, InstitutionRequest.status == "pending"),
        "open_reports": count(Report, Report.status == "open"),
    }


@router.get("/admin/configuration")
def configuration(admin: User = Depends(require_roles(Role.platform_admin))):
    from app.core.config import get_settings

    settings = get_settings()
    return {
        "environment": settings.environment,
        "database": "postgresql" if settings.database_url.startswith("postgresql") else "sqlite (dev)",
        "ai_engine": "local-deterministic-nlp",
        "external_ai_calls": False,
        "embedding_provider": settings.embedding_provider,
        "email_provider": settings.email_provider,
        "max_resume_mb": settings.max_resume_mb,
        "note": "Secrets are never returned by this endpoint.",
    }
