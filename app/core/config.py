import os
from typing import List, Optional
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    ENVIRONMENT: str = "development"
    DEBUG: bool = True
    PROJECT_NAME: str = "Multi-Tenant AI Voice Call Centre Platform"
    API_V1_STR: str = "/api/v1"

    # Security
    SECRET_KEY: str = "demo_super_secret_jwt_key_change_in_production_2026_xyz"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24  # 24 hours

    # Database
    DATABASE_URL: str = "postgresql://postgres:postgres@localhost:5432/callcentre_db"

    # Adapters (mock, openai, twilio, meta)
    LLM_ADAPTER: str = "mock"
    TELEPHONY_ADAPTER: str = "mock"
    WHATSAPP_ADAPTER: str = "mock"

    # AI Guardrail Thresholds
    AI_CONFIDENCE_THRESHOLD: float = 0.75
    MAX_CONCURRENT_CALLS_DEFAULT: int = 10
    AI_AUDIO_LATENCY_TARGET_MS: int = 1800

    # Regional & Timezone Configuration
    DEFAULT_TIMEZONE: str = "Asia/Kolkata"

    # Demo Mode
    DEMO_MODE: bool = False

    # Public Directory
    PUBLIC_COMPANY_DIRECTORY: bool = True

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )


settings = Settings()

