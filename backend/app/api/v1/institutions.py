import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.permissions import auth_rate_limit, get_current_user, require_roles
from app.db.session import get_db
from app.models.entities import (
    Department,
    Institution,
    InstitutionMembership,
    RefreshToken,
    Role,
    User,
)
from app.schemas.common import (
    AdminUserCreateIn,
    DepartmentIn,
    DepartmentOut,
    DepartmentUpdateIn,
    InstitutionIn,
    InstitutionOut,
    InstitutionUpdateIn,
    JoinInstitutionIn,
    ProfileOut,
    StaffCreateIn,
    StaffOut,
    UserOut,
)
from app.services import core as svc

router = APIRouter(tags=["institutions"])


def _get_institution(db: Session, institution_id: uuid.UUID) -> Institution:
    institution = db.get(Institution, institution_id)
    if not institution:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Institution not found")
    return institution


def _institution_out(db: Session, user: User, institution: Institution) -> InstitutionOut:
    """Join code is a secret: only institution managers may see it."""
    visible = svc.can_manage_institution(db, user, institution.id)
    return InstitutionOut(
        id=institution.id,
        name=institution.name,
        code=institution.code,
        join_code=institution.join_code if visible else None,
        city=institution.city,
        state=institution.state,
        is_active=institution.is_active,
    )


@router.post("/institutions", response_model=InstitutionOut, status_code=status.HTTP_201_CREATED)
def create_institution(
    payload: InstitutionIn,
    admin: User = Depends(require_roles(Role.platform_admin)),
    db: Session = Depends(get_db),
):
    code = payload.code.strip().upper()
    if db.scalar(select(Institution).where(Institution.code == code)):
        raise HTTPException(status.HTTP_409_CONFLICT, "Institution code already in use")
    institution = Institution(
        name=payload.name,
        code=code,
        city=payload.city,
        state=payload.state,
        join_code=svc.generate_join_code(db),
    )
    db.add(institution)
    db.flush()
    svc.audit(db, admin.id, "institution.create", str(institution.id), code=code)
    db.commit()
    db.refresh(institution)
    return _institution_out(db, admin, institution)


