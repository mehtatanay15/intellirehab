import os
from pydantic import AnyHttpUrl
from pydantic_settings import BaseSettings
from typing import List, Union


class Settings(BaseSettings):
    PROJECT_NAME: str = "Smart Rehab"
    API_V1_STR: str = "/api/v1"
    BACKEND_CORS_ORIGINS: List[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173"
    ]
    MONGO_DETAILS: str = "mongodb://localhost:27017"
    GEMINI_API_KEY: str = ""
    SECRET_KEY: str = "change-me-in-production"
    FRONTEND_URL: str = ""

    class Config:
        case_sensitive = True
        env_file = ".env"


settings = Settings()

# Dynamically add the deployed frontend URL to CORS origins
if settings.FRONTEND_URL and settings.FRONTEND_URL not in settings.BACKEND_CORS_ORIGINS:
    settings.BACKEND_CORS_ORIGINS.append(settings.FRONTEND_URL)
