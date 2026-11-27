from typing import Optional, List
from datetime import datetime, timezone
from pydantic import BaseModel, Field, ConfigDict
from app.models.ticket import TicketStatus, TicketPriority, IssueCategory


class TicketCommentCreate(BaseModel):
    content: str = Field(..., min_length=1)
    is_internal: bool = True  # Default to internal note


class TicketCommentResponse(BaseModel):
    id: str
    ticket_id: str
    author_id: Optional[str]
    author_name: str
    is_internal: bool
    content: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class TicketAuditLogResponse(BaseModel):
    id: str
    ticket_id: str
    actor_id: Optional[str]
    actor_name: str
    action: str
    old_value: Optional[str]
    new_value: Optional[str]
    details: Optional[str]
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class TicketCreate(BaseModel):
    customer_name: str = Field(..., min_length=2)
    customer_phone: str = Field(..., min_length=3)
    customer_email: Optional[str] = None
    category: str = "General"
    priority: TicketPriority = TicketPriority.MEDIUM
    subject: str = Field(..., min_length=3, max_length=255)
    description: str = Field(..., min_length=5)
    source_channel: str = "voice"  # voice, chat, whatsapp, web
    department_id: Optional[str] = None
    assigned_to_id: Optional[str] = None


class TicketReassignRequest(BaseModel):
    assigned_to_id: Optional[str] = None
    department_id: Optional[str] = None
    notes: Optional[str] = None


class TicketUpdate(BaseModel):
    status: Optional[TicketStatus] = None
    priority: Optional[TicketPriority] = None
    category: Optional[str] = None
    assigned_to_id: Optional[str] = None
    department_id: Optional[str] = None
    resolution_notes: Optional[str] = None
    escalation_reason: Optional[str] = None
    sla_due_date: Optional[datetime] = None


class TicketResponse(BaseModel):
    id: str
    organisation_id: str
    ticket_number: str
    customer_name: str
    customer_phone: str
    customer_email: Optional[str]
    category: str
    priority: str
    status: str
    subject: str
    description: str
    resolution_notes: Optional[str]
    assigned_to_id: Optional[str]
    assigned_to_name: Optional[str] = None
    department_id: Optional[str]
    department_name: Optional[str] = None
    source_channel: str
    sla_due_date: Optional[datetime]
    is_escalated: bool
    escalation_reason: Optional[str]
    escalated_at: Optional[datetime]
    repeat_contact_count: int
    is_sla_breached: bool = False
    created_at: datetime
    updated_at: datetime

    comments: List[TicketCommentResponse] = Field(default_factory=list)
    audit_logs: List[TicketAuditLogResponse] = Field(default_factory=list)
    channel_history: List[dict] = Field(default_factory=list)

    model_config = ConfigDict(from_attributes=True)
