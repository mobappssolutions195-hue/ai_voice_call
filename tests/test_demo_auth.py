"""Tests for Step 4: DEMO_MODE gating, /app demo switcher, demo-personas, and demo-login."""
import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.core.config import settings
from app.core.security import get_password_hash
from app.models.organisation import Organisation
from app.models.user import User, UserRole
from tests.conftest import TestingSessionLocal

client = TestClient(app)


def _ensure_demo_org_and_users():
    db = TestingSessionLocal()
    try:
        demo_org = db.query(Organisation).filter(Organisation.slug == "demo-step4-org").first()
        if not demo_org:
            demo_org = Organisation(
                name="Demo Step4 Org",
                slug="demo-step4-org",
                is_active=True,
                show_in_demo_switcher=True,
            )
            db.add(demo_org)
            db.flush()

        non_demo_org = db.query(Organisation).filter(Organisation.slug == "hidden-step4-org").first()
        if not non_demo_org:
            non_demo_org = Organisation(
                name="Hidden Step4 Org",
                slug="hidden-step4-org",
                is_active=True,
                show_in_demo_switcher=False,
            )
            db.add(non_demo_org)
            db.flush()

        demo_user = db.query(User).filter(User.email == "demo_admin_step4@test.com").first()
        if not demo_user:
            demo_user = User(
                email="demo_admin_step4@test.com",
                full_name="Demo Admin",
                hashed_password=get_password_hash("Pass123!"),
                role=UserRole.ORG_ADMIN.value,
                organisation_id=demo_org.id,
                is_active=True,
                permissions={"title": "Head of CX"},
            )
            db.add(demo_user)
            db.flush()

        hidden_user = db.query(User).filter(User.email == "hidden_admin_step4@test.com").first()
        if not hidden_user:
            hidden_user = User(
                email="hidden_admin_step4@test.com",
                full_name="Hidden Admin",
                hashed_password=get_password_hash("Pass123!"),
                role=UserRole.ORG_ADMIN.value,
                organisation_id=non_demo_org.id,
                is_active=True,
            )
            db.add(hidden_user)
            db.flush()

        owner = db.query(User).filter(User.role == UserRole.PLATFORM_OWNER.value).first()
        db.commit()
        return demo_user.id, hidden_user.id, owner.id
    finally:
        db.close()


def test_demo_endpoints_disabled_when_demo_mode_false(monkeypatch):
    monkeypatch.setattr(settings, "DEMO_MODE", False)
    monkeypatch.setenv("DEMO_MODE", "false")

    assert client.get("/app").status_code == 404
    assert client.get("/api/v1/public/demo-personas").status_code == 404
    assert client.post("/api/v1/auth/demo-login", json={"user_id": "any"}).status_code == 404


def test_demo_personas_and_login_when_demo_mode_true(monkeypatch):
    demo_uid, hidden_uid, owner_id = _ensure_demo_org_and_users()
    monkeypatch.setattr(settings, "DEMO_MODE", True)
    monkeypatch.setenv("DEMO_MODE", "true")

    # 1. Landing & /app serve HTML
    res_root = client.get("/", follow_redirects=False)
    assert res_root.status_code == 200
    assert "Every call answered. Every tenant kept apart." in res_root.text

    res_app = client.get("/app")
    assert res_app.status_code == 200
    assert "Who are you signing in as?" in res_app.text

    # 2. /api/v1/public/demo-personas returns only show_in_demo_switcher=True orgs and never platform_owner
    res_list = client.get("/api/v1/public/demo-personas")
    assert res_list.status_code == 200
    orgs = res_list.json()
    slugs = {o["slug"] for o in orgs}
    assert "demo-step4-org" in slugs
    assert "hidden-step4-org" not in slugs
    all_roles = {p["role"] for o in orgs for p in o["personas"]}
    assert UserRole.PLATFORM_OWNER.value not in all_roles

    # 3. demo-login succeeds for demo org user and returns JWT
    res_login = client.post("/api/v1/auth/demo-login", json={"user_id": demo_uid})
    assert res_login.status_code == 200
    body = res_login.json()
    assert body["access_token"]
    assert body["user"]["id"] == demo_uid

    # 4. demo-login rejects platform_owner with 403
    res_owner = client.post("/api/v1/auth/demo-login", json={"user_id": owner_id})
    assert res_owner.status_code == 403

    # 5. demo-login rejects user from non-demo org (show_in_demo_switcher=False) with 403
    res_hidden = client.post("/api/v1/auth/demo-login", json={"user_id": hidden_uid})
    assert res_hidden.status_code == 403

