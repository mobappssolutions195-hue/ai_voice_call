import uuid
from enum import Enum
from datetime import datetime, timezone
from typing import Optional
from sqlalchemy import String, Text, Boolean, Integer, Float, ForeignKey, DateTime
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import Base, TimestampMixin, TenantMixin


class CallDirection(str, Enum):
    INBOUND = "inbound"
    OUTBOUND = "outbound"


class CallStatus(str, Enum):
    RINGING = "ringing"
    IN_PROGRESS = "in_progress"
    QUEUED = "queued"
    TRANSFERRED = "transferred"
    COMPLETED = "completed"
    FAILED = "failed"
    BUSY = "busy"


class CallOutcome(str, Enum):
    AI_RESOLVED = "ai_resolved"
    TRANSFERRED = "transferred"
    ABANDONED = "abandoned"
    VOICEMAIL = "voicemail"


class CallSession(Base, TimestampMixin, TenantMixin):
    __tablename__ = "call_sessions"

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4())
    )
    call_sid: Mapped[str] = mapped_column(String(100), unique=True, index=True, nullable=False)
    direction: Mapped[str] = mapped_column(String(20), default=CallDirection.INBOUND.value)
    caller_number: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    customer_name: Mapped[str] = mapped_column(String(255), default="Caller", nullable=False)
    customer_id: Mapped[Optional[str]] = mapped_column(
        String(36),
        ForeignKey("customers.id", ondelete="SET NULL"),
        nullable=True,
        index=True
    )
    callee_number: Mapped[str] = mapped_column(String(50), nullable=False)
    status: Mapped[str] = mapped_column(String(50), default=CallStatus.IN_PROGRESS.value, index=True)
    outcome: Mapped[Optional[str]] = mapped_column(String(50), nullable=True, index=True)  # ai_resolved, transferred, abandoned, voicemail

    # Routing, Queues & Assignment
    ai_handled: Mapped[bool] = mapped_column(Boolean, default=True)
    department_id: Mapped[Optional[str]] = mapped_column(
        String(36),
        ForeignKey("departments.id", ondelete="SET NULL"),
        nullable=True,
        index=True
    )
    department_queue_name: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    transferred_to_agent_id: Mapped[Optional[str]] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True
    )
    is_queued: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    queue_entered_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    # Associated Ticket & Follow-up
    ticket_id: Mapped[Optional[str]] = mapped_column(
        String(36),
        ForeignKey("tickets.id", ondelete="SET NULL"),
        nullable=True,
        index=True
    )
    ticket_number: Mapped[Optional[str]] = mapped_column(String(50), nullable=True, index=True)
    follow_up_ticket_created: Mapped[bool] = mapped_column(Boolean, default=False)

    # Metrics
    duration_seconds: Mapped[int] = mapped_column(Integer, default=0)
    ai_latency_ms: Mapped[float] = mapped_column(Float, default=1250.0)
    silence_count: Mapped[int] = mapped_column(Integer, default=0)

    # Transcripts & Recordings
    transcript_summary: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    full_transcript: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    recording_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    escalation_reason: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    # Relationships
    department = relationship("Department", foreign_keys=[department_id])
    ticket = relationship("Ticket", foreign_keys=[ticket_id])
    transferred_to_agent = relationship("User", foreign_keys=[transferred_to_agent_id])
