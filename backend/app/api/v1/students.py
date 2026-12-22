import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.permissions import get_current_user, require_roles
from app.db.session import get_db
from app.models.entities import (
    Department,
    Institution,
    InstitutionMembership,
    Role,
    StudentProfile,
    User,
)
from app.schemas.common import ProfileOut, ProfileUpdateIn, StudentListItem, StudentPage
from app.services import core as svc

router = APIRouter(prefix="/students", tags=["students"])


@router.get("/me/profile", response_model=ProfileOut)
def my_profile(user: User = Depends(require_roles(Role.student)), db: Session = Depends(get_db)):
    return svc.profile_payload(db, user)


@router.put("/me/profile", response_model=ProfileOut)
def update_my_profile(
    payload: ProfileUpdateIn, user: User = Depends(require_roles(Role.student)), db: Session = Depends(get_db)
):
    profile = db.scalar(select(StudentProfile).where(StudentProfile.user_id == user.id))
    if not profile:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Student profile not found")
    data = payload.model_dump(exclude_unset=True)
    if "full_name" in data and data["full_name"]:
        user.full_name = data.pop("full_name")
    department_id = data.pop("department_id", None)
    if department_id is not None:
        memberships = svc.memberships_of(db, user.id)
        if not memberships:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT, "Join an institution before choosing a department"
            )
        dept = db.get(Department, department_id)
        if not dept or dept.institution_id != memberships[0].institution_id:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT, "Department does not belong to your institution"
            )
        memberships[0].department_id = department_id
    for field, value in data.items():
        setattr(profile, field, value)
    svc.sync_target_roles(profile)
    svc.audit(db, user.id, "profile.update", str(user.id), fields=sorted(data.keys()))
    db.commit()
    return svc.profile_payload(db, user)


@router.get("/{user_id}/profile", response_model=ProfileOut)
def student_profile(
    user_id: uuid.UUID, viewer: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    student = db.get(User, user_id)
    # 404 (not 403) for unauthorised viewers: do not confirm the record exists.
    if not student or student.role != Role.student or not svc.can_view_student(db, viewer, user_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Student not found")
    return svc.profile_payload(db, student)


@router.get("", response_model=StudentPage)
def list_students(
    viewer: User = Depends(require_roles(Role.placement_officer, Role.college_admin, Role.platform_admin)),
    db: Session = Depends(get_db),
    institution_id: uuid.UUID | None = None,
    department_id: uuid.UUID | None = None,
    search: str | None = Query(default=None, max_length=120),
    sort: str = Query(default="full_name", pattern="^(full_name|graduation_year|created_at)$"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
):
    if viewer.role == Role.platform_admin:
        allowed = {institution_id} if institution_id else None  # None = all
    else:
        allowed = svc.institution_ids_of(db, viewer.id)
        if institution_id and institution_id not in allowed:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "You do not have access to this institution")
        if institution_id:
            allowed = {institution_id}

    # Membership join is constrained to allowed institutions so a student in
    # several institutions appears once, with the relevant institution shown.
    membership_join = InstitutionMembership.user_id == User.id
    if allowed is not None:
        membership_join = membership_join & InstitutionMembership.institution_id.in_(allowed)
    stmt = (
        select(User, StudentProfile, InstitutionMembership, Institution, Department)
        .join(StudentProfile, StudentProfile.user_id == User.id)
        .outerjoin(InstitutionMembership, membership_join)
        .outerjoin(Institution, Institution.id == InstitutionMembership.institution_id)
        .outerjoin(Department, Department.id == InstitutionMembership.department_id)
        .where(User.role == Role.student)
    )
    if allowed is not None:
        # Unverified claimants belong only in the affiliation queue, never
        # in staff lists/exports.
        stmt = stmt.where(
            InstitutionMembership.institution_id.in_(allowed),
            InstitutionMembership.affiliation_status == "verified",
        )
    if department_id:
        stmt = stmt.where(InstitutionMembership.department_id == department_id)
    if search:
        like = f"%{search.strip()}%"
        stmt = stmt.where(or_(User.full_name.ilike(like), User.email.ilike(like)))

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    order = {
        "full_name": User.full_name,
        "graduation_year": StudentProfile.graduation_year,
        "created_at": User.created_at,
    }[sort]
    rows = db.execute(stmt.order_by(order, User.id).limit(limit).offset(offset)).all()
    # Defensive de-duplication if data ever contains multiple memberships in scope.
    seen: set[uuid.UUID] = set()
    items = []
    for user, profile, _membership, institution, department in rows:
        if user.id in seen:
            continue
        seen.add(user.id)
        items.append(
            StudentListItem(
                user_id=user.id,
                full_name=user.full_name,
                email=user.email,
                institution_id=institution.id if institution else None,
                institution_name=institution.name if institution else None,
                department_id=department.id if department else None,
                department_name=department.name if department else None,
                graduation_year=profile.graduation_year,
                target_roles=profile.target_roles or [],
                primary_target_role=profile.primary_target_role,
                profile_completeness=svc.profile_completeness(profile, institution is not None),
            )
        )
    return StudentPage(items=items, total=total, limit=limit, offset=offset)
