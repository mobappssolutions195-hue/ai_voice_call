import json
from typing import List, Optional
from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db, SessionLocal
from app.core.dependencies import get_current_tenant, get_current_user, RequireRole
from app.core.security import decode_access_token
from app.core.websocket_manager import ws_manager
from app.models.user import User, UserRole
from app.schemas.agent_workspace import (
    QueueItemResponse,
    AcceptItemRequest,
    TransferDepartmentRequest,
    AgentStatusUpdateRequest,
    CustomerContextResponse,
    SupervisorOverviewResponse,
)
from app.services.agent_workspace_service import AgentWorkspaceService

router = APIRouter()


@router.get("/config")
def get_workspace_config(
    current_user: User = Depends(get_current_user),
    current_tenant = Depends(get_current_tenant),
    db: Session = Depends(get_db)
):
    """Returns workspace configuration including enabled services for the agent's organisation."""
    channels = getattr(current_tenant, "enabled_channels", None) or ["voice", "chat", "whatsapp", "campaigns"]
    return {
        "organisation_id": current_tenant.id,
        "organisation_name": current_tenant.name,
        "enabled_channels": channels,
        "voice_enabled": "voice" in channels,
        "chat_enabled": "chat" in channels,
        "whatsapp_enabled": "whatsapp" in channels,
        "campaigns_enabled": "campaigns" in channels,
        "role": current_user.role,
        "user_name": current_user.full_name
    }


@router.get("/queue", response_model=List[QueueItemResponse])
def get_unified_queue(
    department_id: Optional[str] = Query(None, description="Optional filter by department"),
    current_tenant = Depends(get_current_tenant),
    db: Session = Depends(get_db)
):
    """
    Live Queue:
    Returns real-time unified list of waiting voice calls and customer chats.
    Tenant-isolated and sorted by longest waiting time first.
    """
    return AgentWorkspaceService.get_unified_queue(db, current_tenant.id, department_id)


