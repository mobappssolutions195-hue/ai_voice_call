from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.security import get_password_hash
from app.core.dependencies import get_current_user, get_current_tenant, RequireRole
from app.models.user import User, UserRole
from app.schemas.user import UserResponse, UserCreate, UserUpdate, ResetPasswordRequest
from app.services.auth_service import AuthService

router = APIRouter()


@router.get("/", response_model=List[UserResponse])
def list_users(
    current_user: User = Depends(get_current_user),
    current_tenant = Depends(get_current_tenant),
    db: Session = Depends(get_db)
):
    """
    List staff members.
    Enforces strict tenant isolation: only users belonging to the current tenant are returned.
    """
    users = AuthService.list_users(db, organisation_id=current_tenant.id)
    return [UserResponse.model_validate(u) for u in users]


@router.post("/", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def create_staff_user(
    user_in: UserCreate,
    current_user: User = Depends(RequireRole([UserRole.PLATFORM_OWNER.value, UserRole.ORG_ADMIN.value])),
    current_tenant = Depends(get_current_tenant),
    db: Session = Depends(get_db)
):
    """
    Create a staff member (supervisor or agent).
    Org Admins can only create supervisors and agents within their own organisation.
    """
    target_org_id = current_tenant.id if current_user.role != UserRole.PLATFORM_OWNER.value else (user_in.organisation_id or current_tenant.id)

    if current_user.role == UserRole.ORG_ADMIN.value:
        if user_in.role not in [UserRole.SUPERVISOR, UserRole.AGENT]:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Org Admins may only create Supervisors or Agents."
            )

    user = AuthService.create_user(db, user_in, organisation_id=target_org_id)
    return UserResponse.model_validate(user)


@router.patch("/{user_id}", response_model=UserResponse)
def update_staff_user(
    user_id: str,
    user_in: UserUpdate,
    current_user: User = Depends(RequireRole([UserRole.PLATFORM_OWNER.value, UserRole.ORG_ADMIN.value])),
    current_tenant = Depends(get_current_tenant),
    db: Session = Depends(get_db)
):
    """
    Update staff member details, role, department, or active status (disable/enable).
    Enforces tenant isolation.
    """
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    if current_user.role != UserRole.PLATFORM_OWNER.value:
        if user.organisation_id != current_tenant.id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
        # Org admin cannot modify a platform owner or promote someone to owner
        if user.role == UserRole.PLATFORM_OWNER.value:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cannot modify Platform Owner")
        if user_in.role and user_in.role == UserRole.PLATFORM_OWNER:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cannot assign Platform Owner role")

    if user_in.full_name is not None:
        user.full_name = user_in.full_name
    if user_in.role is not None:
        user.role = user_in.role.value if hasattr(user_in.role, 'value') else str(user_in.role)
    if user_in.department_id is not None:
        user.department_id = user_in.department_id
    if user_in.is_active is not None:
        user.is_active = user_in.is_active
    if user_in.password:
        user.hashed_password = get_password_hash(user_in.password)

    db.commit()
    db.refresh(user)
    return UserResponse.model_validate(user)


@router.post("/{user_id}/reset-password", response_model=UserResponse)
def reset_staff_password(
    user_id: str,
    payload: ResetPasswordRequest,
    current_user: User = Depends(RequireRole([UserRole.PLATFORM_OWNER.value, UserRole.ORG_ADMIN.value])),
    current_tenant = Depends(get_current_tenant),
    db: Session = Depends(get_db)
):
    """
    Reset a user's password and set must_change_password=True.
    Enforces tenant isolation.
    """
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    if current_user.role != UserRole.PLATFORM_OWNER.value:
        if user.organisation_id != current_tenant.id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
        if user.role == UserRole.PLATFORM_OWNER.value:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cannot reset password of Platform Owner")

    user.hashed_password = get_password_hash(payload.new_password)
    user.must_change_password = True
    db.commit()
    db.refresh(user)
    return UserResponse.model_validate(user)
