from typing import Optional, List
from pydantic import BaseModel, Field


class AIPromptRequest(BaseModel):
    customer_query: str = Field(..., min_length=1)
    customer_phone: Optional[str] = None
    customer_name: Optional[str] = None
    channel: str = "voice"  # voice, chat, whatsapp
    caller_history_summary: Optional[str] = None


class AIPromptResponse(BaseModel):
    answer: str
    confidence_score: float
    is_grounded: bool
    is_escalated: bool
    escalation_reason: Optional[str] = None
    suggested_ticket_category: Optional[str] = None
    suggested_priority: Optional[str] = None
    retrieved_sources: List[str] = Field(default_factory=list)
    ticket_id: Optional[str] = None
    ticket_number: Optional[str] = None

