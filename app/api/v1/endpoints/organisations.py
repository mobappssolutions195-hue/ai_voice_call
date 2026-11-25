from typing import List, Dict, Any, Optional
from fastapi import APIRouter, Depends, status, HTTPException
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.dependencies import get_current_user, get_current_tenant, RequireRole
from app.models.user import User, UserRole
from app.models.organisation import Organisation
from app.models.department import Department
from app.models.knowledge_base import Document, FAQItem
from app.schemas.organisation import (
    OrganisationCreate,
    OrganisationUpdate,
    OrganisationResponse,
    OrganisationStatusResponse,
    OrganisationOnboardRequest,
    OrganisationOnboardResponse,
    CallSettingsUpdate,
)
from app.services.organisation_service import OrganisationService
from app.services.platform_admin_service import PlatformAdminService
from app.core.exceptions import ResourceNotFoundException

router = APIRouter()


@router.get("/me/checklist")
def get_organisation_setup_checklist(
    current_user: User = Depends(RequireRole([UserRole.PLATFORM_OWNER.value, UserRole.ORG_ADMIN.value, UserRole.SUPERVISOR.value])),
    current_tenant = Depends(get_current_tenant),
    db: Session = Depends(get_db)
):
    """
    Get setup checklist state for the current organisation.
    Saved in the database per company (setup_checklist JSON column).
    Items tick automatically when the action is done and link to their screen.
    Steps for disabled services (e.g., greeting for chat-only) are not shown.
    """
    org = db.query(Organisation).filter(Organisation.id == current_tenant.id).first()
    if not org:
        raise ResourceNotFoundException("Organisation")

    saved_checklist = dict(org.setup_checklist or {})
    channels = org.enabled_channels or []
    has_voice = "voice" in channels

    # 1. Add departments: auto-ticks if departments exist
    dept_count = db.query(Department).filter(Department.organisation_id == org.id).count()
    dept_completed = bool(saved_checklist.get("departments")) or (dept_count > 0)

    # 2. Add staff: auto-ticks if staff members were added (> 1 user in org, or explicitly marked)
    user_count = db.query(User).filter(User.organisation_id == org.id).count()
    staff_completed = bool(saved_checklist.get("staff")) or (user_count > 1)

    # 3. Set greeting and business hours: only for voice-enabled organisations
    greeting_completed = False
    if has_voice:
        call_settings = org.call_settings or {}
        has_custom_greeting = bool(call_settings.get("greeting_text") or call_settings.get("transfer_number"))
        has_custom_hours = bool(org.business_hours)
        greeting_completed = bool(saved_checklist.get("greeting_hours")) or has_custom_greeting or has_custom_hours

    # 4. Upload knowledge base: auto-ticks if documents or FAQs exist
    doc_count = db.query(Document).filter(Document.organisation_id == org.id).count()
    faq_count = db.query(FAQItem).filter(FAQItem.organisation_id == org.id).count()
    kb_completed = bool(saved_checklist.get("knowledge_base")) or (doc_count > 0 or faq_count > 0)

    # Update database record if changed
    computed = {
        "departments": dept_completed,
        "staff": staff_completed,
        "knowledge_base": kb_completed,
    }
    if has_voice:
        computed["greeting_hours"] = greeting_completed

    changed = False
    for k, v in computed.items():
        if saved_checklist.get(k) != v:
            saved_checklist[k] = v
            changed = True

    if changed:
        org.setup_checklist = saved_checklist
        db.commit()
        db.refresh(org)

    # Build checklist items list
    items = [
        {
            "id": "departments",
            "title": "Add departments",
            "completed": dept_completed,
            "url": "/agent-workspace#departments",
            "description": "Organise staff into support or service units."
        },
        {
            "id": "staff",
            "title": "Add staff",
            "completed": staff_completed,
            "url": "/agent-workspace#team",
            "description": "Invite supervisors and agents to handle interactions."
        }
    ]

    if has_voice:
        items.append({
            "id": "greeting_hours",
            "title": "Set greeting and business hours",
            "completed": greeting_completed,
            "url": "/agent-workspace#settings",
            "description": "Configure AI telephone greeting and operating schedule."
        })

    items.append({
        "id": "knowledge_base",
        "title": "Upload knowledge base",
        "completed": kb_completed,
        "url": "/agent-workspace#kb",
        "description": "Provide training documents, articles or FAQ guides."
    })

    return {
        "organisation_id": org.id,
        "organisation_name": org.name,
        "enabled_channels": channels,
        "checklist": saved_checklist,
        "items": items,
        "all_completed": all(item["completed"] for item in items)
    }


