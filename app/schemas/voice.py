from typing import Optional, List
from datetime import datetime
from pydantic import BaseModel, Field, ConfigDict


class VoiceCallStartRequest(BaseModel):
    caller_number: str = Field("+15551234567", min_length=5)
    customer_name: Optional[str] = "Caller"
    callee_number: Optional[str] = "+18005550199"
    simulate_no_agent: Optional[bool] = False


class VoiceTurnRequest(BaseModel):
    user_speech_transcript: Optional[str] = ""
    is_silence: Optional[bool] = False
    is_unclear: Optional[bool] = False
    simulate_no_agent: Optional[bool] = False


class VoiceTurnResponse(BaseModel):
    ai_speech_text: str
    ai_voice_id: str
    latency_ms: float
    confidence_score: float
    is_interrupted: bool = False
    is_escalated: bool = False
    escalation_reason: Optional[str] = None
    created_ticket_number: Optional[str] = None
    call_status: Optional[str] = None
    outcome: Optional[str] = None
    is_queued: bool = False
    department_queue_name: Optional[str] = None
    follow_up_ticket_created: bool = False
    reprompt_type: Optional[str] = None  # "silence", "unclear", None


class VoiceBargeInRequest(BaseModel):
    user_speech_interruption: str


class VoiceEndCallRequest(BaseModel):
    reason: str = "caller_hangup"
    outcome: Optional[str] = None  # ai_resolved, transferred, abandoned, voicemail


class CallSessionResponse(BaseModel):
    id: str
    call_sid: str
    direction: str
    caller_number: str
    customer_name: Optional[str] = None
    callee_number: str
    status: str
    outcome: Optional[str] = None
    ai_handled: bool
    department_id: Optional[str] = None
    department_queue_name: Optional[str] = None
    transferred_to_agent_id: Optional[str] = None
    agent_name: Optional[str] = None
    is_queued: bool = False
    recording_consent: bool = True
    ticket_id: Optional[str] = None
    ticket_number: Optional[str] = None
    follow_up_ticket_created: bool = False
    duration_seconds: int
    ai_latency_ms: float
    transcript_summary: Optional[str] = None
    full_transcript: Optional[str] = None
    recording_url: Optional[str] = None
    greeting_message: Optional[str] = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class AgentQueueCallResponse(BaseModel):
    call_id: str
    call_sid: str
    caller_number: str
    customer_name: str
    department_id: Optional[str] = None
    department_name: Optional[str] = None
    ticket_id: Optional[str] = None
    ticket_reference: Optional[str] = None
    ai_conversation_summary: Optional[str] = None
    escalation_reason: Optional[str] = None
    waiting_seconds: int = 0
    queue_entered_at: Optional[datetime] = None
    full_transcript: Optional[str] = None
    recording_url: Optional[str] = None
    status: str
    outcome: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)
