from typing import List, Optional
from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.dependencies import get_current_tenant, RequireRole
from app.models.user import UserRole
from app.schemas.campaign import (
    CampaignCreate,
    CampaignResponse,
    CampaignTriggerRequest,
    CampaignTriggerResponse,
    OptOutRequest,
)
from app.services.campaign_service import CampaignService

router = APIRouter()


@router.post("/", response_model=CampaignResponse, status_code=status.HTTP_201_CREATED)
def create_campaign(
    campaign_in: CampaignCreate,
    current_tenant = Depends(get_current_tenant),
    current_user = Depends(RequireRole([UserRole.PLATFORM_OWNER.value, UserRole.ORG_ADMIN.value, UserRole.SUPERVISOR.value])),
    db: Session = Depends(get_db)
):
    """
    Schedule or prepare an outbound consented voice or WhatsApp campaign.
    Enforces opt-out/consent checking, daily limits, calling hours, and retry rules.
    """
    campaign = CampaignService.create_campaign(db, current_tenant.id, campaign_in)
    return CampaignResponse.model_validate(campaign)


@router.get("/", response_model=List[CampaignResponse])
def list_campaigns(
    current_tenant = Depends(get_current_tenant),
    db: Session = Depends(get_db)
):
    """List all campaigns for the authenticated tenant."""
    campaigns = CampaignService.list_campaigns(db, current_tenant.id)
    return [CampaignResponse.model_validate(c) for c in campaigns]


@router.post("/{campaign_id}/trigger", response_model=CampaignTriggerResponse)
def trigger_campaign(
    campaign_id: str,
    trigger_req: Optional[CampaignTriggerRequest] = None,
    current_tenant = Depends(get_current_tenant),
    current_user = Depends(RequireRole([UserRole.PLATFORM_OWNER.value, UserRole.ORG_ADMIN.value, UserRole.SUPERVISOR.value])),
    db: Session = Depends(get_db)
):
    """
    Execute campaign batch dispatch:
    - Opted-out contacts are NEVER contacted (strictly skipped).
    - Checks TCPA calling hours (unless force_dispatch=True).
    - Enforces campaign daily limits.
    - Handles retry rules on failed contacts.
    """
    return CampaignService.trigger_campaign(db, current_tenant.id, campaign_id, trigger_req)


@router.post("/opt-out")
def register_customer_opt_out(
    opt_out_in: OptOutRequest,
    current_tenant = Depends(get_current_tenant),
    db: Session = Depends(get_db)
):
    """
    Register an opt-out / DNC request for a phone number:
    Ensures this number is immediately blacklisted from all future campaigns for this tenant.
    """
    res = CampaignService.register_opt_out(db, current_tenant.id, opt_out_in)
    return {
        "status": "opted_out",
        "phone_number": res.phone_number,
        "reason": res.reason,
        "message": "Contact added to Tenant DNC Registry. Will never be contacted again."
    }
