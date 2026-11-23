import uuid
from typing import List, Optional
from sqlalchemy.orm import Session
from app.models.organisation import Organisation, OrganisationStatus
from app.schemas.organisation import (
    OrganisationCreate,
    OrganisationUpdate,
    OrganisationOnboardRequest,
)
from app.core.exceptions import ResourceNotFoundException


class OrganisationService:
    @staticmethod
    def create_organisation(db: Session, org_in: OrganisationCreate) -> Organisation:
        status_val = org_in.status if org_in.status in [s.value for s in OrganisationStatus] else OrganisationStatus.ACTIVE.value
        is_active = (status_val == OrganisationStatus.ACTIVE.value)

        limits_data = org_in.limits or {
            "max_concurrent_calls": org_in.max_concurrent_calls,
            "ai_minutes_quota": org_in.ai_minutes_quota
        }

        from app.core.config import settings

        org = Organisation(
            id=str(uuid.uuid4()),
            name=org_in.name,
            slug=org_in.slug.lower().strip(),
            status=status_val,
            is_active=is_active,
            timezone=getattr(org_in, "timezone", None) or settings.DEFAULT_TIMEZONE,
            branding=org_in.branding,
            business_hours=org_in.business_hours,
            phone_numbers=org_in.phone_numbers,
            languages=org_in.languages,
            ai_voice_id=org_in.ai_voice_id,
            limits=limits_data,
            max_concurrent_calls=limits_data.get("max_concurrent_calls", org_in.max_concurrent_calls),
            ai_minutes_quota=limits_data.get("ai_minutes_quota", org_in.ai_minutes_quota),
            ai_minutes_used=0
        )
        db.add(org)
        db.commit()
        db.refresh(org)
        return org

    @staticmethod
    def onboard_organisation(db: Session, req: OrganisationOnboardRequest):
        """
        Creates an organisation, its first company admin (with must_change_password=True),
        default departments, and default categories inside a SINGLE database transaction.
        Rolls back completely if any step fails.
        """
        from app.models.department import Department
        from app.models.user import User, UserRole
        from app.models.knowledge_base import KBCategory
        from app.core.security import get_password_hash
        from fastapi import HTTPException, status

        clean_slug = req.slug.lower().strip()
        existing_slug = db.query(Organisation).filter(Organisation.slug == clean_slug).first()
        if existing_slug:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Company slug '{clean_slug}' is already taken. Please choose another."
            )

        existing_name = db.query(Organisation).filter(Organisation.name == req.name.strip()).first()
        if existing_name:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Organisation name '{req.name}' is already registered."
            )

        existing_user = db.query(User).filter(User.email == req.admin_email.lower().strip()).first()
        if existing_user:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"User email '{req.admin_email}' is already in use."
            )

        try:
            branding_data = {
                "logo_url": req.logo_url,
                "primary_color": req.primary_color or "#2563eb",
                "greeting_message": req.greeting_text or f"Welcome to {req.name}. How can we assist you today?",
            }
            limits_data = {
                "max_concurrent_calls": req.max_concurrent_calls,
                "ai_minutes_quota": req.ai_minutes_quota,
                "daily_messaging_limit": req.daily_messaging_limit
            }

            org_id = str(uuid.uuid4())
            org = Organisation(
                id=org_id,
                name=req.name.strip(),
                slug=clean_slug,
                status=OrganisationStatus.ACTIVE.value,
                is_active=True,
                timezone=req.timezone or "Asia/Kolkata",
                branding=branding_data,
                business_hours=req.business_hours or {"mon_fri": "09:00-18:00"},
                phone_numbers=req.phone_numbers or [],
                languages=req.languages or ["en"],
                ai_voice_id=req.ai_voice_id or "aura-asteria-en",
                limits=limits_data,
                max_concurrent_calls=req.max_concurrent_calls,
                ai_minutes_quota=req.ai_minutes_quota,
                ai_minutes_used=0
            )
            db.add(org)
            db.flush()

            # Default departments
            dept_support = Department(
                id=str(uuid.uuid4()),
                organisation_id=org_id,
                name="Customer Support",
                description="General customer service and inquiries"
            )
            dept_tech = Department(
                id=str(uuid.uuid4()),
                organisation_id=org_id,
                name="Technical Support",
                description="Technical troubleshooting and operations"
            )
            dept_billing = Department(
                id=str(uuid.uuid4()),
                organisation_id=org_id,
                name="Billing & Accounts",
                description="Payments, invoices and account inquiries"
            )
            db.add_all([dept_support, dept_tech, dept_billing])
            db.flush()

            # Default ticket / KB categories
            cat_gen = KBCategory(
                id=str(uuid.uuid4()),
                organisation_id=org_id,
                name="General Inquiries",
                slug=f"general-{clean_slug[:20]}",
                description="General frequently asked questions"
            )
            cat_tech = KBCategory(
                id=str(uuid.uuid4()),
                organisation_id=org_id,
                name="Technical & Services",
                slug=f"technical-{clean_slug[:20]}",
                description="Service information and troubleshooting"
            )
            cat_bill = KBCategory(
                id=str(uuid.uuid4()),
                organisation_id=org_id,
                name="Billing & Policies",
                slug=f"billing-{clean_slug[:20]}",
                description="Pricing, invoices and refund policies"
            )
            db.add_all([cat_gen, cat_tech, cat_bill])
            db.flush()

            # First company admin (must_change_password=True)
            admin_user = User(
                id=str(uuid.uuid4()),
                email=req.admin_email.lower().strip(),
                hashed_password=get_password_hash(req.admin_password),
                full_name=req.admin_full_name.strip(),
                role=UserRole.ORG_ADMIN.value,
                is_active=True,
                must_change_password=True,
                organisation_id=org_id,
                department_id=dept_support.id
            )
            db.add(admin_user)
            db.flush()

            db.commit()
            db.refresh(org)
            db.refresh(admin_user)

            return {
                "organisation": org,
                "admin_user": {
                    "id": admin_user.id,
                    "email": admin_user.email,
                    "full_name": admin_user.full_name,
                    "role": admin_user.role,
                    "must_change_password": admin_user.must_change_password
                },
                "login_url": f"/c/{org.slug}/login",
                "message": f"Organisation '{org.name}' successfully onboarded with default departments and admin account."
            }
        except Exception as e:
            db.rollback()
            raise e

    @staticmethod
    def get_organisation_by_id(db: Session, org_id: str) -> Optional[Organisation]:
        return db.query(Organisation).filter(Organisation.id == org_id).first()

    @staticmethod
    def get_organisation_by_slug(db: Session, slug: str) -> Optional[Organisation]:
        return db.query(Organisation).filter(Organisation.slug == slug.lower().strip()).first()

    @staticmethod
    def list_organisations(db: Session, skip: int = 0, limit: int = 100) -> List[Organisation]:
        return db.query(Organisation).offset(skip).limit(limit).all()

    @staticmethod
    def update_organisation(db: Session, org_id: str, update_in: OrganisationUpdate) -> Optional[Organisation]:
        org = OrganisationService.get_organisation_by_id(db, org_id)
        if not org:
            return None

        update_data = update_in.model_dump(exclude_unset=True)
        for field, value in update_data.items():
            setattr(org, field, value)

        db.commit()
        db.refresh(org)
        return org

    @staticmethod
    def set_organisation_status(db: Session, org_id: str, status_str: str) -> Optional[Organisation]:
        org = OrganisationService.get_organisation_by_id(db, org_id)
        if not org:
            return None
        org.status = status_str
        org.is_active = (status_str == OrganisationStatus.ACTIVE.value)
        db.commit()
        db.refresh(org)
        return org

    @staticmethod
    def activate_organisation(db: Session, org_id: str) -> Organisation:
        org = OrganisationService.set_organisation_status(db, org_id, OrganisationStatus.ACTIVE.value)
        if not org:
            raise ResourceNotFoundException("Organisation not found")
        return org

    @staticmethod
    def suspend_organisation(db: Session, org_id: str) -> Organisation:
        org = OrganisationService.set_organisation_status(db, org_id, OrganisationStatus.SUSPENDED.value)
        if not org:
            raise ResourceNotFoundException("Organisation not found")
        return org
