import pytest
import os
import tempfile
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

TEST_DB_PATH = os.path.join(tempfile.gettempdir(), f"helix_test_pytest_{os.getpid()}.db")
TEST_DB_URL = f"sqlite:///{TEST_DB_PATH}"
os.environ["DATABASE_URL"] = TEST_DB_URL
os.environ["SECRET_KEY"] = "test_super_secret_key_with_more_than_32_bytes_long_2026_xyz!"

from app.core.config import settings
from app.models.base import Base
import app.models  # Ensure all models are registered in Base.metadata
from app.core.database import get_db
from app.main import app
from app.models.user import User, UserRole
from app.models.organisation import Organisation, OrganisationStatus
from app.models.department import Department
from app.services.organisation_service import OrganisationService
from app.services.department_service import DepartmentService
from app.services.auth_service import AuthService
from app.schemas.organisation import OrganisationCreate
from app.schemas.department import DepartmentCreate
from app.schemas.user import UserCreate

engine = create_engine(TEST_DB_URL, connect_args={"check_same_thread": False})
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def override_get_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = override_get_db


@pytest.fixture(scope="session", autouse=True)
def setup_test_db():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    db = TestingSessionLocal()

    # 1. Platform Owner
    owner = AuthService.create_user(
        db,
        UserCreate(
            email="owner@test.com",
            password="Password123!",
            full_name="Platform Owner",
            role=UserRole.PLATFORM_OWNER,
            organisation_id=None
        )
    )

    # 2. Org A: Bank
    bank = OrganisationService.create_organisation(
        db,
        OrganisationCreate(
            name="Bank Alpha",
            slug="bank-alpha",
            status=OrganisationStatus.ACTIVE.value,
            branding={"primary_color": "#003366"},
            business_hours={"mon_fri": "09:00-17:00"},
            phone_numbers=["+18001111111"],
            languages=["en"]
        )
    )
    dept_bank = DepartmentService.create_department(
        db, bank.id, DepartmentCreate(name="Bank Fraud Dept", description="Fraud prevention")
    )
    admin_bank = AuthService.create_user(
        db,
        UserCreate(
            email="admin_bank@test.com",
            password="Password123!",
            full_name="Admin Bank",
            role=UserRole.ORG_ADMIN,
            organisation_id=bank.id,
            department_id=dept_bank.id
        )
    )
    agent_bank = AuthService.create_user(
        db,
        UserCreate(
            email="agent_bank@test.com",
            password="Password123!",
            full_name="Agent Bank",
            role=UserRole.AGENT,
            organisation_id=bank.id,
            department_id=dept_bank.id
        )
    )

    # 3. Org B: Clinic
    clinic = OrganisationService.create_organisation(
        db,
        OrganisationCreate(
            name="Clinic Beta",
            slug="clinic-beta",
            status=OrganisationStatus.ACTIVE.value,
            branding={"primary_color": "#009933"},
            business_hours={"mon_fri": "08:00-18:00"},
            phone_numbers=["+18002222222"],
            languages=["en"]
        )
    )
    dept_clinic = DepartmentService.create_department(
        db, clinic.id, DepartmentCreate(name="Clinic Triage Dept", description="Urgent triage")
    )
    admin_clinic = AuthService.create_user(
        db,
        UserCreate(
            email="admin_clinic@test.com",
            password="Password123!",
            full_name="Admin Clinic",
            role=UserRole.ORG_ADMIN,
            organisation_id=clinic.id,
            department_id=dept_clinic.id
        )
    )
    agent_clinic = AuthService.create_user(
        db,
        UserCreate(
            email="agent_clinic@test.com",
            password="Password123!",
            full_name="Agent Clinic",
            role=UserRole.AGENT,
            organisation_id=clinic.id,
            department_id=dept_clinic.id
        )
    )

    # 4. Standard Demo Orgs (Meridian Bank & HealthFirst Clinic)
    meridian = OrganisationService.create_organisation(
        db,
        OrganisationCreate(
            name="Meridian Trust Bank",
            slug="meridian-bank",
            status=OrganisationStatus.ACTIVE.value,
            branding={"primary_color": "#003366", "logo_url": "/static/meridian_logo.png"},
            business_hours={"mon_fri": "09:00-17:00"},
            phone_numbers=["+18005550100"],
            languages=["en"]
        )
    )
    dept_meridian = DepartmentService.create_department(
        db, meridian.id, DepartmentCreate(name="Customer Care", description="General inquiries")
    )
    AuthService.create_user(
        db,
        UserCreate(
            email="admin@meridianbank.com",
            password="AdminPass123!",
            full_name="Bank Admin",
            role=UserRole.ORG_ADMIN,
            organisation_id=meridian.id,
            department_id=dept_meridian.id
        )
    )
    AuthService.create_user(
        db,
        UserCreate(
            email="agent.john@meridianbank.com",
            password="AgentPass123!",
            full_name="Bank Agent",
            role=UserRole.AGENT,
            organisation_id=meridian.id,
            department_id=dept_meridian.id
        )
    )

    healthfirst = OrganisationService.create_organisation(
        db,
        OrganisationCreate(
            name="HealthFirst Medical Clinic",
            slug="healthfirst-clinic",
            status=OrganisationStatus.ACTIVE.value,
            branding={"primary_color": "#009933", "logo_url": "/static/healthfirst_logo.png"},
            business_hours={"mon_fri": "08:00-18:00"},
            phone_numbers=["+18005550200"],
            languages=["en"]
        )
    )
    dept_hf = DepartmentService.create_department(
        db, healthfirst.id, DepartmentCreate(name="Appointments", description="Booking appointments")
    )
    AuthService.create_user(
        db,
        UserCreate(
            email="admin@healthfirst.com",
            password="AdminPass123!",
            full_name="Clinic Admin",
            role=UserRole.ORG_ADMIN,
            organisation_id=healthfirst.id,
            department_id=dept_hf.id
        )
    )

    # Demo Platform Owner
    AuthService.create_user(
        db,
        UserCreate(
            email="owner@callcentre.platform",
            password="OwnerPass123!",
            full_name="Platform Owner",
            role=UserRole.PLATFORM_OWNER,
            organisation_id=None
        )
    )

    # 5. Additional Demo Orgs (Sunrise Clinic & QuickCart Store)
    from seed import seed_demo_organisations
    seed_demo_organisations(db)

    db.close()
    yield
    Base.metadata.drop_all(bind=engine)


@pytest.fixture
def client():
    return TestClient(app)


def get_token_for(client: TestClient, username: str, password: str = "Password123!") -> str:
    res = client.post("/api/v1/auth/login", data={"username": username, "password": password})
    assert res.status_code == 200, res.text
    return res.json()["access_token"]


@pytest.fixture
def token_owner(client):
    return get_token_for(client, "owner@test.com")


@pytest.fixture
def token_admin_a(client):
    return get_token_for(client, "admin_bank@test.com")


@pytest.fixture
def token_agent_a(client):
    return get_token_for(client, "agent_bank@test.com")


@pytest.fixture
def token_admin_b(client):
    return get_token_for(client, "admin_clinic@test.com")


@pytest.fixture
def token_agent_b(client):
    return get_token_for(client, "agent_clinic@test.com")


@pytest.fixture
def db():
    db_session = TestingSessionLocal()
    try:
        yield db_session
    finally:
        db_session.close()
