import uuid
from datetime import datetime, timezone
from typing import Optional, List
import json
from sqlalchemy import Column, String, DateTime, ForeignKey, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.types import TypeDecorator, UserDefinedType


class Base(DeclarativeBase):
    pass


class VectorType(TypeDecorator):
    """
    Dual-mode Vector Type:
    - On PostgreSQL: Emits native 'vector(dim)' for pgvector with cosine distance support.
    - On SQLite / other: Emits Text / JSON for cross-platform local tests.
    """
    impl = Text
    cache_ok = True

    def __init__(self, dim: int = 1536, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.dim = dim

    def load_dialect_impl(self, dialect):
        if dialect.name == "postgresql":
            class PGVector(UserDefinedType):
                def __init__(self, dimension):
                    self.dimension = dimension
                def get_col_spec(self, **kw):
                    return f"vector({self.dimension})"
            return dialect.type_descriptor(PGVector(self.dim))
        return dialect.type_descriptor(Text())

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        if isinstance(value, (list, tuple)):
            if dialect.name == "postgresql":
                return "[" + ",".join(str(float(x)) for x in value) + "]"
            return json.dumps([float(x) for x in value])
        return value

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        if isinstance(value, str):
            clean = value.strip("[]() ")
            if not clean:
                return []
            return [float(x.strip()) for x in clean.split(",") if x.strip()]
        return list(value)


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False
    )


class TenantMixin:
    """
    Tenant Isolation Mixin:
    Every entity table (except Organisation itself) enforces organisation_id.
    """
    organisation_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("organisations.id", ondelete="CASCADE"),
        index=True,
        nullable=False
    )

