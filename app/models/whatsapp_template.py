import uuid
from sqlalchemy import String, Text
from sqlalchemy.orm import Mapped, mapped_column
from app.models.base import Base, TimestampMixin, TenantMixin


class WhatsAppTemplate(Base, TimestampMixin, TenantMixin):
    """Tenant-scoped approved WhatsApp message template."""
    __tablename__ = "whatsapp_templates"

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4())
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    category: Mapped[str] = mapped_column(String(50), default="UTILITY", nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="APPROVED", nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    language: Mapped[str] = mapped_column(String(20), default="en", nullable=False)

