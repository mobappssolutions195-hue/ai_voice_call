from typing import Optional
import uuid
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_tenant, RequireRole
from app.core.exceptions import ResourceNotFoundException
from app.core.tenant import scoped_query, set_current_tenant_id
from app.models.department import Department
from app.models.routing import IVROption, RoutingQueue
from app.models.user import User, UserRole
from app.schemas.routing import IVROptionCreate, IVROptionResponse, RoutingQueueCreate, RoutingQueueResponse
from app.services.audit_service import OrganisationAuditService

router = APIRouter()


class RoutingQueueUpdate(BaseModel):
    is_active: Optional[bool] = None
    sla_minutes: Optional[int] = Field(None, ge=1)


class HolidayCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    date: str = Field(..., min_length=4, max_length=32)


class VoicemailUpdate(BaseModel):
    voicemail_message: str = Field(..., min_length=2)


@router.get("/overview")
def get_routing_overview(
    current_tenant=Depends(get_current_tenant),
    current_user: User = Depends(RequireRole([UserRole.PLATFORM_OWNER.value, UserRole.ORG_ADMIN.value])),
    db: Session = Depends(get_db),
):
    set_current_tenant_id(current_tenant.id)
    depts = scoped_query(db, Department).order_by(Department.name.asc()).all()
    dept_map = {d.id: d.name for d in depts}
    queues = scoped_query(db, RoutingQueue).order_by(RoutingQueue.created_at.asc()).all()
    queue_map = {q.id: q.name for q in queues}
    ivr = scoped_query(db, IVROption).order_by(IVROption.digit.asc()).all()

    return {
        "queues": [
            {
                **RoutingQueueResponse.model_validate(q).model_dump(mode="json"),
                "department_name": dept_map.get(q.department_id) if q.department_id else None,
            }
            for q in queues
        ],
        "ivr_options": [
            {
                **IVROptionResponse.model_validate(i).model_dump(mode="json"),
                "target_queue_name": queue_map.get(i.target_queue_id) if i.target_queue_id else None,
            }
            for i in ivr
        ],
        "holidays": list(current_tenant.holidays or []),
        "voicemail_message": current_tenant.voicemail_message or "",
        "departments": [{"id": d.id, "name": d.name} for d in depts],
    }


@router.post("/queues", response_model=RoutingQueueResponse, status_code=status.HTTP_201_CREATED)
def create_routing_queue(
    payload: RoutingQueueCreate,
    current_tenant=Depends(get_current_tenant),
    current_user: User = Depends(RequireRole([UserRole.PLATFORM_OWNER.value, UserRole.ORG_ADMIN.value])),
    db: Session = Depends(get_db),
):
    set_current_tenant_id(current_tenant.id)
    if payload.department_id:
        dept = scoped_query(db, Department).filter(Department.id == payload.department_id).first()
        if not dept:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Department not found")
    q = RoutingQueue(
        id=str(uuid.uuid4()),
        organisation_id=current_tenant.id,
        name=payload.name.strip(),
        department_id=payload.department_id or None,
        sla_minutes=payload.sla_minutes,
        is_active=payload.is_active,
    )
    db.add(q)
    db.commit()
    db.refresh(q)
    OrganisationAuditService.log_action(
        db=db,
        organisation_id=current_tenant.id,
        action="routing.queue_created",
        actor_user_id=current_user.id,
        new_value={"entity": "RoutingQueue", "name": q.name, "sla_minutes": q.sla_minutes},
    )
    return RoutingQueueResponse.model_validate(q)


@router.patch("/queues/{queue_id}", response_model=RoutingQueueResponse)
def update_routing_queue(
    queue_id: str,
    payload: RoutingQueueUpdate,
    current_tenant=Depends(get_current_tenant),
    current_user: User = Depends(RequireRole([UserRole.PLATFORM_OWNER.value, UserRole.ORG_ADMIN.value])),
    db: Session = Depends(get_db),
):
    set_current_tenant_id(current_tenant.id)
    q = scoped_query(db, RoutingQueue).filter(RoutingQueue.id == queue_id).first()
    if not q:
        raise ResourceNotFoundException("RoutingQueue")
    if payload.is_active is not None:
        q.is_active = payload.is_active
    if payload.sla_minutes is not None:
        q.sla_minutes = payload.sla_minutes
    db.commit()
    db.refresh(q)
    OrganisationAuditService.log_action(
        db=db,
        organisation_id=current_tenant.id,
        action="routing.queue_updated",
        actor_user_id=current_user.id,
        new_value={"entity": "RoutingQueue", "name": q.name, "is_active": q.is_active},
    )
    return RoutingQueueResponse.model_validate(q)


