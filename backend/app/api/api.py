from fastapi import APIRouter

from app.api.endpoints import (
    auth,
    dashboard,
    doctor,
    feedback,
    gamification,
    landing,
    medical_reports,
    onboarding,
    progress,
)

api_router = APIRouter()
api_router.include_router(auth.router, prefix="/auth", tags=["auth"])
api_router.include_router(landing.router, prefix="/landing", tags=["landing"])
api_router.include_router(onboarding.router, prefix="/onboarding", tags=["onboarding"])
api_router.include_router(medical_reports.router, prefix="/reports", tags=["medical_reports"])
api_router.include_router(dashboard.router, prefix="/dashboard", tags=["dashboard"])
api_router.include_router(gamification.router, prefix="/gamification", tags=["gamification"])
api_router.include_router(progress.router, prefix="/progress", tags=["progress"])
api_router.include_router(feedback.router, prefix="/feedback", tags=["feedback"])
api_router.include_router(doctor.router, prefix="/doctor", tags=["doctor"])
