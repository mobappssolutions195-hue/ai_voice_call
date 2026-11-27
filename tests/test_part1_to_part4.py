import os
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from app.models.organisation import Organisation
from app.models.audit import OrganisationAuditLog
from app.models.user import User


def get_token(client: TestClient, username: str, password: str = "DemoPass123!") -> str:
    res = client.post("/api/v1/auth/login", data={"username": username, "password": password})
    if res.status_code != 200:
        res = client.post("/api/v1/auth/login", data={"username": username, "password": "Password123!"})
    assert res.status_code == 200, f"Login failed for {username}: {res.text}"
    return res.json()["access_token"]


def test_sunrise_navigation_and_services(client: TestClient):
    """
    Sunrise Clinic shows only Voice enabled in navigation items and services.
    Voice-only company has no chat/campaign in navigation.
    """
    token_priya = get_token(client, "priya@sunriseclinic.com", "DemoPass123!")

    nav_res = client.get("/api/v1/me/navigation", headers={"Authorization": f"Bearer {token_priya}"})
    assert nav_res.status_code == 200
    nav_data = nav_res.json()
    assert nav_data["organisation_name"] == "Sunrise Clinic"
    assert nav_data["enabled_channels"] == ["voice"]

    titles = [item["title"] for item in nav_data["items"]]
    assert len(titles) == 16
    assert "Call history" in titles
    assert "Dashboard" in titles


def test_quickcart_navigation_chat_only(client: TestClient):
    """
    QuickCart Store has chat and whatsapp only.
    Returns Base44 org_admin 16-item navigation and QuickCart enabled_channels.
    """
    token_rohan = get_token(client, "rohan@quickcart.com", "DemoPass123!")

    nav_res = client.get("/api/v1/me/navigation", headers={"Authorization": f"Bearer {token_rohan}"})
    assert nav_res.status_code == 200
    nav_data = nav_res.json()
    assert nav_data["organisation_name"] == "QuickCart Store"
    assert "voice" not in nav_data["enabled_channels"]
    assert "chat" in nav_data["enabled_channels"]

    titles = [item["title"] for item in nav_data["items"]]
    assert len(titles) == 16
    assert "Web chatbot" in titles
    assert "WhatsApp" in titles


def test_editing_services_updates_channels_and_creates_audit_log(client: TestClient, db: Session):
    """
    Editing services updates enabled_channels and writes an OrganisationAuditLog row.
    """
    owner_token = get_token(client, "owner@test.com", "Password123!")

    # Find Sunrise Clinic
    org = db.query(Organisation).filter(Organisation.slug == "sunrise-clinic").first()
    assert org is not None

    # Update services to voice + chat
    update_res = client.post(
        f"/api/v1/admin/organisations/{org.id}/limits",
        headers={"Authorization": f"Bearer {owner_token}"},
        json={
            "max_concurrent_calls": 15,
            "ai_minutes_quota": 2500,
            "monthly_chat_messages_limit": 500,
            "monthly_whatsapp_limit": 0,
            "monthly_campaign_messages_limit": 0,
            "usage_overage_policy": "block",
            "enabled_channels": ["voice", "chat"]
        }
    )
    assert update_res.status_code == 200
    updated_org = update_res.json()
    assert "chat" in updated_org["enabled_channels"]
    assert "voice" in updated_org["enabled_channels"]

    # Check OrganisationAuditLog
    audit_logs = db.query(OrganisationAuditLog).filter(
        OrganisationAuditLog.organisation_id == org.id,
        OrganisationAuditLog.action == "services_updated"
    ).all()
    assert len(audit_logs) >= 1
    assert "voice" in audit_logs[-1].new_value.get("enabled_channels", [])
    assert "chat" in audit_logs[-1].new_value.get("enabled_channels", [])

    # Rollback to voice-only for remaining tests
    client.post(
        f"/api/v1/admin/organisations/{org.id}/limits",
        headers={"Authorization": f"Bearer {owner_token}"},
        json={
            "max_concurrent_calls": 10,
            "ai_minutes_quota": 2000,
            "monthly_chat_messages_limit": 0,
            "monthly_whatsapp_limit": 0,
            "monthly_campaign_messages_limit": 0,
            "usage_overage_policy": "block",
            "enabled_channels": ["voice"]
        }
    )


def test_disabling_voice_makes_call_return_403(client: TestClient, db: Session):
    """
    Disabling voice makes a new voice call return 403 immediately.
    """
    owner_token = get_token(client, "owner@test.com", "Password123!")
    org = db.query(Organisation).filter(Organisation.slug == "sunrise-clinic").first()
    assert org is not None

    token_priya = get_token(client, "priya@sunriseclinic.com", "DemoPass123!")

    # Disable voice (set to chat only)
    res = client.post(
        f"/api/v1/admin/organisations/{org.id}/limits",
        headers={"Authorization": f"Bearer {owner_token}"},
        json={
            "max_concurrent_calls": 5,
            "ai_minutes_quota": 100,
            "monthly_chat_messages_limit": 500,
            "monthly_whatsapp_limit": 0,
            "monthly_campaign_messages_limit": 0,
            "usage_overage_policy": "block",
            "enabled_channels": ["chat"]
        }
    )
    assert res.status_code == 200

    # New call must immediately fail with 403
    call_res = client.post(
        "/api/v1/voice/call/start",
        headers={"Authorization": f"Bearer {token_priya}"},
        json={"caller_number": "+15551234567"}
    )
    assert call_res.status_code == 403
    assert "voice" in call_res.json()["detail"].lower()

    # Re-enable voice
    client.post(
        f"/api/v1/admin/organisations/{org.id}/limits",
        headers={"Authorization": f"Bearer {owner_token}"},
        json={
            "max_concurrent_calls": 10,
            "ai_minutes_quota": 2000,
            "monthly_chat_messages_limit": 0,
            "monthly_whatsapp_limit": 0,
            "monthly_campaign_messages_limit": 0,
            "usage_overage_policy": "block",
            "enabled_channels": ["voice"]
        }
    )


