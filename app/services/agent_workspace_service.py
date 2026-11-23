import uuid
from datetime import datetime, timezone
from typing import List, Optional, Dict, Any
from sqlalchemy.orm import Session
from sqlalchemy import or_, and_

from app.models.call import CallSession, CallStatus, CallOutcome
from app.models.chat import ChatSession, ChatMessage, ChatSessionStatus
from app.models.ticket import Ticket, TicketStatus, TicketPriority
from app.models.user import User, UserRole, AgentPresenceStatus
from app.models.department import Department
from app.models.organisation import Organisation
from app.schemas.agent_workspace import (
    QueueItemResponse,
    AcceptItemRequest,
    TransferDepartmentRequest,
    CustomerContextResponse,
    AgentRosterItem,
    SupervisorOverviewResponse,
)
from app.schemas.ticket import TicketResponse, TicketReassignRequest, TicketCommentCreate
from app.services.ticket_service import TicketService
from app.services.voice_service import VoiceService
from app.core.exceptions import ResourceNotFoundException
from app.core.tenant import scoped_query
from app.core.websocket_manager import ws_manager


class AgentWorkspaceService:
    @staticmethod
    def get_unified_queue(
        db: Session,
        organisation_id: str,
        department_id: Optional[str] = None
    ) -> List[QueueItemResponse]:
        """
        Retrieves real-time unified queue of both waiting voice calls and customer chats.
        Ordered by longest waiting time first.
        """
        now = datetime.now(timezone.utc)
        items: List[QueueItemResponse] = []

        org = db.query(Organisation).filter(Organisation.id == organisation_id).first()
        channels = (getattr(org, "enabled_channels", None) or ["voice", "chat", "whatsapp", "campaigns"]) if org else ["voice", "chat", "whatsapp", "campaigns"]

        # 1. Queued Calls (Only if voice is enabled for this company)
        if "voice" in channels:
            call_q = db.query(CallSession).filter(
                CallSession.organisation_id == organisation_id,
                CallSession.is_queued == True,
                CallSession.status.in_([CallStatus.QUEUED.value, CallStatus.TRANSFERRED.value, CallStatus.IN_PROGRESS.value])
            )
            if department_id:
                call_q = call_q.filter(CallSession.department_id == department_id)

            for c in call_q.all():
                waiting_secs = 0
                if c.queue_entered_at:
                    q_time = c.queue_entered_at if c.queue_entered_at.tzinfo else c.queue_entered_at.replace(tzinfo=timezone.utc)
                    waiting_secs = max(0, int((now - q_time).total_seconds()))

                items.append(
                    QueueItemResponse(
                        id=f"call_{c.id}",
                        type="call",
                        session_id=c.id,
                        customer_name=c.customer_name or "Caller",
                        customer_phone=c.caller_number,
                        channel="voice",
                        department_id=c.department_id,
                        department_name=c.department_queue_name or "General Support",
                        ticket_id=c.ticket_id,
                        ticket_number=c.ticket_number,
                        ai_summary=c.transcript_summary or "Voice call escalated to department queue.",
                        escalation_reason=c.escalation_reason or "Escalation requested",
                        waiting_seconds=waiting_secs,
                        queue_entered_at=c.queue_entered_at,
                        status=c.status
                    )
                )

        # 2. Queued Chats (Only if chat or whatsapp is enabled for this company)
        if "chat" in channels or "whatsapp" in channels:
            chat_q = db.query(ChatSession).filter(
                ChatSession.organisation_id == organisation_id,
                ChatSession.is_queued == True,
                ChatSession.status.in_([ChatSessionStatus.QUEUED.value, ChatSessionStatus.ESCALATED.value])
            )
            if department_id:
                chat_q = chat_q.filter(ChatSession.department_id == department_id)

            for s in chat_q.all():
                waiting_secs = 0
                if s.queue_entered_at:
                    q_time = s.queue_entered_at if s.queue_entered_at.tzinfo else s.queue_entered_at.replace(tzinfo=timezone.utc)
                    waiting_secs = max(0, int((now - q_time).total_seconds()))

                dept = db.query(Department).filter(Department.id == s.department_id).first() if s.department_id else None

                items.append(
                    QueueItemResponse(
                        id=f"chat_{s.id}",
                        type="chat",
                        session_id=s.id,
                        customer_name=s.customer_name or "Web Visitor",
                        customer_phone=s.customer_phone,
                        channel="chat",
                        department_id=s.department_id,
                        department_name=dept.name if dept else "Customer Care",
                        ticket_id=s.ticket_id,
                        ticket_number=s.ticket_number,
                        ai_summary=getattr(s, "transcript_summary", None) or "Visitor requested human agent assistance.",
                        escalation_reason=getattr(s, "escalation_reason", None) or "Customer requested escalation",
                        waiting_seconds=waiting_secs,
                        queue_entered_at=s.queue_entered_at,
                        status=s.status
                    )
                )

        # Sort: longest waiting first
        items.sort(key=lambda x: x.waiting_seconds, reverse=True)
        return items

    @staticmethod
    def accept_queue_item(
        db: Session,
        organisation_id: str,
        req: AcceptItemRequest,
        agent: User
    ) -> Dict[str, Any]:
        """
        Agent accepts waiting call or chat session from queue:
        - Updates session state and assignment.
        - Updates agent presence to 'on_call'.
        - Reassigns ticket to agent with immutable audit trail.
        - Emits WebSocket broadcast.
        """
        ticket_id = None
        session_id = req.item_id.replace("call_", "").replace("chat_", "")

        if req.type == "call":
            call = VoiceService.accept_queue_call(db, organisation_id, session_id, agent)
            ticket_id = call.ticket_id
        elif req.type == "chat":
            chat = db.query(ChatSession).filter(
                ChatSession.id == session_id,
                ChatSession.organisation_id == organisation_id
            ).first()
            if not chat:
                raise ResourceNotFoundException("ChatSession")

            chat.status = ChatSessionStatus.ACTIVE.value
            chat.assigned_agent_id = agent.id
            chat.is_queued = False

            if chat.ticket_id:
                ticket_id = chat.ticket_id
                TicketService.reassign_ticket(
                    db=db,
                    organisation_id=organisation_id,
                    ticket_id=chat.ticket_id,
                    reassign_req=TicketReassignRequest(
                        assigned_to_id=agent.id,
                        department_id=agent.department_id,
                        notes=f"Agent {agent.full_name} accepted chat engagement."
                    ),
                    actor_id=agent.id,
                    actor_name=agent.full_name
                )
            db.commit()

        # Update agent presence
        agent.presence_status = AgentPresenceStatus.ON_CALL.value
        db.commit()

        # WebSocket Broadcast
        ws_manager.broadcast_sync(
            organisation_id,
            "ITEM_ACCEPTED",
            {
                "type": req.type,
                "session_id": session_id,
                "agent_id": agent.id,
                "agent_name": agent.full_name,
                "ticket_id": ticket_id
            }
        )
        ws_manager.broadcast_sync(organisation_id, "QUEUE_UPDATED", {"organisation_id": organisation_id})

        return {
            "success": True,
            "type": req.type,
            "session_id": session_id,
            "agent_id": agent.id,
            "ticket_id": ticket_id
        }

    @staticmethod
    def transfer_to_department(
        db: Session,
        organisation_id: str,
        req: TransferDepartmentRequest,
        agent: User
    ) -> Dict[str, Any]:
        """
        Agent transfers active call or chat to another department:
        - Re-routes session to target department queue.
        - Reassigns ticket department with audit note.
        - Updates agent presence to 'wrap_up'.
        - Emits WebSocket broadcast.
        """
        target_dept = db.query(Department).filter(
            Department.id == req.target_department_id,
            Department.organisation_id == organisation_id
        ).first()
        if not target_dept:
            raise ResourceNotFoundException("Department")

        session_id = req.item_id.replace("call_", "").replace("chat_", "")
        ticket_id = None
        now = datetime.now(timezone.utc)

        if req.type == "call":
            call = db.query(CallSession).filter(
                CallSession.id == session_id,
                CallSession.organisation_id == organisation_id
            ).first()
            if not call:
                raise ResourceNotFoundException("CallSession")

            call.department_id = target_dept.id
            call.department_queue_name = target_dept.name
            call.is_queued = True
            call.queue_entered_at = now
            call.status = CallStatus.QUEUED.value
            call.transferred_to_agent_id = None
            call.full_transcript = (
                (call.full_transcript or "")
                + f"[SYSTEM] Transferred to {target_dept.name} department by {agent.full_name}. Reason: {req.notes}\n"
            )
            ticket_id = call.ticket_id

        elif req.type == "chat":
            chat = db.query(ChatSession).filter(
                ChatSession.id == session_id,
                ChatSession.organisation_id == organisation_id
            ).first()
            if not chat:
                raise ResourceNotFoundException("ChatSession")

            chat.department_id = target_dept.id
            chat.is_queued = True
            chat.queue_entered_at = now
            chat.status = ChatSessionStatus.QUEUED.value
            chat.assigned_agent_id = None
            ticket_id = chat.ticket_id

        if ticket_id:
            TicketService.reassign_ticket(
                db=db,
                organisation_id=organisation_id,
                ticket_id=ticket_id,
                reassign_req=TicketReassignRequest(
                    assigned_to_id=None,
                    department_id=target_dept.id,
                    notes=f"Warm transfer to {target_dept.name} department by {agent.full_name}. Reason: {req.notes or 'Department handover'}"
                ),
                actor_id=agent.id,
                actor_name=agent.full_name
            )

        agent.presence_status = AgentPresenceStatus.WRAP_UP.value
        db.commit()

        # WebSocket Broadcast
        ws_manager.broadcast_sync(
            organisation_id,
            "DEPARTMENT_TRANSFERRED",
            {
                "session_id": session_id,
                "type": req.type,
                "target_department_id": target_dept.id,
                "target_department_name": target_dept.name,
                "agent_name": agent.full_name
            }
        )
        ws_manager.broadcast_sync(organisation_id, "QUEUE_UPDATED", {"organisation_id": organisation_id})

        return {
            "success": True,
            "target_department_id": target_dept.id,
            "target_department_name": target_dept.name,
            "session_id": session_id
        }

    @staticmethod
    def update_agent_status(
        db: Session,
        organisation_id: str,
        agent: User,
        presence_status: str
    ) -> User:
        """Update live agent presence status and broadcast via WebSocket."""
        agent.presence_status = presence_status
        db.commit()
        db.refresh(agent)

        ws_manager.broadcast_sync(
            organisation_id,
            "AGENT_STATUS_CHANGED",
            {
                "agent_id": agent.id,
                "agent_name": agent.full_name,
                "presence_status": presence_status
            }
        )
        return agent

    @staticmethod
    def get_customer_context(
        db: Session,
        organisation_id: str,
        session_id: str,
        item_type: str = "call"
    ) -> CustomerContextResponse:
        """
        Customer Context Panel:
        Retrieves complete customer dossier, repeat contact counter,
        live AI transcript, associated ticket, and past ticket history.
        """
        customer_name = "Customer"
        customer_phone = None
        customer_email = None
        channel = "voice"
        ai_summary = None
        full_transcript = None
        ticket = None

        if item_type == "call":
            call = db.query(CallSession).filter(
                CallSession.id == session_id,
                CallSession.organisation_id == organisation_id
            ).first()
            if not call:
                raise ResourceNotFoundException("CallSession")

            customer_name = call.customer_name or "Caller"
            customer_phone = call.caller_number
            channel = "voice"
            ai_summary = call.transcript_summary
            full_transcript = call.full_transcript

            if call.ticket_id:
                ticket = TicketService.get_ticket(db, organisation_id, call.ticket_id)
            elif call.ticket_number:
                ticket = db.query(Ticket).filter(Ticket.ticket_number == call.ticket_number).first()

        elif item_type == "chat":
            chat = db.query(ChatSession).filter(
                ChatSession.id == session_id,
                ChatSession.organisation_id == organisation_id
            ).first()
            if not chat:
                raise ResourceNotFoundException("ChatSession")

            customer_name = chat.customer_name or "Guest"
            customer_phone = chat.customer_phone
            channel = chat.channel
            full_transcript = "\n".join([f"[{m.sender.upper()}] {m.content}" for m in chat.messages])

            if chat.ticket_id:
                ticket = TicketService.get_ticket(db, organisation_id, chat.ticket_id)
            elif chat.ticket_number:
                ticket = db.query(Ticket).filter(Ticket.ticket_number == chat.ticket_number).first()

        # Query past ticket history for this customer phone
        prev_tickets: List[TicketResponse] = []
        repeat_count = 1
        if customer_phone:
            past = (
                scoped_query(db, Ticket, tenant_id=organisation_id)
                .filter(Ticket.customer_phone == customer_phone)
                .order_by(Ticket.created_at.desc())
                .limit(5)
                .all()
            )
            prev_tickets = [TicketResponse.model_validate(t) for t in past]
            repeat_count = max(len(past), 1)

        current_ticket_resp = TicketResponse.model_validate(ticket) if ticket else None

        return CustomerContextResponse(
            customer_name=customer_name,
            customer_phone=customer_phone,
            customer_email=customer_email,
            channel=channel,
            repeat_contact_count=repeat_count,
            ai_summary=ai_summary,
            full_transcript=full_transcript,
            current_ticket=current_ticket_resp,
            previous_tickets=prev_tickets
        )

    @staticmethod
    def get_supervisor_overview(
        db: Session,
        organisation_id: str
    ) -> SupervisorOverviewResponse:
        """
        Supervisor View:
        Returns aggregated queue metrics, agent roster with presence statuses,
        department breakdown, and all active escalations.
        """
        now = datetime.now(timezone.utc)

        # 1. Queued Calls and Chats
        calls = db.query(CallSession).filter(
            CallSession.organisation_id == organisation_id,
            CallSession.is_queued == True
        ).all()

        chats = db.query(ChatSession).filter(
            ChatSession.organisation_id == organisation_id,
            ChatSession.is_queued == True
        ).all()

        total_queued = len(calls) + len(chats)

        # Longest wait
        longest_wait = 0
        for item in calls + chats:
            if item.queue_entered_at:
                q_time = item.queue_entered_at if item.queue_entered_at.tzinfo else item.queue_entered_at.replace(tzinfo=timezone.utc)
                longest_wait = max(longest_wait, int((now - q_time).total_seconds()))

        # 2. Departments Breakdown
        depts = db.query(Department).filter(Department.organisation_id == organisation_id).all()
        dept_stats = []
        for d in depts:
            w_calls = sum(1 for c in calls if c.department_id == d.id)
            w_chats = sum(1 for s in chats if s.department_id == d.id)
            dept_stats.append({
                "department_id": d.id,
                "department_name": d.name,
                "waiting_calls": w_calls,
                "waiting_chats": w_chats,
                "total_waiting": w_calls + w_chats
            })

        # 3. Agent Roster
        agents = db.query(User).filter(
            User.organisation_id == organisation_id,
            User.role.in_([UserRole.AGENT.value, UserRole.SUPERVISOR.value])
        ).all()

        roster = []
        for a in agents:
            dept_name = a.department.name if a.department else "General Support"
            active_tickets = db.query(Ticket).filter(
                Ticket.organisation_id == organisation_id,
                Ticket.assigned_to_id == a.id,
                Ticket.status.notin_([TicketStatus.RESOLVED.value, TicketStatus.CLOSED.value])
            ).count()

            roster.append(
                AgentRosterItem(
                    agent_id=a.id,
                    full_name=a.full_name,
                    email=a.email,
                    role=a.role,
                    department_id=a.department_id,
                    department_name=dept_name,
                    presence_status=a.presence_status or AgentPresenceStatus.AVAILABLE.value,
                    active_cases_count=active_tickets
                )
            )

        # 4. Active Escalations & SLA Breaches
        escalated_tickets = (
            scoped_query(db, Ticket, tenant_id=organisation_id)
            .filter(
                Ticket.is_escalated == True,
                Ticket.status.notin_([TicketStatus.RESOLVED.value, TicketStatus.CLOSED.value])
            )
            .order_by(Ticket.sla_due_date.asc())
            .all()
        )

        sla_breached_count = sum(
            1 for t in escalated_tickets
            if t.sla_due_date and (t.sla_due_date if t.sla_due_date.tzinfo else t.sla_due_date.replace(tzinfo=timezone.utc)) < now
        )

        escalation_responses = [TicketResponse.model_validate(t) for t in escalated_tickets]

        return SupervisorOverviewResponse(
            total_queued=total_queued,
            total_calls_in_queue=len(calls),
            total_chats_in_queue=len(chats),
            longest_wait_seconds=longest_wait,
            total_escalations=len(escalated_tickets),
            sla_breached_count=sla_breached_count,
            department_queues=dept_stats,
            agent_roster=roster,
            active_escalations=escalation_responses
        )

