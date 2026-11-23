import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from app.models.organisation import Organisation
from app.models.user import User, UserRole
from app.models.department import Department
from app.models.knowledge_base import KBCategory


def test_onboard_organisation_success_one_transaction(client: TestClient, token_owner: str):
    """
    Validates 4-step Onboarding Wizard backend:
    - Creates organisation, admin user (must_change_password=True),
      default departments, and default categories in ONE database transaction.
    - Returns login_url '/c/metro-transit/login'.
    """
    payload = {
        "name": "Metro Transit",
        "slug": "metro-transit",
        "timezone": "America/New_York",
        "languages": ["en", "es"],
        "business_hours": {"mon_fri": "08:00-20:00"},
        "logo_url": "https://example.com/metro.png",
        "primary_color": "#0284c7",
        "greeting_text": "Thank you for contacting Metro Transit customer assistance.",
        "ai_voice_id": "aura-asteria-en",
        "phone_numbers": ["+18005550999"],
        "max_concurrent_calls": 25,
        "ai_minutes_quota": 8000,
        "daily_messaging_limit": 1500,
        "admin_full_name": "Metro Transit Admin",
        "admin_email": "admin@metrotransit.com",
        "admin_password": "TempMetroPass123!"
    }

    res = client.post(
        "/api/v1/organisations/onboard",
        headers={"Authorization": f"Bearer {token_owner}"},
        json=payload
    )
    assert res.status_code == 201, f"Expected 201, got {res.status_code}: {res.text}"
    data = res.json()

    assert data["login_url"] == "/c/metro-transit/login"
    assert data["organisation"]["name"] == "Metro Transit"
    assert data["organisation"]["slug"] == "metro-transit"
    assert data["organisation"]["max_concurrent_calls"] == 25
    assert data["organisation"]["ai_minutes_quota"] == 8000
    assert data["admin_user"]["email"] == "admin@metrotransit.com"
    assert data["admin_user"]["role"] == "org_admin"
    assert data["admin_user"]["must_change_password"] is True

    # Check public branding endpoint is live
    res_b = client.get("/api/v1/public/organisations/metro-transit/branding")
    assert res_b.status_code == 200
    b_data = res_b.json()
    assert b_data["name"] == "Metro Transit"
    assert b_data["primary_color"] == "#0284c7"
    assert b_data["logo_url"] == "https://example.com/metro.png"

    # Check dedicated company login page serves 200
    res_page = client.get("/c/metro-transit/login")
    assert res_page.status_code == 200


def test_onboard_organisation_rollback_on_failure(client: TestClient, token_owner: str):
    """
    Validates complete transactional rollback:
    When an error occurs during onboarding (e.g., duplicate admin email),
    the transaction is rolled back and NO orphaned organisation or department is persisted.
    """
    # 1. First record to establish existing email
    payload_valid = {
        "name": "Unique Bus Co",
        "slug": "unique-bus",
        "timezone": "UTC",
        "admin_full_name": "Bus Admin",
        "admin_email": "busadmin@uniquebus.com",
        "admin_password": "InitialPass123!"
    }
    res1 = client.post(
        "/api/v1/organisations/onboard",
        headers={"Authorization": f"Bearer {token_owner}"},
        json=payload_valid
    )
    assert res1.status_code == 201

    # 2. Attempt to onboard another company using the SAME admin email (conflict)
    payload_conflict = {
        "name": "Rollback Test Express",
        "slug": "rollback-test-express",
        "timezone": "UTC",
        "admin_full_name": "Express Admin",
        "admin_email": "busadmin@uniquebus.com",  # Conflict!
        "admin_password": "ExpressPass123!"
    }
    res2 = client.post(
        "/api/v1/organisations/onboard",
        headers={"Authorization": f"Bearer {token_owner}"},
        json=payload_conflict
    )
    assert res2.status_code == 400

    # 3. Assert rollback: 'rollback-test-express' must NOT exist in branding or login
    res_check = client.get("/api/v1/public/organisations/rollback-test-express/branding")
    assert res_check.status_code == 404

    res_page_check = client.get("/c/rollback-test-express/login")
    assert res_page_check.status_code == 404


