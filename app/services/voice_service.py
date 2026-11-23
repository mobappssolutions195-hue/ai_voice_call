import uuid
import time
from datetime import datetime, timezone
from typing import Optional, List
from sqlalchemy.orm import Session
from app.models.call import CallSession, CallStatus, CallDirection, CallOutcome
from app.models.organisation import Organisation
from app.models.department import Department
from app.models.user import User, UserRole
from app.models.ticket import Ticket, IssueCategory, TicketPriority, TicketStatus
from app.schemas.voice import (
    VoiceCallStartRequest,
    VoiceTurnRequest,
    VoiceTurnResponse,
    VoiceBargeInRequest,
    VoiceEndCallRequest,
    AgentQueueCallResponse,
)
from app.schemas.ai import AIPromptRequest
from app.schemas.ticket import TicketCreate, TicketCommentCreate, TicketReassignRequest
from app.services.ai_service import AIAgentService
from app.services.ticket_service import TicketService
from app.adapters.factory import get_telephony_adapter
from app.core.exceptions import ResourceNotFoundException
from app.core.tenant import scoped_query
from app.core.business_hours import is_within_business_hours
from app.services.access_guard import check_org_access
from app.services.usage_service import UsageService
from fastapi import HTTPException, status


class VoiceService:
    @staticmethod
    def start_call(
        db: Session,
        organisation: Organisation,
        req: VoiceCallStartRequest
    ) -> CallSession:
        # 1. Enforce access guard (channel access, suspension, billing, quotas & concurrency)
        check_org_access(db, organisation, "voice")

        telephony = get_telephony_adapter()
        callee = req.callee_number or (organisation.phone_numbers[0] if organisation.phone_numbers else "+18005550199")
        state = telephony.initiate_call(req.caller_number, callee)

        customer_name = req.customer_name or "Caller"

        # 2. Recording configuration and path prefix
        call_settings = organisation.call_settings or {}
        recording_enabled = call_settings.get("recording_enabled", True)
        if recording_enabled:
            # Per-organisation storage prefix
            recording_url = f"https://storage.callcentre.demo/recordings/{organisation.id}/{state.call_sid}.wav"
        else:
            recording_url = None

        # 3. Apply organisation greeting & business hours in its timezone
        branding = organisation.branding or {}
        org_greeting = (
            branding.get("greeting_message")
            or branding.get("greeting_text")
            or call_settings.get("greeting_text")
            or f"Thank you for calling {organisation.name}. How may I assist you today?"
        )
        is_open, hours_desc = is_within_business_hours(organisation)
        hours_status_note = "" if is_open else f" [NOTE: Outside regular business hours ({hours_desc} {organisation.timezone})]"

        call = CallSession(
            id=str(uuid.uuid4()),
            organisation_id=organisation.id,
            call_sid=state.call_sid,
            direction=CallDirection.INBOUND.value,
            caller_number=req.caller_number,
            customer_name=customer_name,
            callee_number=state.to_number,
            status=CallStatus.IN_PROGRESS.value,
            outcome=None,
            ai_handled=True,
            duration_seconds=5,
            ai_latency_ms=1250.0,
            transcript_summary=f"Call initiated. Initial greeting delivered: {org_greeting[:60]}",
            full_transcript=f"[SYSTEM] Call connected to {organisation.name} AI Agent.{hours_status_note}\n[AI] {org_greeting}\n",
            recording_url=recording_url
        )
        db.add(call)
        db.commit()
        db.refresh(call)
        return call

    @staticmethod
    def process_turn(
        db: Session,
        organisation: Organisation,
        call_id: str,
        req: VoiceTurnRequest
    ) -> VoiceTurnResponse:
        call = db.query(CallSession).filter(
            CallSession.id == call_id,
            CallSession.organisation_id == organisation.id
        ).first()

        if not call:
            raise ResourceNotFoundException("CallSession")

        voice_id = organisation.ai_voice_id or "aura-asteria-en"
        raw_transcript = (req.user_speech_transcript or "").strip()

        # 1. Handle Silence Reprompts
        is_silence = (
            req.is_silence or
            not raw_transcript or
            raw_transcript in ["[SILENCE]", "...", "silence"]
        )
        if is_silence:
            call.silence_count += 1
            call.duration_seconds += 6

            if call.silence_count == 1:
                reprompt_text = "I didn't hear anything. Are you still there? Please let me know how I can help you."
            elif call.silence_count == 2:
                reprompt_text = "I'm still having trouble hearing you. Feel free to speak or ask any question whenever you're ready."
            else:
                reprompt_text = "It seems we are having audio difficulties. I will keep your line open, or you may call us back shortly."

            call.full_transcript = (call.full_transcript or "") + f"[SYSTEM] Silence detected. AI reprompted caller.\n[AI] {reprompt_text}\n"
            db.commit()

            return VoiceTurnResponse(
                ai_speech_text=reprompt_text,
                ai_voice_id=voice_id,
                latency_ms=280.0,
                confidence_score=1.0,
                is_interrupted=False,
                is_escalated=False,
                call_status=call.status,
                outcome=call.outcome,
                is_queued=call.is_queued,
                department_queue_name=call.department_queue_name,
                reprompt_type="silence"
            )

        # 2. Handle Unclear / Inaudible Speech Reprompts
        is_unclear = (
            req.is_unclear or
            raw_transcript in ["[UNCLEAR]", "[INAUDIBLE]"] or
            (len(raw_transcript) < 3 and raw_transcript.lower() not in ["hi", "no", "ok", "yes", "bye"])
        )
        if is_unclear:
            call.duration_seconds += 8
            reprompt_text = "I'm sorry, I didn't quite catch that. Could you please repeat or rephrase your request?"
            call.full_transcript = (call.full_transcript or "") + f"[CALLER (Unclear)] {raw_transcript}\n[AI] {reprompt_text}\n"
            db.commit()

            return VoiceTurnResponse(
                ai_speech_text=reprompt_text,
                ai_voice_id=voice_id,
                latency_ms=320.0,
                confidence_score=0.90,
                is_interrupted=False,
                is_escalated=False,
                call_status=call.status,
                outcome=call.outcome,
                is_queued=call.is_queued,
                department_queue_name=call.department_queue_name,
                reprompt_type="unclear"
            )

        # 3. Grounded AI Turn Processing
        start_time = time.time()
        prompt_req = AIPromptRequest(
            customer_query=raw_transcript,
            customer_phone=call.caller_number,
            customer_name=call.customer_name,
            channel="voice"
        )
        ai_res = AIAgentService.process_query(db, organisation, prompt_req)
        latency_ms = round((time.time() - start_time) * 1000 + 450, 1)

        call.full_transcript = (
            (call.full_transcript or "")
            + f"[CALLER] {raw_transcript}\n"
            + f"[AI] {ai_res.answer}\n"
        )
        call.ai_latency_ms = latency_ms
        call.duration_seconds += 15

        # Check for escalation triggers: low confidence, explicit complaint sentiment, or agent request
        user_lower = raw_transcript.lower()
        is_complaint = any(w in user_lower for w in ["complaint", "unhappy", "terrible", "angry", "dissatisfied", "dispute", "fraud", "unauthorized"])
        is_agent_request = any(w in user_lower for w in ["human", "agent", "representative", "transfer me", "supervisor", "speak to someone"])
        should_escalate = ai_res.is_escalated or is_complaint or is_agent_request

        if should_escalate:
            escalation_reason = ai_res.escalation_reason or (
                "Customer requested live agent representative" if is_agent_request
                else f"Customer complaint voiced: {raw_transcript[:60]}"
            )
            call.escalation_reason = escalation_reason

            # Auto-create or link ticket for repeat customer or complaint
            ticket, is_new = TicketService.auto_create_or_link_ticket(
                db=db,
                organisation_id=organisation.id,
                customer_phone=call.caller_number,
                customer_name=call.customer_name,
                query_text=raw_transcript,
                channel="voice",
                is_complaint=is_complaint,
                is_unresolved=True,
                escalation_reason=escalation_reason
            )
            call.ticket_id = ticket.id
            call.ticket_number = ticket.ticket_number

            # Determine Target Department Queue
            target_dept = db.query(Department).filter(Department.organisation_id == organisation.id).first()
            dept_id = target_dept.id if target_dept else None
            dept_name = target_dept.name if target_dept else "Customer Support"
            call.department_id = dept_id
            call.department_queue_name = dept_name

            # Generate AI Conversation Summary for Agent Dashboard
            call.transcript_summary = (
                f"Customer {call.customer_name} ({call.caller_number}) escalated regarding: {raw_transcript}. "
                f"Escalation Reason: {escalation_reason}. Associated Ticket: {ticket.ticket_number}."
            )

            # Check Agent Availability (respects simulate_no_agent flag for testing)
            agents_query = db.query(User).filter(
                User.organisation_id == organisation.id,
                User.is_active == True,
                User.role.in_([UserRole.AGENT.value, UserRole.SUPERVISOR.value])
            )
            if dept_id:
                dept_agents = agents_query.filter(User.department_id == dept_id).all()
                has_available_agent = len(dept_agents) > 0
            else:
                has_available_agent = agents_query.count() > 0

            is_open, hours_desc = is_within_business_hours(organisation)
            if req.simulate_no_agent:
                has_available_agent = False

            telephony = get_telephony_adapter()

            if has_available_agent:
                # PATH A: Human agents available -> Put call in department queue
                call.status = CallStatus.QUEUED.value
                call.outcome = CallOutcome.TRANSFERRED.value
                call.is_queued = True
                call.queue_entered_at = datetime.now(timezone.utc)
                telephony.transfer_call(call.call_sid, dept_name)

                spoken_text = (
                    f"I am placing your call into our {dept_name} queue. "
                    f"Your ticket reference is {ticket.ticket_number}. "
                    f"Please hold while the next available agent joins."
                )
                call.full_transcript += f"[SYSTEM] Call placed into {dept_name} queue.\n"
                db.commit()

                return VoiceTurnResponse(
                    ai_speech_text=spoken_text,
                    ai_voice_id=voice_id,
                    latency_ms=latency_ms,
                    confidence_score=ai_res.confidence_score,
                    is_interrupted=False,
                    is_escalated=True,
                    escalation_reason=escalation_reason,
                    created_ticket_number=ticket.ticket_number,
                    call_status=call.status,
                    outcome=call.outcome,
                    is_queued=True,
                    department_queue_name=dept_name,
                    follow_up_ticket_created=False
                )
            else:
                # PATH B: No agents available -> Mark voicemail / completed, schedule urgent follow-up ticket
                call.status = CallStatus.COMPLETED.value
                call.outcome = CallOutcome.VOICEMAIL.value
                call.is_queued = False
                call.follow_up_ticket_created = True

                # Upgrade ticket to Urgent follow-up
                ticket.priority = TicketPriority.URGENT.value
                ticket.subject = f"[Callback Follow-up Required] {ticket.subject}"
                comment_note = f"Outside business hours ({hours_desc} {organisation.timezone})." if not is_open else f"No agents available in {dept_name} queue."
                TicketService.add_comment(
                    db=db,
                    organisation_id=organisation.id,
                    ticket_id=ticket.id,
                    comment_in=TicketCommentCreate(
                        content=f"Live Voice Escalation: {comment_note} Urgent callback follow-up ticket scheduled.",
                        is_internal=True
                    ),
                    author_name="Voice AI Engine"
                )

                if not is_open:
                    spoken_text = (
                        f"Thank you for contacting {organisation.name}. Our offices are currently closed outside our regular business hours of {hours_desc} ({organisation.timezone}). "
                        f"I have created an urgent callback ticket reference {ticket.ticket_number}. A specialist will reach out to you on the next business day."
                    )
                else:
                    spoken_text = (
                        f"All of our specialists in the {dept_name} department are currently assisting other callers. "
                        f"I have created high-priority ticket {ticket.ticket_number} and scheduled an urgent callback for you. "
                        f"Thank you for reaching out."
                    )
                call.full_transcript += f"[SYSTEM] No agent available. Urgent follow-up ticket {ticket.ticket_number} created.\n"
                db.commit()

                return VoiceTurnResponse(
                    ai_speech_text=spoken_text,
                    ai_voice_id=voice_id,
                    latency_ms=latency_ms,
                    confidence_score=ai_res.confidence_score,
                    is_interrupted=False,
                    is_escalated=True,
                    escalation_reason=escalation_reason,
                    created_ticket_number=ticket.ticket_number,
                    call_status=call.status,
                    outcome=call.outcome,
                    is_queued=False,
                    department_queue_name=dept_name,
                    follow_up_ticket_created=True
                )

        # AI resolved normally without escalation
        call.outcome = CallOutcome.AI_RESOLVED.value
        db.commit()

        return VoiceTurnResponse(
            ai_speech_text=ai_res.answer,
            ai_voice_id=voice_id,
            latency_ms=latency_ms,
            confidence_score=ai_res.confidence_score,
            is_interrupted=False,
            is_escalated=False,
            call_status=call.status,
            outcome=call.outcome,
            is_queued=False,
            department_queue_name=call.department_queue_name
        )

    @staticmethod
    def process_barge_in(
        db: Session,
        organisation: Organisation,
        call_id: str,
        req: VoiceBargeInRequest
    ) -> VoiceTurnResponse:
        """Handles speech interruption: cancels ongoing AI playback and branches to caller's interruption."""
        call = db.query(CallSession).filter(
            CallSession.id == call_id,
            CallSession.organisation_id == organisation.id
        ).first()

        if not call:
            raise ResourceNotFoundException("CallSession")

        call.full_transcript = (call.full_transcript or "") + f"[CALLER BARGE-IN] {req.user_speech_interruption}\n"
        turn_req = VoiceTurnRequest(user_speech_transcript=req.user_speech_interruption)
        resp = VoiceService.process_turn(db, organisation, call_id, turn_req)
        resp.is_interrupted = True
        return resp

    @staticmethod
    def end_call(
        db: Session,
        organisation_id: str,
        call_id: str,
        req: VoiceEndCallRequest
    ) -> CallSession:
        call = db.query(CallSession).filter(
            CallSession.id == call_id,
            CallSession.organisation_id == organisation_id
        ).first()

        if not call:
            raise ResourceNotFoundException("CallSession")

        call.status = CallStatus.COMPLETED.value
        call.is_queued = False

        # Determine outcome if not already set
        if req.outcome:
            call.outcome = req.outcome
        elif not call.outcome:
            if req.reason in ["caller_hangup", "caller_abandoned"] and call.duration_seconds < 10:
                call.outcome = CallOutcome.ABANDONED.value
            elif call.is_escalated if hasattr(call, "is_escalated") else False:
                call.outcome = CallOutcome.TRANSFERRED.value
            else:
                call.outcome = CallOutcome.AI_RESOLVED.value

        call.transcript_summary = (
            call.transcript_summary or 
            f"Call completed. Reason: {req.reason}. Outcome: {call.outcome}. Duration: {call.duration_seconds}s."
        )

        telephony = get_telephony_adapter()
        telephony.hangup_call(call.call_sid, outcome=call.outcome)

        # Record UsageEvent and update ai_minutes_used
        billable_mins = max(1, int(((call.duration_seconds or 5) + 59) // 60))
        UsageService.record_usage(
            db=db,
            organisation_id=organisation_id,
            channel="voice",
            quantity=billable_mins,
            unit="minutes",
            reference_id=call.id
        )

        db.commit()
        db.refresh(call)
        return call

    @staticmethod
    def get_department_queue(
        db: Session,
        organisation_id: str,
        department_id: Optional[str] = None
    ) -> List[AgentQueueCallResponse]:
        """
        Agent Dashboard View:
        Returns active calls currently waiting in the department queue with caller details,
        ticket reference, and AI conversation summary.
        """
        q = db.query(CallSession).filter(
            CallSession.organisation_id == organisation_id,
            CallSession.status.in_([CallStatus.QUEUED.value, CallStatus.TRANSFERRED.value, CallStatus.IN_PROGRESS.value]),
            CallSession.is_queued == True
        )
        if department_id:
            q = q.filter(CallSession.department_id == department_id)

        calls = q.order_by(CallSession.queue_entered_at.asc()).all()
        now = datetime.now(timezone.utc)
        results = []

        for c in calls:
            waiting_secs = 0
            if c.queue_entered_at:
                q_time = c.queue_entered_at if c.queue_entered_at.tzinfo else c.queue_entered_at.replace(tzinfo=timezone.utc)
                waiting_secs = max(0, int((now - q_time).total_seconds()))

            results.append(
                AgentQueueCallResponse(
                    call_id=c.id,
                    call_sid=c.call_sid,
                    caller_number=c.caller_number,
                    customer_name=c.customer_name or "Caller",
                    department_id=c.department_id,
                    department_name=c.department_queue_name or "General Support",
                    ticket_id=c.ticket_id,
                    ticket_reference=c.ticket_number,
                    ai_conversation_summary=c.transcript_summary or "Customer inquiry escalated to live queue.",
                    escalation_reason=c.escalation_reason or "Escalation requested",
                    waiting_seconds=waiting_secs,
                    queue_entered_at=c.queue_entered_at,
                    full_transcript=c.full_transcript,
                    recording_url=c.recording_url,
                    status=c.status,
                    outcome=c.outcome
                )
            )
        return results

    @staticmethod
    def accept_queue_call(
        db: Session,
        organisation_id: str,
        call_id: str,
        agent: User
    ) -> CallSession:
        """
        Agent Dashboard: Agent accepts a call from the department queue.
        Transitions call to IN_PROGRESS, assigns agent, and links ticket to agent.
        """
        call = db.query(CallSession).filter(
            CallSession.id == call_id,
            CallSession.organisation_id == organisation_id
        ).first()

        if not call:
            raise ResourceNotFoundException("CallSession")

        call.status = CallStatus.IN_PROGRESS.value
        call.transferred_to_agent_id = agent.id
        call.is_queued = False
        call.outcome = CallOutcome.TRANSFERRED.value
        call.full_transcript = (call.full_transcript or "") + f"[SYSTEM] Agent {agent.full_name} accepted the call from queue.\n"

        # Reassign ticket to agent if ticket exists
        if call.ticket_id:
            TicketService.reassign_ticket(
                db=db,
                organisation_id=organisation_id,
                ticket_id=call.ticket_id,
                reassign_req=TicketReassignRequest(
                    assigned_to_id=agent.id,
                    department_id=agent.department_id,
                    notes=f"Agent {agent.full_name} picked up live transferred call {call.call_sid}."
                ),
                actor_id=agent.id,
                actor_name=agent.full_name
            )

        telephony = get_telephony_adapter()
        telephony.transfer_call(call.call_sid, agent.full_name)

        db.commit()
        db.refresh(call)
        return call
