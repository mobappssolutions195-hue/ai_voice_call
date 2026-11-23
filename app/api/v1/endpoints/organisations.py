from typing import List
from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.dependencies import get_current_user, get_current_tenant, RequireRole
from app.models.user import User, UserRole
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
