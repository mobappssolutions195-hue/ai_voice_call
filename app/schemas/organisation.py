import re
from typing import Optional, Dict, Any, List
from datetime import datetime
from pydantic import BaseModel, Field, ConfigDict, field_validator, model_validator
from app.models.organisation import OrganisationStatus


class OrganisationBase(BaseModel):
    name: str = Field(..., min_length=2, max_length=255)
    slug: str = Field(..., min_length=2, max_length=100)
    status: str = Field(default=OrganisationStatus.ACTIVE.value)
    timezone: str = "Asia/Kolkata"
    branding: Dict[str, Any] = Field(default_factory=dict)
    business_hours: Dict[str, Any] = Field(default_factory=dict)
    phone_numbers: List[str] = Field(default_factory=list)
    languages: List[str] = Field(default_factory=lambda: ["en"])
    ai_voice_id: str = "aura-asteria-en"
    limits: Dict[str, Any] = Field(default_factory=lambda: {
        "max_concurrent_calls": 10,
        "ai_minutes_quota": 5000
    })
    max_concurrent_calls: int = 10
    ai_minutes_quota: int = 5000
    enabled_channels: List[str] = Field(default_factory=lambda: ["voice", "chat", "whatsapp", "campaigns"])
    monthly_chat_messages_limit: int = 10000
    monthly_whatsapp_limit: int = 5000
    monthly_campaign_messages_limit: int = 5000
    usage_overage_policy: str = "block"
    call_settings: Dict[str, Any] = Field(default_factory=dict)
    holidays: List[Dict[str, Any]] = Field(default_factory=list)
    billing_status: str = "good_standing"
    setup_checklist: Dict[str, Any] = Field(default_factory=dict)

    @field_validator("slug")
    @classmethod
    def validate_slug(cls, v: str) -> str:
        clean = v.strip().lower()
        if not re.match(r"^[a-z0-9-]+$", clean):
            raise ValueError("Slug must contain only lowercase letters, digits, and hyphens.")
        return clean

    @field_validator("enabled_channels")
    @classmethod
    def validate_channels(cls, v: Optional[List[str]]) -> Optional[List[str]]:
        if v is not None:
            clean = [c for c in v if c and str(c).strip()]
            if len(clean) == 0:
                raise ValueError("At least one service must be enabled.")
            if "campaigns" in clean and "voice" not in clean and "whatsapp" not in clean:
                raise ValueError("Campaigns can be switched on only if Voice or WhatsApp is on.")
        return v


class OrganisationCreate(OrganisationBase):
    pass


class OrganisationUpdate(BaseModel):
    name: Optional[str] = None
    status: Optional[str] = None
    timezone: Optional[str] = None
    branding: Optional[Dict[str, Any]] = None
    business_hours: Optional[Dict[str, Any]] = None
    phone_numbers: Optional[List[str]] = None
    languages: Optional[List[str]] = None
    ai_voice_id: Optional[str] = None
    limits: Optional[Dict[str, Any]] = None
    max_concurrent_calls: Optional[int] = None
    ai_minutes_quota: Optional[int] = None
    is_active: Optional[bool] = None
    enabled_channels: Optional[List[str]] = None
    monthly_chat_messages_limit: Optional[int] = None
    monthly_whatsapp_limit: Optional[int] = None
    monthly_campaign_messages_limit: Optional[int] = None
    usage_overage_policy: Optional[str] = None
    call_settings: Optional[Dict[str, Any]] = None
    holidays: Optional[List[Dict[str, Any]]] = None
    billing_status: Optional[str] = None


