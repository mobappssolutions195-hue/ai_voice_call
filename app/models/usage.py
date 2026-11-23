import uuid
from typing import Optional
from sqlalchemy import String, Float, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import Base, TimestampMixin, TenantMixin


class UsageEvent(Base, TimestampMixin, TenantMixin):
    __tablename__ = "usage_events"

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4())
    )
    # organisation_id provided by TenantMixin
    channel: Mapped[str] = mapped_column(String(50), nullable=False, index=True)  # voice, chat, whatsapp, campaigns
    quantity: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)
    unit: Mapped[str] = mapped_column(String(20), default="messages", nullable=False)  # minutes, messages
    reference_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True, index=True)

    organisation = relationship("Organisation")

