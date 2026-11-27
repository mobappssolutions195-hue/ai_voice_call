from typing import List, Optional
from fastapi import APIRouter, Depends, status, Query
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.dependencies import get_current_tenant, get_current_user
from app.models.user import User
from app.schemas.voice import (
    VoiceCallStartRequest,
    VoiceTurnRequest,
    VoiceTurnResponse,
    VoiceBargeInRequest,
    VoiceEndCallRequest,
    CallSessionResponse,
    AgentQueueCallResponse,
)
from app.services.voice_service import VoiceService
from app.models.call import CallSession
from app.core.exceptions import ResourceNotFoundException

router = APIRouter()


@router.post("/call/start", response_model=CallSessionResponse, status_code=status.HTTP_201_CREATED)
def start_voice_call(
    start_req: VoiceCallStartRequest,
    current_tenant = Depends(get_current_tenant),
    db: Session = Depends(get_db)
):
    """
    Simulate an inbound telephone call to the tenant's number.
    Allocates Call SID, initializes audio recorder placeholder, and establishes call state.
    """
    call = VoiceService.start_call(db, current_tenant, start_req)
    res = CallSessionResponse.model_validate(call)
    branding = current_tenant.branding or {}
    call_settings = current_tenant.call_settings or {}
    res.greeting_message = (
        branding.get("greeting_message")
        or branding.get("greeting_text")
        or call_settings.get("greeting_text")
        or f"Thank you for calling {current_tenant.name}. How may I assist you today?"
    )
    return res


@router.post("/call/{call_id}/turn", response_model=VoiceTurnResponse)
def process_voice_turn(
    call_id: str,
    turn_req: VoiceTurnRequest,
    current_tenant = Depends(get_current_tenant),
    db: Session = Depends(get_db)
):
    """
    Process speech turn in the live call:
    - Handles silence and unclear speech with polite reprompts.
    - Queries tenant's knowledge base.
    - Low confidence (< 0.75) or complaints trigger automatic department queueing & ticket creation.
    - If no human agents available, generates urgent follow-up callback ticket.
    """
    return VoiceService.process_turn(db, current_tenant, call_id, turn_req)


@router.post("/call/{call_id}/barge-in", response_model=VoiceTurnResponse)
def process_barge_in(
    call_id: str,
    barge_req: VoiceBargeInRequest,
    current_tenant = Depends(get_current_tenant),
    db: Session = Depends(get_db)
):
    """
    Simulate caller interrupting (barge-in) while AI is speaking.
    Immediately halts current audio playback and processes the caller's new query.
    """
    return VoiceService.process_barge_in(db, current_tenant, call_id, barge_req)


@router.post("/call/{call_id}/end", response_model=CallSessionResponse)
def end_voice_call(
    call_id: str,
    end_req: VoiceEndCallRequest,
    current_tenant = Depends(get_current_tenant),
    db: Session = Depends(get_db)
):
    """Terminates the call, saves recording metadata, calculates billable duration, and records outcome."""
    call = VoiceService.end_call(db, current_tenant.id, call_id, end_req)
    return CallSessionResponse.model_validate(call)


@router.get("/call/{call_id}", response_model=CallSessionResponse)
def get_call_session(
    call_id: str,
    current_tenant = Depends(get_current_tenant),
    db: Session = Depends(get_db)
):
    """Retrieve full live call session details, transcripts, recording URL, and status."""
    call = db.query(CallSession).filter(
        CallSession.id == call_id,
        CallSession.organisation_id == current_tenant.id
    ).first()
    if not call:
        raise ResourceNotFoundException("CallSession")
    return CallSessionResponse.model_validate(call)


@router.get("/queue", response_model=List[AgentQueueCallResponse])
def get_department_queue(
    department_id: Optional[str] = Query(None, description="Optional filter by department ID"),
    current_tenant = Depends(get_current_tenant),
    db: Session = Depends(get_db)
):
    """
    Agent Dashboard Queue View:
    Returns list of active calls waiting in the department queue with caller details,
    ticket reference, and AI conversation summary.
    """
    return VoiceService.get_department_queue(db, current_tenant.id, department_id)


@router.post("/queue/{call_id}/accept", response_model=CallSessionResponse)
def accept_queue_call(
    call_id: str,
    current_tenant = Depends(get_current_tenant),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Agent Dashboard: Accept an incoming queued call.
    Assigns call to the agent, transitions status, and reassigns the associated ticket.
    """
    call = VoiceService.accept_queue_call(db, current_tenant.id, call_id, current_user)
    return CallSessionResponse.model_validate(call)


@router.get("/calls", response_model=List[CallSessionResponse])
def list_calls(
    status: Optional[str] = Query(None, description="Optional status filter"),
    outcome: Optional[str] = Query(None, description="Optional outcome filter"),
    limit: int = Query(50, description="Max calls to return"),
    current_tenant = Depends(get_current_tenant),
    db: Session = Depends(get_db)
):
    """
    List historical and live voice call sessions for the organisation.
    """
    query = db.query(CallSession).filter(CallSession.organisation_id == current_tenant.id)
    if status:
        query = query.filter(CallSession.status == status)
    if outcome:
        query = query.filter(CallSession.outcome == outcome)
    calls = query.order_by(CallSession.created_at.desc()).limit(limit).all()
    out = []
    for c in calls:
        item = CallSessionResponse.model_validate(c)
        if getattr(c, "transferred_to_agent", None):
            item.agent_name = c.transferred_to_agent.full_name
        item.recording_consent = bool(c.recording_url or True)
        out.append(item)
    return out