@router.get("/institutions", response_model=list[InstitutionOut])
def list_institutions(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if user.role == Role.platform_admin:
        rows = list(db.scalars(select(Institution).order_by(Institution.name)))
    else:
        ids = svc.institution_ids_of(db, user.id)
        rows = (
            list(db.scalars(select(Institution).where(Institution.id.in_(ids)).order_by(Institution.name)))
            if ids
            else []
        )
    return [_institution_out(db, user, row) for row in rows]


@router.patch("/institutions/{institution_id}", response_model=InstitutionOut)
def update_institution(
    institution_id: uuid.UUID,
    payload: InstitutionUpdateIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    institution = _get_institution(db, institution_id)
    if not svc.can_manage_institution(db, user, institution.id):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You cannot manage this institution")
    data = payload.model_dump(exclude_unset=True)
    if "is_active" in data and user.role != Role.platform_admin:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Only a platform administrator can activate or deactivate an institution",
        )
    for field, value in data.items():
        setattr(institution, field, value)
    svc.audit(db, user.id, "institution.update", str(institution.id), fields=sorted(data.keys()))
    db.commit()
    db.refresh(institution)
    return _institution_out(db, user, institution)


@router.post("/institutions/{institution_id}/rotate-join-code", response_model=InstitutionOut)
def rotate_join_code(
    institution_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    institution = _get_institution(db, institution_id)
    if not svc.can_manage_institution(db, user, institution.id):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You cannot manage this institution")
    institution.join_code = svc.generate_join_code(db)
    svc.audit(db, user.id, "institution.rotate_join_code", str(institution.id))
    db.commit()
    db.refresh(institution)
    return _institution_out(db, user, institution)


@router.post("/institutions/join", response_model=ProfileOut, dependencies=[Depends(auth_rate_limit)])
def join_institution(
    payload: JoinInstitutionIn,
    user: User = Depends(require_roles(Role.student)),
    db: Session = Depends(get_db),
):
    """Student links their existing account to a college with its join code."""
    institution = svc.find_institution_by_join_code(db, payload.join_code)
    if not institution:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Unknown institution join code")
    existing = svc.memberships_of(db, user.id)
    if existing:
        if existing[0].institution_id == institution.id:
            existing[0].affiliation_status = "verified"
            svc.audit(db, user.id, "institution.join", str(institution.id))
            db.commit()
            return svc.profile_payload(db, user)
        if existing[0].affiliation_status == "verified":
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                "You already belong to another institution; contact your college to change it",
            )
        db.delete(existing[0])
        db.flush()
    svc.join_institution(db, user, institution)
    svc.audit(db, user.id, "institution.join", str(institution.id))
    db.commit()
    return svc.profile_payload(db, user)


@router.post(
    "/institutions/{institution_id}/departments",
    response_model=DepartmentOut,
    status_code=status.HTTP_201_CREATED,
)
def create_department(
    institution_id: uuid.UUID,
    payload: DepartmentIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    institution = _get_institution(db, institution_id)
    if not svc.can_manage_institution(db, user, institution.id):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You cannot manage this institution")
    code = payload.code.strip().upper()
    exists = db.scalar(
        select(Department).where(
            Department.institution_id == institution.id,
            or_(Department.code == code, Department.name == payload.name.strip()),
        )
    )
    if exists:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "A department with this name or code already exists in this institution"
        )
    department = Department(institution_id=institution.id, name=payload.name.strip(), code=code)
    db.add(department)
    db.flush()
    svc.audit(db, user.id, "department.create", str(department.id), institution=str(institution.id))
    db.commit()
    db.refresh(department)
    return department


@router.get("/institutions/{institution_id}/departments", response_model=list[DepartmentOut])
def list_departments(
    institution_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    institution = _get_institution(db, institution_id)
    if user.role != Role.platform_admin and institution.id not in svc.institution_ids_of(db, user.id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Institution not found")
    return list(
        db.scalars(
            select(Department).where(Department.institution_id == institution.id).order_by(Department.name)
        )
    )


@router.patch("/institutions/{institution_id}/departments/{department_id}", response_model=DepartmentOut)
def update_department(
    institution_id: uuid.UUID,
    department_id: uuid.UUID,
    payload: DepartmentUpdateIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    institution = _get_institution(db, institution_id)
    if not svc.can_manage_institution(db, user, institution.id):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You cannot manage this institution")
    department = db.get(Department, department_id)
    if not department or department.institution_id != institution.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Department not found")
    data = payload.model_dump(exclude_unset=True)
    if "code" in data and data["code"]:
        data["code"] = data["code"].strip().upper()
    if "name" in data and data["name"]:
        data["name"] = data["name"].strip()
    clash = db.scalar(
        select(Department).where(
            Department.institution_id == institution.id,
            Department.id != department.id,
            or_(
                Department.code == data.get("code", department.code),
                Department.name == data.get("name", department.name),
            ),
        )
    )
    if clash and (data.get("code") or data.get("name")):
        raise HTTPException(
            status.HTTP_409_CONFLICT, "A department with this name or code already exists in this institution"
        )
    for field, value in data.items():
        setattr(department, field, value)
    svc.audit(db, user.id, "department.update", str(department.id), fields=sorted(data.keys()))
    db.commit()
    db.refresh(department)
    return department


@router.get("/institutions/{institution_id}/staff", response_model=list[StaffOut])
def list_staff(
    institution_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    institution = _get_institution(db, institution_id)
    if not svc.can_manage_institution(db, user, institution.id):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You cannot manage this institution")
    rows = db.execute(
        select(User, InstitutionMembership, Department)
        .join(InstitutionMembership, InstitutionMembership.user_id == User.id)
        .outerjoin(Department, Department.id == InstitutionMembership.department_id)
        .where(
            InstitutionMembership.institution_id == institution.id,
            User.role.in_([Role.placement_officer, Role.college_admin]),
        )
        .order_by(User.full_name)
    ).all()
    return [
        StaffOut(
            user_id=u.id,
            full_name=u.full_name,
            email=u.email,
            role=u.role,
            department_id=d.id if d else None,
            department_name=d.name if d else None,
            is_active=u.is_active,
        )
        for u, _m, d in rows
    ]


@router.post(
    "/institutions/{institution_id}/staff", response_model=UserOut, status_code=status.HTTP_201_CREATED
)
def create_staff(
    institution_id: uuid.UUID,
    payload: StaffCreateIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    institution = _get_institution(db, institution_id)
    if not svc.can_manage_institution(db, user, institution.id):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You cannot manage this institution")
    if payload.role not in (Role.placement_officer, Role.college_admin):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Staff role must be placement_officer or college_admin"
        )
    if payload.role == Role.college_admin and user.role != Role.platform_admin:
        # Parity with assign/remove: a college admin cannot mint a peer admin.
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Only a platform administrator can create a college administrator",
        )
    staff = svc.create_user(
        db,
        email=payload.email,
        password=payload.password,
        full_name=payload.full_name,
        role=payload.role,
        must_change_password=True,
    )
    staff.is_email_verified = True
    svc.join_institution(db, staff, institution, payload.department_id)
    svc.audit(
        db, user.id, "staff.create", str(staff.id), role=payload.role.value, institution=str(institution.id)
    )
    db.commit()
    db.refresh(staff)
    return staff


class StaffAssignIn(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    role: Role
    department_id: uuid.UUID | None = None


@router.post("/institutions/{institution_id}/staff/assign", response_model=UserOut)
def assign_existing_staff(
    institution_id: uuid.UUID,
    payload: StaffAssignIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Assign an EXISTING account as college admin / placement officer.
    Only platform admins and the institution's college admins may do this;
    a college admin cannot create another college admin (platform decides)."""
    institution = _get_institution(db, institution_id)
    if not svc.can_manage_institution(db, user, institution.id):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You cannot manage this institution")
    if payload.role not in (Role.placement_officer, Role.college_admin):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Staff role must be placement_officer or college_admin"
        )
    if payload.role == Role.college_admin and user.role != Role.platform_admin:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Only a platform administrator can assign a college administrator",
        )
    target = svc.get_user_by_email(db, payload.email.strip().lower())
    if not target:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No account with that email")
    if target.role == Role.platform_admin:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Platform administrators cannot be reassigned"
        )
    if not target.is_active:
        # Assignment must never silently reactivate a deactivated account.
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "This account is deactivated and cannot be assigned as staff",
        )
    target_institutions = svc.institution_ids_of(db, target.id)
    if institution.id in target_institutions:
        raise HTTPException(status.HTTP_409_CONFLICT, "User already belongs to this institution")
    if target_institutions:
        # No conscripting students/staff who belong to another institution.
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "User already belongs to another institution; they must be "
            "removed there before being assigned here",
        )
    if target.role in (Role.college_admin, Role.placement_officer) and (user.role != Role.platform_admin):
        # Existing staff accounts are reassigned by the platform only; a
        # college admin may promote a student to placement_officer.
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Only a platform administrator can reassign an existing staff account",
        )
    target.role = payload.role
    svc.join_institution(db, target, institution, payload.department_id)
    # Role change invalidates existing sessions: old refresh tokens must
    # not mint access tokens carrying stale privileges/context.
    svc.revoke_all_refresh_tokens(db, target.id)
    svc.audit(
        db,
        user.id,
        "staff.assign",
        str(target.id),
        role=payload.role.value,
        institution=str(institution.id),
    )
    db.commit()
    db.refresh(target)
    return target


@router.delete("/institutions/{institution_id}/staff/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_staff(
    institution_id: uuid.UUID,
    user_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Remove a staff member's access to this institution.

    The account is deactivated only if it has no other membership; student
    data and history are never touched.
    """
    institution = _get_institution(db, institution_id)
    if not svc.can_manage_institution(db, user, institution.id):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You cannot manage this institution")
    if user_id == user.id:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "You cannot remove your own access")
    membership = db.scalar(
        select(InstitutionMembership).where(
            InstitutionMembership.institution_id == institution.id, InstitutionMembership.user_id == user_id
        )
    )
    target = db.get(User, user_id)
    if not membership or not target or target.role == Role.student:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Staff member not found in this institution")
    if target.role == Role.platform_admin:
        # A platform admin who happens to hold a membership here must never
        # be removed/deactivated through institution staff management.
        raise HTTPException(
            status.HTTP_403_FORBIDDEN, "Platform administrators cannot be removed as institution staff"
        )
    if target.role == Role.college_admin and user.role != Role.platform_admin:
        # A college admin may not remove a peer admin; platform admin decides.
        raise HTTPException(
            status.HTTP_403_FORBIDDEN, "Only a platform administrator can remove a college administrator"
        )
    db.delete(membership)
    db.flush()
    remaining = svc.memberships_of(db, target.id)
    if not remaining:
        target.is_active = False
        now = datetime.now(UTC)
        for token in db.scalars(
            select(RefreshToken).where(RefreshToken.user_id == target.id, RefreshToken.revoked_at.is_(None))
        ):
            token.revoked_at = now
    svc.audit(
        db,
        user.id,
        "staff.remove",
        str(target.id),
        institution=str(institution.id),
        deactivated=not remaining,
    )
    db.commit()
    return None


@router.post("/admin/users", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def admin_create_user(
    payload: AdminUserCreateIn,
    admin: User = Depends(require_roles(Role.platform_admin)),
    db: Session = Depends(get_db),
):
    user = svc.create_user(
        db,
        email=payload.email,
        password=payload.password,
        full_name=payload.full_name,
        role=payload.role,
        # Staff/admin accounts get a temporary password from the creator;
        # a student account created here keeps the password as set.
        must_change_password=payload.role != Role.student,
    )
    user.is_email_verified = True
    if payload.institution_id:
        institution = _get_institution(db, payload.institution_id)
        svc.join_institution(db, user, institution, payload.department_id)
    svc.audit(db, admin.id, "admin.user_create", str(user.id), role=payload.role.value)
    db.commit()
    db.refresh(user)
    return user