@router.post("/accept")
def accept_queue_item(
    accept_req: AcceptItemRequest,
    current_tenant = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Accept Call / Chat:
    Picks up an incoming waiting call or chat session, assigns the agent,
    reassigns the associated ticket, and broadcasts real-time WebSocket updates.
    """
    return AgentWorkspaceService.accept_queue_item(db, current_tenant.id, accept_req, current_user)


@router.post("/transfer")
def transfer_to_department(
    transfer_req: TransferDepartmentRequest,
    current_tenant = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Transfer to Department:
    Warm-transfers the active engagement and re-routes its ticket to the target department queue.
    """
    return AgentWorkspaceService.transfer_to_department(db, current_tenant.id, transfer_req, current_user)


@router.post("/agent-status")
def update_agent_status(
    status_req: AgentStatusUpdateRequest,
    current_tenant = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Agent Presence:
    Update live status ('available', 'busy', 'on_call', 'wrap_up', 'offline').
    Broadcasts real-time state change to supervisors.
    """
    user = AgentWorkspaceService.update_agent_status(db, current_tenant.id, current_user, status_req.presence_status)
    return {"status": "updated", "presence_status": user.presence_status}


@router.get("/customer-context/{session_id}", response_model=CustomerContextResponse)
def get_customer_context(
    session_id: str,
    item_type: str = Query("call", description="'call' or 'chat'"),
    current_tenant = Depends(get_current_tenant),
    db: Session = Depends(get_db)
):
    """
    Customer Context Panel:
    Retrieves complete caller profile, repeat contact counter, live AI transcript,
    associated ticket details, and historical cases.
    """
    return AgentWorkspaceService.get_customer_context(db, current_tenant.id, session_id, item_type)


@router.get("/supervisor/overview", response_model=SupervisorOverviewResponse)
def get_supervisor_overview(
    current_tenant = Depends(get_current_tenant),
    current_user: User = Depends(RequireRole([UserRole.PLATFORM_OWNER.value, UserRole.ORG_ADMIN.value, UserRole.SUPERVISOR.value])),
    db: Session = Depends(get_db)
):
    """
    Supervisor View:
    Aggregated live department queues, agent presence roster, active escalations,
    and SLA breach monitoring.
    """
    return AgentWorkspaceService.get_supervisor_overview(db, current_tenant.id)


@router.get("/performance")
def get_agent_performance(
    current_tenant = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    My Performance:
    Returns the agent's own calls handled and tickets assigned/resolved, strictly scoped to current user.
    """
    from app.models.call import CallSession
    from app.models.ticket import Ticket

    calls = db.query(CallSession).filter(
        CallSession.organisation_id == current_tenant.id,
        CallSession.transferred_to_agent_id == current_user.id
    ).order_by(CallSession.created_at.desc()).limit(20).all()

    tickets = db.query(Ticket).filter(
        Ticket.organisation_id == current_tenant.id,
        Ticket.assigned_to_id == current_user.id
    ).order_by(Ticket.created_at.desc()).limit(20).all()

    total_calls = db.query(CallSession).filter(
        CallSession.organisation_id == current_tenant.id,
        CallSession.transferred_to_agent_id == current_user.id
    ).count()

    total_tickets = db.query(Ticket).filter(
        Ticket.organisation_id == current_tenant.id,
        Ticket.assigned_to_id == current_user.id
    ).count()

    resolved_tickets = db.query(Ticket).filter(
        Ticket.organisation_id == current_tenant.id,
        Ticket.assigned_to_id == current_user.id,
        Ticket.status.in_(["Resolved", "Closed"])
    ).count()

    from datetime import datetime, timezone
    now = datetime.now(timezone.utc)
    recent_tickets_list = []
    for t in tickets:
        sla_breached = False
        if t.sla_due_date:
            due = t.sla_due_date if t.sla_due_date.tzinfo else t.sla_due_date.replace(tzinfo=timezone.utc)
            if now > due and t.status not in ["Resolved", "Closed"]:
                sla_breached = True
        recent_tickets_list.append({
            "id": t.id,
            "ticket_number": t.ticket_number,
            "customer_name": t.customer_name,
            "subject": t.subject,
            "priority": t.priority,
            "status": t.status,
            "is_sla_breached": sla_breached,
            "created_at": t.created_at.isoformat() if t.created_at else None
        })

    return {
        "agent_id": current_user.id,
        "agent_name": current_user.full_name,
        "total_calls_handled": total_calls,
        "total_tickets_assigned": total_tickets,
        "resolved_tickets": resolved_tickets,
        "resolution_rate": round((resolved_tickets / total_tickets * 100), 1) if total_tickets > 0 else 100.0,
        "recent_calls": [
            {
                "id": c.id,
                "customer_name": c.customer_name,
                "caller_number": c.caller_number,
                "status": c.status,
                "outcome": c.outcome,
                "duration_seconds": c.duration_seconds,
                "created_at": c.created_at.isoformat() if c.created_at else None
            } for c in calls
        ],
        "recent_tickets": recent_tickets_list
    }


@router.get("/team-status")
def get_team_status(
    current_tenant = Depends(get_current_tenant),
    current_user: User = Depends(RequireRole([UserRole.PLATFORM_OWNER.value, UserRole.ORG_ADMIN.value, UserRole.SUPERVISOR.value])),
    db: Session = Depends(get_db)
):
    """
    Team Status:
    List all staff in the company with their current presence status (Available, On Call, Busy, Wrap-up, Offline).
    Strictly tenant isolated.
    """
    from app.models.user import User
    from app.models.department import Department
    from app.models.ticket import Ticket

    users = db.query(User).filter(
        User.organisation_id == current_tenant.id,
        User.is_active == True
    ).order_by(User.full_name.asc()).all()

    roster = []
    for u in users:
        dept = db.query(Department).filter(Department.id == u.department_id).first() if u.department_id else None
        active_tickets = db.query(Ticket).filter(
            Ticket.organisation_id == current_tenant.id,
            Ticket.assigned_to_id == u.id,
            Ticket.status.in_(["New", "Open", "Assigned", "Pending Customer", "Escalated"])
        ).count()
        roster.append({
            "id": u.id,
            "full_name": u.full_name,
            "email": u.email,
            "role": u.role,
            "department_name": dept.name if dept else "General",
            "presence_status": u.presence_status or "available",
            "active_tickets_count": active_tickets
        })

    summary = {
        "total": len(roster),
        "available": sum(1 for r in roster if r["presence_status"] == "available"),
        "on_call": sum(1 for r in roster if r["presence_status"] == "on_call"),
        "busy": sum(1 for r in roster if r["presence_status"] == "busy"),
        "wrap_up": sum(1 for r in roster if r["presence_status"] == "wrap_up"),
        "offline": sum(1 for r in roster if r["presence_status"] == "offline")
    }

    return {"summary": summary, "roster": roster}


@router.get("/company-settings")
def get_company_settings(
    current_tenant = Depends(get_current_tenant),
    current_user: User = Depends(RequireRole([UserRole.PLATFORM_OWNER.value, UserRole.ORG_ADMIN.value])),
    db: Session = Depends(get_db)
):
    """
    Settings view for own company:
    Business hours, call settings / greeting, and SLA configuration.
    """
    from app.models.organisation import Organisation
    org = db.query(Organisation).filter(Organisation.id == current_tenant.id).first()
    if not org:
        raise ResourceNotFoundException("Organisation")

    return {
        "organisation_id": org.id,
        "name": org.name,
        "slug": org.slug,
        "enabled_channels": org.enabled_channels or [],
        "operating_timezone": getattr(org, "timezone", "UTC"),
        "business_hours": org.business_hours or {},
        "holidays": org.holidays or [],
        "call_settings": org.call_settings or {},
        "sla_threshold_hours": {
            "urgent": 2,
            "high": 4,
            "medium": 24,
            "low": 48
        }
    }


@router.websocket("/ws")
async def workspace_websocket(websocket: WebSocket, token: Optional[str] = Query(None)):
    """
    Real-Time WebSocket Feed:
    Pushes live events (CALL_QUEUED, CHAT_QUEUED, ITEM_ACCEPTED, AGENT_STATUS_CHANGED,
    DEPARTMENT_TRANSFERRED, QUEUE_UPDATED) strictly within the authenticated tenant.
    """
    if not token:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    payload = decode_access_token(token)
    if not payload or "org_id" not in payload:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    org_id = payload["org_id"]
    role = payload.get("role")
    if role != "platform_owner" and org_id:
        from app.core.database import SessionLocal
        from app.models.organisation import Organisation, OrganisationStatus
        with SessionLocal() as db_session:
            org = db_session.query(Organisation).filter(Organisation.id == org_id).first()
            if not org or not org.is_active or org.status == OrganisationStatus.SUSPENDED.value:
                await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
                return

    await ws_manager.connect(websocket, org_id)

    try:
        # Initial greeting and connection acknowledgment
        await websocket.send_text(json.dumps({
            "event": "CONNECTED",
            "data": {"organisation_id": org_id, "user_id": payload.get("sub")}
        }))

        while True:
            # Keep-alive heartbeat / client messages
            raw_data = await websocket.receive_text()
            if raw_data == "ping":
                await websocket.send_text(json.dumps({"event": "pong"}))

    except WebSocketDisconnect:
        await ws_manager.disconnect(websocket, org_id)
    except Exception:
        await ws_manager.disconnect(websocket, org_id)

