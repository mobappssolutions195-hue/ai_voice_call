from typing import Optional
import uuid
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_tenant, RequireRole
from app.core.exceptions import ResourceNotFoundException
from app.core.tenant import scoped_query, set_current_tenant_id
from app.models.campaign import CampaignContact, TenantOptOut
from app.models.customer import Customer, CustomerConsentStatus
from app.models.user import User, UserRole
from app.models.whatsapp_template import WhatsAppTemplate
from app.schemas.whatsapp_template import WhatsAppTemplateCreate, WhatsAppTemplateResponse
from app.services.audit_service import OrganisationAuditService

templates_router = APIRouter()
consents_router = APIRouter()


class TemplateUpdateRequest(BaseModel):
    status: Optional[str] = None
    body: Optional[str] = None
    category: Optional[str] = None


class ConsentToggleRequest(BaseModel):
    phone_number: str = Field(..., min_length=3, max_length=50)
    channel: str = Field(..., min_length=2, max_length=20)
    opted_in: bool
    reason: Optional[str] = None


@templates_router.get("/")
def list_templates(
    current_tenant=Depends(get_current_tenant),
    current_user: User = Depends(RequireRole([UserRole.PLATFORM_OWNER.value, UserRole.ORG_ADMIN.value, UserRole.AGENT.value])),
    db: Session = Depends(get_db),
):
    set_current_tenant_id(current_tenant.id)
    rows = scoped_query(db, WhatsAppTemplate).order_by(WhatsAppTemplate.created_at.desc()).all()
    return [WhatsAppTemplateResponse.model_validate(r) for r in rows]


@templates_router.post("/", response_model=WhatsAppTemplateResponse, status_code=status.HTTP_201_CREATED)
def create_template(
    tpl_in: WhatsAppTemplateCreate,
    current_tenant=Depends(get_current_tenant),
    current_user: User = Depends(RequireRole([UserRole.PLATFORM_OWNER.value, UserRole.ORG_ADMIN.value])),
    db: Session = Depends(get_db),
):
    set_current_tenant_id(current_tenant.id)
    clean_name = tpl_in.name.strip().lower().replace(" ", "_")
    exists = scoped_query(db, WhatsAppTemplate).filter(WhatsAppTemplate.name == clean_name).first()
    if exists:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Template '{clean_name}' already exists.")
    tpl = WhatsAppTemplate(
        id=str(uuid.uuid4()),
        organisation_id=current_tenant.id,
        name=clean_name,
        category=tpl_in.category.upper(),
        status=tpl_in.status.upper(),
        body=tpl_in.body,
        language=tpl_in.language,
    )
    db.add(tpl)
    db.commit()
    db.refresh(tpl)
    OrganisationAuditService.log_action(
        db=db,
        organisation_id=current_tenant.id,
        action="template.created",
        actor_user_id=current_user.id,
        new_value={"entity": "WhatsAppTemplate", "name": tpl.name, "status": tpl.status},
    )
    return WhatsAppTemplateResponse.model_validate(tpl)


@templates_router.patch("/{template_id}", response_model=WhatsAppTemplateResponse)
def update_template(
    template_id: str,
    payload: TemplateUpdateRequest,
    current_tenant=Depends(get_current_tenant),
    current_user: User = Depends(RequireRole([UserRole.PLATFORM_OWNER.value, UserRole.ORG_ADMIN.value])),
    db: Session = Depends(get_db),
):
    set_current_tenant_id(current_tenant.id)
    tpl = scoped_query(db, WhatsAppTemplate).filter(WhatsAppTemplate.id == template_id).first()
    if not tpl:
        raise ResourceNotFoundException("WhatsAppTemplate")
    if payload.status is not None:
        tpl.status = payload.status.upper()
    if payload.body is not None:
        tpl.body = payload.body
    if payload.category is not None:
        tpl.category = payload.category.upper()
    db.commit()
    db.refresh(tpl)
    OrganisationAuditService.log_action(
        db=db,
        organisation_id=current_tenant.id,
        action="template.updated",
        actor_user_id=current_user.id,
        new_value={"entity": "WhatsAppTemplate", "name": tpl.name, "status": tpl.status},
    )
    return WhatsAppTemplateResponse.model_validate(tpl)


