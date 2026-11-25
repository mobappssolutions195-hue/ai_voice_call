import uuid
from typing import Optional, List
from sqlalchemy.orm import Session
from app.models.user import User, UserRole
from app.schemas.user import UserCreate, InviteUserRequest, UserUpdate
from app.core.security import get_password_hash, verify_password
from app.core.tenant import scoped_query
from app.core.exceptions import ResourceNotFoundException, AuthenticationFailedException


class AuthService:
    @staticmethod
    def authenticate_user(db: Session, email: str, password: str) -> Optional[User]:
        user = db.query(User).filter(User.email == email.lower().strip()).first()
        if not user:
            return None
        if not verify_password(password, user.hashed_password):
            return None
        return user

    @staticmethod
    def create_user(db: Session, user_in: UserCreate, organisation_id: Optional[str] = None) -> User:
        norm_email = user_in.email.lower().strip()
        existing = db.query(User).filter(User.email == norm_email).first()
        if existing:
            from fastapi import HTTPException, status
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"User with email '{norm_email}' already exists. Please choose a different work email address."
            )

        org_id = organisation_id if organisation_id is not None else user_in.organisation_id
        user = User(
            id=str(uuid.uuid4()),
            email=norm_email,
            hashed_password=get_password_hash(user_in.password),
            full_name=user_in.full_name,
            role=user_in.role.value if isinstance(user_in.role, UserRole) else user_in.role,
            is_active=True,
            organisation_id=org_id,
            department_id=user_in.department_id,
            work_channels=getattr(user_in, "work_channels", []) or [],
            permissions=getattr(user_in, "permissions", {}) or {}
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        return user

    @staticmethod
    def invite_user(db: Session, invite_in: InviteUserRequest, organisation_id: Optional[str] = None) -> User:
        existing = db.query(User).filter(User.email == invite_in.email.lower().strip()).first()
        if existing:
            raise AuthenticationFailedException("User with this email already exists")

        user = User(
            id=str(uuid.uuid4()),
            email=invite_in.email.lower().strip(),
            hashed_password=get_password_hash(invite_in.password),
            full_name=invite_in.full_name,
            role=invite_in.role.value if isinstance(invite_in.role, UserRole) else invite_in.role,
            is_active=True,
            organisation_id=organisation_id,
            department_id=invite_in.department_id
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        return user

    @staticmethod
    def list_users(db: Session, organisation_id: Optional[str] = None) -> List[User]:
        if organisation_id:
            return scoped_query(db, User, tenant_id=organisation_id).all()
        return db.query(User).all()
