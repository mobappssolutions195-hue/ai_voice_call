from typing import List
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.dependencies import get_current_tenant, RequireRole
from app.models.user import UserRole
from app.schemas.escalation import WarmTransferRequest, WarmTransferPayload, SupervisorQueueItem
from app.services.escalation_service import EscalationService

router = APIRouter()


@router.post("/transfer", response_model=WarmTransferPayload)
def initiate_warm_transfer(
    transfer_req: WarmTransferRequest,
    current_tenant = Depends(get_current_tenant),
    db: Session = Depends(get_db)
):
    """
    Perform a live warm-transfer of an AI call to a human agent softphone.
    Provides the receiving agent with caller details, ticket reference, and summary.
    """
    return EscalationService.request_warm_transfer(
        db=db,
        organisation_id=current_tenant.id,
        request=transfer_req
    )


@router.get("/queue", response_model=List[SupervisorQueueItem])
def get_supervisor_queue(
    current_tenant = Depends(get_current_tenant),
    current_user = Depends(RequireRole([UserRole.PLATFORM_OWNER.value, UserRole.ORG_ADMIN.value, UserRole.SUPERVISOR.value])),
    db: Session = Depends(get_db)
):
    """
    Supervisor Workspace: Monitor real-time queue of waiting, escalating, and transferred calls.
    """
    return EscalationService.get_supervisor_queue(db, current_tenant.id)

