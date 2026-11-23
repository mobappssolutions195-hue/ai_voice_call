"""
Public (unauthenticated) endpoints - exposes ONLY safe, non-internal data.
"""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Optional

from app.core.database import get_db
from app.models.organisation import Organisation, OrganisationStatus

router = APIRouter()


class OrgBrandingResponse(BaseModel):
    name: str
    logo_url: Optional[str] = None
    primary_color: Optional[str] = None
    demo_mode: bool = False


@router.get("/config")
def get_public_config():
    """Returns public runtime configuration."""
    from app.core.config import settings
    return {"demo_mode": settings.DEMO_MODE}


@router.get(
    "/organisations/{slug}/branding",
    response_model=OrgBrandingResponse,
    summary="Get public branding for a company login page",
    description=(
        "Returns ONLY name, logo_url, primary_color. "
        "Returns 404 for unknown or suspended organisations. "
        "No internal data is ever exposed."
    ),
)
def get_org_branding(slug: str, db: Session = Depends(get_db)):
    org = db.query(Organisation).filter(Organisation.slug == slug).first()
    if not org:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Organisation not found")
    if not org.is_active or org.status == OrganisationStatus.SUSPENDED.value:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Organisation not found")

    from app.core.config import settings
    branding = org.branding or {}
    return OrgBrandingResponse(
        name=org.name,
        logo_url=branding.get("logo_url"),
        primary_color=branding.get("primary_color") or branding.get("primaryColor"),
        demo_mode=settings.DEMO_MODE,
    )

