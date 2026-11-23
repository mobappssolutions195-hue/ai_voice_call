import contextvars
from typing import Optional, Type, TypeVar, Any
from sqlalchemy.orm import Session, Query
from app.core.exceptions import TenantAccessDeniedException

_tenant_id_ctx: contextvars.ContextVar[Optional[str]] = contextvars.ContextVar("tenant_id", default=None)

T = TypeVar("T")


def set_current_tenant_id(tenant_id: Optional[str]) -> None:
    """Sets the active tenant ID in the request context."""
    _tenant_id_ctx.set(str(tenant_id) if tenant_id else None)


def get_current_tenant_id() -> Optional[str]:
    """Retrieves the active tenant ID from the request context."""
    return _tenant_id_ctx.get()


def scoped_query(db: Session, model_cls: Type[T], tenant_id: Optional[str] = None) -> Query[T]:
    """
    Tenant-scoping query helper.
    Ensures every query on a tenant-scoped model automatically filters by organisation_id.

    1. Uses explicitly provided tenant_id, or falls back to get_current_tenant_id() from context.
    2. If model_cls has an 'organisation_id' attribute, automatically applies:
       .filter(model_cls.organisation_id == active_tenant_id)
    3. Guarantees zero cross-tenant data leakage even if developer omits manual filtering.
    """
    effective_tenant_id = tenant_id or get_current_tenant_id()
    if not effective_tenant_id:
        raise TenantAccessDeniedException("Active tenant context is required to execute a tenant-scoped query")

    query = db.query(model_cls)
    if hasattr(model_cls, "organisation_id"):
        query = query.filter(model_cls.organisation_id == str(effective_tenant_id))
    return query


# Alias for explicit readability
tenant_scoped_query = scoped_query
