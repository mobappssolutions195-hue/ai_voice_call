from typing import List
from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.dependencies import get_current_tenant, RequireRole
from app.models.user import UserRole
from app.schemas.department import DepartmentCreate, DepartmentResponse
from app.services.department_service import DepartmentService
from app.core.exceptions import ResourceNotFoundException

router = APIRouter()


@router.get("/", response_model=List[DepartmentResponse])
def list_departments(
    current_tenant = Depends(get_current_tenant),
    db: Session = Depends(get_db)
):
    """
    List all departments in the current tenant.
    Enforces strict tenant isolation: automatically scoped to current_tenant.id.
    """
    departments = DepartmentService.list_departments(db, organisation_id=current_tenant.id)
    return [DepartmentResponse.model_validate(d) for d in departments]


@router.post("/", response_model=DepartmentResponse, status_code=status.HTTP_201_CREATED)
def create_department(
    dept_in: DepartmentCreate,
    current_tenant = Depends(get_current_tenant),
    current_user = Depends(RequireRole([UserRole.PLATFORM_OWNER.value, UserRole.ORG_ADMIN.value])),
    db: Session = Depends(get_db)
):
    """
    Create a new functional department within the current tenant organization.
    """
    dept = DepartmentService.create_department(db, organisation_id=current_tenant.id, dept_in=dept_in)
    return DepartmentResponse.model_validate(dept)


@router.get("/{department_id}", response_model=DepartmentResponse)
def get_department(
    department_id: str,
    current_tenant = Depends(get_current_tenant),
    db: Session = Depends(get_db)
):
    """Retrieve details for a specific department belonging to current tenant."""
    dept = DepartmentService.get_department(db, current_tenant.id, department_id)
    if not dept:
        raise ResourceNotFoundException("Department")
    return DepartmentResponse.model_validate(dept)

