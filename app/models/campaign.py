import uuid
from enum import Enum
from datetime import datetime
from typing import Optional, List, Dict, Any
from sqlalchemy import String, Text, Integer, Boolean, DateTime, ForeignKey, JSON, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import Base, TimestampMixin, TenantMixin


class CampaignStatus(str, Enum):
    DRAFT = "draft"
    SCHEDULED = "scheduled"
    RUNNING = "running"
    COMPLETED = "completed"
    PAUSED = "paused"
    OUTSIDE_HOURS = "outside_hours"


class ChannelType(str, Enum):
    VOICE = "voice"
    WHATSAPP = "whatsapp"


class ContactStatus(str, Enum):
    PENDING = "pending"
    DIALED = "dialed"
    DELIVERED = "delivered"
    ANSWERED = "answered"
    RETRY_SCHEDULED = "retry_scheduled"
    SKIPPED_OPT_OUT = "skipped_opt_out"
    DAILY_LIMIT_REACHED = "daily_limit_reached"
    OPTED_OUT = "opted_out"
    FAILED = "failed"


class Campaign(Base, TimestampMixin, TenantMixin):
    __tablename__ = "campaigns"

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4())
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    channel: Mapped[str] = mapped_column(String(20), default=ChannelType.VOICE.value)
    status: Mapped[str] = mapped_column(String(30), default=CampaignStatus.DRAFT.value)
    script_template: Mapped[str] = mapped_column(Text, nullable=False)

    # WhatsApp Template metadata
    whatsapp_template_name: Mapped[Optional[str]] = mapped_column(String(100), default="appointment_reminder", nullable=True)
    template_id: Mapped[Optional[str]] = mapped_column(
        String(36),
        ForeignKey("whatsapp_templates.id", ondelete="SET NULL"),
        nullable=True,
        index=True
    )

    # Calling Hours & Timezone (TCPA / Compliance)
    calling_hours_start: Mapped[str] = mapped_column(String(10), default="09:00", nullable=False)
    calling_hours_end: Mapped[str] = mapped_column(String(10), default="18:00", nullable=False)
    timezone: Mapped[str] = mapped_column(String(50), default="UTC", nullable=False)

    # Retry Rules
    max_retries: Mapped[int] = mapped_column(Integer, default=3, nullable=False)
    retry_interval_minutes: Mapped[int] = mapped_column(Integer, default=60, nullable=False)

    # Daily Volume Limits
    daily_limit: Mapped[int] = mapped_column(Integer, default=100, nullable=False)
    dispatched_today: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    # Metrics
    total_contacts: Mapped[int] = mapped_column(Integer, default=0)
    completed_contacts: Mapped[int] = mapped_column(Integer, default=0)
    opted_out_contacts: Mapped[int] = mapped_column(Integer, default=0)

    contacts = relationship("CampaignContact", back_populates="campaign", cascade="all, delete-orphan")


class CampaignContact(Base, TimestampMixin, TenantMixin):
    __tablename__ = "campaign_contacts"

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4())
    )
    campaign_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("campaigns.id", ondelete="CASCADE"),
        index=True,
        nullable=False
    )
    phone_number: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    contact_name: Mapped[str] = mapped_column(String(255), nullable=False)
    email: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    # Consent & Opt-Out Flag (Compliance Guarantee)
    has_opted_out: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    consent_given: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    # Execution State
    status: Mapped[str] = mapped_column(String(30), default=ContactStatus.PENDING.value, index=True)
    retry_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    last_attempt_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    # Dispatch identifiers & notes
    call_sid: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    message_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    outcome_notes: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    template_parameters: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON, nullable=True)

    campaign = relationship("Campaign", back_populates="contacts")


class TenantOptOut(Base, TimestampMixin, TenantMixin):
    """
    Tenant-level Opt-Out & Per-Channel Consent Registry (single source of truth).
    """
    __tablename__ = "tenant_opt_outs"
    __table_args__ = (
        UniqueConstraint("organisation_id", "phone_number", "channel", name="uq_tenant_opt_outs_org_phone_channel"),
    )

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4())
    )
    phone_number: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    channel: Mapped[str] = mapped_column(String(20), default="all", nullable=False)
    opted_in: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    customer_id: Mapped[Optional[str]] = mapped_column(
        String(36),
        ForeignKey("customers.id", ondelete="SET NULL"),
        nullable=True,
        index=True
    )
    updated_by: Mapped[Optional[str]] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True
    )
    reason: Mapped[Optional[str]] = mapped_column(String(255), default="Customer requested opt-out (STOP/DNC)")
