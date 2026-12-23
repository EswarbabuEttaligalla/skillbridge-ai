"""Cross-college student ecosystem API.

Privacy rules enforced here: public payloads never include email, phone,
assessment scores or other private career data; college affiliation and
skills are never auto-verified; blocks hide users from each other.
"""

import re
import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from app.core.permissions import ai_rate_limit, auth_rate_limit, get_current_user, require_roles
from app.core.urls import safe_http_url, validate_http_url
from app.db.session import get_db
from app.models.ecosystem import (
    Announcement,
    Block,
    Connection,
    Follow,
    InstitutionRequest,
    Notification,
    NotificationPreference,
)
from app.models.entities import (
    Department,
    Institution,
    InstitutionMembership,
    Role,
    StudentProfile,
    User,
)
from app.models.platform import EvidenceType, Project, Skill, StudentProject, StudentSkill
from app.services import core as svc
from app.services.email import get_email_service

router = APIRouter(tags=["ecosystem"])
student_only = require_roles(Role.student)


def _url_validator(*fields: str):
    """Pydantic field validator rejecting non-http(s) URLs (stored XSS)."""

    @field_validator(*fields)
    @classmethod
    def _check(cls, value):
        return validate_http_url(value)

    return _check


def _deliver_decision_email(*, to: str, subject: str, body: str) -> None:
    """Background college-decision email. Runs after the response so a
    slow/failing SMTP server can never block or fail the admin decision;
    failure is recorded in email_deliveries by the email service."""
    try:
        get_email_service().send_notification_email(
            to=to, subject=subject, body=body, kind="college_request_decision"
        )
    except Exception:
        pass  # recorded in email_deliveries for admin monitoring


def _queue_decision_email(background: BackgroundTasks, *, to: str, subject: str, body: str) -> None:
    background.add_task(_deliver_decision_email, to=to, subject=subject, body=body)


CRITICAL_KINDS = {
    "college_request_submitted",
    "college_request_approved",
    "college_request_rejected",
    "college_verified",
    "college_verification_rejected",
    "report_resolved",
    "announcement",
    "account_suspended",
}


def notify(db: Session, user_id: uuid.UUID, kind: str, title: str, body: str = "", link=None):
    if kind not in CRITICAL_KINDS:
        pref = db.scalar(select(NotificationPreference).where(NotificationPreference.user_id == user_id))
        if pref and kind in (pref.muted_kinds or []):
            return
    db.add(Notification(user_id=user_id, kind=kind, title=title, body=body, link=link))


def pair_key(a: uuid.UUID, b: uuid.UUID) -> str:
    x, y = sorted([str(a), str(b)])
    return f"{x}:{y}"


def blocked_ids(db: Session, user_id: uuid.UUID) -> set[uuid.UUID]:
    rows = db.scalars(select(Block).where(or_(Block.blocker_id == user_id, Block.blocked_id == user_id)))
    out = set()
    for r in rows:
        out.add(r.blocked_id if r.blocker_id == user_id else r.blocker_id)
    return out


def is_blocked(db: Session, a: uuid.UUID, b: uuid.UUID) -> bool:
    return b in blocked_ids(db, a)


def verified_institution_ids(db: Session, user_id: uuid.UUID) -> set[uuid.UUID]:
    """Institutions the user verifiably belongs to (staff memberships and
    join-code/approved student affiliations; never self-selected)."""
    return {m.institution_id for m in svc.memberships_of(db, user_id) if m.affiliation_status == "verified"}


def require_own_verified_institution(db: Session, user: User, institution_id) -> None:
    if institution_id is not None and institution_id not in verified_institution_ids(db, user.id):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "institution_id must be your own verified institution, or null",
        )


def connection_between(db: Session, a: uuid.UUID, b: uuid.UUID) -> Connection | None:
    return db.scalar(select(Connection).where(Connection.pair_key == pair_key(a, b)))


def are_connected(db: Session, a: uuid.UUID, b: uuid.UUID) -> bool:
    c = connection_between(db, a, b)
    return bool(c and c.status == "accepted")


# ---------------------------------------------------------------- colleges
class CollegeOut(BaseModel):
    id: uuid.UUID
    name: str
    code: str
    university: str | None
    city: str | None
    state: str | None
    country: str | None
    institution_type: str | None
    website_url: str | None
    logo_url: str | None
    description: str | None
    student_count: int = 0


def college_out(db: Session, inst: Institution) -> CollegeOut:
    count = (
        db.scalar(
            select(func.count())
            .select_from(InstitutionMembership)
            .where(InstitutionMembership.institution_id == inst.id)
        )
        or 0
    )
    return CollegeOut(
        id=inst.id,
        name=inst.name,
        code=inst.code,
        university=inst.university,
        city=inst.city,
        state=inst.state,
        country=inst.country,
        institution_type=inst.institution_type,
        website_url=safe_http_url(inst.website_url),
        logo_url=safe_http_url(inst.logo_url),
        description=inst.description,
        student_count=count,
    )


@router.get("/colleges", response_model=list[CollegeOut], dependencies=[Depends(auth_rate_limit)])
def search_colleges(
    q: str = Query(default="", max_length=120),
    city: str | None = Query(default=None, max_length=120),
    state: str | None = Query(default=None, max_length=120),
    limit: int = Query(default=20, ge=1, le=50),
    db: Session = Depends(get_db),
):
    """Public directory search (also powers registration autocomplete).
    Only directory-approved, active colleges; join codes never exposed."""
    stmt = select(Institution).where(
        Institution.is_active.is_(True), Institution.directory_status == "approved"
    )
    if q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                Institution.name.ilike(like),
                Institution.university.ilike(like),
                Institution.city.ilike(like),
                Institution.code.ilike(like),
            )
        )
    if city:
        stmt = stmt.where(Institution.city.ilike(f"%{city}%"))
    if state:
        stmt = stmt.where(Institution.state.ilike(f"%{state}%"))
    rows = db.scalars(stmt.order_by(Institution.name).limit(limit))
    return [college_out(db, r) for r in rows]


@router.get("/colleges/{college_id}", response_model=CollegeOut)
def college_detail(
    college_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    inst = db.get(Institution, college_id)
    if not inst or not inst.is_active or inst.directory_status != "approved":
        raise HTTPException(status.HTTP_404_NOT_FOUND, "College not found")
    return college_out(db, inst)


@router.post("/colleges/{college_id}/select")
def select_college(
    college_id: uuid.UUID,
    user: User = Depends(student_only),
    db: Session = Depends(get_db),
):
    """Choose/update your college. Affiliation becomes 'selected' —
    explicitly NOT verified until staff approval or a join code."""
    inst = db.get(Institution, college_id)
    if not inst or not inst.is_active or inst.directory_status != "approved":
        raise HTTPException(status.HTTP_404_NOT_FOUND, "College not found")
    existing = svc.memberships_of(db, user.id)
    if existing and existing[0].institution_id == inst.id:
        return svc.profile_payload(db, user)
    if existing:
        if existing[0].affiliation_status == "verified":
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                "Your verified college can only be changed by your college or support",
            )
        db.delete(existing[0])
        db.flush()
    svc.join_institution(db, user, inst, affiliation_status="selected")
    svc.audit(db, user.id, "college.select", str(inst.id))
    db.commit()
    return svc.profile_payload(db, user)


@router.post("/colleges/me/request-verification")
def request_verification(user: User = Depends(student_only), db: Session = Depends(get_db)):
    existing = svc.memberships_of(db, user.id)
    if not existing:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Select your college first")
    m = existing[0]
    if m.affiliation_status == "verified":
        return svc.profile_payload(db, user)
    m.affiliation_status = "pending"
    staff_ids = db.scalars(
        select(InstitutionMembership.user_id).where(
            InstitutionMembership.institution_id == m.institution_id,
            InstitutionMembership.role_in_institution.in_([Role.college_admin, Role.placement_officer]),
        )
    ).all()
    admin_ids = db.scalars(select(User.id).where(User.role == Role.platform_admin)).all()
    for sid in set(staff_ids) | set(admin_ids):
        notify(
            db,
            sid,
            "affiliation_review",
            "Affiliation verification requested",
            f"{user.full_name} requested affiliation verification.",
            "/admin",
        )
    svc.audit(db, user.id, "college.verification_request", str(m.institution_id))
    db.commit()
    return svc.profile_payload(db, user)


@router.get("/colleges/{college_id}/affiliation-requests")
def affiliation_queue(
    college_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    if not svc.can_manage_institution(db, user, college_id) and user.role not in (Role.placement_officer,):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You cannot review affiliations here")
    if user.role == Role.placement_officer and college_id not in svc.institution_ids_of(db, user.id):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You cannot review affiliations here")
    rows = db.execute(
        select(InstitutionMembership, User)
        .join(User, User.id == InstitutionMembership.user_id)
        .where(
            InstitutionMembership.institution_id == college_id,
            InstitutionMembership.affiliation_status.in_(["selected", "pending"]),
        )
    ).all()
    return [
        {
            "membership_id": m.id,
            "user_id": u.id,
            "full_name": u.full_name,
            "email": u.email,
            "affiliation_status": m.affiliation_status,
        }
        for m, u in rows
    ]


class AffiliationDecisionIn(BaseModel):
    approve: bool
    reason: str | None = Field(default=None, max_length=1000)


@router.post("/colleges/{college_id}/affiliation-requests/{membership_id}/decide")
def decide_affiliation(
    college_id: uuid.UUID,
    membership_id: uuid.UUID,
    payload: AffiliationDecisionIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if user.role == Role.platform_admin:
        pass
    elif user.role in (Role.college_admin, Role.placement_officer) and (
        college_id in svc.institution_ids_of(db, user.id)
    ):
        pass
    else:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You cannot review affiliations here")
    m = db.get(InstitutionMembership, membership_id)
    if not m or m.institution_id != college_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Affiliation request not found")
    if m.role_in_institution != Role.student:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Only student affiliations are reviewed here"
        )
    if m.affiliation_status == "verified" and not payload.approve:
        raise HTTPException(status.HTTP_409_CONFLICT, "A verified affiliation cannot be downgraded here")
    if not payload.approve and not (payload.reason or "").strip():
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "A reason is required when rejecting")
    if payload.approve:
        m.affiliation_status = "verified"
        notify(
            db,
            m.user_id,
            "college_verified",
            "College affiliation verified",
            "Your college affiliation is now verified.",
            "/colleges",
        )
    else:
        m.affiliation_status = "selected"
        notify(
            db,
            m.user_id,
            "college_verification_rejected",
            "College verification not approved",
            (payload.reason or "Your college could not verify your affiliation yet.").strip(),
            "/colleges",
        )
    svc.audit(
        db,
        user.id,
        "college.affiliation_decide",
        str(m.id),
        approve=payload.approve,
        reason=(payload.reason or "")[:200],
    )
    db.commit()
    return {"membership_id": m.id, "affiliation_status": m.affiliation_status}


class CollegeRequestIn(BaseModel):
    name: str = Field(min_length=3, max_length=240)
    university: str | None = Field(default=None, max_length=240)
    city: str | None = Field(default=None, max_length=120)
    state: str | None = Field(default=None, max_length=120)
    country: str | None = Field(default=None, max_length=120)
    institution_type: str | None = Field(default=None, max_length=80)
    website_url: str | None = Field(default=None, max_length=500)

    _check_website = _url_validator("website_url")


def _normalize(value: str | None) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (value or "").lower()).strip()


def _college_key(name, city=None, state=None, country=None) -> str:
    return "|".join(_normalize(v) for v in (name, city, state, country))


def _valid_website(url: str | None) -> str | None:
    try:
        return validate_http_url(url)
    except ValueError:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "College website must be a valid http(s) URL",
        ) from None


def _request_out(r: InstitutionRequest, db: Session | None = None) -> dict:
    requester = db.get(User, r.requested_by) if db else None
    reviewer = db.get(User, r.reviewed_by) if db and r.reviewed_by else None
    return {
        "id": r.id,
        "name": r.name,
        "university": r.university,
        "city": r.city,
        "state": r.state,
        "country": r.country,
        "institution_type": r.institution_type,
        "website_url": safe_http_url(r.website_url),
        "status": r.status,
        "institution_id": r.institution_id,
        "decision_reason": r.decision_reason,
        "reviewed_at": r.reviewed_at,
        "reviewed_by_name": reviewer.full_name if reviewer else None,
        "requested_by_name": requester.full_name if requester else None,
        "requested_by_email": requester.email if requester else None,
        "created_at": r.created_at,
    }


def _duplicate_institution(db: Session, name, city, state, country, website_url=None):
    """Exact normalised name+location match, or same website host.
    Similar names alone never merge different institutions."""
    key = _college_key(name, city, state, country)
    name_key = _normalize(name)
    for inst in db.scalars(select(Institution)):
        if _college_key(inst.name, inst.city, inst.state, inst.country) == key:
            return inst
        if _normalize(inst.name) == name_key and _normalize(inst.city) == _normalize(city) and city:
            return inst
        if website_url and inst.website_url:

            def host(u):
                return re.sub(r"^https?://(www\.)?", "", u.lower()).split("/")[0]

            if host(website_url) == host(inst.website_url):
                return inst
    return None


