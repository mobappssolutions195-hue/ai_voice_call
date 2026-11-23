from typing import List
from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.dependencies import get_current_user, RequireRole
from app.models.user import User, UserRole
from app.schemas.organisation import (
    OrganisationCreate,
    OrganisationUpdate,
    OrganisationResponse,
    OrganisationStatusResponse,
    OrganisationOnboardRequest,
    OrganisationOnboardResponse,
)
from app.services.organisation_service import OrganisationService
from app.core.exceptions import ResourceNotFoundException

router = APIRouter()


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
