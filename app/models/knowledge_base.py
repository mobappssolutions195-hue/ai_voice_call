import uuid
from enum import Enum
from datetime import datetime, timezone
from typing import Optional, Dict, Any, List
from sqlalchemy import String, Text, Boolean, Integer, Float, JSON, ForeignKey, DateTime
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import Base, TimestampMixin, TenantMixin, VectorType


class KBWorkflowStatus(str, Enum):
    DRAFT = "draft"
    REVIEWED = "reviewed"
    PUBLISHED = "published"
    ARCHIVED = "archived"


class KBCategory(Base, TimestampMixin, TenantMixin):
    __tablename__ = "kb_categories"

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4())
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    slug: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    documents = relationship("Document", back_populates="kb_category")
    faqs = relationship("FAQItem", back_populates="kb_category")


class Document(Base, TimestampMixin, TenantMixin):
    __tablename__ = "documents"

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4())
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    source_type: Mapped[str] = mapped_column(String(50), default="policy")  # policy, txt, pdf, procedure, manual
    category_id: Mapped[Optional[str]] = mapped_column(
        String(36),
        ForeignKey("kb_categories.id", ondelete="SET NULL"),
        nullable=True,
        index=True
    )
    category: Mapped[str] = mapped_column(String(100), default="General", index=True)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    file_path: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)

    status: Mapped[str] = mapped_column(String(20), default=KBWorkflowStatus.DRAFT.value, index=True)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    is_published: Mapped[bool] = mapped_column(Boolean, default=False, index=True)

    kb_category = relationship("KBCategory", back_populates="documents")
    chunks = relationship("DocumentChunk", back_populates="document", cascade="all, delete-orphan")
    versions = relationship("DocumentVersion", back_populates="document", cascade="all, delete-orphan")


class DocumentVersion(Base, TenantMixin):
    __tablename__ = "document_versions"

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4())
    )
    document_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("documents.id", ondelete="CASCADE"),
        index=True,
        nullable=False
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    changed_by_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)
    change_summary: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False
    )

    document = relationship("Document", back_populates="versions")


class FAQItem(Base, TimestampMixin, TenantMixin):
    __tablename__ = "faq_items"

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4())
    )
    question: Mapped[str] = mapped_column(String(500), nullable=False)
    answer: Mapped[str] = mapped_column(Text, nullable=False)
    category_id: Mapped[Optional[str]] = mapped_column(
        String(36),
        ForeignKey("kb_categories.id", ondelete="SET NULL"),
        nullable=True,
        index=True
    )
    category: Mapped[str] = mapped_column(String(100), default="FAQ", index=True)
    status: Mapped[str] = mapped_column(String(20), default=KBWorkflowStatus.DRAFT.value, index=True)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    is_published: Mapped[bool] = mapped_column(Boolean, default=False, index=True)

    kb_category = relationship("KBCategory", back_populates="faqs")
    chunks = relationship("DocumentChunk", back_populates="faq", cascade="all, delete-orphan")


class DocumentChunk(Base, TenantMixin):
    __tablename__ = "document_chunks"

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4())
    )
    document_id: Mapped[Optional[str]] = mapped_column(
        String(36),
        ForeignKey("documents.id", ondelete="CASCADE"),
        index=True,
        nullable=True
    )
    faq_id: Mapped[Optional[str]] = mapped_column(
        String(36),
        ForeignKey("faq_items.id", ondelete="CASCADE"),
        index=True,
        nullable=True
    )
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    embedding = mapped_column(VectorType(dim=1536), nullable=True)
    metadata_json: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)

    document = relationship("Document", back_populates="chunks")
    faq = relationship("FAQItem", back_populates="chunks")


class UnansweredQuestion(Base, TimestampMixin, TenantMixin):
    __tablename__ = "unanswered_questions"

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4())
    )
    question: Mapped[str] = mapped_column(Text, nullable=False)
    channel: Mapped[str] = mapped_column(String(50), default="voice")  # voice, chat, whatsapp, web
    caller_identifier: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    confidence_score: Mapped[float] = mapped_column(Float, default=0.0)
    detected_category: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    status: Mapped[str] = mapped_column(String(30), default="unresolved", index=True)  # unresolved, review_pending, added_to_kb
    resolution_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
