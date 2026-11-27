from typing import List, Optional
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, status, Query
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.dependencies import get_current_tenant, get_current_user, RequireRole
from app.models.user import User, UserRole
from app.schemas.ticket import (
    TicketCreate,
    TicketUpdate,
    TicketReassignRequest,
    TicketResponse,
    TicketCommentCreate,
    TicketCommentResponse,
)
from app.services.ticket_service import TicketService
from app.core.exceptions import ResourceNotFoundException

router = APIRouter()


@router.post("/", response_model=TicketResponse, status_code=status.HTTP_201_CREATED)
def create_ticket(
    ticket_in: TicketCreate,
    current_tenant = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Register a support ticket or complaint:
    - Generates unique reference (e.g. BNK-2026-000123 / CLN-2026-000123).
    - Automatically calculates SLA due date based on priority.
    - Records initial audit log entry.
    """
    ticket = TicketService.create_ticket(
        db=db,
        organisation_id=current_tenant.id,
        ticket_in=ticket_in,
        actor_id=current_user.id,
        actor_name=current_user.full_name
    )
    return _build_ticket_response(ticket, db)


@router.get("/", response_model=List[TicketResponse])
def search_and_filter_tickets(
    query: Optional[str] = Query(None, description="Search across ticket number, customer name, phone, subject, description"),
    status: Optional[str] = Query(None, description="New, Open, Assigned, Pending Customer, Escalated, Resolved, Closed"),
    priority: Optional[str] = Query(None, description="Low, Medium, High, Urgent"),
    category: Optional[str] = Query(None, description="Inquiry, Complaint, Technical, Billing, General"),
    channel: Optional[str] = Query(None, description="voice, chat, whatsapp, web"),
    department_id: Optional[str] = Query(None, description="Filter by assigned department ID"),
    assigned_to_id: Optional[str] = Query(None, description="Filter by assigned agent ID"),
    is_escalated: Optional[bool] = Query(None, description="Filter escalated cases"),
    is_sla_breached: Optional[bool] = Query(None, description="Filter tickets exceeding SLA deadline"),
    skip: int = 0,
    limit: int = 50,
    current_tenant = Depends(get_current_tenant),
    db: Session = Depends(get_db)
):
    """
    Search and filter tickets with multi-dimensional criteria:
    Guaranteed tenant scoping: never returns records from other organisations.
    """
    tickets = TicketService.search_and_filter_tickets(
        db=db,
        organisation_id=current_tenant.id,
        query=query,
        status=status,
        priority=priority,
        category=category,
        channel=channel,
        department_id=department_id,
        assigned_to_id=assigned_to_id,
        is_escalated=is_escalated,
        is_sla_breached=is_sla_breached,
        skip=skip,
        limit=limit
    )
    return [_build_ticket_response(t, db) for t in tickets]


@router.get("/{ticket_id}", response_model=TicketResponse)
def get_ticket(
    ticket_id: str,
    current_tenant = Depends(get_current_tenant),
    db: Session = Depends(get_db)
):
    """Retrieve full ticket details, including notes and immutable audit trail of changes."""
    ticket = TicketService.get_ticket(db, current_tenant.id, ticket_id)
    if not ticket:
        raise ResourceNotFoundException("Ticket")
    return _build_ticket_response(ticket, db, include_history=True)


@router.patch("/{ticket_id}", response_model=TicketResponse)
def update_ticket(
    ticket_id: str,
    update_in: TicketUpdate,
    current_tenant = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Update ticket status, priority, or resolution notes. Automatically records audit trail."""
    ticket = TicketService.update_ticket(
        db=db,
        organisation_id=current_tenant.id,
        ticket_id=ticket_id,
        update_in=update_in,
        actor_id=current_user.id,
        actor_name=current_user.full_name
    )
    return _build_ticket_response(ticket, db)


@router.post("/{ticket_id}/reassign", response_model=TicketResponse)
def reassign_ticket(
    ticket_id: str,
    reassign_req: TicketReassignRequest,
    current_tenant = Depends(get_current_tenant),
    current_user: User = Depends(RequireRole([UserRole.PLATFORM_OWNER.value, UserRole.ORG_ADMIN.value, UserRole.SUPERVISOR.value])),
    db: Session = Depends(get_db)
):
    """
    Reassign ticket to another agent or department.
    Updates status to 'Assigned' and logs reassignment to audit trail.
    """
    ticket = TicketService.reassign_ticket(
        db=db,
        organisation_id=current_tenant.id,
        ticket_id=ticket_id,
        reassign_req=reassign_req,
        actor_id=current_user.id,
        actor_name=current_user.full_name
    )
    return _build_ticket_response(ticket, db)


@router.post("/{ticket_id}/comments", response_model=TicketCommentResponse, status_code=status.HTTP_201_CREATED)
def add_ticket_note(
    ticket_id: str,
    comment_in: TicketCommentCreate,
    current_tenant = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Add an internal staff note or customer message to the ticket."""
    comment = TicketService.add_comment(
        db=db,
        organisation_id=current_tenant.id,
        ticket_id=ticket_id,
        comment_in=comment_in,
        author_id=current_user.id,
        author_name=current_user.full_name
    )
    return TicketCommentResponse.model_validate(comment)


def _build_ticket_response(ticket, db: Optional[Session] = None, include_history: bool = False) -> TicketResponse:
    now = datetime.now(timezone.utc)
    due_date = ticket.sla_due_date
    if due_date is not None:
        if due_date.tzinfo is None:
            due_date = due_date.replace(tzinfo=timezone.utc)
        is_breached = bool(
            due_date < now and
            ticket.status not in ["Resolved", "Closed"]
        )
    else:
        is_breached = False

    resp = TicketResponse.model_validate(ticket)
    resp.is_sla_breached = is_breached
    if getattr(ticket, "assigned_to", None):
        resp.assigned_to_name = ticket.assigned_to.full_name
    if getattr(ticket, "department", None):
        resp.department_name = ticket.department.name

    if include_history and db is not None:
        from app.models.call import CallSession
        from app.models.chat import ChatSession
        history = []
        calls = db.query(CallSession).filter(
            CallSession.organisation_id == ticket.organisation_id,
            CallSession.ticket_id == ticket.id,
        ).all()
        for c in calls:
            history.append({
                "type": "voice",
                "id": c.id,
                "reference": c.call_sid,
                "summary": c.transcript_summary or c.full_transcript or "Voice call",
                "outcome": c.outcome,
                "created_at": c.created_at.isoformat() if c.created_at else None,
            })
        chats = db.query(ChatSession).filter(
            ChatSession.organisation_id == ticket.organisation_id,
            ChatSession.ticket_id == ticket.id,
        ).all()
        for ch in chats:
            history.append({
                "type": ch.channel or "web",
                "id": ch.id,
                "reference": ch.session_token,
                "summary": f"{(ch.channel or 'web').title()} session ({ch.status})",
                "outcome": ch.status,
                "created_at": ch.created_at.isoformat() if ch.created_at else None,
            })
        resp.channel_history = history
    return resp
