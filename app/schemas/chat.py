from typing import Optional, List, Dict, Any
from datetime import datetime
from pydantic import BaseModel, Field, ConfigDict


class ChatStartRequest(BaseModel):
    customer_name: str = "Guest User"
    customer_phone: Optional[str] = None
    channel: str = "web"  # web, whatsapp


class ChatMessageSend(BaseModel):
    content: str = Field(..., min_length=1)


class ChatMessageResponse(BaseModel):
    id: str
    sender: str
    content: str
    confidence_score: Optional[float]
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ChatSessionResponse(BaseModel):
    id: str
    session_token: str
    customer_name: str
    customer_phone: Optional[str]
    channel: str
    status: str
    created_at: datetime
    messages: List[ChatMessageResponse] = Field(default_factory=list)

    model_config = ConfigDict(from_attributes=True)


# Embeddable Widget Schemas
class WidgetConfigResponse(BaseModel):
    organisation_id: str
    name: str
    slug: Optional[str] = None
    branding: Dict[str, Any]
    greeting_message: str
    business_hours: Optional[Dict[str, Any]] = None
    languages: List[str] = ["en"]


class WidgetSessionStartRequest(BaseModel):
    org: str = Field(..., description="Organisation ID or slug (e.g. meridian-bank, clinic-beta)")
    customer_name: Optional[str] = "Website Visitor"
    customer_phone: Optional[str] = None


class WidgetSessionResponse(BaseModel):
    session_id: str
    session_token: str
    organisation_id: str
    customer_name: str
    greeting_message: str


class WidgetMessageSendRequest(BaseModel):
    session_token: str = Field(..., min_length=5)
    content: str = Field(..., min_length=1)
    customer_name: Optional[str] = None
    customer_phone: Optional[str] = None


class WidgetMessageResponse(BaseModel):
    answer: str
    sender: str = "ai"
    confidence_score: float
    is_escalated: bool = False
    ticket_number: Optional[str] = None
    escalation_reason: Optional[str] = None