@router.post("/college-requests", status_code=status.HTTP_201_CREATED)
def request_college(
    payload: CollegeRequestIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    website = _valid_website(payload.website_url)
    existing = _duplicate_institution(db, payload.name, payload.city, payload.state, payload.country, website)
    if existing and existing.directory_status == "approved" and existing.is_active:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "This college is already in the directory; search for it"
        )
    key = _college_key(payload.name, payload.city, payload.state, payload.country)
    pending = db.scalar(
        select(InstitutionRequest).where(
            InstitutionRequest.normalized_key == key,
            InstitutionRequest.status == "pending",
        )
    )
    if pending:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "A request for this college is already pending review by the "
            "SkillBridge AI Platform Administration team",
        )
    data = payload.model_dump()
    data["website_url"] = website
    data["name"] = payload.name.strip()
    r = InstitutionRequest(requested_by=user.id, normalized_key=key, **data)
    db.add(r)
    db.flush()
    notify(
        db,
        user.id,
        "college_request_submitted",
        "College request received",
        f"Your request for {r.name} is pending review by the SkillBridge AI "
        "Platform Administration team. Submitting a request does not verify "
        "your college affiliation.",
        "/colleges",
    )
    for admin_id in db.scalars(select(User.id).where(User.role == Role.platform_admin)):
        notify(
            db,
            admin_id,
            "college_request_review",
            "New college request to review",
            f"{user.full_name} requested {r.name}.",
            "/admin",
        )
    svc.audit(db, user.id, "college.request_create", str(r.id), name=r.name)
    db.commit()
    db.refresh(r)
    return _request_out(r, db)


@router.get("/college-requests/mine")
def my_college_requests(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(
        select(InstitutionRequest)
        .where(InstitutionRequest.requested_by == user.id)
        .order_by(InstitutionRequest.created_at.desc())
    )
    return [_request_out(r, db) for r in rows]


@router.get("/admin/college-requests")
def admin_college_requests(
    status_filter: str | None = Query(default=None, alias="status", max_length=20),
    q: str = Query(default="", max_length=120),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    admin: User = Depends(require_roles(Role.platform_admin)),
    db: Session = Depends(get_db),
):
    stmt = select(InstitutionRequest)
    if status_filter:
        if status_filter not in ("pending", "approved", "rejected"):
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Unknown status filter")
        stmt = stmt.where(InstitutionRequest.status == status_filter)
    if q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                InstitutionRequest.name.ilike(like),
                InstitutionRequest.city.ilike(like),
                InstitutionRequest.university.ilike(like),
            )
        )
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.order_by(InstitutionRequest.created_at.desc()).limit(limit).offset(offset)).all()
    return {"total": total, "items": [_request_out(r, db) for r in rows]}


class CollegeRequestDecisionIn(BaseModel):
    approve: bool
    reason: str | None = Field(default=None, max_length=1000)


@router.post("/admin/college-requests/{request_id}/decide")
def decide_college_request(
    request_id: uuid.UUID,
    payload: CollegeRequestDecisionIn,
    background: BackgroundTasks,
    admin: User = Depends(require_roles(Role.platform_admin)),
    db: Session = Depends(get_db),
):
    r = db.get(InstitutionRequest, request_id)
    if not r:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "College request not found")
    if r.status != "pending":
        raise HTTPException(status.HTTP_409_CONFLICT, "This request was already reviewed")
    if not payload.approve and not (payload.reason or "").strip():
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "A rejection reason is required so the student knows what to correct",
        )
    r.reviewed_by = admin.id
    r.reviewed_at = datetime.now(UTC)
    r.decision_reason = (payload.reason or "").strip() or None
    requester = db.get(User, r.requested_by)
    if payload.approve:
        # Re-check duplicates at approval time; link instead of duplicating.
        inst = _duplicate_institution(db, r.name, r.city, r.state, r.country, r.website_url)
        if inst is None:
            base = re.sub(r"[^A-Z0-9]+", "-", r.name.upper()).strip("-")[:30] or "COLLEGE"
            code, n = base, 1
            while db.scalar(select(Institution).where(Institution.code == code)):
                n += 1
                code = f"{base}-{n}"
            inst = Institution(
                name=r.name,
                code=code,
                join_code=svc.generate_join_code(db),
                university=r.university,
                city=r.city,
                state=r.state,
                country=r.country,
                institution_type=r.institution_type,
                website_url=r.website_url,
                directory_status="approved",
            )
            db.add(inst)
            db.flush()
        else:
            inst.directory_status = "approved"
            inst.is_active = True
        r.institution_id = inst.id
        r.status = "approved"
        notify(
            db,
            r.requested_by,
            "college_request_approved",
            "College added to the directory",
            f"{r.name} is now searchable. Select it to link your affiliation; "
            "affiliation is verified separately by your college.",
            "/colleges",
        )
    else:
        r.status = "rejected"
        notify(
            db,
            r.requested_by,
            "college_request_rejected",
            "College request not approved",
            f"The request for {r.name} was not approved. Reason: {r.decision_reason}",
            "/colleges",
        )
    svc.audit(
        db,
        admin.id,
        "college.request_decide",
        str(r.id),
        approve=payload.approve,
        reason=(r.decision_reason or "")[:200],
    )
    db.commit()
    # Email is a secondary channel sent in the background: slow/failing
    # SMTP can neither block the admin response nor remove the in-app
    # notice (same fix class as the auth email hangs).
    if requester:
        outcome = "approved" if payload.approve else "not approved"
        detail = (
            f"{r.name} is now in the SkillBridge AI college directory."
            if payload.approve
            else f"Reason: {r.decision_reason}"
        )
        _queue_decision_email(
            background,
            to=requester.email,
            subject=f"College request {outcome}: {r.name}",
            body=f"Your college request for {r.name} was {outcome}.\n\n{detail}",
        )
    db.refresh(r)
    return _request_out(r, db)


# ------------------------------------------------------- public profiles


def public_profile(db: Session, viewer: User, student: User) -> dict | None:
    profile = db.scalar(select(StudentProfile).where(StudentProfile.user_id == student.id))
    if not profile:
        return None
    if student.id != viewer.id and (not profile.is_public or is_blocked(db, viewer.id, student.id)):
        return None
    vis = profile.visibility or {}
    memberships = svc.memberships_of(db, student.id)
    m = memberships[0] if memberships else None
    inst = db.get(Institution, m.institution_id) if m else None
    dept = db.get(Department, m.department_id) if m and m.department_id else None
    skills = []
    if vis.get("skills", True):
        rows = db.execute(
            select(StudentSkill, Skill)
            .join(Skill, Skill.id == StudentSkill.skill_id)
            .where(StudentSkill.user_id == student.id)
        ).all()
        best: dict[str, str] = {}
        order = {
            EvidenceType.self_reported: 0,
            EvidenceType.resume_mentioned: 1,
            EvidenceType.project_evidenced: 2,
            EvidenceType.interview_evidenced: 3,
            EvidenceType.assessment_verified: 4,
        }
        for ss, sk in rows:
            if sk.name not in best or order[ss.evidence_type] > order[EvidenceType(best[sk.name])]:
                best[sk.name] = ss.evidence_type.value
        skills = [{"name": n, "evidence": e} for n, e in sorted(best.items())]
    projects = []
    if vis.get("projects", True):
        rows = db.execute(
            select(StudentProject, Project)
            .join(Project, Project.id == StudentProject.project_id)
            .where(
                StudentProject.user_id == student.id,
                StudentProject.status.in_(["in_progress", "completed"]),
            )
        ).all()
        projects = [
            {"title": p.title, "status": sp.status, "github_url": safe_http_url(sp.github_url)}
            for sp, p in rows
        ]
    conn = connection_between(db, viewer.id, student.id) if viewer.id != student.id else None
    following = bool(
        db.scalar(select(Follow).where(Follow.follower_id == viewer.id, Follow.followee_id == student.id))
    )
    return {
        "user_id": student.id,
        "name": profile.display_name or student.full_name,
        "headline": profile.headline,
        "photo_url": safe_http_url(profile.profile_photo_url),
        "college": inst.name if inst else None,
        "college_id": inst.id if inst else None,
        "affiliation_status": m.affiliation_status if m else None,
        "city": inst.city if inst else None,
        "state": inst.state if inst else None,
        "degree": profile.degree,
        "department": dept.name if dept else profile.specialisation,
        "graduation_year": profile.graduation_year,
        "bio": profile.bio if vis.get("bio", True) else None,
        "target_roles": profile.target_roles or [],
        "career_interests": profile.career_interests,
        "learning_interests": profile.learning_interests or [],
        "availability": profile.availability,
        "achievements": profile.achievements or [],
        "certifications": profile.certifications or [],
        "github_url": safe_http_url(profile.github_url) if vis.get("links", True) else None,
        "linkedin_url": safe_http_url(profile.linkedin_url) if vis.get("links", True) else None,
        "portfolio_url": safe_http_url(profile.portfolio_url) if vis.get("links", True) else None,
        "skills": skills,
        "verified_skills": [s["name"] for s in skills if s["evidence"] == "ASSESSMENT_VERIFIED"],
        "projects": projects,
        "profile_completeness": svc.profile_completeness(profile, bool(m)),
        "connection_status": conn.status if conn else None,
        "connection_id": conn.id if conn else None,
        "connection_direction": (
            "outgoing" if conn and conn.requester_id == viewer.id else "incoming" if conn else None
        ),
        "is_following": following,
        "is_self": viewer.id == student.id,
    }


@router.get("/discover/students")
def discover_students(
    q: str = Query(default="", max_length=120),
    college_id: uuid.UUID | None = None,
    city: str | None = Query(default=None, max_length=120),
    skill: str | None = Query(default=None, max_length=80),
    department: str | None = Query(default=None, max_length=120),
    graduation_year: int | None = None,
    career_interest: str | None = Query(default=None, max_length=120),
    target_role: str | None = Query(default=None, max_length=80),
    has_projects: bool = False,
    limit: int = Query(default=30, ge=1, le=60),
    offset: int = Query(default=0, ge=0),
    viewer: User = Depends(student_only),
    db: Session = Depends(get_db),
):
    stmt = (
        select(User)
        .join(StudentProfile, StudentProfile.user_id == User.id)
        .where(
            User.role == Role.student,
            User.is_active.is_(True),
            StudentProfile.is_public.is_(True),
            User.id != viewer.id,
        )
    )
    blocked = blocked_ids(db, viewer.id)
    if blocked:
        stmt = stmt.where(User.id.not_in(blocked))
    if q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(User.full_name.ilike(like), StudentProfile.display_name.ilike(like)))
    if graduation_year:
        stmt = stmt.where(StudentProfile.graduation_year == graduation_year)
    if department:
        stmt = stmt.where(StudentProfile.specialisation.ilike(f"%{department}%"))
    if career_interest:
        stmt = stmt.where(StudentProfile.career_interests.ilike(f"%{career_interest}%"))
    users = list(db.scalars(stmt.limit(500)))
    # Membership/skill/project filters applied on the bounded candidate set.
    out = []
    for u in users:
        m = svc.memberships_of(db, u.id)
        inst = db.get(Institution, m[0].institution_id) if m else None
        if college_id and (not inst or inst.id != college_id):
            continue
        if city and (not inst or not inst.city or city.lower() not in inst.city.lower()):
            continue
        payload = public_profile(db, viewer, u)
        if not payload:
            continue
        if skill and skill.lower() not in [s["name"].lower() for s in payload["skills"]]:
            continue
        if target_role and target_role not in payload["target_roles"]:
            continue
        if has_projects and not payload["projects"]:
            continue
        out.append(payload)
    total = len(out)
    return {"items": out[offset : offset + limit], "total": total}


@router.get("/discover/recommended")
def recommended_students(
    limit: int = Query(default=10, ge=1, le=30),
    viewer: User = Depends(student_only),
    db: Session = Depends(get_db),
):
    """Deterministic similarity: shared target roles, learning interests,
    verified/self skills and college. No invented scores shown to users
    beyond a plain 'shared interests' list."""
    mine = public_profile(db, viewer, viewer)
    my_roles = set(mine["target_roles"]) if mine else set()
    my_interests = {i.lower() for i in (mine["learning_interests"] if mine else [])}
    my_skills = {s["name"].lower() for s in (mine["skills"] if mine else [])}
    result = discover_students(
        q="",
        college_id=None,
        city=None,
        skill=None,
        department=None,
        graduation_year=None,
        career_interest=None,
        target_role=None,
        has_projects=False,
        limit=60,
        offset=0,
        viewer=viewer,
        db=db,
    )
    scored = []
    for item in result["items"]:
        shared = []
        shared += [f"Target role: {r}" for r in item["target_roles"] if r in my_roles]
        shared += [f"Interest: {i}" for i in item["learning_interests"] if i.lower() in my_interests]
        shared += [f"Skill: {s['name']}" for s in item["skills"] if s["name"].lower() in my_skills]
        if mine and item["college_id"] and item["college_id"] == mine["college_id"]:
            shared.append("Same college")
        if item["availability"] and "project" in item["availability"].lower():
            shared.append("Open to project collaboration")
        scored.append((len(shared), {**item, "shared": shared[:5]}))
    scored.sort(key=lambda x: -x[0])
    return [item for _, item in scored[:limit]]