@router.delete("/queues/{queue_id}")
def delete_routing_queue(
    queue_id: str,
    current_tenant=Depends(get_current_tenant),
    current_user: User = Depends(RequireRole([UserRole.PLATFORM_OWNER.value, UserRole.ORG_ADMIN.value])),
    db: Session = Depends(get_db),
):
    set_current_tenant_id(current_tenant.id)
    q = scoped_query(db, RoutingQueue).filter(RoutingQueue.id == queue_id).first()
    if not q:
        raise ResourceNotFoundException("RoutingQueue")
    name = q.name
    db.delete(q)
    db.commit()
    OrganisationAuditService.log_action(
        db=db,
        organisation_id=current_tenant.id,
        action="routing.queue_deleted",
        actor_user_id=current_user.id,
        new_value={"entity": "RoutingQueue", "name": name},
    )
    return {"status": "deleted", "id": queue_id}


@router.post("/ivr", response_model=IVROptionResponse, status_code=status.HTTP_201_CREATED)
def create_ivr_option(
    payload: IVROptionCreate,
    current_tenant=Depends(get_current_tenant),
    current_user: User = Depends(RequireRole([UserRole.PLATFORM_OWNER.value, UserRole.ORG_ADMIN.value])),
    db: Session = Depends(get_db),
):
    set_current_tenant_id(current_tenant.id)
    if payload.target_queue_id:
        q = scoped_query(db, RoutingQueue).filter(RoutingQueue.id == payload.target_queue_id).first()
        if not q:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Target queue not found")
    opt = IVROption(
        id=str(uuid.uuid4()),
        organisation_id=current_tenant.id,
        digit=payload.digit.strip(),
        label=payload.label.strip(),
        target_type=payload.target_type,
        target_queue_id=payload.target_queue_id or None,
    )
    db.add(opt)
    db.commit()
    db.refresh(opt)
    OrganisationAuditService.log_action(
        db=db,
        organisation_id=current_tenant.id,
        action="routing.ivr_created",
        actor_user_id=current_user.id,
        new_value={"entity": "IVROption", "digit": opt.digit, "label": opt.label},
    )
    return IVROptionResponse.model_validate(opt)


@router.delete("/ivr/{ivr_id}")
def delete_ivr_option(
    ivr_id: str,
    current_tenant=Depends(get_current_tenant),
    current_user: User = Depends(RequireRole([UserRole.PLATFORM_OWNER.value, UserRole.ORG_ADMIN.value])),
    db: Session = Depends(get_db),
):
    set_current_tenant_id(current_tenant.id)
    opt = scoped_query(db, IVROption).filter(IVROption.id == ivr_id).first()
    if not opt:
        raise ResourceNotFoundException("IVROption")
    digit = opt.digit
    db.delete(opt)
    db.commit()
    OrganisationAuditService.log_action(
        db=db,
        organisation_id=current_tenant.id,
        action="routing.ivr_deleted",
        actor_user_id=current_user.id,
        new_value={"entity": "IVROption", "digit": digit},
    )
    return {"status": "deleted", "id": ivr_id}


@router.post("/holidays")
def add_holiday(
    payload: HolidayCreate,
    current_tenant=Depends(get_current_tenant),
    current_user: User = Depends(RequireRole([UserRole.PLATFORM_OWNER.value, UserRole.ORG_ADMIN.value])),
    db: Session = Depends(get_db),
):
    holidays = list(current_tenant.holidays or [])
    holidays.append({"name": payload.name.strip(), "date": payload.date.strip()})
    current_tenant.holidays = holidays
    db.commit()
    db.refresh(current_tenant)
    OrganisationAuditService.log_action(
        db=db,
        organisation_id=current_tenant.id,
        action="routing.holiday_added",
        actor_user_id=current_user.id,
        new_value={"entity": "Holiday", "name": payload.name.strip(), "date": payload.date.strip()},
    )
    return {"holidays": current_tenant.holidays}


@router.delete("/holidays/{idx}")
def delete_holiday(
    idx: int,
    current_tenant=Depends(get_current_tenant),
    current_user: User = Depends(RequireRole([UserRole.PLATFORM_OWNER.value, UserRole.ORG_ADMIN.value])),
    db: Session = Depends(get_db),
):
    holidays = list(current_tenant.holidays or [])
    if idx < 0 or idx >= len(holidays):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Holiday index not found")
    removed = holidays.pop(idx)
    current_tenant.holidays = holidays
    db.commit()
    OrganisationAuditService.log_action(
        db=db,
        organisation_id=current_tenant.id,
        action="routing.holiday_removed",
        actor_user_id=current_user.id,
        new_value={"entity": "Holiday", "name": removed.get("name")},
    )
    return {"holidays": current_tenant.holidays}


@router.put("/voicemail")
def update_voicemail(
    payload: VoicemailUpdate,
    current_tenant=Depends(get_current_tenant),
    current_user: User = Depends(RequireRole([UserRole.PLATFORM_OWNER.value, UserRole.ORG_ADMIN.value])),
    db: Session = Depends(get_db),
):
    current_tenant.voicemail_message = payload.voicemail_message.strip()
    db.commit()
    db.refresh(current_tenant)
    OrganisationAuditService.log_action(
        db=db,
        organisation_id=current_tenant.id,
        action="routing.voicemail_updated",
        actor_user_id=current_user.id,
        new_value={"entity": "Voicemail", "message": current_tenant.voicemail_message[:120]},
    )
    return {"voicemail_message": current_tenant.voicemail_message}