@router.post("/me/checklist/{step_id}/complete")
def complete_checklist_step(
    step_id: str,
    current_user: User = Depends(RequireRole([UserRole.PLATFORM_OWNER.value, UserRole.ORG_ADMIN.value])),
    current_tenant = Depends(get_current_tenant),
    db: Session = Depends(get_db)
):
    """Manually mark a checklist step as completed."""
    org = db.query(Organisation).filter(Organisation.id == current_tenant.id).first()
    if not org:
        raise ResourceNotFoundException("Organisation")

    saved_checklist = dict(org.setup_checklist or {})
    saved_checklist[step_id] = True
    org.setup_checklist = saved_checklist
    db.commit()
    return {"message": f"Step '{step_id}' marked as completed.", "checklist": org.setup_checklist}


@router.get("/call-settings")
def get_current_org_call_settings(
    current_user: User = Depends(RequireRole([UserRole.ORG_ADMIN.value, UserRole.SUPERVISOR.value, UserRole.PLATFORM_OWNER.value])),
    current_tenant = Depends(get_current_tenant),
    db: Session = Depends(get_db)
):
    """Retrieve call settings and holidays for the current organisation."""
    return {
        "organisation_id": current_tenant.id,
        "name": current_tenant.name,
        "call_settings": getattr(current_tenant, "call_settings", {}) or {},
        "holidays": getattr(current_tenant, "holidays", []) or []
    }


@router.put("/call-settings")
def update_current_org_call_settings(
    payload: CallSettingsUpdate,
    current_user: User = Depends(RequireRole([UserRole.ORG_ADMIN.value, UserRole.PLATFORM_OWNER.value])),
    current_tenant = Depends(get_current_tenant),
    db: Session = Depends(get_db)
):
    """Update call settings and holidays for the current organisation."""
    cs_dict = payload.model_dump(exclude_unset=True)
    holidays = cs_dict.pop("holidays", None)
    org = PlatformAdminService.update_call_settings(db, current_tenant.id, call_settings=cs_dict, holidays=holidays)
    return {
        "organisation_id": org.id,
        "name": org.name,
        "call_settings": org.call_settings,
        "holidays": org.holidays,
        "message": "Call settings updated successfully."
    }


@router.get("/", response_model=List[OrganisationResponse])
def list_organisations(
    skip: int = 0,
    limit: int = 100,
    current_user: User = Depends(RequireRole([UserRole.PLATFORM_OWNER.value])),
    db: Session = Depends(get_db)
):
    """List all onboarded organisations (Platform Owner only)."""
    orgs = OrganisationService.list_organisations(db, skip=skip, limit=limit)
    return [OrganisationResponse.model_validate(o) for o in orgs]


@router.post("/", response_model=OrganisationResponse, status_code=status.HTTP_201_CREATED)
def create_organisation(
    org_in: OrganisationCreate,
    current_user: User = Depends(RequireRole([UserRole.PLATFORM_OWNER.value])),
    db: Session = Depends(get_db)
):
    """
    Onboard a new organisation without application code changes.
    Sets branding, business hours, languages, and concurrency/minutes limits.
    """
    org = OrganisationService.create_organisation(db, org_in)
    return OrganisationResponse.model_validate(org)


