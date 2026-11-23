from typing import Optional, List
from datetime import datetime
from pydantic import BaseModel, Field


class WarmTransferRequest(BaseModel):
    call_id: str
    target_agent_id: Optional[str] = None
    target_department: str = "Support"
    escalation_reason: str


class WarmTransferPayload(BaseModel):
    call_id: str
    ticket_reference: str
    customer_name: str
    customer_phone: str
    conversation_summary: str
    escalation_reason: str
    recommended_action: str
    transferred_at: datetime


class SupervisorQueueItem(BaseModel):
    call_id: str
    caller_number: str
    customer_name: str
    waiting_seconds: int
    escalation_reason: str
    priority: str
    ai_confidence_at_escalation: float

