from typing import Optional, Dict, Any, List
from datetime import datetime
from pydantic import BaseModel, Field, ConfigDict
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


class OrganisationResponse(OrganisationBase):
    id: str
    is_active: bool
    ai_minutes_used: int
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
    phone_numbers: List[str] = Field(default_factory=list)

    # Step 3: Limits & Quotas
    max_concurrent_calls: int = 15
    ai_minutes_quota: int = 5000
    daily_messaging_limit: int = 1000

    # Step 4: First Company Admin
    admin_full_name: str = Field(..., min_length=2, max_length=255)
    admin_email: str = Field(..., min_length=5)
    admin_password: str = Field(..., min_length=6)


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
    limits: Optional[Dict[str, Any]] = None
