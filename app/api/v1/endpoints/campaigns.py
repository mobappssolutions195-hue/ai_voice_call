import uuid
from typing import List, Optional
from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.dependencies import get_current_tenant, RequireRole
from app.core.exceptions import ResourceNotFoundException
from app.core.tenant import scoped_query, set_current_tenant_id
from app.models.campaign import Campaign, CampaignContact, ContactStatus, TenantOptOut
from app.models.user import UserRole
from app.schemas.campaign import (
    CampaignCreate,
    CampaignResponse,
    CampaignTriggerRequest,
    CampaignTriggerResponse,
    ContactInput,
    OptOutRequest,
)
from app.services.audit_service import OrganisationAuditService
from app.services.campaign_service import CampaignService

router = APIRouter()


@router.post("/", response_model=CampaignResponse, status_code=status.HTTP_201_CREATED)
def create_campaign(
    campaign_in: CampaignCreate,
    current_tenant = Depends(get_current_tenant),
    current_user = Depends(RequireRole([UserRole.PLATFORM_OWNER.value, UserRole.ORG_ADMIN.value])),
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
    current_user = Depends(RequireRole([UserRole.PLATFORM_OWNER.value, UserRole.ORG_ADMIN.value])),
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
    current_user = Depends(RequireRole([UserRole.PLATFORM_OWNER.value, UserRole.ORG_ADMIN.value])),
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


@router.post("/{campaign_id}/contacts", response_model=CampaignResponse)
def add_campaign_contacts(
    campaign_id: str,
    contacts: List[ContactInput],
    current_tenant = Depends(get_current_tenant),
    current_user = Depends(RequireRole([UserRole.PLATFORM_OWNER.value, UserRole.ORG_ADMIN.value])),
    db: Session = Depends(get_db),
):
    """Append contacts to an existing campaign while checking tenant opt-outs."""
    set_current_tenant_id(current_tenant.id)
    camp = scoped_query(db, Campaign).filter(Campaign.id == campaign_id).first()
    if not camp:
        raise ResourceNotFoundException("Campaign")

    opt_outs = {
        r.phone_number
        for r in scoped_query(db, TenantOptOut).filter(TenantOptOut.opted_in == False).all()
    }
    existing_phones = {c.phone_number for c in (camp.contacts or [])}
    added = 0
    for c in contacts:
        if c.phone_number in existing_phones:
            continue
        is_opted_out = c.has_opted_out or (c.phone_number in opt_outs) or (not c.consent_given)
        db.add(CampaignContact(
            id=str(uuid.uuid4()),
            organisation_id=current_tenant.id,
            campaign_id=camp.id,
            phone_number=c.phone_number,
            contact_name=c.contact_name,
            email=c.email,
            has_opted_out=is_opted_out,
            consent_given=c.consent_given and not is_opted_out,
            status=ContactStatus.SKIPPED_OPT_OUT.value if is_opted_out else ContactStatus.PENDING.value,
            outcome_notes="Pre-screened opt-out" if is_opted_out else None,
        ))
        if is_opted_out:
            camp.opted_out_contacts += 1
        added += 1
    camp.total_contacts += added
    db.commit()
    db.refresh(camp)
    OrganisationAuditService.log_action(
        db=db,
        organisation_id=current_tenant.id,
        action="campaign.contacts_added",
        actor_user_id=current_user.id,
        new_value={"entity": "Campaign", "name": camp.name, "added": added},
    )
    return CampaignResponse.model_validate(camp)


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
