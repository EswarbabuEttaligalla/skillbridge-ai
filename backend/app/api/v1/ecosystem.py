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
    InstitutionRequest,
    Notification,
    NotificationPreference,
)
from app.models.entities import (
    Institution,
    InstitutionMembership,
    Role,
    User,
)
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
