import uuid
from enum import Enum
from typing import Optional, List, Dict, Any
from sqlalchemy import String, Boolean, ForeignKey, JSON
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import Base, TimestampMixin


class UserRole(str, Enum):
    PLATFORM_OWNER = "platform_owner"
    ORG_ADMIN = "org_admin"
    SUPERVISOR = "supervisor"
    AGENT = "agent"


class AgentPresenceStatus(str, Enum):
    AVAILABLE = "available"
    BUSY = "busy"
    ON_CALL = "on_call"
    WRAP_UP = "wrap_up"
    OFFLINE = "offline"


class User(Base, TimestampMixin):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4())
    )
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    full_name: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(50), default=UserRole.AGENT.value, nullable=False, index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    must_change_password: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    presence_status: Mapped[str] = mapped_column(String(50), default=AgentPresenceStatus.AVAILABLE.value, nullable=False)

    # Work channels assigned within company services: ["voice", "chat", "whatsapp"]
    work_channels: Mapped[Optional[List[str]]] = mapped_column(JSON, default=list, nullable=True)

    # Optional extra permissions: e.g. {"calls.recordings": true, "customers.export": true, "reports.export": true}
    permissions: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON, default=dict, nullable=True)

    # Tenant linkage: Nullable only for platform_owner
    organisation_id: Mapped[Optional[str]] = mapped_column(
        String(36),
        ForeignKey("organisations.id", ondelete="CASCADE"),
        index=True,
        nullable=True
    )

    # Department linkage within the organisation
    department_id: Mapped[Optional[str]] = mapped_column(
        String(36),
        ForeignKey("departments.id", ondelete="SET NULL"),
        nullable=True,
        index=True
    )

    organisation = relationship("Organisation", back_populates="users")
    department = relationship("Department", back_populates="users")

    @property
    def organisation_name(self) -> Optional[str]:
        if self.organisation:
            return self.organisation.name
        if self.role == UserRole.PLATFORM_OWNER.value:
            return "Global Platform"
        return None

    @property
    def created_by(self) -> str:
        if self.role == UserRole.PLATFORM_OWNER.value:
            return "System"
        return "Platform Owner"