class OrganisationResponse(OrganisationBase):
    id: str
    is_active: bool
    ai_minutes_used: int
    chat_messages_used: int = 0
    whatsapp_messages_used: int = 0
    campaign_messages_used: int = 0
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class OrganisationOnboardRequest(BaseModel):
    # Step 1: General & Locale
    name: str = Field(..., min_length=2, max_length=255)
    slug: str = Field(..., min_length=2, max_length=100)
    timezone: str = "Asia/Kolkata"
    languages: List[str] = Field(default_factory=lambda: ["en"])
    business_hours: Dict[str, Any] = Field(default_factory=lambda: {"mon_fri": "09:00-18:00"})

    # Step 2: Branding & Voice
    logo_url: Optional[str] = None
    primary_color: str = "#2563eb"
    greeting_text: Optional[str] = None
    ai_voice_id: str = "aura-asteria-en"
    phone_numbers: Optional[List[str]] = None

    # Step 3: Services & Limits
    enabled_channels: List[str] = Field(default_factory=lambda: ["voice", "chat", "whatsapp", "campaigns"])
    max_concurrent_calls: int = 15
    ai_minutes_quota: int = 5000
    monthly_chat_messages_limit: int = 10000
    monthly_whatsapp_limit: int = 5000
    monthly_campaign_messages_limit: int = 5000
    usage_overage_policy: str = "block"
    daily_messaging_limit: int = 1000
    call_settings: Optional[Dict[str, Any]] = None
    holidays: Optional[List[Dict[str, Any]]] = None

    # Step 4: First Company Admin
    admin_full_name: str = Field(..., min_length=2, max_length=255)
    admin_email: str = Field(..., min_length=5)
    admin_password: str = Field(..., min_length=6)

    @field_validator("slug")
    @classmethod
    def validate_slug(cls, v: str) -> str:
        clean = v.strip().lower()
        if not re.match(r"^[a-z0-9-]+$", clean):
            raise ValueError("Slug must contain only lowercase letters, digits, and hyphens.")
        return clean

    @field_validator("enabled_channels")
    @classmethod
    def validate_channels(cls, v: Optional[List[str]]) -> Optional[List[str]]:
        if v is not None:
            clean = [c for c in v if c and str(c).strip()]
            if len(clean) == 0:
                raise ValueError("At least one service must be enabled.")
            if "campaigns" in clean and "voice" not in clean and "whatsapp" not in clean:
                raise ValueError("Campaigns can be switched on only if Voice or WhatsApp is on.")
        return v

    @field_validator("logo_url")
    @classmethod
    def validate_logo_url(cls, v: Optional[str]) -> Optional[str]:
        if not v:
            return None
        clean = v.strip()
        if not clean:
            return None
        if not (clean.startswith("http://") or clean.startswith("https://")):
            raise ValueError("Logo URL must be a valid http or https URL or empty.")
        return clean

    @model_validator(mode="after")
    def validate_voice_phone(self):
        channels = self.enabled_channels or []
        if "voice" in channels and self.phone_numbers is not None:
            valid_phones = [p for p in self.phone_numbers if p and str(p).strip()]
            if not valid_phones:
                raise ValueError("Phone number is required when Voice service is enabled.")
        if "campaigns" in channels and "voice" not in channels and "whatsapp" not in channels:
            raise ValueError("Campaigns can be switched on only if Voice or WhatsApp is on.")
        return self


class OrganisationOnboardResponse(BaseModel):
    organisation: OrganisationResponse
    admin_user: Dict[str, Any]
    login_url: str
    message: str


class OrganisationStatusResponse(BaseModel):
    id: str
    name: str
    status: str
    is_active: bool
    message: str


class OrganisationLimitsUpdate(BaseModel):
    max_concurrent_calls: Optional[int] = Field(None, ge=1, le=1000)
    ai_minutes_quota: Optional[int] = Field(None, ge=100, le=1000000)
    enabled_channels: Optional[List[str]] = None
    monthly_chat_messages_limit: Optional[int] = Field(None, ge=0)
    monthly_whatsapp_limit: Optional[int] = Field(None, ge=0)
    monthly_campaign_messages_limit: Optional[int] = Field(None, ge=0)
    usage_overage_policy: Optional[str] = None
    limits: Optional[Dict[str, Any]] = None

    @field_validator("enabled_channels")
    @classmethod
    def validate_channels(cls, v: Optional[List[str]]) -> Optional[List[str]]:
        if v is not None:
            clean = [c for c in v if c and str(c).strip()]
            if len(clean) == 0:
                raise ValueError("At least one service must be enabled.")
            if "campaigns" in clean and "voice" not in clean and "whatsapp" not in clean:
                raise ValueError("Campaigns can be switched on only if Voice or WhatsApp is on.")
        return v


class CallSettingsUpdate(BaseModel):
    greeting_text: Optional[str] = None
    recording_enabled: Optional[bool] = None
    transfer_number: Optional[str] = None
    max_call_duration_seconds: Optional[int] = None
    silence_timeout_seconds: Optional[int] = None
    language_default: Optional[str] = None
    holidays: Optional[List[Dict[str, Any]]] = None


class OrganisationAuditLogResponse(BaseModel):
    id: str
    organisation_id: str
    organisation_name: Optional[str] = None
    actor_user_id: Optional[str] = None
    actor_email: Optional[str] = None
    action: str
    old_value: Optional[Dict[str, Any]] = None
    new_value: Optional[Dict[str, Any]] = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class OrganisationAlertResponse(BaseModel):
    id: str
    organisation_id: str
    organisation_name: Optional[str] = None
    channel: str
    threshold_percent: int
    current_usage: float
    limit_value: float
    message: str
    is_dismissed: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
