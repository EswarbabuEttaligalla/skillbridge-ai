from fastapi import APIRouter

from app.api.v1 import (
    analytics,
    assistant,
    auth,
    ecosystem,
    institutions,
    learning,
    resumes,
    skills,
    students,
    users,
)

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(auth.router)
api_router.include_router(students.router)
api_router.include_router(institutions.router)
api_router.include_router(users.router)
api_router.include_router(resumes.router)
api_router.include_router(skills.router)
api_router.include_router(learning.router)
api_router.include_router(assistant.router)
api_router.include_router(analytics.router)
api_router.include_router(ecosystem.router)
