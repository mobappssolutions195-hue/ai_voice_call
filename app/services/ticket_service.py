import uuid
import re
from datetime import datetime, timedelta, timezone
from typing import List, Optional, Tuple
from sqlalchemy.orm import Session
from sqlalchemy import or_, and_
from app.models.ticket import (
    Ticket,
    TicketComment,
    TicketAuditLog,
    TicketStatus,
    TicketPriority,
    IssueCategory,
)
from app.models.organisation import Organisation
from app.models.user import User
from app.models.department import Department
from app.schemas.ticket import TicketCreate, TicketUpdate, TicketCommentCreate, TicketReassignRequest
from app.core.tenant import scoped_query
from app.core.exceptions import ResourceNotFoundException


class TicketService:
    @staticmethod
    def generate_ticket_number(db: Session, organisation_id: str) -> str:
        """
        Generates unique reference in the format ORG-YYYY-000123.
        Prefix is derived from the tenant slug (e.g. BNK for bank, CLN for clinic).
        """
        org = db.query(Organisation).filter(Organisation.id == organisation_id).first()
        prefix = "ORG"
        if org and org.slug:
            clean_slug = re.sub(r"[^a-zA-Z]", "", org.slug).upper()
            if "BANK" in clean_slug:
                prefix = "BNK"
            elif "CLINIC" in clean_slug or "HEALTH" in clean_slug:
                prefix = "CLN"
            elif len(clean_slug) >= 3:
                prefix = clean_slug[:3]

        year = datetime.now(timezone.utc).year
        count = scoped_query(db, Ticket, tenant_id=organisation_id).count() + 1
        return f"{prefix}-{year}-{count:06d}"

    @staticmethod
    def calculate_sla_due_date(priority: str, from_time: Optional[datetime] = None) -> datetime:
        """
        Computes SLA due date according to priority targets:
        - Urgent: 2 hours
        - High: 8 hours
        - Medium: 24 hours
        - Low: 48 hours
        """
        base = from_time or datetime.now(timezone.utc)
        p_val = priority.value if hasattr(priority, "value") else str(priority)
        
        if p_val == TicketPriority.URGENT.value:
            return base + timedelta(hours=2)
        elif p_val == TicketPriority.HIGH.value:
            return base + timedelta(hours=8)
        elif p_val == TicketPriority.LOW.value:
            return base + timedelta(hours=48)
        return base + timedelta(hours=24)  # Medium default

    @staticmethod
    def create_ticket(
        db: Session,
        organisation_id: str,
        ticket_in: TicketCreate,
        actor_id: Optional[str] = None,
        actor_name: str = "System"
    ) -> Ticket:
        now = datetime.now(timezone.utc)
        ticket_num = TicketService.generate_ticket_number(db, organisation_id)
        
        p_val = ticket_in.priority.value if hasattr(ticket_in.priority, "value") else str(ticket_in.priority)
        c_val = ticket_in.category.value if hasattr(ticket_in.category, "value") else str(ticket_in.category)
        sla_due = TicketService.calculate_sla_due_date(p_val, now)

        # Automated escalation rule: Urgent priority tickets are escalated immediately
        is_urgent = (p_val == TicketPriority.URGENT.value)
        initial_status = TicketStatus.NEW.value
        if ticket_in.assigned_to_id or ticket_in.department_id:
            initial_status = TicketStatus.ASSIGNED.value
        if is_urgent:
            initial_status = TicketStatus.ESCALATED.value

        ticket = Ticket(
            id=str(uuid.uuid4()),
            organisation_id=organisation_id,
            ticket_number=ticket_num,
            customer_name=ticket_in.customer_name,
            customer_phone=ticket_in.customer_phone,
            customer_email=ticket_in.customer_email,
            category=c_val,
            priority=p_val,
            status=initial_status,
            subject=ticket_in.subject,
            description=ticket_in.description,
            assigned_to_id=ticket_in.assigned_to_id,
            department_id=ticket_in.department_id,
            source_channel=ticket_in.source_channel,
            sla_due_date=sla_due,
            is_escalated=is_urgent,
            escalation_reason="Urgent priority automated escalation rule triggered" if is_urgent else None,
            escalated_at=now if is_urgent else None,
            repeat_contact_count=1
        )
        db.add(ticket)
        db.flush()

        # Audit Log: Ticket Created
        audit = TicketAuditLog(
            id=str(uuid.uuid4()),
            organisation_id=organisation_id,
            ticket_id=ticket.id,
            actor_id=actor_id,
            actor_name=actor_name,
            action="Created",
            old_value=None,
            new_value=ticket.status,
            details=f"Ticket registered via {ticket.source_channel}. SLA due at {sla_due.strftime('%Y-%m-%d %H:%M UTC')}."
        )
        db.add(audit)

        db.commit()
        db.refresh(ticket)
        return ticket

    @staticmethod
    def auto_create_or_link_ticket(
        db: Session,
        organisation_id: str,
        customer_phone: str,
        customer_name: str,
        query_text: str,
        channel: str = "voice",
        is_complaint: bool = False,
        is_unresolved: bool = False,
        escalation_reason: Optional[str] = None
    ) -> Tuple[Ticket, bool]:
        """
        AI Agent Automated Ticketing Engine with Repeat Customer Linking:
        - If customer has an active/open ticket: links inquiry to existing case, adds audit trail, updates priority.
        - If no open ticket exists: auto-creates a new ticket with calculated SLA.
        Returns (ticket, is_new).
        """
        now = datetime.now(timezone.utc)
        open_statuses = [
            TicketStatus.NEW.value,
            TicketStatus.OPEN.value,
            TicketStatus.ASSIGNED.value,
            TicketStatus.PENDING_CUSTOMER.value,
            TicketStatus.ESCALATED.value,
        ]

        # Check for existing open case for this customer in this organisation
        existing_ticket = (
            scoped_query(db, Ticket, tenant_id=organisation_id)
            .filter(
                Ticket.customer_phone == customer_phone,
                Ticket.status.in_(open_statuses)
            )
            .order_by(Ticket.created_at.desc())
            .first()
        )

        if existing_ticket:
            # REPEAT CUSTOMER: Link to existing active case
            existing_ticket.repeat_contact_count += 1
            if is_complaint or is_unresolved:
                existing_ticket.is_escalated = True
                existing_ticket.status = TicketStatus.ESCALATED.value
                existing_ticket.escalated_at = now
                existing_ticket.escalation_reason = escalation_reason or "Customer repeated contact with complaint / unresolved inquiry."
                if existing_ticket.priority in [TicketPriority.LOW.value, TicketPriority.MEDIUM.value]:
                    existing_ticket.priority = TicketPriority.HIGH.value

            note_text = (
                f"[Repeat Customer Contact via {channel.upper()}]\n"
                f"Customer contacted support again regarding:\n\"{query_text}\"\n"
                f"{f'Escalation Context: {escalation_reason}' if escalation_reason else ''}"
            )
            note = TicketComment(
                id=str(uuid.uuid4()),
                organisation_id=organisation_id,
                ticket_id=existing_ticket.id,
                author_name="AI Agent",
                is_internal=True,
                content=note_text
            )
            db.add(note)

            audit = TicketAuditLog(
                id=str(uuid.uuid4()),
                organisation_id=organisation_id,
                ticket_id=existing_ticket.id,
                actor_name="AI Agent",
                action="Repeat Contact Linked",
                old_value=None,
                new_value=existing_ticket.status,
                details=f"Caller linked to existing case {existing_ticket.ticket_number}. Total contacts: {existing_ticket.repeat_contact_count}."
            )
            db.add(audit)
            db.commit()
            db.refresh(existing_ticket)
            return existing_ticket, False

        # NEW CASE: Auto-create ticket
        cat = IssueCategory.COMPLAINT if is_complaint else IssueCategory.INQUIRY
        prio = TicketPriority.HIGH if (is_complaint or is_unresolved) else TicketPriority.MEDIUM

        ticket_in = TicketCreate(
            customer_name=customer_name or "Customer",
            customer_phone=customer_phone,
            category=cat,
            priority=prio,
            subject=f"AI {'Complaint' if is_complaint else 'Support'}: {query_text[:60]}",
            description=f"Automated Case Generated by AI Agent via {channel.upper()}.\nCustomer Inquiry:\n{query_text}\n{f'Escalation Note: {escalation_reason}' if escalation_reason else ''}",
            source_channel=channel
        )
        new_ticket = TicketService.create_ticket(db, organisation_id, ticket_in, actor_name="AI Agent")
        return new_ticket, True

    @staticmethod
    def reassign_ticket(
        db: Session,
        organisation_id: str,
        ticket_id: str,
        reassign_req: TicketReassignRequest,
        actor_id: Optional[str] = None,
        actor_name: str = "Supervisor"
    ) -> Ticket:
        """Reassigns ticket to an agent and/or department and creates an audit log entry."""
        ticket = TicketService.get_ticket(db, organisation_id, ticket_id)
        if not ticket:
            raise ResourceNotFoundException("Ticket")

        if reassign_req.assigned_to_id is not None and reassign_req.assigned_to_id != ticket.assigned_to_id:
            old_agent_id = ticket.assigned_to_id
            ticket.assigned_to_id = reassign_req.assigned_to_id
            if ticket.status in [TicketStatus.NEW.value, TicketStatus.OPEN.value]:
                ticket.status = TicketStatus.ASSIGNED.value

            audit = TicketAuditLog(
                id=str(uuid.uuid4()),
                organisation_id=organisation_id,
                ticket_id=ticket.id,
                actor_id=actor_id,
                actor_name=actor_name,
                action="Reassigned Agent",
                old_value=old_agent_id or "Unassigned",
                new_value=ticket.assigned_to_id or "Unassigned",
                details=f"Agent assignment updated by {actor_name}."
            )
            db.add(audit)

        if reassign_req.department_id is not None and reassign_req.department_id != ticket.department_id:
            old_dept_id = ticket.department_id
            ticket.department_id = reassign_req.department_id

            audit = TicketAuditLog(
                id=str(uuid.uuid4()),
                organisation_id=organisation_id,
                ticket_id=ticket.id,
                actor_id=actor_id,
                actor_name=actor_name,
                action="Reassigned Department",
                old_value=old_dept_id or "Unassigned",
                new_value=ticket.department_id or "Unassigned",
                details=f"Department routing updated by {actor_name}."
            )
            db.add(audit)

        if reassign_req.notes:
            note = TicketComment(
                id=str(uuid.uuid4()),
                organisation_id=organisation_id,
                ticket_id=ticket.id,
                author_id=actor_id,
                author_name=actor_name,
                is_internal=True,
                content=f"[Reassignment Note] {reassign_req.notes}"
            )
            db.add(note)

        db.commit()
        db.refresh(ticket)
        return ticket

    @staticmethod
    def update_ticket(
        db: Session,
        organisation_id: str,
        ticket_id: str,
        update_in: TicketUpdate,
        actor_id: Optional[str] = None,
        actor_name: str = "Staff"
    ) -> Ticket:
        now = datetime.now(timezone.utc)
        ticket = TicketService.get_ticket(db, organisation_id, ticket_id)
        if not ticket:
            raise ResourceNotFoundException("Ticket")

        # Status Transition Audit
        if update_in.status and update_in.status.value != ticket.status:
            old_status = ticket.status
            new_status = update_in.status.value
            ticket.status = new_status

            if new_status == TicketStatus.ESCALATED.value:
                ticket.is_escalated = True
                ticket.escalated_at = now
                if update_in.escalation_reason:
                    ticket.escalation_reason = update_in.escalation_reason

            audit = TicketAuditLog(
                id=str(uuid.uuid4()),
                organisation_id=organisation_id,
                ticket_id=ticket.id,
                actor_id=actor_id,
                actor_name=actor_name,
                action="Status Changed",
                old_value=old_status,
                new_value=new_status,
                details=f"Status transitioned from {old_status} to {new_status}."
            )
            db.add(audit)

        # Priority Transition Audit
        if update_in.priority and update_in.priority.value != ticket.priority:
            old_prio = ticket.priority
            new_prio = update_in.priority.value
            ticket.priority = new_prio
            ticket.sla_due_date = TicketService.calculate_sla_due_date(new_prio, ticket.created_at)

            audit = TicketAuditLog(
                id=str(uuid.uuid4()),
                organisation_id=organisation_id,
                ticket_id=ticket.id,
                actor_id=actor_id,
                actor_name=actor_name,
                action="Priority Changed",
                old_value=old_prio,
                new_value=new_prio,
                details=f"Priority adjusted to {new_prio}. SLA recalculated."
            )
            db.add(audit)

        if update_in.category:
            ticket.category = update_in.category.value if hasattr(update_in.category, "value") else str(update_in.category)
        if update_in.assigned_to_id is not None:
            ticket.assigned_to_id = update_in.assigned_to_id or None
        if update_in.department_id is not None:
            ticket.department_id = update_in.department_id or None
        if update_in.resolution_notes is not None:
            ticket.resolution_notes = update_in.resolution_notes
        if update_in.escalation_reason is not None:
            ticket.escalation_reason = update_in.escalation_reason
        if getattr(update_in, "sla_due_date", None) is not None:
            ticket.sla_due_date = update_in.sla_due_date

        db.commit()
        db.refresh(ticket)
        return ticket

    @staticmethod
    def get_ticket(db: Session, organisation_id: str, ticket_id: str) -> Optional[Ticket]:
        return (
            scoped_query(db, Ticket, tenant_id=organisation_id)
            .filter(Ticket.id == ticket_id)
            .first()
        )

    @staticmethod
    def search_and_filter_tickets(
        db: Session,
        organisation_id: str,
        query: Optional[str] = None,
        status: Optional[str] = None,
        priority: Optional[str] = None,
        category: Optional[str] = None,
        channel: Optional[str] = None,
        department_id: Optional[str] = None,
        assigned_to_id: Optional[str] = None,
        is_escalated: Optional[bool] = None,
        is_sla_breached: Optional[bool] = None,
        skip: int = 0,
        limit: int = 50
    ) -> List[Ticket]:
        q = scoped_query(db, Ticket, tenant_id=organisation_id)
        now = datetime.now(timezone.utc)

        if query:
            pattern = f"%{query}%"
            q = q.filter(
                or_(
                    Ticket.ticket_number.ilike(pattern),
                    Ticket.customer_name.ilike(pattern),
                    Ticket.customer_phone.ilike(pattern),
                    Ticket.subject.ilike(pattern),
                    Ticket.description.ilike(pattern)
                )
            )

        if status:
            q = q.filter(Ticket.status == status)
        if priority:
            q = q.filter(Ticket.priority == priority)
        if category:
            q = q.filter(Ticket.category == category)
        if channel:
            q = q.filter(Ticket.source_channel == channel)
        if department_id:
            q = q.filter(Ticket.department_id == department_id)
        if assigned_to_id:
            q = q.filter(Ticket.assigned_to_id == assigned_to_id)
        if is_escalated is not None:
            q = q.filter(Ticket.is_escalated == is_escalated)
        if is_sla_breached is True:
            q = q.filter(
                Ticket.sla_due_date < now,
                Ticket.status.notin_([TicketStatus.RESOLVED.value, TicketStatus.CLOSED.value])
            )

        return q.order_by(Ticket.created_at.desc()).offset(skip).limit(limit).all()

    @staticmethod
    def add_comment(
        db: Session,
        organisation_id: str,
        ticket_id: str,
        comment_in: TicketCommentCreate,
        author_id: Optional[str] = None,
        author_name: str = "Agent"
    ) -> TicketComment:
        ticket = TicketService.get_ticket(db, organisation_id, ticket_id)
        if not ticket:
            raise ResourceNotFoundException("Ticket")

        comment = TicketComment(
            id=str(uuid.uuid4()),
            organisation_id=organisation_id,
            ticket_id=ticket.id,
            author_id=author_id,
            author_name=author_name,
            is_internal=comment_in.is_internal,
            content=comment_in.content
        )
        db.add(comment)

        audit = TicketAuditLog(
            id=str(uuid.uuid4()),
            organisation_id=organisation_id,
            ticket_id=ticket.id,
            actor_id=author_id,
            actor_name=author_name,
            action="Note Added",
            old_value=None,
            new_value="Internal Note" if comment_in.is_internal else "Customer Message",
            details=comment_in.content[:100]
        )
        db.add(audit)

        db.commit()
        db.refresh(comment)
        return comment