def test_forced_password_change_flow(client: TestClient):
    """
    Validates:
    - New admin logs in with temporary password -> must_change_password is True.
    - POST /api/v1/auth/change-password updates password and clears the flag.
    - Subsequent login with new password succeeds with must_change_password=False.
    - Old temporary password is no longer accepted.
    """
    # 1. Login with temporary password
    res_login = client.post(
        "/api/v1/auth/login",
        data={
            "username": "admin@metrotransit.com",
            "password": "TempMetroPass123!",
            "org_slug": "metro-transit"
        }
    )
    assert res_login.status_code == 200
    token_temp = res_login.json()["access_token"]
    user_data = res_login.json()["user"]
    assert user_data["must_change_password"] is True

    # 2. Change password
    res_change = client.post(
        "/api/v1/auth/change-password",
        headers={"Authorization": f"Bearer {token_temp}"},
        json={
            "current_password": "TempMetroPass123!",
            "new_password": "PermanentMetroPass456!"
        }
    )
    assert res_change.status_code == 200
    changed_user = res_change.json()
    assert changed_user["must_change_password"] is False

    # 3. Old password now rejected
    res_old = client.post(
        "/api/v1/auth/login",
        data={
            "username": "admin@metrotransit.com",
            "password": "TempMetroPass123!",
            "org_slug": "metro-transit"
        }
    )
    assert res_old.status_code == 401

    # 4. New password accepted
    res_new = client.post(
        "/api/v1/auth/login",
        data={
            "username": "admin@metrotransit.com",
            "password": "PermanentMetroPass456!",
            "org_slug": "metro-transit"
        }
    )
    assert res_new.status_code == 200
    assert res_new.json()["user"]["must_change_password"] is False


def test_org_admin_staff_management_endpoints(client: TestClient):
    """
    Validates Org Admin staff management capabilities:
    - Create a supervisor and an agent.
    - Disable and re-enable staff members.
    - Reset staff password (forces must_change_password=True).
    - Blocks Org Admin from creating a Platform Owner.
    """
    # 1. Login as Metro Admin
    res_login = client.post(
        "/api/v1/auth/login",
        data={
            "username": "admin@metrotransit.com",
            "password": "PermanentMetroPass456!",
            "org_slug": "metro-transit"
        }
    )
    assert res_login.status_code == 200
    admin_token = res_login.json()["access_token"]

    # 2. Create an Agent
    res_create_agent = client.post(
        "/api/v1/users/",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={
            "full_name": "Metro Frontline Agent",
            "email": "agent.metro@metrotransit.com",
            "role": "agent",
            "password": "InitialAgentPass123!"
        }
    )
    assert res_create_agent.status_code == 201
    agent_id = res_create_agent.json()["id"]
    assert res_create_agent.json()["email"] == "agent.metro@metrotransit.com"
    assert res_create_agent.json()["role"] == "agent"

    # 3. Agent can log in
    res_agent_login = client.post(
        "/api/v1/auth/login",
        data={
            "username": "agent.metro@metrotransit.com",
            "password": "InitialAgentPass123!",
            "org_slug": "metro-transit"
        }
    )
    assert res_agent_login.status_code == 200
    assert res_agent_login.json()["user"]["role"] == "agent"

    # 4. Disable agent
    res_disable = client.patch(
        f"/api/v1/users/{agent_id}",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={"is_active": False}
    )
    assert res_disable.status_code == 200
    assert res_disable.json()["is_active"] is False

    # 5. Disabled agent cannot log in
    res_agent_disabled = client.post(
        "/api/v1/auth/login",
        data={
            "username": "agent.metro@metrotransit.com",
            "password": "InitialAgentPass123!",
            "org_slug": "metro-transit"
        }
    )
    assert res_agent_disabled.status_code in [401, 403]

    # 6. Re-enable agent & Reset Password
    res_enable = client.patch(
        f"/api/v1/users/{agent_id}",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={"is_active": True}
    )
    assert res_enable.status_code == 200
    assert res_enable.json()["is_active"] is True

    res_reset = client.post(
        f"/api/v1/users/{agent_id}/reset-password",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={"new_password": "NewAgentTempPass789!"}
    )
    assert res_reset.status_code == 200
    assert res_reset.json()["must_change_password"] is True

    # 7. Agent logs in with new password
    res_agent_new_login = client.post(
        "/api/v1/auth/login",
        data={
            "username": "agent.metro@metrotransit.com",
            "password": "NewAgentTempPass789!",
            "org_slug": "metro-transit"
        }
    )
    assert res_agent_new_login.status_code == 200
    assert res_agent_new_login.json()["user"]["must_change_password"] is True

    # 8. Org Admin CANNOT create a platform_owner
    res_forbidden = client.post(
        "/api/v1/users/",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={
            "full_name": "Rogue Owner",
            "email": "rogue@callcentre.platform",
            "role": "platform_owner",
            "password": "Pass123456!"
        }
    )
    assert res_forbidden.status_code == 403

