from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.security import get_password_hash
from app.core.dependencies import get_current_user, get_current_tenant, RequireRole
from app.models.ticket import Ticket, TicketStatus
from app.models.user import AgentPresenceStatus, User, UserRole
from app.models.organisation import Organisation
from app.schemas.user import UserResponse, UserCreate, UserUpdate, ResetPasswordRequest
from app.services.auth_service import AuthService
from app.services.audit_service import OrganisationAuditService

router = APIRouter()


@router.get("/", response_model=List[UserResponse])
def list_users(
    organisation_id: Optional[str] = Query(None, description="Optional organisation ID filter for Platform Owner"),
    current_user: User = Depends(RequireRole([UserRole.PLATFORM_OWNER.value, UserRole.ORG_ADMIN.value, UserRole.SUPERVISOR.value])),
    current_tenant = Depends(get_current_tenant),
    db: Session = Depends(get_db)
):
    """
    List staff members.
    Platform Owner can list all users across companies or filter by organisation_id.
    Other roles are strictly scoped to the current tenant.
    """
    if current_user.role == UserRole.PLATFORM_OWNER.value:
        query = db.query(User)
        if organisation_id and organisation_id not in ["all", ""]:
            query = query.filter(User.organisation_id == organisation_id)
        users = query.order_by(User.created_at.desc()).all()
    else:
        users = AuthService.list_users(db, organisation_id=current_tenant.id)

    user_ids = [u.id for u in users]
    ticket_counts = {}
    if user_ids:
        open_tickets = (
            db.query(Ticket.assigned_to_id)
            .filter(
                Ticket.assigned_to_id.in_(user_ids),
                Ticket.status.notin_([TicketStatus.RESOLVED.value, TicketStatus.CLOSED.value]),
            )
            .all()
        )
        for (uid,) in open_tickets:
            ticket_counts[uid] = ticket_counts.get(uid, 0) + 1

    out = []
    for u in users:
        item = UserResponse.model_validate(u)
        item.open_tickets = ticket_counts.get(u.id, 0)
        out.append(item)
    return out


@router.post("/", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def create_staff_user(
    user_in: UserCreate,
    current_user: User = Depends(RequireRole([UserRole.PLATFORM_OWNER.value, UserRole.ORG_ADMIN.value])),
    current_tenant = Depends(get_current_tenant),
    db: Session = Depends(get_db)
):
    """
    Create a staff member.
    Platform Owner must explicitly provide organisation_id (never fall back to a default tenant).
    Org Admins can only create supervisors and agents within their own organisation.
    Logs creation in OrganisationAuditLog.
    """
    target_role = user_in.role.value if hasattr(user_in.role, 'value') else str(user_in.role)
    if current_user.role == UserRole.PLATFORM_OWNER.value:
        if not user_in.organisation_id and target_role != UserRole.PLATFORM_OWNER.value:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="A company (organisation_id) is required when creating staff members."
            )
        if target_role in [UserRole.SUPERVISOR.value, UserRole.AGENT.value]:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Platform Owner creates only the company and its first org admin. Supervisors and agents must be created by the Organisation Admin."
            )
        if target_role == UserRole.PLATFORM_OWNER.value:
            target_org_id = None
        else:
            target_org_id = user_in.organisation_id
    else:
        if target_role not in [UserRole.SUPERVISOR.value, UserRole.AGENT.value]:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Org Admins may only create Supervisors or Agents in their own organisation."
            )
        target_org_id = current_tenant.id

    # Verify organisation exists if target_org_id is specified
    if target_org_id:
        org = db.query(Organisation).filter(Organisation.id == target_org_id).first()
        if not org:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Selected organisation not found.")

        # Ensure assigned work_channels are within company's enabled services
        allowed_channels = set(org.enabled_channels or ["voice", "chat", "whatsapp", "campaigns"])
        req_channels = set(user_in.work_channels or [])
        if not req_channels.issubset(allowed_channels):
            invalid = list(req_channels - allowed_channels)
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Cannot assign work channels not enabled for this company: {', '.join(invalid)}"
            )

    user = AuthService.create_user(db, user_in, organisation_id=target_org_id)
    if user_in.presence_status:
        valid_statuses = {s.value for s in AgentPresenceStatus}
        if user_in.presence_status in valid_statuses:
            user.presence_status = user_in.presence_status
            db.commit()
            db.refresh(user)

    # Log in OrganisationAuditLog
    if target_org_id:
        OrganisationAuditService.log_action(
            db=db,
            organisation_id=target_org_id,
            action="staff_created",
            user_id=current_user.id,
            user_email=current_user.email,
            new_value={"user_id": user.id, "email": user.email, "role": user.role, "full_name": user.full_name}
        )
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
    Enforces tenant isolation and writes to OrganisationAuditLog.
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

    old_active = user.is_active
    old_role = user.role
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

    if user_in.work_channels is not None:
        if user.organisation_id:
            org = db.query(Organisation).filter(Organisation.id == user.organisation_id).first()
            if org:
                allowed_channels = set(org.enabled_channels or ["voice", "chat", "whatsapp", "campaigns"])
                req_channels = set(user_in.work_channels)
                if not req_channels.issubset(allowed_channels):
                    invalid = list(req_channels - allowed_channels)
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail=f"Cannot assign work channels not enabled for this company: {', '.join(invalid)}"
                    )
        user.work_channels = user_in.work_channels

    if user_in.permissions is not None:
        user.permissions = user_in.permissions

    if user_in.presence_status is not None:
        valid_statuses = {s.value for s in AgentPresenceStatus}
        if user_in.presence_status not in valid_statuses:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid presence_status. Must be one of: {', '.join(sorted(valid_statuses))}"
            )
        user.presence_status = user_in.presence_status

    db.commit()
    db.refresh(user)

    if user.organisation_id:
        action_name = "staff_updated"
        if user_in.is_active is not None and user_in.is_active != old_active:
            action_name = "staff_disabled" if not user.is_active else "staff_enabled"
        OrganisationAuditService.log_action(
            db=db,
            organisation_id=user.organisation_id,
            action=action_name,
            user_id=current_user.id,
            user_email=current_user.email,
            old_value={"is_active": old_active, "role": old_role},
            new_value={"is_active": user.is_active, "role": user.role}
        )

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
    Enforces tenant isolation and writes to OrganisationAuditLog.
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

    if user.organisation_id:
        OrganisationAuditService.log_action(
            db=db,
            organisation_id=user.organisation_id,
            action="staff_password_reset",
            user_id=current_user.id,
            user_email=current_user.email,
            new_value={"user_id": user.id, "email": user.email}
        )

    return UserResponse.model_validate(user)