@router.post("/onboard", response_model=OrganisationOnboardResponse, status_code=status.HTTP_201_CREATED)
def onboard_organisation_wizard(
    req: OrganisationOnboardRequest,
    current_user: User = Depends(RequireRole([UserRole.PLATFORM_OWNER.value])),
    db: Session = Depends(get_db)
):
    """
    4-step Onboarding Wizard endpoint for Platform Owners.
    Creates organisation, admin with must_change_password=True, default departments,
    and default categories in a single transaction.
    """
    res = OrganisationService.onboard_organisation(db, req)
    return OrganisationOnboardResponse(
        organisation=OrganisationResponse.model_validate(res["organisation"]),
        admin_user=res["admin_user"],
        login_url=res["login_url"],
        message=res["message"]
    )


@router.get("/{org_id}", response_model=OrganisationResponse)
def get_organisation(
    org_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Retrieve details for a specific organisation."""
    # Ensure tenant isolation: non-platform owners can only view their own organisation
    if current_user.role != UserRole.PLATFORM_OWNER.value and current_user.organisation_id != org_id:
        raise ResourceNotFoundException("Organisation")

    org = OrganisationService.get_organisation_by_id(db, org_id)
    if not org:
        raise ResourceNotFoundException("Organisation")
    return OrganisationResponse.model_validate(org)


@router.patch("/{org_id}", response_model=OrganisationResponse)
def update_organisation(
    org_id: str,
    update_in: OrganisationUpdate,
    current_user: User = Depends(RequireRole([UserRole.PLATFORM_OWNER.value, UserRole.ORG_ADMIN.value])),
    db: Session = Depends(get_db)
):
    """Update organisation configuration, branding, business hours, and quotas."""
    if current_user.role != UserRole.PLATFORM_OWNER.value and current_user.organisation_id != org_id:
        raise ResourceNotFoundException("Organisation")

    # Org admin cannot enable a service the owner has not enabled
    if current_user.role != UserRole.PLATFORM_OWNER.value and update_in.enabled_channels is not None:
        existing_org = OrganisationService.get_organisation_by_id(db, org_id)
        if not existing_org:
            raise ResourceNotFoundException("Organisation")
        owner_allowed = set(existing_org.enabled_channels or [])
        requested = set(update_in.enabled_channels)
        if not requested.issubset(owner_allowed):
            from fastapi import HTTPException
            disallowed = list(requested - owner_allowed)
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Org Admin cannot enable services not granted by the Platform Owner: {', '.join(disallowed)}"
            )

    org = OrganisationService.update_organisation(db, org_id, update_in)
    return OrganisationResponse.model_validate(org)


@router.post("/{org_id}/activate", response_model=OrganisationStatusResponse)
def activate_organisation(
    org_id: str,
    current_user: User = Depends(RequireRole([UserRole.PLATFORM_OWNER.value])),
    db: Session = Depends(get_db)
):
    """
    Platform Owner Endpoint: Activate an organisation without code changes.
    Unlocks platform usage and enables staff logins.
    """
    org = OrganisationService.activate_organisation(db, org_id)
    return OrganisationStatusResponse(
        id=org.id,
        name=org.name,
        status=org.status,
        is_active=org.is_active,
        message=f"Organisation '{org.name}' has been activated successfully."
    )


@router.post("/{org_id}/suspend", response_model=OrganisationStatusResponse)
def suspend_organisation(
    org_id: str,
    current_user: User = Depends(RequireRole([UserRole.PLATFORM_OWNER.value])),
    db: Session = Depends(get_db)
):
    """
    Platform Owner Endpoint: Suspend an organisation immediately without code changes.
    Blocks inbound traffic and prevents non-owner logins.
    """
    org = OrganisationService.suspend_organisation(db, org_id)
    return OrganisationStatusResponse(
        id=org.id,
        name=org.name,
        status=org.status,
        is_active=org.is_active,
        message=f"Organisation '{org.name}' has been suspended immediately."
    )
