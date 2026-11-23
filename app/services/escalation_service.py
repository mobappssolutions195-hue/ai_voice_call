import uuid
from datetime import datetime, timezone
from typing import List, Optional
from sqlalchemy.orm import Session
from app.models.call import CallSession, CallStatus
from app.models.ticket import Ticket, IssueCategory, TicketPriority, TicketStatus
from app.schemas.escalation import WarmTransferRequest, WarmTransferPayload, SupervisorQueueItem
from app.adapters.factory import get_telephony_adapter
from app.core.exceptions import ResourceNotFoundException


class EscalationService:
    @staticmethod
    def request_warm_transfer(
        db: Session,
        organisation_id: str,
        request: WarmTransferRequest
    ) -> WarmTransferPayload:
        call = db.query(CallSession).filter(
            CallSession.id == request.call_id,
            CallSession.organisation_id == organisation_id
        ).first()

        if not call:
            raise ResourceNotFoundException("CallSession")

        telephony = get_telephony_adapter()
        target_ext = request.target_agent_id or "human_queue_1"
        telephony.transfer_call(call.call_sid, target_ext)

        # Update call state
        call.status = CallStatus.TRANSFERRED.value
        call.transferred_to_agent_id = request.target_agent_id
        call.escalation_reason = request.escalation_reason

        # Automatically create/associate an escalated ticket with live context
        ticket_num = f"TCK-ESC-{datetime.now().strftime('%H%M%S')}"
        ticket = Ticket(
            id=str(uuid.uuid4()),
            organisation_id=organisation_id,
            ticket_number=ticket_num,
            customer_name="Caller (Escalated)",
            customer_phone=call.caller_number,
            category=IssueCategory.COMPLAINT.value,
            priority=TicketPriority.URGENT.value,
            status=TicketStatus.ESCALATED.value,
            subject=f"Live Call Escalation: {request.escalation_reason[:60]}",
            description=f"Automated Warm Transfer Context:\nCaller: {call.caller_number}\nReason: {request.escalation_reason}\nTranscript Summary: {call.transcript_summary or 'In progress'}",
            source_channel="voice"
        )
        db.add(ticket)
        db.commit()

        return WarmTransferPayload(
            call_id=call.id,
            ticket_reference=ticket.ticket_number,
            customer_name=ticket.customer_name,
            customer_phone=call.caller_number,
            conversation_summary=call.transcript_summary or "Customer inquiry escalated due to knowledge gap or policy sensitivity.",
            escalation_reason=request.escalation_reason,
            recommended_action=f"Connect with caller on extension {target_ext} and verify account details.",
            transferred_at=datetime.now(timezone.utc)
        )

    @staticmethod
    def get_supervisor_queue(db: Session, organisation_id: str) -> List[SupervisorQueueItem]:
        # Active calls marked as transferred or ringing
        calls = db.query(CallSession).filter(
            CallSession.organisation_id == organisation_id,
            CallSession.status.in_([CallStatus.TRANSFERRED.value, CallStatus.IN_PROGRESS.value])
        ).all()

        queue = []
        for c in calls:
            queue.append(
                SupervisorQueueItem(
                    call_id=c.id,
                    caller_number=c.caller_number,
                    customer_name="Caller",
                    waiting_seconds=c.duration_seconds,
                    escalation_reason=c.escalation_reason or "In conversation with AI",
                    priority="Urgent" if c.status == CallStatus.TRANSFERRED.value else "Normal",
                    ai_confidence_at_escalation=0.45 if c.status == CallStatus.TRANSFERRED.value else 0.90
                )
            )
        return queue

