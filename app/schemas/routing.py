from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field, ConfigDict


class RoutingQueueCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=150)
    department_id: Optional[str] = None
    sla_minutes: int = Field(15, ge=1)
    is_active: bool = True


class RoutingQueueResponse(RoutingQueueCreate):
    id: str
    organisation_id: str
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class IVROptionCreate(BaseModel):
    digit: str = Field(..., min_length=1, max_length=4)
    label: str = Field(..., min_length=1, max_length=255)
    target_type: str = Field("queue", max_length=30)
    target_queue_id: Optional[str] = None


class IVROptionResponse(IVROptionCreate):
    id: str
    organisation_id: str
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)

