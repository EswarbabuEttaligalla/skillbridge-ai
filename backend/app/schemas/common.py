import re
import uuid
from datetime import datetime
from urllib.parse import urlparse

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.core.catalogue import CAREER_ROLES, LEARNING_FORMATS
from app.models.entities import Role


def _validate_http_url(value: str | None) -> str | None:
    if value is None or value == "":
        return None
    parsed = urlparse(value.strip())
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError("Enter a valid http(s) URL")
    return value.strip()


def _validate_role(value: str | None) -> str | None:
    if value is None or value == "":
        return None
    if value not in CAREER_ROLES:
        raise ValueError(f"Target role must be one of: {', '.join(CAREER_ROLES)}")
    return value


def _validate_roles(value: list[str] | None) -> list[str] | None:
    if value is None:
        return value
    cleaned = list(dict.fromkeys(v.strip() for v in value if v and v.strip()))
    invalid = [v for v in cleaned if v not in CAREER_ROLES]
    if invalid:
        raise ValueError(f"Unknown target role(s): {', '.join(invalid)}")
    return cleaned


def _clean_str_list(value: list[str] | None) -> list[str] | None:
    if value is None:
        return value
    return list(dict.fromkeys(v.strip()[:80] for v in value if v and v.strip()))[:10]


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    email: EmailStr
    full_name: str
    role: Role
    is_active: bool
    is_email_verified: bool
    created_at: datetime


class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=10, max_length=128)
    full_name: str = Field(min_length=2, max_length=160)
    # Institution join code (legacy field name kept for compatibility).
    institution_code: str | None = Field(default=None, max_length=40)
    # Directory-selected college: creates a *selected* (unverified)
    # affiliation. Ignored when a valid join code is supplied.
    institution_id: uuid.UUID | None = None


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut
    # Only populated in development when EXPOSE_DEV_TOKENS=true.
    dev_verification_token: str | None = None


class RefreshIn(BaseModel):
    refresh_token: str | None = None


class TokenActionIn(BaseModel):
    token: str = Field(min_length=10)


class ForgotPasswordIn(BaseModel):
    email: EmailStr


class ResetPasswordIn(BaseModel):
    token: str = Field(min_length=10)
    new_password: str = Field(min_length=10, max_length=128)


class ChangePasswordIn(BaseModel):
    current_password: str
    new_password: str = Field(min_length=10, max_length=128)


class DeleteAccountIn(BaseModel):
    password: str


class SessionOut(BaseModel):
    id: uuid.UUID
    created_at: datetime
    expires_at: datetime
    is_current: bool


class ProfileOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    user_id: uuid.UUID
    full_name: str
    email: EmailStr
    phone: str | None
    degree: str | None
    specialisation: str | None
    graduation_year: int | None
    current_academic_year: int | None
    current_semester: int | None
    bio: str | None
    target_roles: list[str]
    primary_target_role: str | None
    secondary_target_roles: list[str]
    preferred_domains: list[str]
    career_interests: str | None
    preferred_learning_format: str | None
    preparation_goals: str | None
    target_preparation_months: int | None
    weekly_study_hours: int | None
    github_url: str | None
    linkedin_url: str | None
    portfolio_url: str | None
    profile_photo_url: str | None
    institution_id: uuid.UUID | None = None
    institution_name: str | None = None
    affiliation_status: str | None = None
    department_id: uuid.UUID | None = None
    department_name: str | None = None
    display_name: str | None = None
    headline: str | None = None
    achievements: list[str] = []
    certifications: list[str] = []
    learning_interests: list[str] = []
    availability: str | None = None
    is_public: bool = True
    visibility: dict = {}
    profile_completeness: int  # 0-100, computed from real filled fields
    updated_at: datetime


