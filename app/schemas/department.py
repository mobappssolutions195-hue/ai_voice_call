from typing import Optional
from datetime import datetime
from pydantic import BaseModel, Field, ConfigDict


class DepartmentBase(BaseModel):
    name: str = Field(..., min_length=2, max_length=100)
    description: Optional[str] = None


class DepartmentCreate(DepartmentBase):
    pass


class DepartmentResponse(DepartmentBase):
    id: str
    organisation_id: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)