def test_agent_never_sees_settings_or_users_403(client: TestClient):
    """
    Agent role cannot access /api/v1/users/ or org settings (returns 403 Forbidden).
    """
    token_amina = get_token(client, "amina@sunriseclinic.com", "DemoPass123!")

    # Attempt to access users endpoint
    res = client.get("/api/v1/users/", headers={"Authorization": f"Bearer {token_amina}"})
    assert res.status_code == 403

    # Attempt to access an organisation details endpoint
    res2 = client.get("/api/v1/organisations/00000000-0000-0000-0000-000000000001", headers={"Authorization": f"Bearer {token_amina}"})
    assert res2.status_code in (403, 404)

    # In navigation, Agent has no Settings or Team & Staff
    nav_res = client.get("/api/v1/me/navigation", headers={"Authorization": f"Bearer {token_amina}"})
    assert nav_res.status_code == 200
    titles = [item["title"] for item in nav_res.json()["items"]]
    assert "Settings" not in titles
    assert "Team & Staff" not in titles
    assert "Organisations" not in titles


def test_owner_navigation(client: TestClient):
    """
    Platform owner navigation contains Dashboard, Organisations, All Staff, Usage & Billing, Reports, System Health, Audit Log.
    No Campaigns, Agent Workspace, or Softphone.
    """
    owner_token = get_token(client, "owner@test.com", "Password123!")
    nav_res = client.get("/api/v1/me/navigation", headers={"Authorization": f"Bearer {owner_token}"})
    assert nav_res.status_code == 200
    titles = [item["title"] for item in nav_res.json()["items"]]
    assert "Dashboard" in titles
    assert "Organisations" in titles
    assert "All Staff" in titles
    assert "Usage & Billing" in titles
    assert "Reports" in titles
    assert "System Health" in titles
    assert "Audit Log" in titles

    assert "Campaigns" not in titles
    assert "Agent Desk and Voice Softphone" not in titles
    assert "Voice Softphone" not in titles


def test_voice_only_chat_api_returns_403(client: TestClient):
    """
    Sunrise Clinic is voice-only. Chat API must return 403 Forbidden.
    """
    token_priya = get_token(client, "priya@sunriseclinic.com", "DemoPass123!")
    chat_res = client.post(
        "/api/v1/chat/sessions",
        headers={"Authorization": f"Bearer {token_priya}"},
        json={"customer_name": "Test Patient", "channel": "web"}
    )
    assert chat_res.status_code == 403
    assert "chat" in chat_res.json()["detail"].lower()


def test_chat_only_voice_api_returns_403(client: TestClient):
    """
    QuickCart Store is chat/whatsapp only. Voice API must return 403 Forbidden.
    """
    token_rohan = get_token(client, "rohan@quickcart.com", "DemoPass123!")
    voice_res = client.post(
        "/api/v1/voice/call/start",
        headers={"Authorization": f"Bearer {token_rohan}"},
        json={"caller_number": "+15559876543"}
    )
    assert voice_res.status_code == 403
    assert "voice" in voice_res.json()["detail"].lower()


def test_owner_cannot_create_staff_without_company(client: TestClient):
    """
    Platform Owner must explicitly provide organisation_id when creating staff (returns 400).
    """
    owner_token = get_token(client, "owner@test.com", "Password123!")
    res = client.post(
        "/api/v1/users/",
        headers={"Authorization": f"Bearer {owner_token}"},
        json={
            "full_name": "Unassigned Agent",
            "email": "unassigned@test.com",
            "password": "Password123!",
            "role": "agent",
            "organisation_id": None
        }
    )
    assert res.status_code == 400
    assert "organisation_id" in res.json()["detail"].lower() or "company" in res.json()["detail"].lower()


def test_admin_tenant_isolation_staff_visibility(client: TestClient):
    """
    Admin of one company cannot see another company's staff members.
    """
    token_rohan = get_token(client, "rohan@quickcart.com", "DemoPass123!")
    res = client.get("/api/v1/users/", headers={"Authorization": f"Bearer {token_rohan}"})
    assert res.status_code == 200
    users = res.json()
    emails = [u["email"] for u in users]
    assert "rohan@quickcart.com" in emails
    assert "priya@sunriseclinic.com" not in emails
    assert "amina@sunriseclinic.com" not in emails
    assert "admin_bank@test.com" not in emails