@templates_router.delete("/{template_id}")
def delete_template(
    template_id: str,
    current_tenant=Depends(get_current_tenant),
    current_user: User = Depends(RequireRole([UserRole.PLATFORM_OWNER.value, UserRole.ORG_ADMIN.value])),
    db: Session = Depends(get_db),
):
    set_current_tenant_id(current_tenant.id)
    tpl = scoped_query(db, WhatsAppTemplate).filter(WhatsAppTemplate.id == template_id).first()
    if not tpl:
        raise ResourceNotFoundException("WhatsAppTemplate")
    name = tpl.name
    db.delete(tpl)
    db.commit()
    OrganisationAuditService.log_action(
        db=db,
        organisation_id=current_tenant.id,
        action="template.deleted",
        actor_user_id=current_user.id,
        new_value={"entity": "WhatsAppTemplate", "name": name},
    )
    return {"status": "deleted", "id": template_id}


@consents_router.get("/")
def list_consents(
    current_tenant=Depends(get_current_tenant),
    current_user: User = Depends(RequireRole([UserRole.PLATFORM_OWNER.value, UserRole.ORG_ADMIN.value])),
    db: Session = Depends(get_db),
):
    set_current_tenant_id(current_tenant.id)
    customers = scoped_query(db, Customer).all()
    cust_by_id = {c.id: c.full_name for c in customers}
    cust_by_phone = {c.phone: c.full_name for c in customers}
    rows = scoped_query(db, TenantOptOut).order_by(TenantOptOut.created_at.desc()).all()
    return [
        {
            "id": r.id,
            "customer_name": cust_by_id.get(r.customer_id) or cust_by_phone.get(r.phone_number) or r.phone_number,
            "phone_number": r.phone_number,
            "channel": r.channel or "voice",
            "opted_in": bool(r.opted_in),
            "source": r.reason or ("WhatsApp opt-in form" if (r.channel == "whatsapp") else "Phone onboarding"),
            "updated_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rows
    ]


@consents_router.post("/toggle")
def toggle_consent(
    payload: ConsentToggleRequest,
    current_tenant=Depends(get_current_tenant),
    current_user: User = Depends(RequireRole([UserRole.PLATFORM_OWNER.value, UserRole.ORG_ADMIN.value])),
    db: Session = Depends(get_db),
):
    set_current_tenant_id(current_tenant.id)
    ch = payload.channel.lower().strip()
    rec = (
        scoped_query(db, TenantOptOut)
        .filter(TenantOptOut.phone_number == payload.phone_number, TenantOptOut.channel == ch)
        .first()
    )
    cust = scoped_query(db, Customer).filter(Customer.phone == payload.phone_number).first()
    if not rec:
        rec = TenantOptOut(
            id=str(uuid.uuid4()),
            organisation_id=current_tenant.id,
            phone_number=payload.phone_number,
            channel=ch,
            opted_in=payload.opted_in,
            customer_id=cust.id if cust else None,
            updated_by=current_user.full_name,
            reason=payload.reason or ("Admin opted in" if payload.opted_in else "Admin opted out"),
        )
        db.add(rec)
    else:
        rec.opted_in = payload.opted_in
        rec.updated_by = current_user.full_name
        if payload.reason:
            rec.reason = payload.reason

    # Sync Customer aggregate consent status cleanly
    if cust:
        cust.consent_status = CustomerConsentStatus.AVAILABLE.value if payload.opted_in else CustomerConsentStatus.BLOCKED.value

    # Sync pending campaign contacts for this phone number
    pending_contacts = (
        scoped_query(db, CampaignContact)
        .filter(CampaignContact.phone_number == payload.phone_number)
        .all()
    )
    for cc in pending_contacts:
        cc.has_opted_out = not payload.opted_in
        cc.consent_given = payload.opted_in

    db.commit()
    db.refresh(rec)
    OrganisationAuditService.log_action(
        db=db,
        organisation_id=current_tenant.id,
        action="consent.updated",
        actor_user_id=current_user.id,
        new_value={"entity": "Consent", "phone": payload.phone_number, "channel": ch, "opted_in": payload.opted_in},
    )
    return {
        "id": rec.id,
        "phone_number": rec.phone_number,
        "channel": rec.channel,
        "opted_in": rec.opted_in,
    }

