import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from app.main import app
from app.models.organisation import Organisation
from app.models.user import User, UserRole
from app.models.department import Department
from app.models.knowledge_base import Document, FAQItem
from app.core.security import get_password_hash, create_access_token

client = TestClient(app)


def test_first_login_forces_password_change_and_opens_dashboard(db: Session):
    # 1. Create a tenant org with voice and chat
    org = Organisation(
        name="Apex Health",
        slug="apex-health",
        enabled_channels=["voice", "chat"],
        is_active=True,
        setup_checklist={}
    )
    db.add(org)
    db.commit()
    db.refresh(org)

    # 2. Create org admin with must_change_password=True
    admin_user = User(
        email="admin@apexhealth.com",
        hashed_password=get_password_hash("TempPass123!"),
        full_name="Apex Admin",
        role=UserRole.ORG_ADMIN.value,
        organisation_id=org.id,
        is_active=True,
        must_change_password=True
    )
    db.add(admin_user)
    db.commit()
    db.refresh(admin_user)

    # Authenticate via login
    login_resp = client.post("/api/v1/auth/login", json={
        "username": "admin@apexhealth.com",
        "password": "TempPass123!",
        "org_slug": "apex-health"
    })
    assert login_resp.status_code == 200
    login_data = login_resp.json()
    assert login_data["user"]["must_change_password"] is True
    token = login_data["access_token"]

    # Forced password change
    cp_resp = client.post("/api/v1/auth/change-password", headers={
        "Authorization": f"Bearer {token}"
    }, json={
        "current_password": "TempPass123!",
        "new_password": "NewSecurePass123!"
    })
    assert cp_resp.status_code == 200
    cp_data = cp_resp.json()
    assert cp_data["must_change_password"] is False

    # Check that new password works on login
    login_resp2 = client.post("/api/v1/auth/login", json={
        "username": "admin@apexhealth.com",
        "password": "NewSecurePass123!",
        "org_slug": "apex-health"
    })
    assert login_resp2.status_code == 200
    assert login_resp2.json()["user"]["must_change_password"] is False