@router.get("/discover/teammates", dependencies=[Depends(ai_rate_limit)])
def discover_teammates(
    needed: str = "",
    limit: int = Query(default=10, ge=1, le=30),
    viewer: User = Depends(student_only),
    db: Session = Depends(get_db),
):
    from app.services.intelligence import teammate_recommendations

    skills = [s.strip() for s in needed.split(",") if s.strip()][:10]
    return teammate_recommendations(db, viewer, needed_skills=skills, limit=limit)


@router.get("/students/{user_id}/public-profile")
def student_public_profile(
    user_id: uuid.UUID, viewer: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    student = db.get(User, user_id)
    if not student or student.role != Role.student:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Student not found")
    payload = public_profile(db, viewer, student)
    if not payload:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Student not found")
    return payload


# ------------------------------------------------------------- connections
from app.models.ecosystem import Report  # noqa: E402


def _student_or_404(db: Session, user_id: uuid.UUID) -> User:
    u = db.get(User, user_id)
    if not u or u.role != Role.student or not u.is_active:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Student not found")
    return u


@router.post("/connections/{user_id}", status_code=status.HTTP_201_CREATED)
def send_connection(user_id: uuid.UUID, user: User = Depends(student_only), db: Session = Depends(get_db)):
    if user_id == user.id:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "You cannot connect with yourself")
    target = _student_or_404(db, user_id)
    if is_blocked(db, user.id, user_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Student not found")
    existing = connection_between(db, user.id, user_id)
    if existing:
        if existing.status == "accepted":
            raise HTTPException(status.HTTP_409_CONFLICT, "Already connected")
        if existing.status == "pending":
            raise HTTPException(status.HTTP_409_CONFLICT, "Connection request already pending")
        existing.requester_id, existing.addressee_id = user.id, user_id
        existing.status = "pending"
        conn = existing
    else:
        conn = Connection(requester_id=user.id, addressee_id=user_id, pair_key=pair_key(user.id, user_id))
        db.add(conn)
    notify(
        db,
        target.id,
        "connection_request",
        "New connection request",
        f"{user.full_name} wants to connect with you.",
        "/connections",
    )
    db.commit()
    db.refresh(conn)
    return {"id": conn.id, "status": conn.status}


@router.post("/connections/{connection_id}/respond")
def respond_connection(
    connection_id: uuid.UUID,
    payload: AffiliationDecisionIn,
    user: User = Depends(student_only),
    db: Session = Depends(get_db),
):
    conn = db.get(Connection, connection_id)
    if not conn or conn.addressee_id != user.id or conn.status != "pending":
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Connection request not found")
    conn.status = "accepted" if payload.approve else "rejected"
    if payload.approve:
        notify(
            db,
            conn.requester_id,
            "connection_accepted",
            "Connection accepted",
            f"{user.full_name} accepted your connection request.",
            "/connections",
        )
    db.commit()
    return {"id": conn.id, "status": conn.status}


@router.delete("/connections/{connection_id}")
def remove_connection(
    connection_id: uuid.UUID, user: User = Depends(student_only), db: Session = Depends(get_db)
):
    conn = db.get(Connection, connection_id)
    if not conn or user.id not in (conn.requester_id, conn.addressee_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Connection not found")
    # Cancelling a pending outgoing request or removing an accepted
    # connection both end the relationship; a fresh request is allowed later.
    conn.status = "cancelled" if conn.status == "pending" else "removed"
    db.commit()
    return {"id": conn.id, "status": conn.status}


@router.get("/connections")
def list_connections(
    box: str = Query(default="accepted", pattern="^(accepted|incoming|outgoing)$"),
    user: User = Depends(student_only),
    db: Session = Depends(get_db),
):
    if box == "accepted":
        rows = db.scalars(
            select(Connection).where(
                Connection.status == "accepted",
                or_(Connection.requester_id == user.id, Connection.addressee_id == user.id),
            )
        )
    elif box == "incoming":
        rows = db.scalars(
            select(Connection).where(Connection.status == "pending", Connection.addressee_id == user.id)
        )
    else:
        rows = db.scalars(
            select(Connection).where(Connection.status == "pending", Connection.requester_id == user.id)
        )
    out = []
    for c in rows:
        other_id = c.addressee_id if c.requester_id == user.id else c.requester_id
        other = db.get(User, other_id)
        if other:
            payload = public_profile(db, user, other) or {
                "user_id": other.id,
                "name": other.full_name,
            }
            out.append({"connection_id": c.id, "status": c.status, "student": payload})
    return out


@router.post("/follows/{user_id}")
def follow(user_id: uuid.UUID, user: User = Depends(student_only), db: Session = Depends(get_db)):
    if user_id == user.id:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "You cannot follow yourself")
    _student_or_404(db, user_id)
    if is_blocked(db, user.id, user_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Student not found")
    if not db.scalar(select(Follow).where(Follow.follower_id == user.id, Follow.followee_id == user_id)):
        db.add(Follow(follower_id=user.id, followee_id=user_id))
        notify(db, user_id, "new_follower", "New follower", f"{user.full_name} followed you.", "/connections")
        db.commit()
    return {"following": True}


@router.delete("/follows/{user_id}")
def unfollow(user_id: uuid.UUID, user: User = Depends(student_only), db: Session = Depends(get_db)):
    row = db.scalar(select(Follow).where(Follow.follower_id == user.id, Follow.followee_id == user_id))
    if row:
        db.delete(row)
        db.commit()
    return {"following": False}


@router.post("/blocks/{user_id}")
def block(user_id: uuid.UUID, user: User = Depends(student_only), db: Session = Depends(get_db)):
    if user_id == user.id:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "You cannot block yourself")
    _student_or_404(db, user_id)
    if not db.scalar(select(Block).where(Block.blocker_id == user.id, Block.blocked_id == user_id)):
        db.add(Block(blocker_id=user.id, blocked_id=user_id))
    conn = connection_between(db, user.id, user_id)
    if conn and conn.status in ("pending", "accepted"):
        conn.status = "removed"
    for follow_row in db.scalars(
        select(Follow).where(
            or_(
                and_(Follow.follower_id == user.id, Follow.followee_id == user_id),
                and_(Follow.follower_id == user_id, Follow.followee_id == user.id),
            )
        )
    ):
        db.delete(follow_row)
    db.commit()
    return {"blocked": True}


@router.get("/blocks")
def list_blocks(user: User = Depends(student_only), db: Session = Depends(get_db)):
    """Students the caller has blocked, so the UI can offer unblock.

    Only the caller's own blocks are returned; being blocked by someone
    else is never disclosed here.
    """
    rows = db.execute(
        select(Block, User)
        .join(User, User.id == Block.blocked_id)
        .where(Block.blocker_id == user.id)
        .order_by(Block.created_at.desc())
    ).all()
    return [{"user_id": u.id, "name": u.full_name, "blocked_at": b.created_at} for b, u in rows]


@router.delete("/blocks/{user_id}")
def unblock(user_id: uuid.UUID, user: User = Depends(student_only), db: Session = Depends(get_db)):
    row = db.scalar(select(Block).where(Block.blocker_id == user.id, Block.blocked_id == user_id))
    if row:
        db.delete(row)
        db.commit()
    return {"blocked": False}


class ReportIn(BaseModel):
    target_type: str = Field(pattern="^(user|post|comment|project|event|community|message)$")
    target_id: uuid.UUID
    reason: str = Field(min_length=3, max_length=1000)


@router.post("/reports", status_code=status.HTTP_201_CREATED)
def report(payload: ReportIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from app.models.ecosystem import CollabProject, Community, CommunityPost, Event, PostComment

    targets = {
        "user": User,
        "post": CommunityPost,
        "comment": PostComment,
        "project": CollabProject,
        "event": Event,
        "community": Community,
    }
    model = targets.get(payload.target_type)
    if model is not None and not db.get(model, payload.target_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Reported content not found")
    dupe = db.scalar(
        select(Report).where(
            Report.reporter_id == user.id,
            Report.target_type == payload.target_type,
            Report.target_id == payload.target_id,
            Report.status == "open",
        )
    )
    if dupe:
        return {"id": dupe.id, "status": dupe.status, "duplicate": True}
    r = Report(reporter_id=user.id, **payload.model_dump())
    db.add(r)
    db.flush()
    for admin_id in db.scalars(select(User.id).where(User.role == Role.platform_admin)):
        notify(db, admin_id, "report_review", "New abuse report", payload.reason[:200], "/admin")
    svc.audit(db, user.id, "report.create", str(r.id), target_type=payload.target_type)
    db.commit()
    return {"id": r.id, "status": r.status}


@router.get("/admin/reports")
def admin_reports(
    status_filter: str | None = Query(default=None, alias="status", max_length=20),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    admin: User = Depends(require_roles(Role.platform_admin)),
    db: Session = Depends(get_db),
):
    stmt = select(Report)
    if status_filter:
        stmt = stmt.where(Report.status == status_filter)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.order_by(Report.created_at.desc()).limit(limit).offset(offset)).all()
    items = []
    for r in rows:
        reporter = db.get(User, r.reporter_id)
        items.append(
            {
                "id": r.id,
                "reporter_id": r.reporter_id,
                "reporter_name": reporter.full_name if reporter else None,
                "reporter_email": reporter.email if reporter else None,
                "target_type": r.target_type,
                "target_id": r.target_id,
                "reason": r.reason,
                "status": r.status,
                "resolution_note": r.resolution_note,
                "reviewed_at": r.reviewed_at,
                "created_at": r.created_at,
            }
        )
    return {"total": total, "items": items}


class ReportDecisionIn(BaseModel):
    status: str = Field(pattern="^(reviewed|dismissed|actioned)$")
    note: str | None = Field(default=None, max_length=1000)


@router.post("/admin/reports/{report_id}/decide")
def decide_report(
    report_id: uuid.UUID,
    payload: ReportDecisionIn,
    admin: User = Depends(require_roles(Role.platform_admin)),
    db: Session = Depends(get_db),
):
    r = db.get(Report, report_id)
    if not r:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Report not found")
    if r.status != "open":
        raise HTTPException(status.HTTP_409_CONFLICT, "This report was already resolved")
    r.status = payload.status
    r.reviewed_by = admin.id
    r.reviewed_at = datetime.now(UTC)
    r.resolution_note = (payload.note or "").strip() or None
    notify(
        db,
        r.reporter_id,
        "report_resolved",
        "Your report was reviewed",
        f"Outcome: {payload.status}." + (f" Note: {r.resolution_note}" if r.resolution_note else ""),
        "/notifications",
    )
    svc.audit(db, admin.id, "report.decide", str(r.id), status=payload.status)
    db.commit()
    return {"id": r.id, "status": r.status, "resolution_note": r.resolution_note}


# ------------------------------------------------------------ announcements
class AnnouncementIn(BaseModel):
    title: str = Field(min_length=3, max_length=240)
    body: str = Field(min_length=3, max_length=5000)
    audience: str = Field(default="all", pattern="^(all|students|staff)$")


def _announcement_out(a: Announcement) -> dict:
    return {
        "id": a.id,
        "title": a.title,
        "body": a.body,
        "audience": a.audience,
        "is_active": a.is_active,
        "created_at": a.created_at,
    }


@router.get("/announcements")
def list_announcements(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    audiences = ["all", "students" if user.role == Role.student else "staff"]
    rows = db.scalars(
        select(Announcement)
        .where(Announcement.is_active.is_(True), Announcement.audience.in_(audiences))
        .order_by(Announcement.created_at.desc())
        .limit(50)
    )
    return [_announcement_out(a) for a in rows]


@router.post("/admin/announcements", status_code=status.HTTP_201_CREATED)
def create_announcement(
    payload: AnnouncementIn,
    admin: User = Depends(require_roles(Role.platform_admin)),
    db: Session = Depends(get_db),
):
    a = Announcement(author_id=admin.id, **payload.model_dump())
    db.add(a)
    db.flush()
    stmt = select(User.id).where(User.is_active.is_(True))
    if payload.audience == "students":
        stmt = stmt.where(User.role == Role.student)
    elif payload.audience == "staff":
        stmt = stmt.where(User.role != Role.student)
    recipients = db.scalars(stmt.limit(5000)).all()
    for uid in recipients:
        if uid != admin.id:
            notify(db, uid, "announcement", payload.title, payload.body[:500], "/notifications")
    svc.audit(db, admin.id, "announcement.create", str(a.id), audience=payload.audience)
    db.commit()
    db.refresh(a)
    return {**_announcement_out(a), "notified": len(recipients)}


@router.get("/admin/announcements")
def admin_list_announcements(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    admin: User = Depends(require_roles(Role.platform_admin)),
    db: Session = Depends(get_db),
):
    """All announcements for platform-admin management, including
    deactivated ones and every audience (the public list only returns
    active items for the caller's own audience)."""
    total = db.scalar(select(func.count()).select_from(Announcement)) or 0
    rows = db.scalars(
        select(Announcement).order_by(Announcement.created_at.desc()).limit(limit).offset(offset)
    ).all()
    return {"total": total, "items": [_announcement_out(a) for a in rows]}


@router.delete("/admin/announcements/{announcement_id}")
def deactivate_announcement(
    announcement_id: uuid.UUID,
    admin: User = Depends(require_roles(Role.platform_admin)),
    db: Session = Depends(get_db),
):
    a = db.get(Announcement, announcement_id)
    if not a:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Announcement not found")
    a.is_active = False
    svc.audit(db, admin.id, "announcement.deactivate", str(a.id))
    db.commit()
    return {"id": a.id, "is_active": False}


# ------------------------------------------------------------ notifications
@router.get("/notifications")
def list_notifications(
    unread_only: bool = False,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(Notification).where(Notification.user_id == user.id)
    if unread_only:
        stmt = stmt.where(Notification.is_read.is_(False))
    rows = db.scalars(stmt.order_by(Notification.created_at.desc()).limit(100))
    unread = (
        db.scalar(
            select(func.count())
            .select_from(Notification)
            .where(Notification.user_id == user.id, Notification.is_read.is_(False))
        )
        or 0
    )
    return {
        "unread": unread,
        "items": [
            {
                "id": n.id,
                "kind": n.kind,
                "title": n.title,
                "body": n.body,
                "link": n.link,
                "is_read": n.is_read,
                "created_at": n.created_at,
            }
            for n in rows
        ],
    }


@router.post("/notifications/read-all")
def read_all_notifications(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(
        select(Notification).where(Notification.user_id == user.id, Notification.is_read.is_(False))
    )
    for n in rows:
        n.is_read = True
    db.commit()
    return {"unread": 0}


@router.post("/notifications/{notification_id}/read")
def read_notification(
    notification_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    n = db.get(Notification, notification_id)
    if not n or n.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Notification not found")
    n.is_read = True
    db.commit()
    return {"id": n.id, "is_read": True}


class NotificationPrefsIn(BaseModel):
    muted_kinds: list[str] = Field(default_factory=list, max_length=30)


@router.get("/notifications/preferences")
def get_prefs(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    pref = db.scalar(select(NotificationPreference).where(NotificationPreference.user_id == user.id))
    return {"muted_kinds": pref.muted_kinds if pref else []}


@router.put("/notifications/preferences")
def put_prefs(
    payload: NotificationPrefsIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    pref = db.scalar(select(NotificationPreference).where(NotificationPreference.user_id == user.id))
    if not pref:
        pref = NotificationPreference(user_id=user.id)
        db.add(pref)
    pref.muted_kinds = payload.muted_kinds
    db.commit()
    return {"muted_kinds": pref.muted_kinds}


# --------------------------------------------------- collaboration projects
from datetime import timedelta  # noqa: E402

from app.models.ecosystem import (  # noqa: E402
    CollabProject,
    ProjectApplication,
    ProjectMember,
    ProjectTask,
    ProjectUpdate,
)


class CollabProjectIn(BaseModel):
    title: str = Field(min_length=4, max_length=200)
    description: str = Field(min_length=20, max_length=5000)
    technologies: list[str] = Field(default_factory=list, max_length=20)
    required_skills: list[str] = Field(default_factory=list, max_length=20)
    roles_needed: list[str] = Field(default_factory=list, max_length=10)
    positions: int = Field(default=1, ge=1, le=20)
    difficulty: str = Field(default="intermediate", pattern="^(beginner|intermediate|advanced)$")
    duration_weeks: int | None = Field(default=None, ge=1, le=52)
    application_deadline: datetime | None = None
    github_url: str | None = Field(default=None, max_length=500)

    _check_github = _url_validator("github_url")


def project_out(db: Session, viewer: User, p: CollabProject, detail: bool = False) -> dict:
    owner = db.get(User, p.owner_id)
    members = list(db.scalars(select(ProjectMember).where(ProjectMember.project_id == p.id)))
    data = {
        "id": p.id,
        "title": p.title,
        "description": p.description,
        "technologies": p.technologies or [],
        "required_skills": p.required_skills or [],
        "roles_needed": p.roles_needed or [],
        "positions": p.positions,
        "difficulty": p.difficulty,
        "duration_weeks": p.duration_weeks,
        "application_deadline": p.application_deadline,
        "github_url": safe_http_url(p.github_url),
        "status": p.status,
        "owner": public_profile(db, viewer, owner) if owner else None,
        "member_count": len(members),
        "is_owner": p.owner_id == viewer.id,
        "is_member": any(m.user_id == viewer.id for m in members),
        "created_at": p.created_at,
    }
    if detail:
        data.setdefault("members", [])
        data.setdefault("tasks", [])
        data.setdefault("updates", [])
    if detail and data["is_member"]:
        data["members"] = [
            {
                "user_id": m.user_id,
                "role": m.role,
                "student": public_profile(db, viewer, db.get(User, m.user_id))
                if db.get(User, m.user_id)
                else None,
            }
            for m in members
        ]
        data["tasks"] = [
            {
                "id": t.id,
                "title": t.title,
                "status": t.status,
                "assignee_id": t.assignee_id,
            }
            for t in db.scalars(
                select(ProjectTask).where(ProjectTask.project_id == p.id).order_by(ProjectTask.created_at)
            )
        ]
        data["updates"] = [
            {
                "id": u.id,
                "author_id": u.author_id,
                "author_name": (db.get(User, u.author_id).full_name if db.get(User, u.author_id) else ""),
                "body": u.body,
                "created_at": u.created_at,
            }
            for u in db.scalars(
                select(ProjectUpdate)
                .where(ProjectUpdate.project_id == p.id)
                .order_by(ProjectUpdate.created_at.desc())
                .limit(50)
            )
        ]
        my_app = db.scalar(
            select(ProjectApplication).where(
                ProjectApplication.project_id == p.id,
                ProjectApplication.applicant_id == viewer.id,
            )
        )
        data["my_application"] = (
            {"id": my_app.id, "status": my_app.status, "role": my_app.role} if my_app else None
        )
    return data


@router.post("/collab-projects", status_code=status.HTTP_201_CREATED)
def create_collab_project(
    payload: CollabProjectIn, user: User = Depends(student_only), db: Session = Depends(get_db)
):
    p = CollabProject(owner_id=user.id, **payload.model_dump())
    db.add(p)
    db.flush()
    db.add(ProjectMember(project_id=p.id, user_id=user.id, role="Project lead"))
    db.commit()
    db.refresh(p)
    return project_out(db, user, p, detail=True)


@router.get("/collab-projects")
def list_collab_projects(
    q: str = Query(default="", max_length=120),
    technology: str | None = Query(default=None, max_length=80),
    role: str | None = Query(default=None, max_length=80),
    status_filter: str = Query(default="open", alias="status"),
    mine: bool = False,
    user: User = Depends(student_only),
    db: Session = Depends(get_db),
):
    stmt = select(CollabProject)
    if mine:
        member_ids = select(ProjectMember.project_id).where(ProjectMember.user_id == user.id)
        stmt = stmt.where(or_(CollabProject.owner_id == user.id, CollabProject.id.in_(member_ids)))
    elif status_filter != "all":
        stmt = stmt.where(CollabProject.status == status_filter)
    if q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(CollabProject.title.ilike(like), CollabProject.description.ilike(like)))
    rows = list(db.scalars(stmt.order_by(CollabProject.created_at.desc()).limit(200)))
    out = []
    for p in rows:
        if is_blocked(db, user.id, p.owner_id):
            continue
        if technology and technology.lower() not in [t.lower() for t in (p.technologies or [])]:
            continue
        if role and role.lower() not in [r.lower() for r in (p.roles_needed or [])]:
            continue
        out.append(project_out(db, user, p))
    return out


@router.get(
    "/collab-projects/{project_id}/team-recommendations",
    dependencies=[Depends(ai_rate_limit)],
)
def collab_team_recommendations(
    project_id: uuid.UUID, user: User = Depends(student_only), db: Session = Depends(get_db)
):
    """Complementary teammate recommendations for the project owner only."""
    from app.services.intelligence import project_team_recommendations

    result = project_team_recommendations(db, user, project_id)
    if result is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Project not found")
    return result


@router.get("/collab-projects/{project_id}")
def collab_project_detail(
    project_id: uuid.UUID, user: User = Depends(student_only), db: Session = Depends(get_db)
):
    p = db.get(CollabProject, project_id)
    if not p or is_blocked(db, user.id, p.owner_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Project not found")
    return project_out(db, user, p, detail=True)


class CollabProjectPatch(BaseModel):
    status: str | None = Field(default=None, pattern="^(open|in_progress|completed|closed)$")
    github_url: str | None = Field(default=None, max_length=500)
    positions: int | None = Field(default=None, ge=1, le=20)

    _check_github = _url_validator("github_url")


@router.patch("/collab-projects/{project_id}")
def patch_collab_project(
    project_id: uuid.UUID,
    payload: CollabProjectPatch,
    user: User = Depends(student_only),
    db: Session = Depends(get_db),
):
    p = db.get(CollabProject, project_id)
    if not p or p.owner_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Project not found")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(p, k, v)
    if payload.status == "completed":
        # Completion records PROJECT_EVIDENCED skill evidence for members —
        # never assessment-verified proficiency.
        from app.models.platform import StudentSkill

        for m in db.scalars(select(ProjectMember).where(ProjectMember.project_id == p.id)):
            for skill_name in p.required_skills or []:
                skill = db.scalar(select(Skill).where(func.lower(Skill.name) == skill_name.lower()))
                if not skill:
                    continue
                exists = db.scalar(
                    select(StudentSkill).where(
                        StudentSkill.user_id == m.user_id,
                        StudentSkill.skill_id == skill.id,
                        StudentSkill.evidence_type == EvidenceType.project_evidenced,
                    )
                )
                if not exists:
                    db.add(
                        StudentSkill(
                            user_id=m.user_id,
                            skill_id=skill.id,
                            evidence_type=EvidenceType.project_evidenced,
                            proficiency=5.0,
                            confidence=0.6,
                            source_ref=f"collab:{p.id}",
                            evidence={"project": p.title},
                        )
                    )
            notify(
                db,
                m.user_id,
                "project_completed",
                "Project completed",
                f"'{p.title}' was marked completed. Project-evidenced skills were recorded.",
                f"/collab-projects/{p.id}",
            )
    db.commit()
    return project_out(db, user, p, detail=True)


class ApplicationIn(BaseModel):
    role: str = Field(min_length=2, max_length=120)
    message: str = Field(default="", max_length=2000)


@router.post("/collab-projects/{project_id}/apply", status_code=status.HTTP_201_CREATED)
def apply_to_project(
    project_id: uuid.UUID,
    payload: ApplicationIn,
    user: User = Depends(student_only),
    db: Session = Depends(get_db),
):
    p = db.get(CollabProject, project_id)
    if not p or p.status != "open":
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Project not open for applications")
    if p.owner_id == user.id:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "You own this project")
    if is_blocked(db, user.id, p.owner_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Project not found")
    if p.application_deadline:
        deadline = p.application_deadline
        if deadline.tzinfo is None:
            deadline = deadline.replace(tzinfo=UTC)
        if deadline < datetime.now(UTC):
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Application deadline passed")
    existing = db.scalar(
        select(ProjectApplication).where(
            ProjectApplication.project_id == p.id, ProjectApplication.applicant_id == user.id
        )
    )
    if existing and existing.status in ("pending", "accepted"):
        raise HTTPException(status.HTTP_409_CONFLICT, "You already applied to this project")
    if existing:
        existing.role, existing.message, existing.status = payload.role, payload.message, "pending"
        app_row = existing
    else:
        app_row = ProjectApplication(project_id=p.id, applicant_id=user.id, **payload.model_dump())
        db.add(app_row)
    notify(
        db,
        p.owner_id,
        "project_application",
        "New project application",
        f"{user.full_name} applied to '{p.title}' as {payload.role}.",
        f"/collab-projects/{p.id}",
    )
    db.commit()
    db.refresh(app_row)
    return {"id": app_row.id, "status": app_row.status}


@router.delete("/collab-projects/{project_id}/apply")
def withdraw_application(
    project_id: uuid.UUID, user: User = Depends(student_only), db: Session = Depends(get_db)
):
    app_row = db.scalar(
        select(ProjectApplication).where(
            ProjectApplication.project_id == project_id,
            ProjectApplication.applicant_id == user.id,
        )
    )
    if not app_row or app_row.status != "pending":
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Pending application not found")
    app_row.status = "withdrawn"
    db.commit()
    return {"status": "withdrawn"}


@router.get("/collab-projects/{project_id}/applications")
def list_applications(
    project_id: uuid.UUID, user: User = Depends(student_only), db: Session = Depends(get_db)
):
    p = db.get(CollabProject, project_id)
    if not p or p.owner_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Project not found")
    rows = db.scalars(
        select(ProjectApplication)
        .where(ProjectApplication.project_id == p.id)
        .order_by(ProjectApplication.created_at.desc())
    )
    return [
        {
            "id": a.id,
            "role": a.role,
            "message": a.message,
            "status": a.status,
            "student": public_profile(db, user, db.get(User, a.applicant_id))
            if db.get(User, a.applicant_id)
            else None,
        }
        for a in rows
    ]


@router.post("/collab-projects/{project_id}/applications/{application_id}/respond")
def respond_application(
    project_id: uuid.UUID,
    application_id: uuid.UUID,
    payload: AffiliationDecisionIn,
    user: User = Depends(student_only),
    db: Session = Depends(get_db),
):
    p = db.get(CollabProject, project_id)
    if not p or p.owner_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Project not found")
    a = db.get(ProjectApplication, application_id)
    if not a or a.project_id != p.id or a.status != "pending":
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Application not found")
    if payload.approve:
        member_count = (
            db.scalar(select(func.count()).select_from(ProjectMember).where(ProjectMember.project_id == p.id))
            or 0
        )
        if member_count - 1 >= p.positions:
            raise HTTPException(status.HTTP_409_CONFLICT, "All positions are filled")
        a.status = "accepted"
        if not db.scalar(
            select(ProjectMember).where(
                ProjectMember.project_id == p.id, ProjectMember.user_id == a.applicant_id
            )
        ):
            db.add(ProjectMember(project_id=p.id, user_id=a.applicant_id, role=a.role))
        notify(
            db,
            a.applicant_id,
            "project_application_accepted",
            "Application accepted",
            f"You joined '{p.title}' as {a.role}.",
            f"/collab-projects/{p.id}",
        )
    else:
        a.status = "rejected"
        notify(
            db,
            a.applicant_id,
            "project_application_rejected",
            "Application update",
            f"Your application to '{p.title}' was not accepted this time.",
            f"/collab-projects/{p.id}",
        )
    db.commit()
    return {"id": a.id, "status": a.status}


def _member_or_404(db: Session, project_id: uuid.UUID, user: User) -> CollabProject:
    p = db.get(CollabProject, project_id)
    if not p:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Project not found")
    if p.owner_id != user.id and not db.scalar(
        select(ProjectMember).where(ProjectMember.project_id == p.id, ProjectMember.user_id == user.id)
    ):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only project members can do this")
    return p


class TaskIn(BaseModel):
    title: str = Field(min_length=3, max_length=240)
    assignee_id: uuid.UUID | None = None


@router.post("/collab-projects/{project_id}/tasks", status_code=status.HTTP_201_CREATED)
def create_task(
    project_id: uuid.UUID, payload: TaskIn, user: User = Depends(student_only), db: Session = Depends(get_db)
):
    p = _member_or_404(db, project_id, user)
    t = ProjectTask(project_id=p.id, created_by=user.id, **payload.model_dump())
    db.add(t)
    db.commit()
    db.refresh(t)
    return {"id": t.id, "title": t.title, "status": t.status, "assignee_id": t.assignee_id}


class TaskPatch(BaseModel):
    status: str = Field(pattern="^(todo|in_progress|done)$")


@router.patch("/collab-projects/{project_id}/tasks/{task_id}")
def patch_task(
    project_id: uuid.UUID,
    task_id: uuid.UUID,
    payload: TaskPatch,
    user: User = Depends(student_only),
    db: Session = Depends(get_db),
):
    _member_or_404(db, project_id, user)
    t = db.get(ProjectTask, task_id)
    if not t or t.project_id != project_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Task not found")
    t.status = payload.status
    db.commit()
    return {"id": t.id, "status": t.status}


class UpdateIn(BaseModel):
    body: str = Field(min_length=2, max_length=3000)


@router.post("/collab-projects/{project_id}/updates", status_code=status.HTTP_201_CREATED)
def post_update(
    project_id: uuid.UUID,
    payload: UpdateIn,
    user: User = Depends(student_only),
    db: Session = Depends(get_db),
):
    p = _member_or_404(db, project_id, user)
    u = ProjectUpdate(project_id=p.id, author_id=user.id, body=payload.body)
    db.add(u)
    for m in db.scalars(select(ProjectMember).where(ProjectMember.project_id == p.id)):
        if m.user_id != user.id:
            notify(
                db,
                m.user_id,
                "project_update",
                "Project update",
                f"New update on '{p.title}'.",
                f"/collab-projects/{p.id}",
            )
    db.commit()
    db.refresh(u)
    return {"id": u.id, "body": u.body}


# -------------------------------------------------------------- communities
from app.models.ecosystem import (  # noqa: E402
    Bookmark,
    Community,
    CommunityMember,
    CommunityPost,
    PostComment,
    PostVote,
)

SEED_COMMUNITIES = [
    (
        "dsa",
        "DSA Practice",
        "Data structures and algorithms practice, patterns and problem discussion.",
        "dsa",
    ),
    (
        "competitive-programming",
        "Competitive Programming",
        "Contests, ratings and problem-solving strategies.",
        "competitive-programming",
    ),
    (
        "artificial-intelligence",
        "Artificial Intelligence",
        "AI concepts, projects and research discussion.",
        "ai",
    ),
    ("machine-learning", "Machine Learning", "ML models, datasets, Kaggle and MLOps.", "ml"),
    ("web-development", "Web Development", "Frontend, backend and full-stack web development.", "web"),
    (
        "backend-development",
        "Backend Development",
        "APIs, databases, system design and DevOps basics.",
        "backend",
    ),
    ("cybersecurity", "Cybersecurity", "Security fundamentals, CTFs and ethical hacking.", "security"),
    (
        "open-source",
        "Open Source",
        "Contributing to open source, GSoC and maintainer stories.",
        "open-source",
    ),
    (
        "placement-preparation",
        "Placement Preparation",
        "Aptitude, interviews and placement experiences.",
        "placements",
    ),
    (
        "internship-preparation",
        "Internship Preparation",
        "Finding and preparing for internships.",
        "internships",
    ),
    ("hackathons", "Hackathons", "Team up, share hackathon experiences and demos.", "hackathons"),
]


def ensure_seed_communities(db: Session) -> None:
    existing = {c.slug for c in db.scalars(select(Community))}
    added = False
    for slug, name, desc, topic in SEED_COMMUNITIES:
        if slug not in existing:
            db.add(Community(slug=slug, name=name, description=desc, topic=topic, is_official=True))
            added = True
    if added:
        db.commit()


def community_out(db: Session, viewer: User, c: Community) -> dict:
    member = db.scalar(
        select(CommunityMember).where(
            CommunityMember.community_id == c.id, CommunityMember.user_id == viewer.id
        )
    )
    return {
        "id": c.id,
        "slug": c.slug,
        "name": c.name,
        "description": c.description,
        "topic": c.topic,
        "institution_id": c.institution_id,
        "is_official": c.is_official,
        "member_count": db.scalar(
            select(func.count()).select_from(CommunityMember).where(CommunityMember.community_id == c.id)
        )
        or 0,
        "post_count": db.scalar(
            select(func.count())
            .select_from(CommunityPost)
            .where(CommunityPost.community_id == c.id, CommunityPost.is_removed.is_(False))
        )
        or 0,
        "is_member": bool(member),
        "my_role": member.role if member else None,
    }


def _require_community_scope(db: Session, user: User, c: Community) -> None:
    """Institution-scoped communities are visible/usable only by students
    with a verified affiliation to that institution (same rule as creating
    one). Community membership alone does not grant scope, so members who
    joined before this check cannot bypass it. Non-scoped communities are
    unaffected. 404 so existence is not confirmed to outsiders."""
    if c.institution_id is not None and c.institution_id not in verified_institution_ids(db, user.id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Community not found")


class TagSuggestIn(BaseModel):
    title: str = Field(min_length=3, max_length=300)
    body: str = Field(default="", max_length=5000)


@router.post("/communities/suggest-tags", dependencies=[Depends(ai_rate_limit)])
def suggest_post_tags(
    payload: TagSuggestIn, user: User = Depends(student_only), db: Session = Depends(get_db)
):
    from app.services.intelligence import duplicate_candidates, suggest_tags

    return {
        "engine": "local-deterministic-nlp",
        "suggested_tags": suggest_tags(payload.title, payload.body),
        "possible_duplicates": duplicate_candidates(db, payload.title, payload.body, user=user),
    }


@router.get("/community-intelligence", dependencies=[Depends(ai_rate_limit)])
def get_community_intelligence(user: User = Depends(student_only), db: Session = Depends(get_db)):
    from app.services.intelligence import community_intelligence

    return community_intelligence(db, user)


@router.get("/communities")
def list_communities(
    q: str = Query(default="", max_length=120),
    user: User = Depends(student_only),
    db: Session = Depends(get_db),
):
    ensure_seed_communities(db)
    verified = verified_institution_ids(db, user.id)
    stmt = select(Community).where(
        or_(Community.institution_id.is_(None), Community.institution_id.in_(verified))
    )
    if q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(Community.name.ilike(like), Community.description.ilike(like)))
    rows = db.scalars(stmt.order_by(Community.is_official.desc(), Community.name).limit(100))
    return [community_out(db, user, c) for c in rows]


class CommunityIn(BaseModel):
    name: str = Field(min_length=3, max_length=160)
    description: str = Field(default="", max_length=2000)
    topic: str = Field(default="general", max_length=80)
    institution_id: uuid.UUID | None = None


@router.post("/communities", status_code=status.HTTP_201_CREATED)
def create_community(payload: CommunityIn, user: User = Depends(student_only), db: Session = Depends(get_db)):
    require_own_verified_institution(db, user, payload.institution_id)
    slug = re.sub(r"[^a-z0-9]+", "-", payload.name.lower()).strip("-")[:100] or "community"
    base, n = slug, 1
    while db.scalar(select(Community).where(Community.slug == slug)):
        n += 1
        slug = f"{base}-{n}"
    c = Community(slug=slug, created_by=user.id, **payload.model_dump())
    db.add(c)
    db.flush()
    db.add(CommunityMember(community_id=c.id, user_id=user.id, role="admin"))
    db.commit()
    db.refresh(c)
    return community_out(db, user, c)


@router.get("/communities/{community_id}")
def community_detail(
    community_id: uuid.UUID, user: User = Depends(student_only), db: Session = Depends(get_db)
):
    ensure_seed_communities(db)
    c = db.get(Community, community_id)
    if not c:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Community not found")
    _require_community_scope(db, user, c)
    data = community_out(db, user, c)
    members = db.scalars(select(CommunityMember).where(CommunityMember.community_id == c.id).limit(100))
    data["members"] = [
        {
            "role": m.role,
            "student": public_profile(db, user, db.get(User, m.user_id)) if db.get(User, m.user_id) else None,
        }
        for m in members
    ]
    return data


@router.post("/communities/{community_id}/join")
def join_community(
    community_id: uuid.UUID, user: User = Depends(student_only), db: Session = Depends(get_db)
):
    c = db.get(Community, community_id)
    if not c:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Community not found")
    _require_community_scope(db, user, c)
    if not db.scalar(
        select(CommunityMember).where(
            CommunityMember.community_id == c.id, CommunityMember.user_id == user.id
        )
    ):
        db.add(CommunityMember(community_id=c.id, user_id=user.id))
        db.commit()
    return community_out(db, user, c)


@router.post("/communities/{community_id}/leave")
def leave_community(
    community_id: uuid.UUID, user: User = Depends(student_only), db: Session = Depends(get_db)
):
    row = db.scalar(
        select(CommunityMember).where(
            CommunityMember.community_id == community_id, CommunityMember.user_id == user.id
        )
    )
    if row:
        db.delete(row)
        db.commit()
    return {"left": True}


def post_out(db: Session, viewer: User, p: CommunityPost) -> dict:
    author = db.get(User, p.author_id)
    return {
        "id": p.id,
        "community_id": p.community_id,
        "kind": p.kind,
        "title": p.title,
        "body": p.body,
        "tags": p.tags or [],
        "author": public_profile(db, viewer, author) if author else None,
        "upvotes": db.scalar(select(func.count()).select_from(PostVote).where(PostVote.post_id == p.id)) or 0,
        "comment_count": db.scalar(
            select(func.count())
            .select_from(PostComment)
            .where(PostComment.post_id == p.id, PostComment.is_removed.is_(False))
        )
        or 0,
        "has_upvoted": bool(
            db.scalar(select(PostVote).where(PostVote.post_id == p.id, PostVote.user_id == viewer.id))
        ),
        "is_bookmarked": bool(
            db.scalar(select(Bookmark).where(Bookmark.post_id == p.id, Bookmark.user_id == viewer.id))
        ),
        "created_at": p.created_at,
    }


@router.get("/communities/{community_id}/posts")
def list_posts(
    community_id: uuid.UUID,
    q: str = Query(default="", max_length=120),
    tag: str | None = Query(default=None, max_length=60),
    sort: str = Query(default="recent", pattern="^(recent|trending)$"),
    user: User = Depends(student_only),
    db: Session = Depends(get_db),
):
    community = db.get(Community, community_id)
    if community is not None:
        _require_community_scope(db, user, community)
    stmt = select(CommunityPost).where(
        CommunityPost.community_id == community_id, CommunityPost.is_removed.is_(False)
    )
    if q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(CommunityPost.title.ilike(like), CommunityPost.body.ilike(like)))
    rows = list(db.scalars(stmt.order_by(CommunityPost.created_at.desc()).limit(200)))
    blocked = blocked_ids(db, user.id)
    out = [post_out(db, user, p) for p in rows if p.author_id not in blocked]
    if tag:
        out = [o for o in out if tag.lower() in [t.lower() for t in o["tags"]]]
    if sort == "trending":
        out.sort(key=lambda o: -(o["upvotes"] * 2 + o["comment_count"]))
    return out[:60]


class PostIn(BaseModel):
    kind: str = Field(default="post", pattern="^(post|question)$")
    title: str = Field(min_length=4, max_length=240)
    body: str = Field(min_length=4, max_length=8000)
    tags: list[str] = Field(default_factory=list, max_length=8)


@router.post("/communities/{community_id}/posts", status_code=status.HTTP_201_CREATED)
def create_post(
    community_id: uuid.UUID,
    payload: PostIn,
    user: User = Depends(student_only),
    db: Session = Depends(get_db),
):
    c = db.get(Community, community_id)
    if not c:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Community not found")
    _require_community_scope(db, user, c)
    if not db.scalar(
        select(CommunityMember).where(
            CommunityMember.community_id == c.id, CommunityMember.user_id == user.id
        )
    ):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Join this community to post")
    p = CommunityPost(community_id=c.id, author_id=user.id, **payload.model_dump())
    db.add(p)
    db.commit()
    db.refresh(p)
    return post_out(db, user, p)


@router.get("/posts/{post_id}")
def post_detail(post_id: uuid.UUID, user: User = Depends(student_only), db: Session = Depends(get_db)):
    p = db.get(CommunityPost, post_id)
    if not p or p.is_removed or is_blocked(db, user.id, p.author_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Post not found")
    community = db.get(Community, p.community_id)
    if community is not None:
        _require_community_scope(db, user, community)
    data = post_out(db, user, p)
    comments = db.scalars(
        select(PostComment)
        .where(PostComment.post_id == p.id, PostComment.is_removed.is_(False))
        .order_by(PostComment.created_at)
    )
    blocked = blocked_ids(db, user.id)
    data["comments"] = [
        {
            "id": c.id,
            "parent_id": c.parent_id,
            "body": c.body,
            "is_answer": c.is_answer,
            "author": public_profile(db, user, db.get(User, c.author_id))
            if db.get(User, c.author_id)
            else None,
            "created_at": c.created_at,
        }
        for c in comments
        if c.author_id not in blocked
    ]
    return data


class CommentIn(BaseModel):
    body: str = Field(min_length=2, max_length=4000)
    parent_id: uuid.UUID | None = None
    is_answer: bool = False


@router.post("/posts/{post_id}/comments", status_code=status.HTTP_201_CREATED)
def create_comment(
    post_id: uuid.UUID, payload: CommentIn, user: User = Depends(student_only), db: Session = Depends(get_db)
):
    p = db.get(CommunityPost, post_id)
    if not p or p.is_removed or is_blocked(db, user.id, p.author_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Post not found")
    community = db.get(Community, p.community_id)
    if community is not None:
        _require_community_scope(db, user, community)
    if not db.scalar(
        select(CommunityMember).where(
            CommunityMember.community_id == p.community_id, CommunityMember.user_id == user.id
        )
    ):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Join this community to comment")
    c = PostComment(post_id=p.id, author_id=user.id, **payload.model_dump())
    db.add(c)
    if p.author_id != user.id:
        notify(
            db,
            p.author_id,
            "community",
            "New comment on your post",
            f"{user.full_name} commented on '{p.title}'.",
            f"/posts/{p.id}",
        )
    db.commit()
    db.refresh(c)
    return {"id": c.id, "body": c.body}


@router.post("/posts/{post_id}/upvote")
def upvote(post_id: uuid.UUID, user: User = Depends(student_only), db: Session = Depends(get_db)):
    p = db.get(CommunityPost, post_id)
    if not p or p.is_removed or is_blocked(db, user.id, p.author_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Post not found")
    row = db.scalar(select(PostVote).where(PostVote.post_id == p.id, PostVote.user_id == user.id))
    if row:
        db.delete(row)
        voted = False
    else:
        db.add(PostVote(post_id=p.id, user_id=user.id))
        voted = True
    db.commit()
    return {"has_upvoted": voted}


@router.post("/posts/{post_id}/bookmark")
def bookmark(post_id: uuid.UUID, user: User = Depends(student_only), db: Session = Depends(get_db)):
    p = db.get(CommunityPost, post_id)
    if not p or p.is_removed or is_blocked(db, user.id, p.author_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Post not found")
    row = db.scalar(select(Bookmark).where(Bookmark.post_id == p.id, Bookmark.user_id == user.id))
    if row:
        db.delete(row)
        saved = False
    else:
        db.add(Bookmark(post_id=p.id, user_id=user.id))
        saved = True
    db.commit()
    return {"is_bookmarked": saved}


@router.get("/bookmarks")
def my_bookmarks(user: User = Depends(student_only), db: Session = Depends(get_db)):
    rows = db.scalars(
        select(CommunityPost)
        .join(Bookmark, Bookmark.post_id == CommunityPost.id)
        .where(Bookmark.user_id == user.id, CommunityPost.is_removed.is_(False))
        .order_by(Bookmark.created_at.desc())
    )
    blocked = blocked_ids(db, user.id)
    return [post_out(db, user, p) for p in rows if p.author_id not in blocked]


@router.delete("/posts/{post_id}")
def moderate_post(post_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Author, community admin/moderator, or platform admin can remove."""
    p = db.get(CommunityPost, post_id)
    if not p:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Post not found")
    member = db.scalar(
        select(CommunityMember).where(
            CommunityMember.community_id == p.community_id, CommunityMember.user_id == user.id
        )
    )
    allowed = (
        p.author_id == user.id
        or user.role == Role.platform_admin
        or (member and member.role in ("admin", "moderator"))
    )
    if not allowed:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You cannot remove this post")
    p.is_removed = True
    svc.audit(db, user.id, "community.post_remove", str(p.id))
    db.commit()
    return {"removed": True}


@router.delete("/comments/{comment_id}")
def moderate_comment(
    comment_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    c = db.get(PostComment, comment_id)
    if not c:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Comment not found")
    post = db.get(CommunityPost, c.post_id)
    member = (
        db.scalar(
            select(CommunityMember).where(
                CommunityMember.community_id == post.community_id, CommunityMember.user_id == user.id
            )
        )
        if post
        else None
    )
    allowed = (
        c.author_id == user.id
        or user.role == Role.platform_admin
        or (member and member.role in ("admin", "moderator"))
    )
    if not allowed:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You cannot remove this comment")
    c.is_removed = True
    svc.audit(db, user.id, "community.comment_remove", str(c.id))
    db.commit()
    return {"removed": True}


# -------------------------------------------------------------- study groups
from app.models.ecosystem import StudyCheckin, StudyGroup, StudyGroupMember, StudySession  # noqa: E402


class StudyGroupIn(BaseModel):
    name: str = Field(min_length=3, max_length=180)
    topic: str = Field(min_length=2, max_length=80)
    description: str = Field(default="", max_length=2000)
    goal: str = Field(default="", max_length=1000)
    weekly_target: str = Field(default="", max_length=240)
    resources: list[str] = Field(default_factory=list, max_length=20)
    is_public: bool = True

    @field_validator("resources")
    @classmethod
    def _check_resources(cls, value):
        # Resources are rendered as links; each must be a valid http(s) URL.
        cleaned = []
        for item in value or []:
            url = validate_http_url(item)
            if url is None or len(url) > 500:
                raise ValueError("Each resource must be a valid http(s) URL")
            cleaned.append(url)
        return cleaned


def group_out(db: Session, viewer: User, g: StudyGroup, detail: bool = False) -> dict:
    member = db.scalar(
        select(StudyGroupMember).where(
            StudyGroupMember.group_id == g.id, StudyGroupMember.user_id == viewer.id
        )
    )
    data = {
        "id": g.id,
        "name": g.name,
        "topic": g.topic,
        "description": g.description,
        "goal": g.goal,
        "weekly_target": g.weekly_target,
        "resources": [u for u in (safe_http_url(r) for r in (g.resources or [])) if u],
        "is_public": g.is_public,
        "owner": public_profile(db, viewer, db.get(User, g.owner_id)) if db.get(User, g.owner_id) else None,
        "member_count": db.scalar(
            select(func.count()).select_from(StudyGroupMember).where(StudyGroupMember.group_id == g.id)
        )
        or 0,
        "is_member": bool(member),
        "is_owner": g.owner_id == viewer.id,
    }
    if detail:
        data.setdefault("members", [])
        data.setdefault("checkins", [])
        data.setdefault("sessions", [])
        data.setdefault("total_minutes", 0)
    if detail and member:
        data["members"] = [
            {
                "role": m.role,
                "student": public_profile(db, viewer, db.get(User, m.user_id))
                if db.get(User, m.user_id)
                else None,
            }
            for m in db.scalars(select(StudyGroupMember).where(StudyGroupMember.group_id == g.id))
        ]
        checkins = list(
            db.scalars(
                select(StudyCheckin)
                .where(StudyCheckin.group_id == g.id)
                .order_by(StudyCheckin.created_at.desc())
                .limit(50)
            )
        )
        data["checkins"] = [
            {
                "id": c.id,
                "user_id": c.user_id,
                "author_name": db.get(User, c.user_id).full_name if db.get(User, c.user_id) else "",
                "note": c.note,
                "minutes": c.minutes,
                "created_at": c.created_at,
            }
            for c in checkins
        ]
        data["total_minutes"] = sum(c.minutes for c in checkins)
        data["sessions"] = [
            {
                "id": s.id,
                "kind": s.kind,
                "title": s.title,
                "scheduled_at": s.scheduled_at,
                "meeting_url": safe_http_url(s.meeting_url),
            }
            for s in db.scalars(
                select(StudySession).where(StudySession.group_id == g.id).order_by(StudySession.scheduled_at)
            )
        ]
    return data


@router.get("/study-groups")
def list_study_groups(
    q: str = Query(default="", max_length=120),
    topic: str | None = Query(default=None, max_length=80),
    mine: bool = False,
    user: User = Depends(student_only),
    db: Session = Depends(get_db),
):
    stmt = select(StudyGroup)
    if mine:
        ids = select(StudyGroupMember.group_id).where(StudyGroupMember.user_id == user.id)
        stmt = stmt.where(or_(StudyGroup.owner_id == user.id, StudyGroup.id.in_(ids)))
    else:
        stmt = stmt.where(StudyGroup.is_public.is_(True))
    if topic:
        stmt = stmt.where(StudyGroup.topic.ilike(f"%{topic}%"))
    if q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(StudyGroup.name.ilike(like), StudyGroup.description.ilike(like)))
    rows = db.scalars(stmt.order_by(StudyGroup.created_at.desc()).limit(100))
    return [group_out(db, user, g) for g in rows if not is_blocked(db, user.id, g.owner_id)]


@router.post("/study-groups", status_code=status.HTTP_201_CREATED)
def create_study_group(
    payload: StudyGroupIn, user: User = Depends(student_only), db: Session = Depends(get_db)
):
    g = StudyGroup(owner_id=user.id, **payload.model_dump())
    db.add(g)
    db.flush()
    db.add(StudyGroupMember(group_id=g.id, user_id=user.id, role="admin"))
    db.commit()
    db.refresh(g)
    return group_out(db, user, g, detail=True)


@router.get("/study-groups/{group_id}")
def study_group_detail(
    group_id: uuid.UUID, user: User = Depends(student_only), db: Session = Depends(get_db)
):
    g = db.get(StudyGroup, group_id)
    if not g:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Study group not found")
    data = group_out(db, user, g, detail=True)
    if not g.is_public and not data["is_member"]:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Study group not found")
    return data


@router.post("/study-groups/{group_id}/join")
def join_study_group(group_id: uuid.UUID, user: User = Depends(student_only), db: Session = Depends(get_db)):
    g = db.get(StudyGroup, group_id)
    if not g or not g.is_public or is_blocked(db, user.id, g.owner_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Study group not found")
    if not db.scalar(
        select(StudyGroupMember).where(StudyGroupMember.group_id == g.id, StudyGroupMember.user_id == user.id)
    ):
        db.add(StudyGroupMember(group_id=g.id, user_id=user.id))
        notify(
            db,
            g.owner_id,
            "study_group",
            "New study group member",
            f"{user.full_name} joined '{g.name}'.",
            f"/study-groups/{g.id}",
        )
        db.commit()
    return group_out(db, user, g, detail=True)


@router.post("/study-groups/{group_id}/leave")
def leave_study_group(group_id: uuid.UUID, user: User = Depends(student_only), db: Session = Depends(get_db)):
    row = db.scalar(
        select(StudyGroupMember).where(
            StudyGroupMember.group_id == group_id, StudyGroupMember.user_id == user.id
        )
    )
    if row:
        db.delete(row)
        db.commit()
    return {"left": True}


class InviteIn(BaseModel):
    user_id: uuid.UUID


@router.post("/study-groups/{group_id}/invite")
def invite_to_group(
    group_id: uuid.UUID, payload: InviteIn, user: User = Depends(student_only), db: Session = Depends(get_db)
):
    g = db.get(StudyGroup, group_id)
    if not g or not db.scalar(
        select(StudyGroupMember).where(StudyGroupMember.group_id == g.id, StudyGroupMember.user_id == user.id)
    ):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only members can invite")
    if not are_connected(db, user.id, payload.user_id):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "You can invite your connections")
    if is_blocked(db, user.id, payload.user_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Student not found")
    notify(
        db,
        payload.user_id,
        "study_invite",
        "Study group invitation",
        f"{user.full_name} invited you to '{g.name}'.",
        f"/study-groups/{g.id}",
    )
    db.commit()
    return {"invited": True}


@router.post("/study-groups/{group_id}/accept-invite")
def accept_group_invite(
    group_id: uuid.UUID, user: User = Depends(student_only), db: Session = Depends(get_db)
):
    g = db.get(StudyGroup, group_id)
    if not g:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Study group not found")
    invited = db.scalar(
        select(Notification).where(
            Notification.user_id == user.id,
            Notification.kind == "study_invite",
            Notification.link == f"/study-groups/{g.id}",
        )
    )
    if not invited and not g.is_public:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You have not been invited to this private group")
    if is_blocked(db, user.id, g.owner_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Study group not found")
    if not db.scalar(
        select(StudyGroupMember).where(StudyGroupMember.group_id == g.id, StudyGroupMember.user_id == user.id)
    ):
        db.add(StudyGroupMember(group_id=g.id, user_id=user.id))
        db.commit()
    return group_out(db, user, g, detail=True)


class CheckinIn(BaseModel):
    note: str = Field(min_length=2, max_length=1000)
    minutes: int = Field(default=0, ge=0, le=1440)


@router.post("/study-groups/{group_id}/checkins", status_code=status.HTTP_201_CREATED)
def group_checkin(
    group_id: uuid.UUID, payload: CheckinIn, user: User = Depends(student_only), db: Session = Depends(get_db)
):
    g = db.get(StudyGroup, group_id)
    if not g or not db.scalar(
        select(StudyGroupMember).where(StudyGroupMember.group_id == g.id, StudyGroupMember.user_id == user.id)
    ):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Join this group to check in")
    c = StudyCheckin(group_id=g.id, user_id=user.id, **payload.model_dump())
    db.add(c)
    db.commit()
    return {"id": c.id}


class SessionIn(BaseModel):
    kind: str = Field(default="study", pattern="^(study|mock_interview|coding_practice|mentorship)$")
    title: str = Field(min_length=3, max_length=200)
    scheduled_at: datetime
    meeting_url: str | None = Field(default=None, max_length=500)

    _check_meeting = _url_validator("meeting_url")


@router.post("/study-groups/{group_id}/sessions", status_code=status.HTTP_201_CREATED)
def create_session(
    group_id: uuid.UUID, payload: SessionIn, user: User = Depends(student_only), db: Session = Depends(get_db)
):
    g = db.get(StudyGroup, group_id)
    if not g or not db.scalar(
        select(StudyGroupMember).where(StudyGroupMember.group_id == g.id, StudyGroupMember.user_id == user.id)
    ):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Join this group to schedule sessions")
    s = StudySession(group_id=g.id, created_by=user.id, **payload.model_dump())
    db.add(s)
    for m in db.scalars(select(StudyGroupMember).where(StudyGroupMember.group_id == g.id)):
        if m.user_id != user.id:
            notify(
                db,
                m.user_id,
                "study_group",
                "New study session",
                f"'{payload.title}' scheduled in '{g.name}'.",
                f"/study-groups/{g.id}",
            )
    db.commit()
    return {"id": s.id}


@router.get("/peer-partners")
def peer_partners(
    topic: str = Query(min_length=2, max_length=80),
    user: User = Depends(student_only),
    db: Session = Depends(get_db),
):
    """Find practice/learning partners by topic: students whose learning
    interests, skills or availability mention it. Mentorship is peer-to-peer
    via connections + study sessions."""
    result = discover_students(
        q="",
        college_id=None,
        city=None,
        skill=None,
        department=None,
        graduation_year=None,
        career_interest=None,
        target_role=None,
        has_projects=False,
        limit=60,
        offset=0,
        viewer=user,
        db=db,
    )
    t = topic.lower()
    out = []
    for item in result["items"]:
        haystack = " ".join(
            [item["headline"] or "", item["availability"] or "", item["career_interests"] or ""]
            + item["learning_interests"]
            + [s["name"] for s in item["skills"]]
        ).lower()
        if t in haystack:
            out.append(item)
    return out[:20]


# ------------------------------------------------------- events/opportunities
from app.models.ecosystem import Event, EventRegistration, SavedEvent  # noqa: E402

EVENT_CATEGORIES = (
    "hackathon|competition|workshop|webinar|festival|technical_event|"
    "internship|placement|open_source|scholarship|other"
)


class EventIn(BaseModel):
    title: str = Field(min_length=4, max_length=240)
    description: str = Field(min_length=20, max_length=8000)
    category: str = Field(pattern=f"^({EVENT_CATEGORIES})$")
    mode: str = Field(default="online", pattern="^(online|offline|hybrid)$")
    location: str | None = Field(default=None, max_length=240)
    starts_at: datetime
    ends_at: datetime | None = None
    registration_deadline: datetime | None = None
    external_url: str | None = Field(default=None, max_length=500)
    capacity: int | None = Field(default=None, ge=1, le=100000)
    institution_id: uuid.UUID | None = None

    _check_external = _url_validator("external_url")


def event_out(db: Session, viewer: User, e: Event) -> dict:
    organizer = db.get(User, e.organizer_id)
    inst = db.get(Institution, e.institution_id) if e.institution_id else None
    reg = db.scalar(
        select(EventRegistration).where(
            EventRegistration.event_id == e.id, EventRegistration.user_id == viewer.id
        )
    )
    return {
        "id": e.id,
        "title": e.title,
        "description": e.description,
        "category": e.category,
        "mode": e.mode,
        "location": e.location,
        "starts_at": e.starts_at,
        "ends_at": e.ends_at,
        "registration_deadline": e.registration_deadline,
        "external_url": safe_http_url(e.external_url),
        "capacity": e.capacity,
        "verification_status": e.verification_status,
        "organizer": public_profile(db, viewer, organizer) if organizer else None,
        "institution_name": inst.name if inst else None,
        "registered_count": db.scalar(
            select(func.count()).select_from(EventRegistration).where(EventRegistration.event_id == e.id)
        )
        or 0,
        "my_registration": reg.status if reg else None,
        "is_saved": bool(
            db.scalar(select(SavedEvent).where(SavedEvent.event_id == e.id, SavedEvent.user_id == viewer.id))
        ),
        "is_organizer": e.organizer_id == viewer.id,
    }


@router.get("/events")
def list_events(
    q: str = Query(default="", max_length=120),
    category: str | None = Query(default=None, max_length=40),
    mode: str | None = Query(default=None, max_length=20),
    location: str | None = Query(default=None, max_length=120),
    upcoming_only: bool = True,
    saved_only: bool = False,
    user: User = Depends(student_only),
    db: Session = Depends(get_db),
):
    stmt = select(Event)
    if saved_only:
        ids = select(SavedEvent.event_id).where(SavedEvent.user_id == user.id)
        stmt = stmt.where(Event.id.in_(ids))
    if upcoming_only:
        stmt = stmt.where(Event.starts_at >= datetime.now(UTC) - timedelta(days=1))
    if category:
        stmt = stmt.where(Event.category == category)
    if mode:
        stmt = stmt.where(Event.mode == mode)
    if location:
        stmt = stmt.where(Event.location.ilike(f"%{location}%"))
    if q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(Event.title.ilike(like), Event.description.ilike(like)))
    rows = db.scalars(stmt.order_by(Event.starts_at).limit(100))
    return [event_out(db, user, e) for e in rows if not is_blocked(db, user.id, e.organizer_id)]


@router.post("/events", status_code=status.HTTP_201_CREATED)
def create_event(payload: EventIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Listings are always user/organiser-submitted — never fabricated.
    Staff/platform listings tied to their institution are 'official';
    student submissions are labelled 'community' until verified."""

    # Date validation (naive datetimes are treated as UTC).
    def _aware(dt):
        return dt.replace(tzinfo=UTC) if dt and dt.tzinfo is None else dt

    starts_at = _aware(payload.starts_at)
    if starts_at < datetime.now(UTC) - timedelta(days=1):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Event start date cannot be in the past")
    if payload.ends_at and _aware(payload.ends_at) <= starts_at:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Event end must be after its start")
    if payload.registration_deadline and _aware(payload.registration_deadline) > starts_at:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Registration deadline cannot be after the event starts",
        )
    status_value = "community"
    if user.role == Role.platform_admin:
        if payload.institution_id and not db.get(Institution, payload.institution_id):
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Unknown institution")
        status_value = "official"
    elif user.role in (Role.college_admin, Role.placement_officer):
        if payload.institution_id and payload.institution_id in verified_institution_ids(db, user.id):
            status_value = "official"
        else:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "Staff listings must belong to your institution",
            )
    else:
        # Students may only attach their own verified institution (or none);
        # the listing stays "community" until verified.
        require_own_verified_institution(db, user, payload.institution_id)
    e = Event(organizer_id=user.id, verification_status=status_value, **payload.model_dump())
    db.add(e)
    db.commit()
    db.refresh(e)
    return event_out(db, user, e)


@router.get("/events/{event_id}")
def event_detail(event_id: uuid.UUID, user: User = Depends(student_only), db: Session = Depends(get_db)):
    e = db.get(Event, event_id)
    if not e or is_blocked(db, user.id, e.organizer_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Event not found")
    return event_out(db, user, e)


@router.post("/events/{event_id}/verify")
def verify_event(
    event_id: uuid.UUID,
    admin: User = Depends(require_roles(Role.platform_admin)),
    db: Session = Depends(get_db),
):
    e = db.get(Event, event_id)
    if not e:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Event not found")
    e.verification_status = "official"
    svc.audit(db, admin.id, "event.verify", str(e.id))
    notify(
        db,
        e.organizer_id,
        "event_verified",
        "Listing verified",
        f"'{e.title}' is now an official listing.",
        f"/events/{e.id}",
    )
    db.commit()
    return event_out(db, admin, e)


@router.get("/admin/events")
def admin_events(
    verification_status: str | None = Query(default=None, max_length=20),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    admin: User = Depends(require_roles(Role.platform_admin)),
    db: Session = Depends(get_db),
):
    stmt = select(Event)
    if verification_status:
        stmt = stmt.where(Event.verification_status == verification_status)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.order_by(Event.starts_at.desc()).limit(limit).offset(offset)).all()
    return {"total": total, "items": [event_out(db, admin, e) for e in rows]}


@router.delete("/admin/events/{event_id}")
def admin_remove_event(
    event_id: uuid.UUID,
    admin: User = Depends(require_roles(Role.platform_admin)),
    db: Session = Depends(get_db),
):
    e = db.get(Event, event_id)
    if not e:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Event not found")
    organizer_id, title = e.organizer_id, e.title
    db.delete(e)
    notify(
        db,
        organizer_id,
        "event_removed",
        "Listing removed by moderation",
        f"Your listing '{title}' was removed by the platform team.",
        "/events",
    )
    svc.audit(db, admin.id, "event.remove", str(event_id))
    db.commit()
    return {"removed": True}


@router.post("/events/{event_id}/register")
def register_event(event_id: uuid.UUID, user: User = Depends(student_only), db: Session = Depends(get_db)):
    e = db.get(Event, event_id)
    if not e or is_blocked(db, user.id, e.organizer_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Event not found")
    if e.registration_deadline:
        deadline = e.registration_deadline
        if deadline.tzinfo is None:
            deadline = deadline.replace(tzinfo=UTC)
        if deadline < datetime.now(UTC):
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Registration deadline passed")
    if e.capacity:
        count = (
            db.scalar(
                select(func.count()).select_from(EventRegistration).where(EventRegistration.event_id == e.id)
            )
            or 0
        )
        if count >= e.capacity:
            raise HTTPException(status.HTTP_409_CONFLICT, "This event is full")
    existing = db.scalar(
        select(EventRegistration).where(
            EventRegistration.event_id == e.id, EventRegistration.user_id == user.id
        )
    )
    if existing:
        existing.status = "registered"
    else:
        db.add(EventRegistration(event_id=e.id, user_id=user.id))
    notify(
        db,
        user.id,
        "event_reminder",
        "You're registered",
        f"Registered for '{e.title}'. Starts {e.starts_at:%d %b %Y %H:%M} UTC.",
        f"/events/{e.id}",
    )
    db.commit()
    return {"status": "registered"}


@router.delete("/events/{event_id}/register")
def cancel_registration(
    event_id: uuid.UUID, user: User = Depends(student_only), db: Session = Depends(get_db)
):
    row = db.scalar(
        select(EventRegistration).where(
            EventRegistration.event_id == event_id, EventRegistration.user_id == user.id
        )
    )
    if row:
        db.delete(row)
        db.commit()
    return {"status": "cancelled"}


@router.post("/events/{event_id}/save")
def save_event(event_id: uuid.UUID, user: User = Depends(student_only), db: Session = Depends(get_db)):
    e = db.get(Event, event_id)
    if not e or is_blocked(db, user.id, e.organizer_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Event not found")
    row = db.scalar(select(SavedEvent).where(SavedEvent.event_id == e.id, SavedEvent.user_id == user.id))
    if row:
        db.delete(row)
        saved = False
    else:
        db.add(SavedEvent(event_id=e.id, user_id=user.id))
        saved = True
    db.commit()
    return {"is_saved": saved}


# ------------------------------------------------------------ direct messages
from app.models.ecosystem import DirectConversation, DirectMessage  # noqa: E402


def _conversation_for(db: Session, user: User, other_id: uuid.UUID) -> DirectConversation:
    if not are_connected(db, user.id, other_id):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You can only message students you are connected with")
    if is_blocked(db, user.id, other_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Student not found")
    conv = db.scalar(
        select(DirectConversation).where(DirectConversation.pair_key == pair_key(user.id, other_id))
    )
    if not conv:
        conv = DirectConversation(user_a_id=user.id, user_b_id=other_id, pair_key=pair_key(user.id, other_id))
        db.add(conv)
        db.flush()
    return conv


@router.get("/messages/conversations")
def list_conversations(user: User = Depends(student_only), db: Session = Depends(get_db)):
    convs = db.scalars(
        select(DirectConversation).where(
            or_(
                DirectConversation.user_a_id == user.id,
                DirectConversation.user_b_id == user.id,
            )
        )
    )
    out = []
    total_unread = 0
    for conv in convs:
        other_id = conv.user_b_id if conv.user_a_id == user.id else conv.user_a_id
        if is_blocked(db, user.id, other_id):
            continue
        last = db.scalar(
            select(DirectMessage)
            .where(DirectMessage.conversation_id == conv.id)
            .order_by(DirectMessage.created_at.desc())
            .limit(1)
        )
        unread = (
            db.scalar(
                select(func.count())
                .select_from(DirectMessage)
                .where(
                    DirectMessage.conversation_id == conv.id,
                    DirectMessage.sender_id != user.id,
                    DirectMessage.read_at.is_(None),
                )
            )
            or 0
        )
        total_unread += unread
        other = db.get(User, other_id)
        out.append(
            {
                "conversation_id": conv.id,
                "student": public_profile(db, user, other) if other else None,
                "last_message": last.body if last else None,
                "last_at": last.created_at if last else conv.created_at,
                "unread": unread,
            }
        )
    out.sort(key=lambda x: x["last_at"], reverse=True)
    return {"unread": total_unread, "items": out}


@router.get("/messages/{other_id}")
def message_history(
    other_id: uuid.UUID,
    user: User = Depends(student_only),
    db: Session = Depends(get_db),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
):
    _student_or_404(db, other_id)
    conv = _conversation_for(db, user, other_id)
    db.commit()
    total = (
        db.scalar(
            select(func.count()).select_from(DirectMessage).where(DirectMessage.conversation_id == conv.id)
        )
        or 0
    )
    rows = list(
        db.scalars(
            select(DirectMessage)
            .where(DirectMessage.conversation_id == conv.id)
            .order_by(DirectMessage.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
    )[::-1]
    messages = []
    now = datetime.now(UTC)
    for m in rows:
        if m.sender_id != user.id and m.read_at is None:
            m.read_at = now
        messages.append(
            {
                "id": m.id,
                "sender_id": m.sender_id,
                "body": m.body,
                "is_mine": m.sender_id == user.id,
                "created_at": m.created_at,
            }
        )
    db.commit()
    other = db.get(User, other_id)
    return {
        "student": public_profile(db, user, other) if other else None,
        "messages": messages,
        "total": total,
        "has_more": offset + len(messages) < total,
    }


class MessageIn(BaseModel):
    body: str = Field(min_length=1, max_length=4000)

    @field_validator("body")
    @classmethod
    def _strip_body(cls, value):
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Message cannot be empty")
        return cleaned


@router.post(
    "/messages/{other_id}",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(auth_rate_limit)],
)
def send_message(
    other_id: uuid.UUID,
    payload: MessageIn,
    user: User = Depends(student_only),
    db: Session = Depends(get_db),
):
    _student_or_404(db, other_id)
    conv = _conversation_for(db, user, other_id)
    m = DirectMessage(conversation_id=conv.id, sender_id=user.id, body=payload.body.strip())
    db.add(m)
    notify(
        db,
        other_id,
        "message",
        "New message",
        f"{user.full_name} sent you a message.",
        f"/messages/{user.id}",
    )
    db.commit()
    db.refresh(m)
    return {"id": m.id, "body": m.body, "created_at": m.created_at}


# ------------------------------------------------------------- accountability
from app.models.ecosystem import ActivityEntry, WeeklyGoal  # noqa: E402


def _week_start(dt: datetime) -> datetime:
    monday = dt - timedelta(days=dt.weekday())
    return monday.replace(hour=0, minute=0, second=0, microsecond=0)


class GoalIn(BaseModel):
    title: str = Field(min_length=3, max_length=240)
    category: str = Field(
        default="learning",
        pattern="^(learning|dsa|project|interview|skill|other)$",
    )
    target_count: int = Field(default=1, ge=1, le=1000)
    is_shared: bool = False


def goal_out(g: WeeklyGoal) -> dict:
    return {
        "id": g.id,
        "title": g.title,
        "category": g.category,
        "target_count": g.target_count,
        "progress_count": g.progress_count,
        "week_start": g.week_start,
        "is_shared": g.is_shared,
        "completed": g.progress_count >= g.target_count,
    }


@router.get("/accountability/goals")
def list_goals(user: User = Depends(student_only), db: Session = Depends(get_db)):
    ws = _week_start(datetime.now(UTC))
    rows = db.scalars(
        select(WeeklyGoal)
        .where(WeeklyGoal.user_id == user.id, WeeklyGoal.week_start >= ws - timedelta(days=7))
        .order_by(WeeklyGoal.created_at.desc())
    )
    return [goal_out(g) for g in rows]


@router.post("/accountability/goals", status_code=status.HTTP_201_CREATED)
def create_goal(payload: GoalIn, user: User = Depends(student_only), db: Session = Depends(get_db)):
    g = WeeklyGoal(user_id=user.id, week_start=_week_start(datetime.now(UTC)), **payload.model_dump())
    db.add(g)
    db.commit()
    db.refresh(g)
    return goal_out(g)


class GoalProgressIn(BaseModel):
    increment: int = Field(default=1, ge=1, le=100)


@router.post("/accountability/goals/{goal_id}/progress")
def goal_progress(
    goal_id: uuid.UUID,
    payload: GoalProgressIn,
    user: User = Depends(student_only),
    db: Session = Depends(get_db),
):
    g = db.get(WeeklyGoal, goal_id)
    if not g or g.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Goal not found")
    g.progress_count = min(g.target_count, g.progress_count + payload.increment)
    db.commit()
    return goal_out(g)


@router.delete("/accountability/goals/{goal_id}")
def delete_goal(goal_id: uuid.UUID, user: User = Depends(student_only), db: Session = Depends(get_db)):
    g = db.get(WeeklyGoal, goal_id)
    if not g or g.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Goal not found")
    db.delete(g)
    db.commit()
    return {"deleted": True}


class ActivityIn(BaseModel):
    kind: str = Field(pattern="^(dsa|learning|project|interview|assessment|community|other)$")
    note: str = Field(default="", max_length=300)
    minutes: int = Field(default=0, ge=0, le=1440)


@router.post("/accountability/activity", status_code=status.HTTP_201_CREATED)
def log_activity(payload: ActivityIn, user: User = Depends(student_only), db: Session = Depends(get_db)):
    entry = ActivityEntry(user_id=user.id, activity_date=datetime.now(UTC), **payload.model_dump())
    db.add(entry)
    db.commit()
    return {"id": entry.id}


@router.get("/accountability/summary")
def accountability_summary(user: User = Depends(student_only), db: Session = Depends(get_db)):
    now = datetime.now(UTC)
    entries = list(
        db.scalars(
            select(ActivityEntry)
            .where(
                ActivityEntry.user_id == user.id,
                ActivityEntry.activity_date >= now - timedelta(days=60),
            )
            .order_by(ActivityEntry.activity_date.desc())
        )
    )
    days = {
        (e.activity_date if e.activity_date.tzinfo else e.activity_date.replace(tzinfo=UTC)).date()
        for e in entries
    }
    streak = 0
    cursor = now.date()
    if cursor not in days:
        cursor -= timedelta(days=1)
    while cursor in days:
        streak += 1
        cursor -= timedelta(days=1)
    ws = _week_start(now)
    goals = list(
        db.scalars(select(WeeklyGoal).where(WeeklyGoal.user_id == user.id, WeeklyGoal.week_start >= ws))
    )
    # Accountability partners = connections with shared goals visible.
    partners = []
    for item in list_connections(box="accepted", user=user, db=db):
        partner_id = item["student"]["user_id"]
        shared = db.scalars(
            select(WeeklyGoal).where(
                WeeklyGoal.user_id == partner_id,
                WeeklyGoal.is_shared.is_(True),
                WeeklyGoal.week_start >= ws,
            )
        )
        partners.append({"student": item["student"], "shared_goals": [goal_out(g) for g in shared]})
    return {
        "streak_days": streak,
        "active_days_last_60": len(days),
        "minutes_last_7_days": sum(
            e.minutes
            for e in entries
            if (e.activity_date if e.activity_date.tzinfo else e.activity_date.replace(tzinfo=UTC))
            >= now - timedelta(days=7)
        ),
        "dsa_sessions_last_7_days": sum(
            1
            for e in entries
            if e.kind == "dsa"
            and (e.activity_date if e.activity_date.tzinfo else e.activity_date.replace(tzinfo=UTC))
            >= now - timedelta(days=7)
        ),
        "goals": [goal_out(g) for g in goals],
        "goals_completed": sum(1 for g in goals if g.progress_count >= g.target_count),
        "recent_activity": [
            {"kind": e.kind, "note": e.note, "minutes": e.minutes, "date": e.activity_date}
            for e in entries[:10]
        ],
        "partners": partners,
    }


@router.get("/ecosystem/dashboard")
def ecosystem_dashboard(user: User = Depends(student_only), db: Session = Depends(get_db)):
    """One call for the student dashboard ecosystem widgets."""
    pending = list_connections(box="incoming", user=user, db=db)
    summary = accountability_summary(user=user, db=db)
    upcoming = list_events(
        q="",
        category=None,
        mode=None,
        location=None,
        upcoming_only=True,
        saved_only=False,
        user=user,
        db=db,
    )[:5]
    projects = list_collab_projects(
        q="", technology=None, role=None, status_filter="open", mine=False, user=user, db=db
    )[:5]
    ensure_seed_communities(db)
    communities = list_communities(q="", user=user, db=db)[:6]
    unread_notifications = (
        db.scalar(
            select(func.count())
            .select_from(Notification)
            .where(Notification.user_id == user.id, Notification.is_read.is_(False))
        )
        or 0
    )
    unread_messages = list_conversations(user=user, db=db)["unread"]
    return {
        "pending_connections": pending[:5],
        "recommended_students": recommended_students(limit=5, viewer=user, db=db),
        "recommended_projects": projects,
        "communities": communities,
        "upcoming_events": upcoming,
        "weekly_goals": summary["goals"],
        "streak_days": summary["streak_days"],
        "unread_notifications": unread_notifications,
        "unread_messages": unread_messages,
    }
