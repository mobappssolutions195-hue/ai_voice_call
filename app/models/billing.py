import uuid
from enum import Enum
from datetime import datetime, timezone
from typing import Optional
from sqlalchemy import String, Integer, Float, DateTime, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import Base, TimestampMixin, TenantMixin


class BillingStatus(str, Enum):
    GOOD_STANDING = "good_standing"
    OVERDUE = "overdue"
    SUSPENDED_FOR_NONPAYMENT = "suspended_for_nonpayment"


class PaymentStatus(str, Enum):
    PAID = "good_standing"
    GOOD_STANDING = "good_standing"
    PENDING = "pending"
    OVERDUE = "overdue"
    SUSPENDED_FOR_NONPAYMENT = "suspended_for_nonpayment"


class BillingRecord(Base, TimestampMixin, TenantMixin):
    __tablename__ = "billing_records"

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4())
    )
    invoice_number: Mapped[str] = mapped_column(String(50), unique=True, index=True, nullable=False)
    billing_period: Mapped[str] = mapped_column(String(20), index=True, nullable=False)  # e.g. "2026-11"
    
    # Usage metrics captured
    ai_minutes_consumed: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    ai_minutes_quota: Mapped[int] = mapped_column(Integer, default=5000, nullable=False)
    calls_processed: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    tickets_logged: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    chat_sessions: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    # Financials
    base_fee: Mapped[float] = mapped_column(Float, default=299.0, nullable=False)
    overage_fee: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    total_amount: Mapped[float] = mapped_column(Float, default=299.0, nullable=False)
    currency: Mapped[str] = mapped_column(String(10), default="USD", nullable=False)

    payment_status: Mapped[str] = mapped_column(String(50), default=BillingStatus.GOOD_STANDING.value, index=True)
    due_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    paid_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    organisation = relationship("Organisation")
