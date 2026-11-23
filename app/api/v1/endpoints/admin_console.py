from typing import Dict, Any, List, Optional
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.dependencies import RequireRole
from app.models.user import UserRole
from app.schemas.organisation import OrganisationResponse, OrganisationLimitsUpdate
from app.schemas.billing import (
    BillingRecordResponse,
    BillingGenerateRequest,
    BillingStatusUpdateRequest,
)
from app.services.platform_admin_service import PlatformAdminService
from app.services.organisation_service import OrganisationService
from app.core.exceptions import ResourceNotFoundException

router = APIRouter()


@router.get("/overview")
def get_platform_overview(
    current_user = Depends(RequireRole([UserRole.PLATFORM_OWNER.value])),
    db: Session = Depends(get_db)
) -> Dict[str, Any]:
    """
    Platform Owner Centralized Dashboard:
    Monitors all onboarded organisations, total concurrent call load, usage against quotas,
    call outcomes breakdown, and overall system metrics.
    """
    return PlatformAdminService.get_platform_overview(db)


@router.get("/organisations")
def list_organisations_admin(
    current_user = Depends(RequireRole([UserRole.PLATFORM_OWNER.value])),
    db: Session = Depends(get_db)
) -> List[Dict[str, Any]]:
    """List all organisations with usage vs quotas and status."""
    overview = PlatformAdminService.get_platform_overview(db)
    return overview["organisations"]


@router.post("/tenant/{org_id}/toggle-status")
def toggle_tenant_status(
    org_id: str,
    current_user = Depends(RequireRole([UserRole.PLATFORM_OWNER.value])),
    db: Session = Depends(get_db)
):
    """Suspend or re-activate a tenant account immediately."""
    org = OrganisationService.get_organisation_by_id(db, org_id)
    if not org:
        raise ResourceNotFoundException("Organisation")

    org.is_active = not org.is_active
    org.status = "active" if org.is_active else "suspended"
    db.commit()
    db.refresh(org)

    status_str = "Active" if org.is_active else "Suspended"
    return {
        "message": f"Organisation {org.name} is now {status_str}",
        "is_active": org.is_active,
        "status": org.status
    }


@router.post("/organisations/{org_id}/limits", response_model=OrganisationResponse)
def update_organisation_limits(
    org_id: str,
    limits_in: OrganisationLimitsUpdate,
    current_user = Depends(RequireRole([UserRole.PLATFORM_OWNER.value])),
    db: Session = Depends(get_db)
):
    """
    Update tenant limits and quotas:
    - Maximum concurrent calls
    - Monthly AI voice/chat minutes quota
    - Custom quota dictionary
    """
    org = PlatformAdminService.update_organisation_limits(
        db,
        org_id,
        max_concurrent_calls=limits_in.max_concurrent_calls,
        ai_minutes_quota=limits_in.ai_minutes_quota,
        limits=limits_in.limits
    )
    return OrganisationResponse.model_validate(org)


@router.get("/billing", response_model=List[BillingRecordResponse])
def list_billing_records(
    status: Optional[str] = Query(None, description="Filter by payment status (paid, pending, overdue)"),
    period: Optional[str] = Query(None, description="Filter by billing period (YYYY-MM)"),
    org_id: Optional[str] = Query(None, description="Filter by organisation ID"),
    current_user = Depends(RequireRole([UserRole.PLATFORM_OWNER.value])),
    db: Session = Depends(get_db)
):
    """Retrieve billing and usage invoices across all customer organisations."""
    return PlatformAdminService.list_billing_records(db, status=status, period=period, org_id=org_id)


@router.post("/billing/generate", response_model=BillingRecordResponse, status_code=status.HTTP_201_CREATED)
def generate_billing_record(
    req: BillingGenerateRequest,
    current_user = Depends(RequireRole([UserRole.PLATFORM_OWNER.value])),
    db: Session = Depends(get_db)
):
    """Generate a billing invoice for an organisation based on their AI minutes, calls, and chats."""
    record = PlatformAdminService.generate_billing_record(
        db,
        org_id=req.organisation_id,
        billing_period=req.billing_period,
        base_fee=req.base_fee,
        overage_rate=req.overage_rate_per_minute
    )
    # Convert to response dictionary
    org = OrganisationService.get_organisation_by_id(db, record.organisation_id)
    res_dict = {
        "id": record.id,
        "organisation_id": record.organisation_id,
        "organisation_name": org.name if org else "Unknown",
        "invoice_number": record.invoice_number,
        "billing_period": record.billing_period,
        "ai_minutes_consumed": record.ai_minutes_consumed,
        "ai_minutes_quota": record.ai_minutes_quota,
        "calls_processed": record.calls_processed,
        "tickets_logged": record.tickets_logged,
        "chat_sessions": record.chat_sessions,
        "base_fee": record.base_fee,
        "overage_fee": record.overage_fee,
        "total_amount": record.total_amount,
        "currency": record.currency,
        "payment_status": record.payment_status,
        "due_date": record.due_date,
        "paid_at": record.paid_at,
        "created_at": record.created_at
    }
    return BillingRecordResponse(**res_dict)


@router.patch("/billing/{record_id}/status", response_model=BillingRecordResponse)
def update_billing_status(
    record_id: str,
    req: BillingStatusUpdateRequest,
    current_user = Depends(RequireRole([UserRole.PLATFORM_OWNER.value])),
    db: Session = Depends(get_db)
):
    """Update invoice payment status ('paid', 'pending', 'overdue')."""
    record = PlatformAdminService.update_billing_status(db, record_id, req.payment_status)
    org = OrganisationService.get_organisation_by_id(db, record.organisation_id)
    res_dict = {
        "id": record.id,
        "organisation_id": record.organisation_id,
        "organisation_name": org.name if org else "Unknown",
        "invoice_number": record.invoice_number,
        "billing_period": record.billing_period,
        "ai_minutes_consumed": record.ai_minutes_consumed,
        "ai_minutes_quota": record.ai_minutes_quota,
        "calls_processed": record.calls_processed,
        "tickets_logged": record.tickets_logged,
        "chat_sessions": record.chat_sessions,
        "base_fee": record.base_fee,
        "overage_fee": record.overage_fee,
        "total_amount": record.total_amount,
        "currency": record.currency,
        "payment_status": record.payment_status,
        "due_date": record.due_date,
        "paid_at": record.paid_at,
        "created_at": record.created_at
    }
    return BillingRecordResponse(**res_dict)


@router.get("/system-health")
def get_system_health(
    current_user = Depends(RequireRole([UserRole.PLATFORM_OWNER.value])),
    db: Session = Depends(get_db)
):
    """
    Platform Infrastructure & Adapter Health check:
    Reports database latency, vector extension readiness, telephony / WhatsApp / LLM adapters,
    active channels, and system totals.
    """
    return PlatformAdminService.get_system_health(db)
