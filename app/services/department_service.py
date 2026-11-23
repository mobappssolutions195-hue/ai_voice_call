import uuid
from typing import List, Optional
from sqlalchemy.orm import Session
from app.models.department import Department
from app.schemas.department import DepartmentCreate
from app.core.tenant import scoped_query
from app.core.exceptions import ResourceNotFoundException


class DepartmentService:
    @staticmethod
    def create_department(db: Session, organisation_id: str, dept_in: DepartmentCreate) -> Department:
        dept = Department(
            id=str(uuid.uuid4()),
            organisation_id=organisation_id,
            name=dept_in.name,
            description=dept_in.description
        )
        db.add(dept)
        db.commit()
        db.refresh(dept)
        return dept

    @staticmethod
    def list_departments(db: Session, organisation_id: str) -> List[Department]:
        # Uses tenant-scoping query helper to guarantee strict isolation
        return scoped_query(db, Department, tenant_id=organisation_id).all()

    @staticmethod
    def get_department(db: Session, organisation_id: str, department_id: str) -> Optional[Department]:
        return scoped_query(db, Department, tenant_id=organisation_id).filter(Department.id == department_id).first()

