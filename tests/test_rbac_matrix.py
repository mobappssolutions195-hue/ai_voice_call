"""Tests for Step 4: Role-wise RBAC permission matrix (backend API + auth.js route rules)."""
import os
from fastapi.testclient import TestClient
from app.main import app
from app.core.security import create_access_token, get_password_hash
from app.models.organisation import Organisation
from app.models.user import User, UserRole
from tests.conftest import TestingSessionLocal

client = TestClient(app)


def _get_role_tokens():
    db = TestingSessionLocal()
    try:
        org = db.query(Organisation).filter(Organisation.is_active == True).first()
        owner = db.query(User).filter(User.role == UserRole.PLATFORM_OWNER.value).first()

        users = {}
        for role in (UserRole.ORG_ADMIN.value, UserRole.SUPERVISOR.value, UserRole.AGENT.value):
            email = f"rbac_{role}@test.com"
            u = db.query(User).filter(User.email == email).first()
            if not u:
                u = User(
                    email=email,
                    full_name=f"RBAC {role}",
                    hashed_password=get_password_hash("Pass123!"),
                    role=role,
                    organisation_id=org.id,
                    is_active=True,
                )
                db.add(u)
                db.flush()
            users[role] = u
        db.commit()

        return {
            "platform_owner": create_access_token(owner.id, owner.role, None),
            "org_admin": create_access_token(users["org_admin"].id, "org_admin", org.id),
            "supervisor": create_access_token(users["supervisor"].id, "supervisor", org.id),
            "agent": create_access_token(users["agent"].id, "agent", org.id),
        }
    finally:
        db.close()


def test_rbac_backend_permission_matrix():
    tokens = _get_role_tokens()

    # 1. /api/v1/admin/overview -> platform_owner ONLY
    assert client.get("/api/v1/admin/overview", headers={"Authorization": f"Bearer {tokens['platform_owner']}"}).status_code == 200
    for r in ("org_admin", "supervisor", "agent"):
        assert client.get("/api/v1/admin/overview", headers={"Authorization": f"Bearer {tokens[r]}"}).status_code == 403

    # 2. /api/v1/kb/faqs POST -> org_admin & platform_owner allowed; supervisor & agent blocked (403)
    faq_payload = {"question": "RBAC test Q?", "answer": "RBAC test A.", "category": "General", "status": "draft"}
    assert client.post("/api/v1/kb/faqs", json=faq_payload, headers={"Authorization": f"Bearer {tokens['org_admin']}"}).status_code == 201
    assert client.post("/api/v1/kb/faqs", json=faq_payload, headers={"Authorization": f"Bearer {tokens['supervisor']}"}).status_code == 403
    assert client.post("/api/v1/kb/faqs", json=faq_payload, headers={"Authorization": f"Bearer {tokens['agent']}"}).status_code == 403

    # 3. /api/v1/campaigns/ GET -> org_admin allowed; supervisor & agent blocked (403)
    assert client.get("/api/v1/campaigns/", headers={"Authorization": f"Bearer {tokens['org_admin']}"}).status_code == 200
    assert client.get("/api/v1/campaigns/", headers={"Authorization": f"Bearer {tokens['supervisor']}"}).status_code == 403
    assert client.get("/api/v1/campaigns/", headers={"Authorization": f"Bearer {tokens['agent']}"}).status_code == 403

    # 4. /api/v1/reports/summary -> org_admin & supervisor allowed; agent blocked (403)
    assert client.get("/api/v1/reports/summary", headers={"Authorization": f"Bearer {tokens['org_admin']}"}).status_code == 200
    assert client.get("/api/v1/reports/summary", headers={"Authorization": f"Bearer {tokens['supervisor']}"}).status_code == 200
    assert client.get("/api/v1/reports/summary", headers={"Authorization": f"Bearer {tokens['agent']}"}).status_code == 403


def test_auth_js_route_rules_block_supervisor_from_knowledge():
    res = client.get("/auth.js")
    assert res.status_code == 200
    js = res.text
    assert "'/knowledge'" in js
    assert "'/queues'" in js
    assert "'/softphone'" in js
    assert "org_admin: '/dashboard'" in js
    assert "supervisor: '/queues'" in js
    assert "agent: '/softphone'" in js

