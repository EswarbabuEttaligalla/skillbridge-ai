"""Business logic for Phase 1: auth, memberships, profiles, audit.

Tenant rule enforced here (not only in routers): a student record is visible
to the student themselves, a platform admin, or staff sharing an institution
membership with that student.
"""

import uuid
from datetime import UTC, datetime, timedelta

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import (
    hash_password,
    hash_token,
    new_opaque_token,
    password_needs_rehash,
    validate_password_strength,
    verify_dummy_password,
    verify_password,
)
from app.core.urls import safe_http_url
from app.models.entities import (
    AuditLog,
    AuthToken,
    Department,
    Institution,
    InstitutionMembership,
    RefreshToken,
    Role,
    StudentProfile,
    User,
)


def audit(db: Session, actor_id, action: str, target: str | None = None, **meta) -> None:
    db.add(AuditLog(actor_id=actor_id, action=action, target=target, metadata_json=meta))


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


# ---------------------------------------------------------------- users
def get_user_by_email(db: Session, email: str) -> User | None:
    return db.scalar(select(User).where(User.email == email.lower()))


def create_user(
    db: Session,
    *,
    email: str,
    password: str,
    full_name: str,
    role: Role,
    must_change_password: bool = False,
) -> User:
    if get_user_by_email(db, email):
        raise HTTPException(status.HTTP_409_CONFLICT, "An account with this email already exists")
    problem = validate_password_strength(password, email=email, full_name=full_name)
    if problem:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, problem)
    user = User(
        email=email.lower(),
        password_hash=hash_password(password),
        full_name=full_name.strip(),
        role=role,
        must_change_password=must_change_password,
    )
    db.add(user)
    db.flush()
    if role == Role.student:
        db.add(
            StudentProfile(user_id=user.id, target_roles=[], secondary_target_roles=[], preferred_domains=[])
        )
    return user


def join_institution(
    db: Session,
    user: User,
    institution: Institution,
    department_id: uuid.UUID | None = None,
    affiliation_status: str = "verified",
) -> InstitutionMembership:
    if department_id:
        dept = db.get(Department, department_id)
        if not dept or dept.institution_id != institution.id:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT, "Department does not belong to this institution"
            )
    membership = InstitutionMembership(
        user_id=user.id,
        institution_id=institution.id,
        department_id=department_id,
        role_in_institution=user.role,
        affiliation_status=affiliation_status,
    )
    db.add(membership)
    db.flush()
    return membership


def memberships_of(db: Session, user_id: uuid.UUID) -> list[InstitutionMembership]:
    return list(db.scalars(select(InstitutionMembership).where(InstitutionMembership.user_id == user_id)))


def institution_ids_of(db: Session, user_id: uuid.UUID) -> set[uuid.UUID]:
    return {m.institution_id for m in memberships_of(db, user_id)}


def can_view_student(db: Session, viewer: User, student_id: uuid.UUID) -> bool:
    if viewer.id == student_id or viewer.role == Role.platform_admin:
        return True
    if viewer.role not in (Role.placement_officer, Role.college_admin):
        return False
    # Staff see a student's private record only for verified affiliations;
    # selected/pending students appear in the verification queue instead.
    verified = {
        m.institution_id for m in memberships_of(db, student_id) if m.affiliation_status == "verified"
    }
    return bool(institution_ids_of(db, viewer.id) & verified)


def can_manage_institution(db: Session, user: User, institution_id: uuid.UUID) -> bool:
    if user.role == Role.platform_admin:
        return True
    if user.role != Role.college_admin:
        return False
    return institution_id in institution_ids_of(db, user.id)


def generate_join_code(db: Session) -> str:
    import secrets as _secrets

    while True:
        code = "SB-" + _secrets.token_hex(8).upper()  # 64-bit secret
        if not db.scalar(select(Institution).where(Institution.join_code == code)):
            return code


def find_institution_by_join_code(db: Session, code: str) -> Institution | None:
    cleaned = code.strip().upper()
    institution = db.scalar(
        select(Institution).where(Institution.join_code == cleaned, Institution.is_active.is_(True))
    )
    # The public institution code is never a join secret.
    return institution


# ---------------------------------------------------------------- tokens
def issue_refresh_token(db: Session, user: User) -> str:
    raw = new_opaque_token()
    db.add(
        RefreshToken(
            user_id=user.id,
            token_hash=hash_token(raw),
            expires_at=datetime.now(UTC) + timedelta(days=get_settings().refresh_token_days),
        )
    )
    db.flush()
    return raw


def rotate_refresh_token(db: Session, raw: str) -> tuple[User, str]:
    record = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == hash_token(raw)))
    if not record:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid refresh token")
    now = datetime.now(UTC)
    if record.revoked_at is not None:
        # Reuse of a rotated/revoked token: treat as compromise, kill the family.
        for token in db.scalars(
            select(RefreshToken).where(
                RefreshToken.user_id == record.user_id, RefreshToken.revoked_at.is_(None)
            )
        ):
            token.revoked_at = now
        db.commit()
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Refresh token reuse detected; please log in again")
    if _aware(record.expires_at) < now:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Refresh token expired")
    user = db.get(User, record.user_id)
    if not user or not user.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Account is inactive")
    new_raw = issue_refresh_token(db, user)
    new_record = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == hash_token(new_raw)))
    record.revoked_at = now
    record.replaced_by_id = new_record.id
    return user, new_raw


