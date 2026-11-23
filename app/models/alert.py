import uuid
from typing import Optional
from sqlalchemy import String, Integer, Float, Boolean, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import Base, TimestampMixin, TenantMixin


class OrganisationAlert(Base, TimestampMixin, TenantMixin):
    __tablename__ = "organisation_alerts"

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4())
    )
    # organisation_id provided by TenantMixin
    channel: Mapped[str] = mapped_column(String(50), nullable=False, index=True)  # voice, chat, whatsapp, campaigns
    threshold_percent: Mapped[int] = mapped_column(Integer, nullable=False)  # 80, 100
    current_usage: Mapped[float] = mapped_column(Float, nullable=False)
    limit_value: Mapped[float] = mapped_column(Float, nullable=False)
    message: Mapped[str] = mapped_column(String(255), nullable=False)
    is_dismissed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    organisation = relationship("Organisation")

