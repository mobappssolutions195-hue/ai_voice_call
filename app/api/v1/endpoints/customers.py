from typing import List, Optional
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import or_
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.dependencies import get_current_tenant, get_current_user
from app.core.exceptions import ResourceNotFoundException
from app.core.tenant import scoped_query, set_current_tenant_id
from app.models.customer import Customer
from app.models.ticket import Ticket, TicketStatus
from app.schemas.customer import CustomerCreate, CustomerUpdate, CustomerResponse

router = APIRouter()


@router.get("/", response_model=List[dict])
def list_customers(
    q: Optional[str] = Query(None, description="Search by name, phone, email, or notes"),
    current_tenant=Depends(get_current_tenant),
    db: Session = Depends(get_db),
):
    set_current_tenant_id(current_tenant.id)
    query = scoped_query(db, Customer)
    if q and q.strip():
        pat = f"%{q.strip()}%"
        query = query.filter(
            or_(
                Customer.full_name.ilike(pat),
                Customer.phone.ilike(pat),
                Customer.email.ilike(pat),
                Customer.notes.ilike(pat),
            )
        )
    customers = query.order_by(Customer.full_name.asc()).all()
    tickets = scoped_query(db, Ticket).all()
    ticket_counts = {}
    escalated_counts = {}
    for t in tickets:
        key = t.customer_id or t.customer_phone
        ticket_counts[key] = ticket_counts.get(key, 0) + 1
        if t.status == TicketStatus.ESCALATED.value:
            escalated_counts[key] = escalated_counts.get(key, 0) + 1

    out = []
    for c in customers:
        item = CustomerResponse.model_validate(c).model_dump()
        item["ticket_count"] = ticket_counts.get(c.id, 0) or ticket_counts.get(c.phone, 0)
        item["escalated_count"] = escalated_counts.get(c.id, 0) or escalated_counts.get(c.phone, 0)
        out.append(item)
    return out


@router.post("/", response_model=CustomerResponse, status_code=status.HTTP_201_CREATED)
def create_customer(
    payload: CustomerCreate,
    current_tenant=Depends(get_current_tenant),
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    cust = Customer(
        organisation_id=current_tenant.id,
        full_name=payload.full_name,
        email=payload.email,
        phone=payload.phone,
        language=payload.language,
        consent_status=payload.consent_status,
        notes=payload.notes,
    )
    db.add(cust)
    db.commit()
    db.refresh(cust)
    return CustomerResponse.model_validate(cust)


@router.patch("/{customer_id}", response_model=CustomerResponse)
def update_customer(
    customer_id: str,
    payload: CustomerUpdate,
    current_tenant=Depends(get_current_tenant),
    db: Session = Depends(get_db),
):
    set_current_tenant_id(current_tenant.id)
    cust = scoped_query(db, Customer).filter(Customer.id == customer_id).first()
    if not cust:
        raise ResourceNotFoundException("Customer")
    for field, val in payload.model_dump(exclude_unset=True).items():
        setattr(cust, field, val)
    db.commit()
    db.refresh(cust)
    return CustomerResponse.model_validate(cust)

