from typing import Dict, Any, List, Optional
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.dependencies import RequireRole
from app.models.user import UserRole
from app.schemas.organisation import (
    OrganisationResponse,
    OrganisationLimitsUpdate,
    OrganisationAuditLogResponse,
    OrganisationAlertResponse,
    CallSettingsUpdate,
)
from app.schemas.billing import (
    BillingRecordResponse,
    BillingGenerateRequest,
    BillingStatusUpdateRequest,
)
from app.services.platform_admin_service import PlatformAdminService
from app.services.organisation_service import OrganisationService
from app.services.audit_service import OrganisationAuditService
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


@router.get("/organisations/{org_id}/details")
def get_organisation_details(
    org_id: str,
    current_user = Depends(RequireRole([UserRole.PLATFORM_OWNER.value])),
    db: Session = Depends(get_db)
):
    """
    Detailed 360-degree organisation view for Platform Owner.
    Returns KPIs, enabled channels, usage events, staff members, settings, and audit trail.
    """
    return PlatformAdminService.get_organisation_details(db, org_id)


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

    old_status = org.status
    old_active = org.is_active

    org.is_active = not org.is_active
    org.status = "active" if org.is_active else "suspended"
    db.commit()
    db.refresh(org)

    OrganisationAuditService.log_action(
        db, org.id, "status_changed",
        actor_user_id=current_user.id,
        old_value={"status": old_status, "is_active": old_active},
        new_value={"status": org.status, "is_active": org.is_active}
    )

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
    Update tenant limits, services and quotas:
    - Maximum concurrent calls
    - Monthly AI voice/chat minutes quota
    - Enabled services / channels
    - Per-channel limits and overage policy
    """
    org = PlatformAdminService.update_organisation_limits(
        db,
        org_id,
        max_concurrent_calls=limits_in.max_concurrent_calls,
        ai_minutes_quota=limits_in.ai_minutes_quota,
        limits=limits_in.limits,
        enabled_channels=limits_in.enabled_channels,
        monthly_chat_messages_limit=limits_in.monthly_chat_messages_limit,
        monthly_whatsapp_limit=limits_in.monthly_whatsapp_limit,
        monthly_campaign_messages_limit=limits_in.monthly_campaign_messages_limit,
        usage_overage_policy=limits_in.usage_overage_policy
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


@router.get("/audit-logs", response_model=List[OrganisationAuditLogResponse])
def list_audit_logs(
    org_id: Optional[str] = Query(None, description="Filter by organisation ID"),
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    current_user = Depends(RequireRole([UserRole.PLATFORM_OWNER.value])),
    db: Session = Depends(get_db)
):
    """Retrieve audit logs for all organisations or a specific organisation."""
    return PlatformAdminService.get_audit_logs(db, org_id=org_id, limit=limit, offset=offset)


@router.get("/organisations/{org_id}/audit-logs", response_model=List[OrganisationAuditLogResponse])
def get_organisation_audit_logs(
    org_id: str,
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    current_user = Depends(RequireRole([UserRole.PLATFORM_OWNER.value])),
    db: Session = Depends(get_db)
):
    """Retrieve audit logs for a specific organisation."""
    return PlatformAdminService.get_audit_logs(db, org_id=org_id, limit=limit, offset=offset)


@router.get("/alerts", response_model=List[OrganisationAlertResponse])
def list_organisation_alerts(
    org_id: Optional[str] = Query(None, description="Filter by organisation ID"),
    current_user = Depends(RequireRole([UserRole.PLATFORM_OWNER.value])),
    db: Session = Depends(get_db)
):
    """Retrieve active 80% and 100% quota alerts across organisations."""
    return PlatformAdminService.get_active_alerts(db, org_id=org_id)


@router.post("/alerts/{alert_id}/dismiss")
def dismiss_organisation_alert(
    alert_id: str,
    current_user = Depends(RequireRole([UserRole.PLATFORM_OWNER.value])),
    db: Session = Depends(get_db)
):
    """Dismiss a quota alert."""
    from app.models.alert import OrganisationAlert
    alert = db.query(OrganisationAlert).filter(OrganisationAlert.id == alert_id).first()
    if not alert:
        raise ResourceNotFoundException("OrganisationAlert")
    alert.is_dismissed = True
    db.commit()
    return {"message": "Alert dismissed successfully", "id": alert_id}


@router.get("/usage-daily")
def get_daily_usage(
    org_id: Optional[str] = Query(None, description="Filter by organisation ID"),
    month: Optional[str] = Query(None, description="Billing month (YYYY-MM)"),
    current_user = Depends(RequireRole([UserRole.PLATFORM_OWNER.value])),
    db: Session = Depends(get_db)
):
    """Retrieve daily usage events aggregated by channel for the current month."""
    return PlatformAdminService.get_usage_by_day(db, org_id=org_id, month=month)


@router.get("/organisations/{org_id}/call-settings")
def get_organisation_call_settings(
    org_id: str,
    current_user = Depends(RequireRole([UserRole.PLATFORM_OWNER.value])),
    db: Session = Depends(get_db)
):
    """Get per-organisation call settings and holidays."""
    org = OrganisationService.get_organisation_by_id(db, org_id)
    if not org:
        raise ResourceNotFoundException("Organisation")
    return {
        "organisation_id": org.id,
        "name": org.name,
        "call_settings": getattr(org, "call_settings", {}) or {},
        "holidays": getattr(org, "holidays", []) or []
    }


@router.put("/organisations/{org_id}/call-settings")
def update_organisation_call_settings(
    org_id: str,
    payload: CallSettingsUpdate,
    current_user = Depends(RequireRole([UserRole.PLATFORM_OWNER.value])),
    db: Session = Depends(get_db)
):
    """Update per-organisation call settings and holidays."""
    cs_dict = payload.model_dump(exclude_unset=True)
    holidays = cs_dict.pop("holidays", None)
    org = PlatformAdminService.update_call_settings(db, org_id, call_settings=cs_dict, holidays=holidays)
    return {
        "organisation_id": org.id,
        "name": org.name,
        "call_settings": org.call_settings,
        "holidays": org.holidays,
        "message": "Call settings updated successfully."
    }
