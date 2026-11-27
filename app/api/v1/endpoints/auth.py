from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.security import create_access_token, verify_password, get_password_hash
from app.core.dependencies import get_current_user, get_current_tenant, RequireRole
from app.models.user import User, UserRole
from app.models.organisation import Organisation, OrganisationStatus
from app.schemas.user import (
    LoginRequest,
    TokenResponse,
    UserResponse,
    InviteUserRequest,
    ChangePasswordRequest,
)
from app.services.auth_service import AuthService
from app.core.exceptions import AuthenticationFailedException, TenantAccessDeniedException
from app.core.rate_limiter import login_rate_limiter

router = APIRouter()


@router.post("/login", response_model=TokenResponse)
async def login(
    request: Request,
    db: Session = Depends(get_db)
):
    """
    OAuth2 compatible token login supporting form-urlencoded and JSON payloads.

    Optional extra fields:
    - ``org_slug``: when set the user must belong to that organisation;
      platform_owner is rejected; users of other orgs are rejected;
      unknown / suspended org returns 403.
    - ``portal``: when set to ``platform`` only platform_owner is allowed.
    """
    content_type = request.headers.get("content-type", "")
    username = None
    password = None
    org_slug = None
    portal = None

    if "application/json" in content_type:
        try:
            body = await request.json()
            username = body.get("username") or body.get("email")
            password = body.get("password")
            org_slug = body.get("org_slug")
            portal = body.get("portal")
        except Exception:
            pass
    else:
        try:
            form = await request.form()
            username = form.get("username") or form.get("email")
            password = form.get("password")
            org_slug = form.get("org_slug")
            portal = form.get("portal")
        except Exception:
            pass

    from fastapi import HTTPException

    rate_limit_key = (username or "").lower().strip()
    login_rate_limiter.check_lockout(rate_limit_key)

    if not username or not password:
        login_rate_limiter.record_failure(rate_limit_key)
        raise AuthenticationFailedException("Invalid email or password")

    user = AuthService.authenticate_user(db, username, password)
    if not user:
        login_rate_limiter.record_failure(rate_limit_key)
        raise AuthenticationFailedException("Invalid email or password")

    if not user.is_active:
        raise AuthenticationFailedException("User account is deactivated")

    # ── portal=platform: only platform_owner may log in here ─────────────────
    if portal == "platform":
        if user.role != UserRole.PLATFORM_OWNER.value:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="This portal is for Platform Owners only."
            )

    # ── org_slug check ────────────────────────────────────────────────────────
    if org_slug:
        # platform_owner is not allowed on a company portal
        if user.role == UserRole.PLATFORM_OWNER.value:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Platform owners must use the platform login, not a company portal."
            )

        # Resolve the organisation from slug
        org = db.query(Organisation).filter(Organisation.slug == org_slug).first()
        if not org or not org.is_active or org.status == OrganisationStatus.SUSPENDED.value:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="This account is unavailable."
            )

        # User must belong to this specific organisation
        if user.organisation_id != org.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="This account is unavailable."
            )

    # ── Suspended org check for all non-owner logins ──────────────────────────
    if user.role != UserRole.PLATFORM_OWNER.value and user.organisation_id:
        org = db.query(Organisation).filter(Organisation.id == user.organisation_id).first()
        if org and (not org.is_active or org.status == OrganisationStatus.SUSPENDED.value):
            raise TenantAccessDeniedException(f"Organisation '{org.name}' is suspended. Access blocked.")

    # Authentication succeeded - clear failed attempts
    login_rate_limiter.record_success(rate_limit_key)

    access_token = create_access_token(
        subject=user.id,
        role=user.role,
        organisation_id=user.organisation_id
    )
    return TokenResponse(
        access_token=access_token,
        token_type="bearer",
        user=UserResponse.model_validate(user)
    )


@router.post("/demo-login", response_model=TokenResponse)
async def demo_login(
    request: Request,
    db: Session = Depends(get_db)
):
    """
    One-click demo persona login (DEMO_MODE=true only).
    - Never issues tokens for platform_owner (403).
    - Only allows users whose organisation is active and has show_in_demo_switcher=True.
    - Rate-limited and issues the exact same JWT as /login.
    """
    import os
    from app.core.config import settings

    is_demo = settings.DEMO_MODE or os.getenv("DEMO_MODE", "false").lower() in ("1", "true", "yes")
    if not is_demo:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Demo login is disabled.",
        )

    try:
        body = await request.json()
        user_id = (body.get("user_id") or "").strip()
    except Exception:
        user_id = ""

    client_ip = request.client.host if request.client else "unknown"
    rate_limit_key = f"demo:{user_id or client_ip}"
    login_rate_limiter.check_lockout(rate_limit_key)

    if not user_id:
        login_rate_limiter.record_failure(rate_limit_key)
        raise AuthenticationFailedException("user_id is required")

    user = db.query(User).filter(User.id == user_id).first()
    if not user or not user.is_active:
        login_rate_limiter.record_failure(rate_limit_key)
        raise AuthenticationFailedException("Demo user not found or inactive")

    if user.role == UserRole.PLATFORM_OWNER.value:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Platform Owner cannot be accessed via demo login.",
        )

    if not user.organisation_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Demo user must belong to a demo organisation.",
        )

    org = db.query(Organisation).filter(Organisation.id == user.organisation_id).first()
    if (
        not org
        or not org.is_active
        or org.status == OrganisationStatus.SUSPENDED.value
        or not org.show_in_demo_switcher
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This organisation is not enabled for demo switching.",
        )

    login_rate_limiter.record_success(rate_limit_key)
    access_token = create_access_token(
        subject=user.id,
        role=user.role,
        organisation_id=user.organisation_id,
    )
    return TokenResponse(
        access_token=access_token,
        token_type="bearer",
        user=UserResponse.model_validate(user),
    )


@router.get("/me", response_model=UserResponse)
def get_current_user_profile(
    current_user: User = Depends(get_current_user)
):
    """Returns the authenticated user profile and assigned role."""
    return UserResponse.model_validate(current_user)


@router.post("/change-password", response_model=UserResponse)
def change_password(
    payload: ChangePasswordRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Allows an authenticated user to change their password and clears must_change_password flag."""
    if not verify_password(payload.current_password, current_user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Current password is incorrect."
        )
    if len(payload.new_password) < 6:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="New password must be at least 6 characters long."
        )
    if payload.current_password == payload.new_password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="New password must be different from current password."
        )

    current_user.hashed_password = get_password_hash(payload.new_password)
    current_user.must_change_password = False
    db.commit()
    db.refresh(current_user)
    return UserResponse.model_validate(current_user)


@router.post("/invite", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def invite_user(
    invite_in: InviteUserRequest,
    current_user: User = Depends(RequireRole([UserRole.PLATFORM_OWNER.value, UserRole.ORG_ADMIN.value])),
    current_tenant = Depends(get_current_tenant),
    db: Session = Depends(get_db)
):
    """
    Invites and creates a staff user.
    Only platform_owner may create platform_owner or org_admin.
    org_admin may create only supervisor and agent in their own organisation (403 otherwise).
    """
    target_role = invite_in.role.value if hasattr(invite_in.role, 'value') else str(invite_in.role)

    if current_user.role != UserRole.PLATFORM_OWNER.value:
        # Org Admins can only create supervisors or agents
        if target_role not in [UserRole.SUPERVISOR.value, UserRole.AGENT.value]:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Org Admins may only create Supervisors or Agents in their own organisation."
            )
        target_org_id = current_tenant.id
    else:
        # Platform Owner
        if target_role == UserRole.PLATFORM_OWNER.value:
            target_org_id = None
        else:
            target_org_id = current_tenant.id if current_tenant else getattr(invite_in, "organisation_id", None)

    user = AuthService.invite_user(db, invite_in, organisation_id=target_org_id)
    return UserResponse.model_validate(user)
