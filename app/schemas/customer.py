from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field, ConfigDict


class CustomerBase(BaseModel):
    full_name: str = Field(..., min_length=1, max_length=255)
    email: Optional[str] = Field(None, max_length=255)
    phone: str = Field(..., min_length=3, max_length=50)
    language: str = Field("English", max_length=50)
    consent_status: str = Field("AVAILABLE", max_length=20)
    notes: Optional[str] = None


class CustomerCreate(CustomerBase):
    pass


class CustomerUpdate(BaseModel):
    full_name: Optional[str] = Field(None, min_length=1, max_length=255)
    email: Optional[str] = Field(None, max_length=255)
    phone: Optional[str] = Field(None, min_length=3, max_length=50)
    language: Optional[str] = Field(None, max_length=50)
    consent_status: Optional[str] = Field(None, max_length=20)
    notes: Optional[str] = None


class CustomerResponse(CustomerBase):
    id: str
    organisation_id: str
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)

