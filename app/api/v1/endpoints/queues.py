from datetime import datetime, timedelta, timezone
from typing import Dict, Any, Optional
import uuid
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_tenant, get_current_user, RequireRole
from app.core.exceptions import ResourceNotFoundException
from app.core.tenant import scoped_query, set_current_tenant_id
from app.models.call import CallSession, CallStatus, CallOutcome
from app.models.chat import ChatSession, ChatSessionStatus
from app.models.customer import Customer
from app.models.department import Department
from app.models.knowledge_base import FAQItem, KBWorkflowStatus, UnansweredQuestion
from app.models.ticket import Ticket, TicketAuditLog, TicketComment, TicketPriority, TicketStatus
from app.models.user import AgentPresenceStatus, User, UserRole
from app.services.audit_service import OrganisationAuditService

router = APIRouter()


class SLAPolicyUpdate(BaseModel):
    urgent: int = 30
    high: int = 120
    normal: int = 480
    low: int = 1440
    auto_escalate_breached: bool = True


class AppointmentRescheduleRequest(BaseModel):
    new_slot: str = Field(..., min_length=2, max_length=255)
    reason: Optional[str] = None
    assigned_to_id: Optional[str] = None
    department_id: Optional[str] = None
    mark_resolved: bool = False


def _overdue_minutes(t: Ticket, now: datetime) -> int:
    if not t.sla_due_date or t.status in (TicketStatus.RESOLVED.value, TicketStatus.CLOSED.value):
        return 0
    due = t.sla_due_date if t.sla_due_date.tzinfo else t.sla_due_date.replace(tzinfo=timezone.utc)
    if due >= now:
        return 0
    return max(1, int((now - due).total_seconds() // 60))


def _is_breached(t: Ticket, now: datetime) -> bool:
    if not t.sla_due_date or t.status in (TicketStatus.RESOLVED.value, TicketStatus.CLOSED.value):
        return False
    due = t.sla_due_date if t.sla_due_date.tzinfo else t.sla_due_date.replace(tzinfo=timezone.utc)
    return due < now


@router.get("/dashboard")
def get_dashboard_overview(
    current_tenant=Depends(get_current_tenant),
    current_user: User = Depends(RequireRole([UserRole.PLATFORM_OWNER.value, UserRole.ORG_ADMIN.value, UserRole.SUPERVISOR.value])),
    db: Session = Depends(get_db),
):
    set_current_tenant_id(current_tenant.id)
    now = datetime.now(timezone.utc)
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)

    tickets = scoped_query(db, Ticket).order_by(Ticket.created_at.desc()).all()
    open_tickets = [t for t in tickets if t.status not in (TicketStatus.RESOLVED.value, TicketStatus.CLOSED.value)]
    urgent_tickets = [t for t in open_tickets if t.priority == TicketPriority.URGENT.value or _is_breached(t, now)]

    calls = scoped_query(db, CallSession).order_by(CallSession.created_at.desc()).all()
    total_calls = len(calls)
    calls_today = sum(
        1 for c in calls
        if (c.created_at.replace(tzinfo=timezone.utc) if c.created_at and c.created_at.tzinfo is None else c.created_at) >= today_start
    )
    contained_calls = sum(1 for c in calls if c.outcome == CallOutcome.AI_RESOLVED.value or c.ai_handled)
    containment_pct = round((contained_calls / total_calls) * 100) if total_calls else 0
    avg_handle_sec = round(sum(c.duration_seconds or 0 for c in calls) / total_calls) if total_calls else 0

    unanswered_count = scoped_query(db, UnansweredQuestion).filter(UnansweredQuestion.status == "unresolved").count()
    chats = scoped_query(db, ChatSession).order_by(ChatSession.updated_at.desc()).all()
    live_conversations = sum(1 for ch in chats if ch.status in (ChatSessionStatus.ACTIVE.value, ChatSessionStatus.ESCALATED.value, ChatSessionStatus.QUEUED.value))
    waiting_for_human = sum(1 for ch in chats if ch.is_queued or ch.status == ChatSessionStatus.ESCALATED.value)
    customers_count = scoped_query(db, Customer).count()
    published_kb_count = scoped_query(db, FAQItem).filter(FAQItem.status == KBWorkflowStatus.PUBLISHED.value).count()

    agents = scoped_query(db, User).filter(User.role == UserRole.AGENT.value, User.is_active == True).all()
    agents_online = sum(1 for a in agents if a.presence_status == AgentPresenceStatus.AVAILABLE.value)

    recent_conversations = [
        {
            "id": ch.id,
            "customer_name": ch.customer_name,
            "channel": (ch.channel or "web").upper(),
            "status": (ch.status or "active").upper(),
            "ticket_number": ch.ticket_number,
            "updated_at": ch.updated_at.isoformat() if ch.updated_at else None,
        }
        for ch in chats[:6]
    ]
    latest_tickets = [
        {
            "id": t.id,
            "ticket_number": t.ticket_number,
            "subject": t.subject,
            "customer_name": t.customer_name,
            "priority": t.priority,
            "status": t.status,
            "is_sla_breached": _is_breached(t, now),
        }
        for t in tickets[:5]
    ]

    return {
        "organisation_name": current_tenant.name,
        "kpis": {
            "open_tickets": len(open_tickets),
            "urgent_tickets": len(urgent_tickets),
            "containment_percent": containment_pct,
            "calls_today": calls_today,
            "total_calls": total_calls,
            "unanswered_count": unanswered_count,
            "live_conversations": live_conversations,
            "waiting_for_human": waiting_for_human,
            "customers_count": customers_count,
            "published_kb_count": published_kb_count,
            "agents_online": agents_online,
            "agents_total": len(agents),
            "avg_handle_seconds": avg_handle_sec,
        },
        "recent_conversations": recent_conversations,
        "latest_tickets": latest_tickets,
    }


@router.get("/monitor")
def get_queue_monitor(
    current_tenant=Depends(get_current_tenant),
    current_user: User = Depends(RequireRole([UserRole.PLATFORM_OWNER.value, UserRole.ORG_ADMIN.value, UserRole.SUPERVISOR.value])),
    db: Session = Depends(get_db),
):
    set_current_tenant_id(current_tenant.id)
    now = datetime.now(timezone.utc)

    calls = scoped_query(db, CallSession).all()
    calls_waiting = [c for c in calls if c.is_queued or c.status == CallStatus.QUEUED.value]
    calls_in_progress = [c for c in calls if c.status == CallStatus.IN_PROGRESS.value]

    waiting_chats = scoped_query(db, ChatSession).filter(
        (ChatSession.is_queued == True) | (ChatSession.status == ChatSessionStatus.ESCALATED.value)
    ).all()

    all_users = {u.id: u.full_name for u in scoped_query(db, User).all()}
    depts = scoped_query(db, Department).all()
    dept_map = {d.id: d.name for d in depts}
    tickets = scoped_query(db, Ticket).order_by(Ticket.created_at.desc()).all()
    escalated_breached = [
        {
            "id": t.id,
            "ticket_number": t.ticket_number,
            "subject": t.subject,
            "description": t.description,
            "category": t.category,
            "customer_name": t.customer_name,
            "customer_phone": t.customer_phone,
            "priority": t.priority,
            "status": t.status,
            "assigned_to_id": t.assigned_to_id,
            "assigned_to_name": all_users.get(t.assigned_to_id) if t.assigned_to_id else None,
            "department_id": t.department_id,
            "department_name": dept_map.get(t.department_id) if t.department_id else None,
            "is_sla_breached": _is_breached(t, now),
            "overdue_minutes": _overdue_minutes(t, now),
            "is_appointment": (
                (t.category or "").lower() == "appointments"
                or "appointment" in (t.subject or "").lower()
                or "reschedule" in (t.subject or "").lower()
            ),
            "sla_due_date": t.sla_due_date.isoformat() if t.sla_due_date else None,
        }
        for t in tickets
        if t.status not in (TicketStatus.RESOLVED.value, TicketStatus.CLOSED.value)
        and (t.status == TicketStatus.ESCALATED.value or t.is_escalated or _is_breached(t, now))
    ]

    agents = scoped_query(db, User).filter(User.role == UserRole.AGENT.value, User.is_active == True).all()
    open_by_agent: Dict[str, int] = {}
    for t in tickets:
        if t.assigned_to_id and t.status not in (TicketStatus.RESOLVED.value, TicketStatus.CLOSED.value):
            open_by_agent[t.assigned_to_id] = open_by_agent.get(t.assigned_to_id, 0) + 1

    default_sla = {"urgent": 30, "high": 120, "normal": 480, "low": 1440, "auto_escalate_breached": True}
    sla_policy = {**default_sla, **(current_tenant.sla_policy or {})}

    return {
        "kpis": {
            "calls_waiting": len(calls_waiting),
            "calls_in_progress": len(calls_in_progress),
            "agents_available": sum(1 for a in agents if a.presence_status == AgentPresenceStatus.AVAILABLE.value),
            "agents_total": len(agents),
            "escalated_breached": len(escalated_breached),
        },
        "calls_waiting": [
            {
                "id": c.id,
                "call_sid": c.call_sid,
                "customer_name": c.customer_name,
                "caller_number": c.caller_number,
                "ticket_number": c.ticket_number,
                "department_queue_name": c.department_queue_name,
            }
            for c in calls_waiting
        ],
        "calls_in_progress": [
            {
                "id": c.id,
                "call_sid": c.call_sid,
                "customer_name": c.customer_name,
                "caller_number": c.caller_number,
                "ticket_number": c.ticket_number,
            }
            for c in calls_in_progress
        ],
        "waiting_conversations": [
            {
                "id": ch.id,
                "customer_name": ch.customer_name,
                "channel": (ch.channel or "web").upper(),
                "status": (ch.status or "escalated").upper(),
                "ticket_number": ch.ticket_number,
                "waiting_minutes": max(
                    0,
                    int((now - (ch.queue_entered_at.replace(tzinfo=timezone.utc) if ch.queue_entered_at and ch.queue_entered_at.tzinfo is None else (ch.queue_entered_at or now))).total_seconds() // 60),
                ),
            }
            for ch in waiting_chats
        ],
        "escalated_breached": escalated_breached,
        "agents": [
            {
                "id": a.id,
                "full_name": a.full_name,
                "presence_status": a.presence_status,
                "active_tickets": open_by_agent.get(a.id, 0),
            }
            for a in agents
        ],
        "departments": [{"id": d.id, "name": d.name} for d in depts],
        "sla_policy": sla_policy,
    }


@router.post("/sla-sweep")
def run_sla_sweep(
    current_tenant=Depends(get_current_tenant),
    current_user: User = Depends(RequireRole([UserRole.PLATFORM_OWNER.value, UserRole.ORG_ADMIN.value, UserRole.SUPERVISOR.value])),
    db: Session = Depends(get_db),
):
    set_current_tenant_id(current_tenant.id)
    now = datetime.now(timezone.utc)
    policy = current_tenant.sla_policy or {}
    auto_escalate = policy.get("auto_escalate_breached", True)

    tickets = scoped_query(db, Ticket).all()
    breached_count = 0
    escalated_count = 0
    for t in tickets:
        if _is_breached(t, now):
            breached_count += 1
            if auto_escalate and t.status != TicketStatus.ESCALATED.value:
                old_status = t.status
                t.status = TicketStatus.ESCALATED.value
                t.is_escalated = True
                t.escalation_reason = t.escalation_reason or "SLA breached — auto-escalated by sweep"
                t.escalated_at = now
                db.add(TicketAuditLog(
                    organisation_id=current_tenant.id,
                    ticket_id=t.id,
                    actor_id=current_user.id,
                    actor_name=current_user.full_name,
                    action="ticket.sla_breach",
                    old_value=old_status,
                    new_value=TicketStatus.ESCALATED.value,
                    details="Auto-escalated via SLA sweep",
                ))
                escalated_count += 1
    db.commit()
    return {"breached_count": breached_count, "escalated_count": escalated_count}


@router.post("/tickets/{ticket_id}/reschedule")
def reschedule_appointment_ticket(
    ticket_id: str,
    payload: AppointmentRescheduleRequest,
    current_tenant=Depends(get_current_tenant),
    current_user: User = Depends(RequireRole([UserRole.PLATFORM_OWNER.value, UserRole.ORG_ADMIN.value])),
    db: Session = Depends(get_db),
):
    """Org Admin appointment reschedule action for escalated/breached appointment tickets."""
    set_current_tenant_id(current_tenant.id)
    tkt = scoped_query(db, Ticket).filter(Ticket.id == ticket_id).first()
    if not tkt:
        raise ResourceNotFoundException("Ticket")

    now = datetime.now(timezone.utc)
    old_status = tkt.status
    if payload.assigned_to_id:
        agent = scoped_query(db, User).filter(User.id == payload.assigned_to_id).first()
        if agent:
            tkt.assigned_to_id = agent.id
    if payload.department_id:
        dept = scoped_query(db, Department).filter(Department.id == payload.department_id).first()
        if dept:
            tkt.department_id = dept.id

    note_line = f"Appointment rescheduled to {payload.new_slot}"
    if payload.reason:
        note_line += f" — {payload.reason}"
    tkt.resolution_notes = ((tkt.resolution_notes + "\n") if tkt.resolution_notes else "") + note_line
    tkt.sla_due_date = now + timedelta(hours=8)

    if payload.mark_resolved:
        tkt.status = TicketStatus.RESOLVED.value
        tkt.is_escalated = False
    elif tkt.status == TicketStatus.ESCALATED.value and (tkt.assigned_to_id or payload.assigned_to_id):
        tkt.status = TicketStatus.ASSIGNED.value
        tkt.is_escalated = False

    db.add(TicketComment(
        id=str(uuid.uuid4()),
        organisation_id=current_tenant.id,
        ticket_id=tkt.id,
        author_id=current_user.id,
        author_name=current_user.full_name,
        is_internal=False,
        content=note_line,
    ))
    db.add(TicketAuditLog(
        id=str(uuid.uuid4()),
        organisation_id=current_tenant.id,
        ticket_id=tkt.id,
        actor_id=current_user.id,
        actor_name=current_user.full_name,
        action="appointment.rescheduled",
        old_value=old_status,
        new_value=tkt.status,
        details=note_line,
    ))
    db.commit()
    OrganisationAuditService.log_action(
        db=db,
        organisation_id=current_tenant.id,
        action="appointment.rescheduled",
        actor_user_id=current_user.id,
        new_value={"entity": "Ticket", "ticket_number": tkt.ticket_number, "new_slot": payload.new_slot, "status": tkt.status},
    )
    return {
        "status": "rescheduled",
        "ticket_id": tkt.id,
        "ticket_number": tkt.ticket_number,
        "new_slot": payload.new_slot,
        "ticket_status": tkt.status,
    }


@router.put("/sla-policy")
def update_sla_policy(
    payload: SLAPolicyUpdate,
    current_tenant=Depends(get_current_tenant),
    current_user: User = Depends(RequireRole([UserRole.PLATFORM_OWNER.value, UserRole.ORG_ADMIN.value, UserRole.SUPERVISOR.value])),
    db: Session = Depends(get_db),
):
    current_tenant.sla_policy = payload.model_dump()
    db.commit()
    db.refresh(current_tenant)
    return {"sla_policy": current_tenant.sla_policy}


@router.post("/conversations/{session_id}/take-over")
def take_over_conversation(
    session_id: str,
    current_tenant=Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    set_current_tenant_id(current_tenant.id)
    ch = scoped_query(db, ChatSession).filter(ChatSession.id == session_id).first()
    if not ch:
        raise ResourceNotFoundException("ChatSession")
    ch.assigned_agent_id = current_user.id
    ch.is_queued = False
    ch.status = ChatSessionStatus.ACTIVE.value
    if ch.ticket_id:
        tkt = scoped_query(db, Ticket).filter(Ticket.id == ch.ticket_id).first()
        if tkt:
            tkt.assigned_to_id = current_user.id
            if tkt.status in (TicketStatus.NEW.value, TicketStatus.OPEN.value):
                tkt.status = TicketStatus.ASSIGNED.value
    db.commit()
    return {"status": "taken_over", "session_id": ch.id, "assigned_agent_id": current_user.id}


@router.get("/softphone")
def get_softphone_state(
    current_tenant=Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    set_current_tenant_id(current_tenant.id)
    calls = scoped_query(db, CallSession).order_by(CallSession.created_at.desc()).all()
    agents = scoped_query(db, User).filter(User.role == UserRole.AGENT.value, User.is_active == True).all()
    agents_available = sum(1 for a in agents if a.presence_status == AgentPresenceStatus.AVAILABLE.value)

    waiting_calls = [
        {
            "id": c.id,
            "call_sid": c.call_sid,
            "customer_name": c.customer_name,
            "caller_number": c.caller_number,
            "department_queue_name": c.department_queue_name,
            "ticket_id": c.ticket_id,
            "ticket_number": c.ticket_number,
            "transcript_summary": c.transcript_summary,
        }
        for c in calls if c.is_queued or c.status == CallStatus.QUEUED.value
    ]
    in_progress = [
        {
            "id": c.id,
            "call_sid": c.call_sid,
            "customer_name": c.customer_name,
            "caller_number": c.caller_number,
            "ticket_id": c.ticket_id,
            "ticket_number": c.ticket_number,
            "transferred_to_agent_id": c.transferred_to_agent_id,
        }
        for c in calls if c.status == CallStatus.IN_PROGRESS.value
    ]

    return {
        "presence_status": current_user.presence_status,
        "taking_calls": current_user.presence_status == AgentPresenceStatus.AVAILABLE.value,
        "agents_available": agents_available,
        "agents_total": len(agents),
        "max_lines": current_tenant.max_concurrent_calls or 10,
        "active_lines": len(in_progress),
        "waiting_calls": waiting_calls,
        "calls_in_progress": in_progress,
    }
