import uuid
from typing import Optional, Dict, Any
from sqlalchemy.orm import Session
from app.models.audit import OrganisationAuditLog


class OrganisationAuditService:
    @staticmethod
    def log_action(
        db: Session,
        organisation_id: str,
        action: str,
        actor_user_id: Optional[str] = None,
        user_id: Optional[str] = None,
        user_email: Optional[str] = None,
        old_value: Optional[Dict[str, Any]] = None,
        new_value: Optional[Dict[str, Any]] = None,
        **kwargs
    ) -> OrganisationAuditLog:
        """Persists an audit record for tenant administrative operations."""
        actor = actor_user_id or user_id
        entry = OrganisationAuditLog(
            id=str(uuid.uuid4()),
            organisation_id=organisation_id,
            actor_user_id=actor,
            action=action,
            old_value=old_value,
            new_value=new_value
        )
        db.add(entry)
        db.commit()
        db.refresh(entry)
        return entry

