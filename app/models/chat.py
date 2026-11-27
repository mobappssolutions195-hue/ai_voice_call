import uuid
from enum import Enum
from datetime import datetime
from typing import Optional, List
from sqlalchemy import String, Text, Float, Boolean, ForeignKey, DateTime
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import Base, TimestampMixin, TenantMixin


class ChatSessionStatus(str, Enum):
    ACTIVE = "active"
    QUEUED = "queued"
    ESCALATED = "escalated"
    CLOSED = "closed"


class MessageSender(str, Enum):
    CUSTOMER = "customer"
    AI = "ai"
    AGENT = "agent"


class ChatSession(Base, TimestampMixin, TenantMixin):
    __tablename__ = "chat_sessions"

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4())
    )
    session_token: Mapped[str] = mapped_column(String(100), unique=True, index=True, nullable=False)
    customer_name: Mapped[str] = mapped_column(String(255), default="Guest")
    customer_phone: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    customer_id: Mapped[Optional[str]] = mapped_column(
        String(36),
        ForeignKey("customers.id", ondelete="SET NULL"),
        nullable=True,
        index=True
    )
    channel: Mapped[str] = mapped_column(String(30), default="web")  # web, whatsapp
    status: Mapped[str] = mapped_column(String(30), default=ChatSessionStatus.ACTIVE.value)
    last_customer_message_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    # Queue, Routing & Assignment
    department_id: Mapped[Optional[str]] = mapped_column(
        String(36),
        ForeignKey("departments.id", ondelete="SET NULL"),
        nullable=True,
        index=True
    )
    assigned_agent_id: Mapped[Optional[str]] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True
    )
    is_queued: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    queue_entered_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    # Associated Ticket
    ticket_id: Mapped[Optional[str]] = mapped_column(
        String(36),
        ForeignKey("tickets.id", ondelete="SET NULL"),
        nullable=True,
        index=True
    )
    ticket_number: Mapped[Optional[str]] = mapped_column(String(50), nullable=True, index=True)

    messages = relationship("ChatMessage", back_populates="session", cascade="all, delete-orphan", order_by="ChatMessage.created_at.asc()")
    assigned_agent = relationship("User", foreign_keys=[assigned_agent_id])
    department = relationship("Department", foreign_keys=[department_id])
    ticket = relationship("Ticket", foreign_keys=[ticket_id])


class ChatMessage(Base, TimestampMixin, TenantMixin):
    __tablename__ = "chat_messages"

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4())
    )
    session_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("chat_sessions.id", ondelete="CASCADE"),
        index=True,
        nullable=False
    )
    sender: Mapped[str] = mapped_column(String(20), nullable=False)  # customer, ai, agent
    content: Mapped[str] = mapped_column(Text, nullable=False)
    confidence_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    session = relationship("ChatSession", back_populates="messages")
