import uuid
from enum import Enum
from typing import Optional, Dict, Any, List
from sqlalchemy import String, Boolean, Integer, JSON, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import Base, TimestampMixin


class OrganisationStatus(str, Enum):
    ACTIVE = "active"
    SUSPENDED = "suspended"


class Organisation(Base, TimestampMixin):
    __tablename__ = "organisations"

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4())
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    slug: Mapped[str] = mapped_column(String(100), nullable=False, unique=True, index=True)
    status: Mapped[str] = mapped_column(String(20), default=OrganisationStatus.ACTIVE.value, nullable=False, index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    
    # Configuration & Branding
    timezone: Mapped[str] = mapped_column(String(50), default="Asia/Kolkata", nullable=False)
    branding: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)
    business_hours: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)
    phone_numbers: Mapped[List[str]] = mapped_column(JSON, default=list)
    languages: Mapped[List[str]] = mapped_column(JSON, default=lambda: ["en"])
    ai_voice_id: Mapped[str] = mapped_column(String(100), default="aura-asteria-en")
    
    # Quotas & Limits
    limits: Mapped[Dict[str, Any]] = mapped_column(JSON, default=lambda: {
        "max_concurrent_calls": 10,
        "ai_minutes_quota": 5000
    })
    max_concurrent_calls: Mapped[int] = mapped_column(Integer, default=10, nullable=False)
    ai_minutes_quota: Mapped[int] = mapped_column(Integer, default=5000, nullable=False)
    ai_minutes_used: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    # Multi-Tenant Service Access & Channel Limits
    enabled_channels: Mapped[List[str]] = mapped_column(
        JSON, default=lambda: ["voice", "chat", "whatsapp", "campaigns"]
    )
    monthly_chat_messages_limit: Mapped[int] = mapped_column(Integer, default=10000, nullable=False)
    monthly_whatsapp_limit: Mapped[int] = mapped_column(Integer, default=5000, nullable=False)
    monthly_campaign_messages_limit: Mapped[int] = mapped_column(Integer, default=5000, nullable=False)
    usage_overage_policy: Mapped[str] = mapped_column(String(20), default="block", nullable=False)  # "block" | "allow"

    # Per-Channel Usage Counters
    chat_messages_used: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    whatsapp_messages_used: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    campaign_messages_used: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    # Call Settings & Holidays
    call_settings: Mapped[Dict[str, Any]] = mapped_column(JSON, default=lambda: {
        "greeting_text": "Thank you for calling. How may I assist you today?",
        "recording_enabled": True,
        "transfer_number": "+18005550199",
        "max_call_duration_seconds": 900,
        "silence_timeout_seconds": 10,
        "language_default": "en"
    })
    holidays: Mapped[List[Dict[str, Any]]] = mapped_column(JSON, default=list)

    # Billing Status
    billing_status: Mapped[str] = mapped_column(String(50), default="good_standing", nullable=False, index=True)

    # Setup Checklist
    setup_checklist: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)

    # Demo Switcher, SLA Policy, AI Behaviour & Voicemail
    show_in_demo_switcher: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    sla_policy: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON, nullable=True, default=lambda: {
        "urgent": 30,
        "high": 120,
        "normal": 480,
        "low": 1440,
        "auto_escalate_breached": True
    })
    ai_behaviour: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON, nullable=True)
    voicemail_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Relationships
    departments = relationship("Department", back_populates="organisation", cascade="all, delete-orphan")
    users = relationship("User", back_populates="organisation", cascade="all, delete-orphan")
