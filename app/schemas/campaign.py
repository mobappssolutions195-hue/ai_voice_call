from typing import Optional, List, Dict, Any
from datetime import datetime
from pydantic import BaseModel, Field, ConfigDict
from app.models.campaign import CampaignStatus, ChannelType, ContactStatus


class ContactInput(BaseModel):
    phone_number: str = Field(..., min_length=5)
    contact_name: str = Field(..., min_length=2)
    email: Optional[str] = None
    has_opted_out: bool = False
    consent_given: bool = True
    template_parameters: Optional[Dict[str, Any]] = None


class CampaignCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=255)
    channel: ChannelType = ChannelType.VOICE
    script_template: str = Field(..., min_length=5)
    whatsapp_template_name: Optional[str] = "appointment_reminder"
    calling_hours_start: str = "09:00"
    calling_hours_end: str = "18:00"
    timezone: str = "UTC"
    max_retries: int = Field(3, ge=1, le=10)
    retry_interval_minutes: int = Field(60, ge=1)
    daily_limit: int = Field(100, ge=1)
    contacts: List[ContactInput] = Field(default_factory=list)


class CampaignContactResponse(BaseModel):
    id: str
    phone_number: str
    contact_name: str
    email: Optional[str] = None
    has_opted_out: bool
    consent_given: bool
    status: str
    retry_count: int
    last_attempt_at: Optional[datetime] = None
    call_sid: Optional[str] = None
    message_id: Optional[str] = None
    outcome_notes: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class CampaignResponse(BaseModel):
    id: str
    name: str
    channel: str
    status: str
    script_template: str
    whatsapp_template_name: Optional[str] = None
    calling_hours_start: str
    calling_hours_end: str
    timezone: str
    max_retries: int
    retry_interval_minutes: int
    daily_limit: int
    dispatched_today: int
    total_contacts: int
    completed_contacts: int
    opted_out_contacts: int
    created_at: datetime
    contacts: List[CampaignContactResponse] = Field(default_factory=list)

    model_config = ConfigDict(from_attributes=True)


class CampaignTriggerRequest(BaseModel):
    force_dispatch: bool = False  # Allows testing dispatch outside strict daytime hours
    simulate_failure_phone: Optional[str] = None  # To test retry logic against a specific contact


class CampaignTriggerResponse(BaseModel):
    campaign_id: str
    status: str
    channel: str
    dialed_count: int
    successful_count: int
    opted_out_count: int
    retried_count: int
    daily_limit_stopped: bool = False
    outside_hours_stopped: bool = False
    failed_count: int = 0


class OptOutRequest(BaseModel):
    phone_number: str = Field(..., min_length=5)
    reason: Optional[str] = "Customer reply STOP / DNC"