class ProfileUpdateIn(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=160)
    phone: str | None = Field(default=None, max_length=32)
    degree: str | None = Field(default=None, max_length=120)
    specialisation: str | None = Field(default=None, max_length=160)
    graduation_year: int | None = Field(default=None, ge=2000, le=2100)
    current_academic_year: int | None = Field(default=None, ge=1, le=6)
    current_semester: int | None = Field(default=None, ge=1, le=12)
    bio: str | None = Field(default=None, max_length=2000)
    target_roles: list[str] | None = Field(default=None, max_length=5)
    primary_target_role: str | None = Field(default=None, max_length=80)
    secondary_target_roles: list[str] | None = Field(default=None, max_length=4)
    preferred_domains: list[str] | None = Field(default=None, max_length=10)
    career_interests: str | None = Field(default=None, max_length=2000)
    preferred_learning_format: str | None = Field(default=None, max_length=40)
    preparation_goals: str | None = Field(default=None, max_length=2000)
    target_preparation_months: int | None = Field(default=None, ge=1, le=36)
    weekly_study_hours: int | None = Field(default=None, ge=1, le=80)
    github_url: str | None = Field(default=None, max_length=500)
    linkedin_url: str | None = Field(default=None, max_length=500)
    portfolio_url: str | None = Field(default=None, max_length=500)
    profile_photo_url: str | None = Field(default=None, max_length=500)
    department_id: uuid.UUID | None = None
    display_name: str | None = Field(default=None, max_length=160)
    headline: str | None = Field(default=None, max_length=200)
    achievements: list[str] | None = Field(default=None, max_length=20)
    certifications: list[str] | None = Field(default=None, max_length=20)
    learning_interests: list[str] | None = Field(default=None, max_length=20)
    availability: str | None = Field(default=None, max_length=60)
    is_public: bool | None = None
    visibility: dict | None = None

    @field_validator("target_roles", "secondary_target_roles")
    @classmethod
    def check_roles(cls, value):
        return _validate_roles(value)

    @field_validator("primary_target_role")
    @classmethod
    def check_primary_role(cls, value):
        return _validate_role(value)

    @field_validator("preferred_domains")
    @classmethod
    def check_domains(cls, value):
        return _clean_str_list(value)

    @field_validator("preferred_learning_format")
    @classmethod
    def check_format(cls, value):
        if value in (None, ""):
            return None
        if value not in LEARNING_FORMATS:
            raise ValueError(f"Learning format must be one of: {', '.join(LEARNING_FORMATS)}")
        return value

    @field_validator("github_url", "linkedin_url", "portfolio_url", "profile_photo_url")
    @classmethod
    def check_urls(cls, value):
        return _validate_http_url(value)

    @field_validator("phone")
    @classmethod
    def check_phone(cls, value):
        if value in (None, ""):
            return None
        cleaned = value.strip()
        if not re.fullmatch(r"\+?[0-9\s\-()]{7,20}", cleaned):
            raise ValueError("Enter a valid phone number")
        return cleaned


class StudentListItem(BaseModel):
    user_id: uuid.UUID
    full_name: str
    email: EmailStr
    institution_id: uuid.UUID | None
    institution_name: str | None
    department_id: uuid.UUID | None = None
    department_name: str | None
    graduation_year: int | None
    target_roles: list[str]
    primary_target_role: str | None = None
    profile_completeness: int


class StudentPage(BaseModel):
    items: list[StudentListItem]
    total: int
    limit: int
    offset: int


class InstitutionIn(BaseModel):
    name: str = Field(min_length=2, max_length=240)
    code: str = Field(min_length=2, max_length=40, pattern=r"^[A-Za-z0-9_-]+$")
    city: str | None = Field(default=None, max_length=120)
    state: str | None = Field(default=None, max_length=120)


class InstitutionUpdateIn(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=240)
    city: str | None = Field(default=None, max_length=120)
    state: str | None = Field(default=None, max_length=120)
    is_active: bool | None = None


class InstitutionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    name: str
    code: str
    # Only returned to users authorised to manage the institution; else None.
    join_code: str | None = None
    city: str | None
    state: str | None
    is_active: bool


class JoinInstitutionIn(BaseModel):
    join_code: str = Field(min_length=2, max_length=40)


class DepartmentIn(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    code: str = Field(min_length=1, max_length=40, pattern=r"^[A-Za-z0-9_-]+$")


class DepartmentUpdateIn(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    code: str | None = Field(default=None, min_length=1, max_length=40, pattern=r"^[A-Za-z0-9_-]+$")


class DepartmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    institution_id: uuid.UUID
    name: str
    code: str


class StaffCreateIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=10, max_length=128)
    full_name: str = Field(min_length=2, max_length=160)
    role: Role
    department_id: uuid.UUID | None = None


class StaffOut(BaseModel):
    user_id: uuid.UUID
    full_name: str
    email: EmailStr
    role: Role
    department_id: uuid.UUID | None
    department_name: str | None
    is_active: bool


class AdminUserCreateIn(StaffCreateIn):
    institution_id: uuid.UUID | None = None
