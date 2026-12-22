"""Cross-college student ecosystem API.

Privacy rules enforced here: public payloads never include email, phone,
assessment scores or other private career data; college affiliation and
skills are never auto-verified; blocks hide users from each other.
"""

import re
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.permissions import auth_rate_limit, get_current_user, require_roles
from app.db.session import get_db
from app.models.ecosystem import (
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

router = APIRouter(tags=["ecosystem"])
student_only = require_roles(Role.student)


def notify(db: Session, user_id: uuid.UUID, kind: str, title: str, body: str = "", link=None):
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
        website_url=inst.website_url,
        logo_url=inst.logo_url,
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
            "Your college could not verify your affiliation yet.",
            "/colleges",
        )
    svc.audit(db, user.id, "college.affiliation_decide", str(m.id), approve=payload.approve)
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


def _request_out(r: InstitutionRequest) -> dict:
    return {
        "id": r.id,
        "name": r.name,
        "university": r.university,
        "city": r.city,
        "state": r.state,
        "country": r.country,
        "institution_type": r.institution_type,
        "website_url": r.website_url,
        "status": r.status,
        "institution_id": r.institution_id,
        "created_at": r.created_at,
    }


@router.post("/college-requests", status_code=status.HTTP_201_CREATED)
def request_college(
    payload: CollegeRequestIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    existing = db.scalar(
        select(Institution).where(
            func.lower(Institution.name) == payload.name.strip().lower(),
            Institution.directory_status == "approved",
        )
    )
    if existing:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "This college is already in the directory; search for it"
        )
    r = InstitutionRequest(requested_by=user.id, **payload.model_dump())
    db.add(r)
    db.commit()
    db.refresh(r)
    return _request_out(r)


@router.get("/college-requests/mine")
def my_college_requests(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(
        select(InstitutionRequest)
        .where(InstitutionRequest.requested_by == user.id)
        .order_by(InstitutionRequest.created_at.desc())
    )
    return [_request_out(r) for r in rows]


@router.get("/admin/college-requests")
def admin_college_requests(
    admin: User = Depends(require_roles(Role.platform_admin)), db: Session = Depends(get_db)
):
    rows = db.scalars(select(InstitutionRequest).order_by(InstitutionRequest.created_at.desc()).limit(100))
    return [_request_out(r) for r in rows]


class CollegeRequestDecisionIn(BaseModel):
    approve: bool


@router.post("/admin/college-requests/{request_id}/decide")
def decide_college_request(
    request_id: uuid.UUID,
    payload: CollegeRequestDecisionIn,
    admin: User = Depends(require_roles(Role.platform_admin)),
    db: Session = Depends(get_db),
):
    r = db.get(InstitutionRequest, request_id)
    if not r:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "College request not found")
    if r.status != "pending":
        raise HTTPException(status.HTTP_409_CONFLICT, "This request was already reviewed")
    r.reviewed_by = admin.id
    if payload.approve:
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
        r.institution_id = inst.id
        r.status = "approved"
        notify(
            db,
            r.requested_by,
            "college_request_approved",
            "College added to the directory",
            f"{r.name} is now searchable. Select it to link your affiliation.",
            "/colleges",
        )
    else:
        r.status = "rejected"
        notify(
            db,
            r.requested_by,
            "college_request_rejected",
            "College request not approved",
            f"The request for {r.name} was not approved.",
            "/colleges",
        )
    svc.audit(db, admin.id, "college.request_decide", str(r.id), approve=payload.approve)
    db.commit()
    return _request_out(r)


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
        projects = [{"title": p.title, "status": sp.status, "github_url": sp.github_url} for sp, p in rows]
    conn = connection_between(db, viewer.id, student.id) if viewer.id != student.id else None
    following = bool(
        db.scalar(select(Follow).where(Follow.follower_id == viewer.id, Follow.followee_id == student.id))
    )
    return {
        "user_id": student.id,
        "name": profile.display_name or student.full_name,
        "headline": profile.headline,
        "photo_url": profile.profile_photo_url,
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
        "github_url": profile.github_url if vis.get("links", True) else None,
        "linkedin_url": profile.linkedin_url if vis.get("links", True) else None,
        "portfolio_url": profile.portfolio_url if vis.get("links", True) else None,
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
    result = discover_students(limit=60, viewer=viewer, db=db)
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
