"""
Public (unauthenticated) endpoints - exposes ONLY safe, non-internal data.
"""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Optional, List
from sqlalchemy import or_, func
from app.core.config import settings

from app.core.database import get_db
from app.models.organisation import Organisation, OrganisationStatus

router = APIRouter()


class OrgBrandingResponse(BaseModel):
    name: str
    logo_url: Optional[str] = None
    primary_color: Optional[str] = None
    demo_mode: bool = False


class PublicOrganisationCard(BaseModel):
    name: str
    slug: str
    colour: Optional[str] = None
    logo: Optional[str] = None


@router.get("/config")
def get_public_config():
    """Returns public runtime configuration."""
    return {
        "demo_mode": settings.DEMO_MODE,
        "public_company_directory": settings.PUBLIC_COMPANY_DIRECTORY,
    }


@router.get(
    "/organisations",
    response_model=List[PublicOrganisationCard],
    summary="List active companies for the public directory",
    description="Returns active companies only, sorted by name, exposing only name, slug, colour, logo.",
)
def list_public_organisations(db: Session = Depends(get_db)):
    if not settings.PUBLIC_COMPANY_DIRECTORY:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Public company directory is disabled."
        )

    orgs = (
        db.query(Organisation)
        .filter(
            Organisation.is_active == True,
            Organisation.status != OrganisationStatus.SUSPENDED.value,
        )
        .order_by(Organisation.name.asc())
        .all()
    )

    result = []
    for o in orgs:
        branding = o.branding or {}
        col = branding.get("primary_color") or branding.get("primaryColor") or branding.get("colour") or "#2563eb"
        lg = branding.get("logo_url") or branding.get("logo")
        result.append(
            PublicOrganisationCard(
                name=o.name,
                slug=o.slug,
                colour=col,
                logo=lg,
            )
        )
    return result


@router.get(
    "/organisations/{slug}/branding",
    response_model=OrgBrandingResponse,
    summary="Get public branding for a company login page",
    description=(
        "Returns ONLY name, logo_url, primary_color. "
        "Accepts company slug OR name, case-insensitive, with spaces turned to hyphens. "
        "Returns 404 with standard message for unknown or suspended organisations. "
        "No internal data is ever exposed."
    ),
)
def get_org_branding(slug: str, db: Session = Depends(get_db)):
    # 1. Trim spaces and turn spaces into hyphens, lowercase
    raw_clean = slug.strip()
    slug_key = raw_clean.replace(" ", "-").lower()

    # Look up by slug or exact name (case-insensitive) or slugified name
    org = (
        db.query(Organisation)
        .filter(
            or_(
                Organisation.slug.ilike(slug_key),
                Organisation.name.ilike(raw_clean),
                Organisation.name.ilike(slug_key),
                func.replace(func.lower(Organisation.name), " ", "-") == slug_key,
            )
        )
        .first()
    )

    not_found_detail = "No company with this code. Check the code your platform owner gave you."

    if not org:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=not_found_detail)
    # Never reveal that a company exists but is suspended
    if not org.is_active or org.status == OrganisationStatus.SUSPENDED.value:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=not_found_detail)

    branding = org.branding or {}
    return OrgBrandingResponse(
        name=org.name,
        logo_url=branding.get("logo_url") or branding.get("logo"),
        primary_color=branding.get("primary_color") or branding.get("primaryColor") or branding.get("colour"),
        demo_mode=settings.DEMO_MODE,
    )