def revoke_refresh_token(db: Session, raw: str | None) -> None:
    if not raw:
        return
    record = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == hash_token(raw)))
    if record and record.revoked_at is None:
        record.revoked_at = datetime.now(UTC)


def revoke_all_refresh_tokens(db: Session, user_id: uuid.UUID) -> None:
    now = datetime.now(UTC)
    for token in db.scalars(
        select(RefreshToken).where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
    ):
        token.revoked_at = now


def issue_auth_token(db: Session, user: User, purpose: str, hours: int) -> str:
    for prior in db.scalars(
        select(AuthToken).where(
            AuthToken.user_id == user.id,
            AuthToken.purpose == purpose,
            AuthToken.used_at.is_(None),
        )
    ):
        prior.used_at = datetime.now(UTC)
    raw = new_opaque_token()
    db.add(
        AuthToken(
            user_id=user.id,
            purpose=purpose,
            token_hash=hash_token(raw),
            expires_at=datetime.now(UTC) + timedelta(hours=hours),
        )
    )
    db.flush()
    return raw


def consume_auth_token(db: Session, raw: str, purpose: str) -> User:
    record = db.scalar(
        select(AuthToken).where(AuthToken.token_hash == hash_token(raw), AuthToken.purpose == purpose)
    )
    now = datetime.now(UTC)
    if not record or record.used_at is not None or _aware(record.expires_at) < now:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "This link is invalid or has expired")
    record.used_at = now
    user = db.get(User, record.user_id)
    if not user:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "This link is invalid or has expired")
    return user


def authenticate(db: Session, email: str, password: str) -> User:
    user = get_user_by_email(db, email)
    if not user:
        verify_dummy_password(password)  # equalise timing; do not reveal existence
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Incorrect email or password")
    # Same error either way: do not reveal whether the email exists.
    if not verify_password(password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Incorrect email or password")
    if password_needs_rehash(user.password_hash):
        user.password_hash = hash_password(password)
    if not user.is_active:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "This account has been deactivated")
    return user


# ---------------------------------------------------------------- profile
# Completeness is the share of meaningful profile fields the student has
# actually completed. Self-reported values never count as verified skill.
PROFILE_FIELDS = [
    "phone",
    "degree",
    "specialisation",
    "graduation_year",
    "current_academic_year",
    "bio",
    "weekly_study_hours",
    "preferred_learning_format",
    "preparation_goals",
    "target_preparation_months",
    "github_url",
    "linkedin_url",
    "portfolio_url",
]


def profile_completeness(profile: StudentProfile, has_institution: bool) -> int:
    filled = sum(1 for f in PROFILE_FIELDS if getattr(profile, f))
    filled += 1 if (profile.primary_target_role or profile.target_roles) else 0
    filled += 1 if profile.preferred_domains else 0
    filled += 1 if has_institution else 0
    return round(100 * filled / (len(PROFILE_FIELDS) + 3))


def sync_target_roles(profile: StudentProfile) -> None:
    roles: list[str] = []
    if profile.primary_target_role:
        roles.append(profile.primary_target_role)
    for role in profile.secondary_target_roles or []:
        if role not in roles:
            roles.append(role)
    if not roles and profile.target_roles:
        roles = list(profile.target_roles)
        profile.primary_target_role = roles[0]
        profile.secondary_target_roles = roles[1:]
    profile.target_roles = roles[:5]


def profile_payload(db: Session, user: User) -> dict:
    profile = db.scalar(select(StudentProfile).where(StudentProfile.user_id == user.id))
    if not profile:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Student profile not found")
    membership = memberships_of(db, user.id)
    first = membership[0] if membership else None
    institution = db.get(Institution, first.institution_id) if first else None
    department = db.get(Department, first.department_id) if first and first.department_id else None
    return {
        "id": profile.id,
        "user_id": user.id,
        "full_name": user.full_name,
        "email": user.email,
        "phone": profile.phone,
        "degree": profile.degree,
        "specialisation": profile.specialisation,
        "graduation_year": profile.graduation_year,
        "current_academic_year": profile.current_academic_year,
        "current_semester": profile.current_semester,
        "bio": profile.bio,
        "target_roles": profile.target_roles or [],
        "primary_target_role": profile.primary_target_role,
        "secondary_target_roles": profile.secondary_target_roles or [],
        "preferred_domains": profile.preferred_domains or [],
        "career_interests": profile.career_interests,
        "preferred_learning_format": profile.preferred_learning_format,
        "preparation_goals": profile.preparation_goals,
        "target_preparation_months": profile.target_preparation_months,
        "weekly_study_hours": profile.weekly_study_hours,
        "github_url": safe_http_url(profile.github_url),
        "linkedin_url": safe_http_url(profile.linkedin_url),
        "portfolio_url": safe_http_url(profile.portfolio_url),
        "profile_photo_url": safe_http_url(profile.profile_photo_url),
        "institution_id": institution.id if institution else None,
        "institution_name": institution.name if institution else None,
        "affiliation_status": first.affiliation_status if first else None,
        "department_id": department.id if department else None,
        "department_name": department.name if department else None,
        "display_name": profile.display_name,
        "headline": profile.headline,
        "achievements": profile.achievements or [],
        "certifications": profile.certifications or [],
        "learning_interests": profile.learning_interests or [],
        "availability": profile.availability,
        "is_public": profile.is_public,
        "visibility": profile.visibility or {},
        "profile_completeness": profile_completeness(profile, bool(first)),
        "updated_at": profile.updated_at,
    }
