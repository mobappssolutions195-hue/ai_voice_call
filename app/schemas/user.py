from typing import Optional, List, Dict, Any
from datetime import datetime
from pydantic import BaseModel, EmailStr, Field, ConfigDict
from app.models.user import UserRole


class UserBase(BaseModel):
    email: EmailStr
    full_name: str = Field(..., min_length=2, max_length=255)
    role: UserRole = UserRole.AGENT
    department_id: Optional[str] = None
    work_channels: Optional[List[str]] = Field(default_factory=list)
    permissions: Optional[Dict[str, Any]] = Field(default_factory=dict)


class UserCreate(UserBase):
    password: str = Field(..., min_length=6)
    organisation_id: Optional[str] = None
    presence_status: Optional[str] = "available"


class InviteUserRequest(BaseModel):
    email: EmailStr
    full_name: str
    role: UserRole = UserRole.AGENT
    department_id: Optional[str] = None
    organisation_id: Optional[str] = None
    work_channels: Optional[List[str]] = Field(default_factory=list)
    permissions: Optional[Dict[str, Any]] = Field(default_factory=dict)
    password: str = Field(default="DemoPass123!", min_length=6)


class UserUpdate(BaseModel):
    full_name: Optional[str] = None
    role: Optional[UserRole] = None
    department_id: Optional[str] = None
    is_active: Optional[bool] = None
    password: Optional[str] = None
    presence_status: Optional[str] = None
    work_channels: Optional[List[str]] = None
    permissions: Optional[Dict[str, Any]] = None


class UserResponse(UserBase):
    id: str
    is_active: bool
    must_change_password: bool = False
    presence_status: Optional[str] = "available"
    open_tickets: int = 0
    organisation_id: Optional[str]
    organisation_name: Optional[str] = None
    created_by: Optional[str] = "Platform Owner"
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str = Field(..., min_length=6)


class ResetPasswordRequest(BaseModel):
    new_password: str = Field(..., min_length=6)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse
