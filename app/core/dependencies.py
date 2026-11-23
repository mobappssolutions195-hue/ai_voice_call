from typing import Generator, List, Optional
from fastapi import Depends, Header, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
import jwt
from sqlalchemy.orm import Session
from uuid import UUID

from app.core.config import settings
from app.core.database import get_db
from app.core.security import decode_access_token
from app.core.tenant import set_current_tenant_id, get_current_tenant_id
from app.models.organisation import OrganisationStatus
from app.core.exceptions import (
    AuthenticationFailedException,
    RolePermissionDeniedException,
    TenantAccessDeniedException,
    TenantNotFoundException
)

oauth2_scheme = OAuth2PasswordBearer(
    tokenUrl=f"{settings.API_V1_STR}/auth/login"
)


def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db)
):
    """
    Decodes JWT token, extracts user, verifies active status and binds tenant context.
    """
    from app.models.user import User
    
    try:
        payload = decode_access_token(token)
        user_id = payload.get("sub")
        role = payload.get("role")
        org_id = payload.get("org_id")
        if user_id is None or role is None:
            raise AuthenticationFailedException()
    except (jwt.PyJWTError, Exception):
        raise AuthenticationFailedException()

    user = db.query(User).filter(User.id == user_id, User.is_active == True).first()
    if not user:
        raise AuthenticationFailedException("User not found or account deactivated")

    # Reject if user belongs to an inactive or suspended organisation (Platform Owner exempt)
    if user.role != "platform_owner" and user.organisation_id:
        from app.models.organisation import Organisation, OrganisationStatus
        org = db.query(Organisation).filter(Organisation.id == user.organisation_id).first()
        if not org or not org.is_active or org.status == OrganisationStatus.SUSPENDED.value:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Organisation is currently suspended or inactive. Access blocked."
            )

    # Set tenant context
    if user.organisation_id:
        set_current_tenant_id(str(user.organisation_id))
    elif user.role == "platform_owner" and org_id:
        set_current_tenant_id(str(org_id))
    else:
        set_current_tenant_id(None)

    return user


def get_current_tenant(
    x_organisation_id: Optional[str] = Header(None, alias="X-Organisation-ID"),
    current_user = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Strict Tenant Isolation Dependency.
    - If user is org_admin, supervisor, or agent: organisation_id MUST come from verified token.
    - If user is platform_owner: can specify X-Organisation-ID header to switch context.
    - If organization is suspended, standard tenant access is rejected immediately.
    """
    from app.models.organisation import Organisation
    
    target_org_id = None
    if current_user.role == "platform_owner":
        if x_organisation_id:
            target_org_id = x_organisation_id
        elif current_user.organisation_id:
            target_org_id = str(current_user.organisation_id)
        else:
            first_org = db.query(Organisation).filter(Organisation.status == OrganisationStatus.ACTIVE.value).first()
            if first_org:
                target_org_id = str(first_org.id)
    else:
        if not current_user.organisation_id:
            raise TenantAccessDeniedException("User is not associated with any organisation")
        target_org_id = str(current_user.organisation_id)
        
        if x_organisation_id and x_organisation_id != target_org_id:
            raise TenantAccessDeniedException("Cross-tenant access attempted and rejected")

    if not target_org_id:
        raise TenantNotFoundException("No organisation context found")

    org = db.query(Organisation).filter(Organisation.id == target_org_id).first()
    if not org:
        raise TenantNotFoundException(f"Organisation {target_org_id} not found")

    # Enforce suspended check for non-platform owners
    if current_user.role != "platform_owner":
        if not org.is_active or org.status == OrganisationStatus.SUSPENDED.value:
            raise TenantAccessDeniedException(f"Organisation '{org.name}' is currently suspended. Access blocked.")

    # Lock tenant context for this request lifecycle
    set_current_tenant_id(str(org.id))
    return org


class RequireRole:
    """Enforces specific RBAC roles on endpoints."""
    def __init__(self, allowed_roles: List[str]):
        self.allowed_roles = allowed_roles

    def __call__(self, current_user = Depends(get_current_user)):
        if current_user.role not in self.allowed_roles:
            raise RolePermissionDeniedException(
                f"Role '{current_user.role}' is not authorized. Allowed: {', '.join(self.allowed_roles)}"
            )
        return current_user
