from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.permissions import get_current_user
from app.core.security import verify_password
from app.db.session import get_db
from app.models.entities import Institution, StudentProfile, User
from app.schemas.common import DeleteAccountIn
from app.services import core as svc

router = APIRouter(prefix="/users", tags=["users"])


@router.get("/me/export")
def export_my_data(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    profile = db.scalar(select(StudentProfile).where(StudentProfile.user_id == user.id))
    memberships = []
    for m in svc.memberships_of(db, user.id):
        institution = db.get(Institution, m.institution_id)
        memberships.append(
            {
                "institution": institution.name if institution else None,
                "institution_code": institution.code if institution else None,
                "role_in_institution": m.role_in_institution.value,
            }
        )
    from app.models.platform import (
        AssessmentAttempt,
        Conversation,
        Interview,
        Resume,
        Roadmap,
        StudentProject,
        StudentSkill,
    )

    def _count(model):
        return db.scalar(select(func.count()).select_from(model).where(model.user_id == user.id)) or 0

    return {
        "platform_data_counts": {
            "resumes": _count(Resume),
            "skill_evidence_records": _count(StudentSkill),
            "assessment_attempts": _count(AssessmentAttempt),
            "roadmaps": _count(Roadmap),
            "interviews": _count(Interview),
            "projects": _count(StudentProject),
            "assistant_conversations": _count(Conversation),
        },
        "account": {
            "id": str(user.id),
            "email": user.email,
            "full_name": user.full_name,
            "role": user.role.value,
            "is_email_verified": user.is_email_verified,
            "created_at": user.created_at.isoformat(),
        },
        "memberships": memberships,
        "student_profile": None
        if not profile
        else {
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
            "github_url": profile.github_url,
            "linkedin_url": profile.linkedin_url,
            "portfolio_url": profile.portfolio_url,
            "profile_photo_url": profile.profile_photo_url,
        },
    }


@router.delete("/me", status_code=status.HTTP_204_NO_CONTENT)
def delete_my_account(
    payload: DeleteAccountIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    if not verify_password(payload.password, user.password_hash):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Password is incorrect")
    svc.audit(db, None, "account.delete", str(user.id), role=user.role.value)
    db.flush()
    # Explicit dependency closure: DB cascades alone 409'd on the
    # refresh-token rotation self-FK and vary by deployed schema.
    from app.services.account_deletion import delete_account

    delete_account(db, user)
    return None