def test_voice_only_checklist_includes_greeting_and_ticks_actions(db: Session):
    # Voice-only organisation
    org = Organisation(
        name="Voice Clinic",
        slug="voice-clinic",
        enabled_channels=["voice"],
        is_active=True,
        setup_checklist={}
    )
    db.add(org)
    db.commit()
    db.refresh(org)

    admin = User(
        email="admin@voiceclinic.com",
        hashed_password=get_password_hash("Pass123!"),
        full_name="Voice Admin",
        role=UserRole.ORG_ADMIN.value,
        organisation_id=org.id,
        is_active=True,
        must_change_password=False
    )
    db.add(admin)
    db.commit()
    db.refresh(admin)

    token = create_access_token(subject=admin.id, role=admin.role, organisation_id=org.id)

    # 1. Fetch checklist initial state
    resp = client.get("/api/v1/organisations/me/checklist", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 200
    data = resp.json()
    items = {item["id"]: item for item in data["items"]}

    # Because voice is enabled, greeting_hours must be present
    assert "greeting_hours" in items
    assert items["greeting_hours"]["title"] == "Set greeting and business hours"
    assert "departments" in items
    assert "staff" in items
    assert "knowledge_base" in items

    # Staff is not yet completed (only 1 user)
    assert items["staff"]["completed"] is False
    assert items["knowledge_base"]["completed"] is False

    # 2. Add department
    dept = Department(name="Cardiology", organisation_id=org.id)
    db.add(dept)
    db.commit()

    # 3. Add staff
    agent = User(
        email="agent@voiceclinic.com",
        hashed_password=get_password_hash("Pass123!"),
        full_name="Voice Agent",
        role=UserRole.AGENT.value,
        organisation_id=org.id,
        is_active=True
    )
    db.add(agent)
    db.commit()

    # 4. Set greeting
    org.call_settings = {"greeting_text": "Welcome to Voice Clinic"}
    db.commit()

    # 5. Upload document
    doc = Document(title="Clinic Policy", content="Standard clinic guidelines", organisation_id=org.id)
    db.add(doc)
    db.commit()

    # Fetch checklist again: all should now be automatically completed
    resp2 = client.get("/api/v1/organisations/me/checklist", headers={"Authorization": f"Bearer {token}"})
    assert resp2.status_code == 200
    data2 = resp2.json()
    items2 = {item["id"]: item for item in data2["items"]}

    assert items2["departments"]["completed"] is True
    assert items2["staff"]["completed"] is True
    assert items2["greeting_hours"]["completed"] is True
    assert items2["knowledge_base"]["completed"] is True
    assert data2["all_completed"] is True


def test_chat_only_checklist_omits_greeting_step(db: Session):
    # Chat-only organisation (no voice)
    org = Organisation(
        name="Chat Mart",
        slug="chat-mart",
        enabled_channels=["chat", "whatsapp"],
        is_active=True,
        setup_checklist={}
    )
    db.add(org)
    db.commit()
    db.refresh(org)

    admin = User(
        email="admin@chatmart.com",
        hashed_password=get_password_hash("Pass123!"),
        full_name="Chat Admin",
        role=UserRole.ORG_ADMIN.value,
        organisation_id=org.id,
        is_active=True,
        must_change_password=False
    )
    db.add(admin)
    db.commit()
    db.refresh(admin)

    token = create_access_token(subject=admin.id, role=admin.role, organisation_id=org.id)

    resp = client.get("/api/v1/organisations/me/checklist", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 200
    data = resp.json()
    item_ids = [item["id"] for item in data["items"]]

    # Voice-specific greeting step must NOT be present
    assert "greeting_hours" not in item_ids
    assert "departments" in item_ids
    assert "staff" in item_ids
    assert "knowledge_base" in item_ids


def test_admin_cannot_enable_unapproved_service(db: Session):
    # Org only has chat and whatsapp
    org = Organisation(
        name="Restricted Org",
        slug="restricted-org",
        enabled_channels=["chat", "whatsapp"],
        is_active=True
    )
    db.add(org)
    db.commit()
    db.refresh(org)

    admin = User(
        email="admin@restricted.com",
        hashed_password=get_password_hash("Pass123!"),
        full_name="Restricted Admin",
        role=UserRole.ORG_ADMIN.value,
        organisation_id=org.id,
        is_active=True
    )
    db.add(admin)
    db.commit()
    db.refresh(admin)

    token = create_access_token(subject=admin.id, role=admin.role, organisation_id=org.id)

    # Attempt to enable voice without owner approval
    patch_resp = client.patch(
        f"/api/v1/organisations/{org.id}",
        headers={"Authorization": f"Bearer {token}"},
        json={"enabled_channels": ["chat", "whatsapp", "voice"]}
    )
    assert patch_resp.status_code == 403
    assert "Org Admin cannot enable services not granted by the Platform Owner" in patch_resp.json()["detail"]


def test_admin_sees_only_own_company(db: Session):
    org1 = Organisation(name="Company One", slug="comp-1", is_active=True)
    org2 = Organisation(name="Company Two", slug="comp-2", is_active=True)
    db.add_all([org1, org2])
    db.commit()

    admin1 = User(
        email="admin@comp1.com",
        full_name="Comp One Admin",
        hashed_password=get_password_hash("Pass123!"),
        role=UserRole.ORG_ADMIN.value,
        organisation_id=org1.id,
        is_active=True
    )
    db.add(admin1)
    db.commit()

    token1 = create_access_token(subject=admin1.id, role=admin1.role, organisation_id=org1.id)

    # Org admin accessing own organisation checklist
    me_resp = client.get("/api/v1/organisations/me/checklist", headers={"Authorization": f"Bearer {token1}"})
    assert me_resp.status_code == 200
    assert me_resp.json()["organisation_id"] == org1.id

    # Org admin trying to update another organisation must fail (404/not allowed)
    cross_resp = client.patch(
        f"/api/v1/organisations/{org2.id}",
        headers={"Authorization": f"Bearer {token1}"},
        json={"name": "Hacked Org"}
    )
    assert cross_resp.status_code in [403, 404]
