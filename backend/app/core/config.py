"""
Application configuration loaded from environment variables.
"""

from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    """Central configuration — reads from .env file or environment."""

    # ── App ──
    APP_ENV: str = "development"
    FRONTEND_URL: str = "http://localhost:3000"

    # ── Database ──
    DATABASE_URL: str = "sqlite+aiosqlite:///./zoom_intelligence.db"

    # ── Redis / Celery ──
    REDIS_URL: str = "redis://localhost:6379/0"
    CELERY_BROKER_URL: str = "redis://localhost:6379/0"
    CELERY_RESULT_BACKEND: str = "redis://localhost:6379/1"

    # ── JWT Auth ──
    JWT_SECRET_KEY: str = "change-me-to-a-random-secret"
    JWT_ALGORITHM: str = "HS256"
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = 60

    # ── Zoom OAuth ──
    ZOOM_CLIENT_ID: str = ""
    ZOOM_CLIENT_SECRET: str = ""
    ZOOM_REDIRECT_URI: str = "http://localhost:8000/auth/zoom/callback"
    ZOOM_WEBHOOK_SECRET_TOKEN: str = ""

    # ── OpenAI ──
    OPENAI_API_KEY: str = ""

    # ── Storage ──
    STORAGE_DIR: str = "./storage"

    class Config:
        env_file = ("../.env", ".env")
        env_file_encoding = "utf-8"
        case_sensitive = True


@lru_cache()
def get_settings() -> Settings:
    """Cached singleton for settings."""
    return Settings()
