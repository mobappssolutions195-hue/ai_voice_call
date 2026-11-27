import uuid
from typing import Optional
from sqlalchemy import String, Integer, Boolean, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import Base, TimestampMixin, TenantMixin


class RoutingQueue(Base, TimestampMixin, TenantMixin):
    """Tenant-scoped call routing queue with department & SLA target."""
    __tablename__ = "routing_queues"

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4())
    )
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    department_id: Mapped[Optional[str]] = mapped_column(
        String(36),
        ForeignKey("departments.id", ondelete="SET NULL"),
        nullable=True,
        index=True
    )
    sla_minutes: Mapped[int] = mapped_column(Integer, default=15, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    department = relationship("Department", foreign_keys=[department_id])


class IVROption(Base, TimestampMixin, TenantMixin):
    """Tenant-scoped IVR DTMF menu option."""
    __tablename__ = "ivr_options"

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4())
    )
    digit: Mapped[str] = mapped_column(String(4), nullable=False)
    label: Mapped[str] = mapped_column(String(255), nullable=False)
    target_type: Mapped[str] = mapped_column(String(30), default="queue", nullable=False)
    target_queue_id: Mapped[Optional[str]] = mapped_column(
        String(36),
        ForeignKey("routing_queues.id", ondelete="SET NULL"),
        nullable=True
    )

    target_queue = relationship("RoutingQueue", foreign_keys=[target_queue_id])

