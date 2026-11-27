from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field, ConfigDict


class WhatsAppTemplateCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    category: str = Field("UTILITY", max_length=50)
    status: str = Field("APPROVED", max_length=30)
    body: str = Field(..., min_length=2)
    language: str = Field("en", max_length=20)


class WhatsAppTemplateResponse(WhatsAppTemplateCreate):
    id: str
    organisation_id: str
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)

