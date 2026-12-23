import uuid

from pydantic import BaseModel, Field, field_validator

from app.core.urls import validate_http_url


class JobDescriptionIn(BaseModel):
    title: str = Field(min_length=2, max_length=240)
    company: str | None = Field(default=None, max_length=240)
    raw_text: str = Field(min_length=50, max_length=30000)


class CompareIn(BaseModel):
    resume_id: uuid.UUID
    job_description_id: uuid.UUID


class SelfReportedSkillIn(BaseModel):
    skill: str = Field(min_length=1, max_length=120)
    proficiency: float = Field(ge=0, le=10)


class RoleRequirementIn(BaseModel):
    skill: str = Field(min_length=1, max_length=120)
    required_proficiency: float = Field(ge=1, le=10)
    is_preferred: bool = False
    weight: float = Field(default=1.0, gt=0, le=3)


class StartAssessmentIn(BaseModel):
    category: str = Field(min_length=2, max_length=80)
    total_questions: int = Field(default=10, ge=5, le=20)


class AnswerIn(BaseModel):
    question_id: uuid.UUID
    answer: str = Field(default="", max_length=20000)


class RoadmapIn(BaseModel):
    career_role: str | None = Field(default=None, max_length=120)
    weekly_hours: int | None = Field(default=None, ge=1, le=40)


class TaskStatusIn(BaseModel):
    status: str = Field(pattern="^(pending|in_progress|completed|skipped)$")


class StartInterviewIn(BaseModel):
    category: str = Field(min_length=2, max_length=80)
    career_role: str | None = Field(default=None, max_length=120)
    difficulty: str = Field(default="medium", pattern="^(easy|medium|hard)$")


class InterviewAnswerIn(BaseModel):
    question_id: uuid.UUID
    answer: str = Field(min_length=1, max_length=20000)


class StudentProjectIn(BaseModel):
    status: str | None = Field(default=None, pattern="^(saved|in_progress|completed)$")
    progress_percent: int | None = Field(default=None, ge=0, le=100)
    github_url: str | None = Field(default=None, max_length=500)
    description: str | None = Field(default=None, max_length=5000)

    @field_validator("github_url")
    @classmethod
    def check_github_url(cls, value):
        return validate_http_url(value)


class ConversationIn(BaseModel):
    title: str | None = Field(default=None, max_length=240)


class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
