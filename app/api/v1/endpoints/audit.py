from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_tenant, RequireRole
from app.core.tenant import scoped_query, set_current_tenant_id
from app.models.audit import OrganisationAuditLog
from app.models.ticket import Ticket, TicketAuditLog
from app.models.user import User, UserRole

router = APIRouter()


@router.get("/")
def list_organisation_audit_log(
    limit: int = Query(150, ge=1, le=500),
    current_tenant=Depends(get_current_tenant),
    current_user: User = Depends(RequireRole([UserRole.PLATFORM_OWNER.value, UserRole.ORG_ADMIN.value])),
    db: Session = Depends(get_db),
):
    """Org Admin append-only audit view merging organisation admin and ticket audit events for the current tenant."""
    set_current_tenant_id(current_tenant.id)
    users = scoped_query(db, User).all()
    user_map = {u.id: u for u in users}
    ticket_num_map = {t.id: t.ticket_number for t in scoped_query(db, Ticket).all()}

    org_logs = (
        scoped_query(db, OrganisationAuditLog)
        .order_by(OrganisationAuditLog.created_at.desc())
        .limit(limit)
        .all()
    )
    tkt_logs = (
        scoped_query(db, TicketAuditLog)
        .order_by(TicketAuditLog.created_at.desc())
        .limit(limit)
        .all()
    )

    entries = []
    for row in org_logs:
        actor = user_map.get(row.actor_user_id) if row.actor_user_id else None
        nv = row.new_value or {}
        entity = nv.get("entity") or "Organisation"
        detail = (
            nv.get("question")
            or nv.get("ticket_number")
            or nv.get("name")
            or nv.get("full_name")
            or nv.get("email")
            or nv.get("preview")
            or nv.get("message")
            or ", ".join(f"{k}={v}" for k, v in list(nv.items())[:3])
            or "Recorded"
        )
        entries.append({
            "id": row.id,
            "when": row.created_at.isoformat() if row.created_at else None,
            "action": row.action,
            "actor_name": actor.full_name if actor else "System",
            "actor_role": actor.role if actor else "system",
            "entity": entity,
            "detail": str(detail),
        })

    for row in tkt_logs:
        actor = user_map.get(row.actor_id) if row.actor_id else None
        tkt_ref = ticket_num_map.get(row.ticket_id) or row.ticket_id
        detail = f"{tkt_ref}: {row.details}" if row.details else f"{tkt_ref}: {row.old_value or ''} -> {row.new_value or ''}"
        entries.append({
            "id": row.id,
            "when": row.created_at.isoformat() if row.created_at else None,
            "action": row.action,
            "actor_name": row.actor_name or (actor.full_name if actor else "System"),
            "actor_role": actor.role if actor else "agent",
            "entity": "Ticket",
            "detail": detail,
        })

    entries.sort(key=lambda e: e["when"] or "", reverse=True)
    trimmed = entries[:limit]
    return {"total": len(trimmed), "entries": trimmed}

