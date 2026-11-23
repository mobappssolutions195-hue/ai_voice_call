from typing import Optional, List, Dict, Any
from datetime import datetime
from pydantic import BaseModel, Field, ConfigDict
from app.schemas.ticket import TicketResponse


class QueueItemResponse(BaseModel):
    id: str
    type: str  # "call" | "chat"
    session_id: str
    customer_name: str
    customer_phone: Optional[str] = None
    channel: str = "voice"
    department_id: Optional[str] = None
    department_name: Optional[str] = None
    ticket_id: Optional[str] = None
    ticket_number: Optional[str] = None
    ai_summary: Optional[str] = None
    escalation_reason: Optional[str] = None
    waiting_seconds: int = 0
    queue_entered_at: Optional[datetime] = None
    status: str

    model_config = ConfigDict(from_attributes=True)


class AcceptItemRequest(BaseModel):
    item_id: str
    type: str = "call"  # "call" | "chat"


class TransferDepartmentRequest(BaseModel):
    item_id: str
    type: str = "call"  # "call" | "chat"
    target_department_id: str
    notes: Optional[str] = "Customer transferred to specialist department."


class AgentStatusUpdateRequest(BaseModel):
    presence_status: str = Field(..., description="available, busy, on_call, wrap_up, offline")


class CustomerContextResponse(BaseModel):
    customer_name: str
    customer_phone: Optional[str] = None
    customer_email: Optional[str] = None
    channel: str
    repeat_contact_count: int = 1
    ai_summary: Optional[str] = None
    full_transcript: Optional[str] = None
    current_ticket: Optional[TicketResponse] = None
    previous_tickets: List[TicketResponse] = []


class AgentRosterItem(BaseModel):
    agent_id: str
    full_name: str
    email: str
    role: str
    department_id: Optional[str] = None
    department_name: Optional[str] = None
    presence_status: str
    active_cases_count: int = 0


class SupervisorOverviewResponse(BaseModel):
    total_queued: int
    total_calls_in_queue: int
    total_chats_in_queue: int
    longest_wait_seconds: int
    total_escalations: int
    sla_breached_count: int
    department_queues: List[Dict[str, Any]]
    agent_roster: List[AgentRosterItem]
    active_escalations: List[TicketResponse]

