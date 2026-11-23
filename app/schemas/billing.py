from typing import Optional
from datetime import datetime
from pydantic import BaseModel


class BillingRecordResponse(BaseModel):
    id: str
    organisation_id: str
    organisation_name: Optional[str] = None
    invoice_number: str
    billing_period: str
    ai_minutes_consumed: int
    ai_minutes_quota: int
    calls_processed: int
    tickets_logged: int
    chat_sessions: int
    base_fee: float
    overage_fee: float
    total_amount: float
    currency: str
    payment_status: str
    due_date: datetime
    paid_at: Optional[datetime] = None
    created_at: datetime

    class Config:
        from_attributes = True


class BillingGenerateRequest(BaseModel):
    organisation_id: str
    billing_period: str  # e.g. "2026-11"
    base_fee: float = 299.0
    overage_rate_per_minute: float = 0.05


class BillingStatusUpdateRequest(BaseModel):
    payment_status: str  # paid, pending, overdue

