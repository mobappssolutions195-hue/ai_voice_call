import pytest
from fastapi.testclient import TestClient
from app.models.organisation import Organisation
from app.models.user import User


def get_token(client: TestClient, username: str, password: str = "DemoPass123!") -> str:
    res = client.post("/api/v1/auth/login", data={"username": username, "password": password})
    if res.status_code != 200:
        # Fallback to test password
        res = client.post("/api/v1/auth/login", data={"username": username, "password": "Password123!"})
    assert res.status_code == 200, f"Login failed for {username}: {res.text}"
    return res.json()["access_token"]


def test_sunrise_chat_endpoint_403_and_voice_works(client: TestClient):
    """
    Sunrise Clinic is voice-only (enabled_channels = ["voice"]).
    Calling a chat endpoint must return 403 Forbidden.
    Calling a voice endpoint must succeed (201 Created).
    """
    token_sunrise = get_token(client, "priya@sunriseclinic.com", "DemoPass123!")

    # 1. Chat endpoint must return 403
    chat_res = client.post(
        "/api/v1/chat/sessions",
        headers={"Authorization": f"Bearer {token_sunrise}"},
        json={"customer_name": "Test Visitor", "channel": "web"}
    )
    assert chat_res.status_code == 403
    assert "chat" in chat_res.json()["detail"].lower()

    # 2. Voice endpoint must succeed
    voice_res = client.post(
        "/api/v1/voice/call/start",
        headers={"Authorization": f"Bearer {token_sunrise}"},
        json={"caller_number": "+15551234567"}
    )
    assert voice_res.status_code == 201
    assert voice_res.json()["caller_number"] == "+15551234567"


def test_quickcart_voice_403_and_chat_works(client: TestClient):
    """
    QuickCart Store is chat+whatsapp only (enabled_channels = ["chat", "whatsapp"]).
    Calling a voice endpoint must return 403 Forbidden.
    Calling a chat endpoint must succeed (201 Created).
    """
    token_quickcart = get_token(client, "rohan@quickcart.com", "DemoPass123!")

    # 1. Voice endpoint must return 403
    voice_res = client.post(
        "/api/v1/voice/call/start",
        headers={"Authorization": f"Bearer {token_quickcart}"},
        json={"caller_number": "+15551234567"}
    )
    assert voice_res.status_code == 403
    assert "voice" in voice_res.json()["detail"].lower()

    # 2. Chat endpoint must succeed
    chat_res = client.post(
        "/api/v1/chat/sessions",
        headers={"Authorization": f"Bearer {token_quickcart}"},
        json={"customer_name": "Online Shopper", "channel": "web"}
    )
    assert chat_res.status_code == 201
    assert chat_res.json()["customer_name"] == "Online Shopper"


def test_owner_cannot_create_staff_without_company(client: TestClient):
    """
    On the Platform Owner side, the 'Add Staff Member' form must have a REQUIRED Company
    dropdown. An attempt to create staff without organisation_id returns HTTP 400.
    """
    owner_token = get_token(client, "owner@test.com", "Password123!")

    res = client.post(
        "/api/v1/users/",
        headers={"Authorization": f"Bearer {owner_token}"},
        json={
            "full_name": "No Org Agent",
            "email": "noorg_agent@test.com",
            "password": "Password123!",
            "role": "agent",
            "organisation_id": None
        }
    )
    assert res.status_code == 400
    assert "organisation_id" in res.json()["detail"].lower() or "company" in res.json()["detail"].lower()


def test_staff_of_sunrise_invisible_to_quickcart_admin(client: TestClient):
    """
    Tenant isolation verification:
    QuickCart admin can only see QuickCart staff; Sunrise staff are completely invisible.
    """
    token_quickcart = get_token(client, "rohan@quickcart.com", "DemoPass123!")

    res = client.get("/api/v1/users/", headers={"Authorization": f"Bearer {token_quickcart}"})
    assert res.status_code == 200
    users = res.json()
    emails = [u["email"] for u in users]

    assert "rohan@quickcart.com" in emails
    assert "priya@sunriseclinic.com" not in emails
    assert "amina@sunriseclinic.com" not in emails
    assert "admin_bank@test.com" not in emails


def test_all_staff_tab_shows_correct_company_per_user(client: TestClient):
    """
    Platform Owner 'All Staff' query returns users across companies with their correct organisation_name
    and created_by metadata.
    """
    owner_token = get_token(client, "owner@test.com", "Password123!")

    res = client.get("/api/v1/users/", headers={"Authorization": f"Bearer {owner_token}"})
    assert res.status_code == 200
    all_users = res.json()

    sunrise_user = next((u for u in all_users if u["email"] == "priya@sunriseclinic.com"), None)
    assert sunrise_user is not None
    assert sunrise_user["organisation_name"] == "Sunrise Clinic"
    assert sunrise_user["created_by"] == "Platform Owner"

    quickcart_user = next((u for u in all_users if u["email"] == "rohan@quickcart.com"), None)
    assert quickcart_user is not None
    assert quickcart_user["organisation_name"] == "QuickCart Store"
    assert quickcart_user["created_by"] == "Platform Owner"


def test_wizard_rejects_invalid_slug_and_logo(client: TestClient):
    """
    Onboard wizard validation tests:
    - Slug with uppercase, spaces, or invalid characters is rejected (400 or 422).
    - Invalid logo URL is rejected (400 or 422).
    - Enabling Voice without phone numbers is rejected (400 or 422).
    """
    owner_token = get_token(client, "owner@test.com", "Password123!")

    # 1. Invalid slug (contains spaces / uppercase / special characters)
    res_slug = client.post(
        "/api/v1/organisations/onboard",
        headers={"Authorization": f"Bearer {owner_token}"},
        json={
            "name": "Invalid Slug Org",
            "slug": "Invalid Slug 123!",
            "admin_full_name": "Test Admin",
            "admin_email": "admin@invalidslug.com",
            "admin_password": "Password123!"
        }
    )
    assert res_slug.status_code in (400, 422)

    # 2. Invalid logo URL (not http/https)
    res_logo = client.post(
        "/api/v1/organisations/onboard",
        headers={"Authorization": f"Bearer {owner_token}"},
        json={
            "name": "Invalid Logo Org",
            "slug": "invalid-logo-org",
            "logo_url": "javascript:alert('xss')",
            "phone_numbers": ["+18005550199"],
            "admin_full_name": "Test Admin",
            "admin_email": "admin@invalidlogo.com",
            "admin_password": "Password123!"
        }
    )
    assert res_logo.status_code in (400, 422)

    # 3. Voice enabled but no phone numbers provided
    res_phone = client.post(
        "/api/v1/organisations/onboard",
        headers={"Authorization": f"Bearer {owner_token}"},
        json={
            "name": "No Phone Org",
            "slug": "no-phone-org",
            "enabled_channels": ["voice"],
            "phone_numbers": [],
            "admin_full_name": "Test Admin",
            "admin_email": "admin@nophone.com",
            "admin_password": "Password123!"
        }
    )
    assert res_phone.status_code in (400, 422)


def test_company_details_api_sunrise_and_security_guards(client: TestClient):
    """
    Company Details endpoint (/api/v1/admin/organisations/{id}/details):
    - Platform owner receives complete 360° details: Sunrise has Voice ON, Chat OFF.
    - Non-owner (org admin) gets 403 Forbidden.
    - Unknown organisation id returns 404 Not Found.
    - Data of Sunrise never appears in QuickCart details.
    """
    owner_token = get_token(client, "owner@test.com", "Password123!")
    token_quickcart = get_token(client, "rohan@quickcart.com", "DemoPass123!")

    # Fetch organisations to retrieve IDs
    orgs_res = client.get("/api/v1/admin/organisations", headers={"Authorization": f"Bearer {owner_token}"})
    assert orgs_res.status_code == 200
    orgs = orgs_res.json()

    sunrise = next((o for o in orgs if o["slug"] == "sunrise-clinic"), None)
    quickcart = next((o for o in orgs if o["slug"] == "quickcart-store"), None)

    assert sunrise is not None, "Sunrise Clinic must be seeded"
    assert quickcart is not None, "QuickCart Store must be seeded"

    # 1. Sunrise Details as Platform Owner
    res = client.get(f"/api/v1/admin/organisations/{sunrise['id']}/details", headers={"Authorization": f"Bearer {owner_token}"})
    assert res.status_code == 200
    data = res.json()

    assert data["organisation"]["name"] == "Sunrise Clinic"
    assert data["services"]["voice"]["badge"] == "ON"
    assert data["services"]["voice"]["enabled"] is True
    assert data["services"]["chat"]["badge"] == "OFF"
    assert data["services"]["chat"]["enabled"] is False
    assert data["services"]["chat"]["status_text"] == "Not included in plan"
    assert data["company_info"]["legal_name"] == "Sunrise Clinic"
    assert len(data["staff"]) >= 2

    # 2. Org Admin gets 403
    res_admin = client.get(f"/api/v1/admin/organisations/{sunrise['id']}/details", headers={"Authorization": f"Bearer {token_quickcart}"})
    assert res_admin.status_code == 403

    # 3. Unknown ID gets 404
    res_404 = client.get("/api/v1/admin/organisations/00000000-0000-0000-0000-000000000000/details", headers={"Authorization": f"Bearer {owner_token}"})
    assert res_404.status_code == 404

    # 4. Cross-company data isolation: Sunrise staff does not appear in QuickCart details
    res_qc = client.get(f"/api/v1/admin/organisations/{quickcart['id']}/details", headers={"Authorization": f"Bearer {owner_token}"})
    assert res_qc.status_code == 200
    data_qc = res_qc.json()

    assert data_qc["organisation"]["name"] == "QuickCart Store"
    assert data_qc["services"]["chat"]["badge"] == "ON"
    assert data_qc["services"]["voice"]["badge"] == "OFF"

    qc_emails = [s["email"] for s in data_qc["staff"]]
    assert "priya@sunriseclinic.com" not in qc_emails
    assert "rohan@quickcart.com" in qc_emails


def test_org_admin_cannot_enable_service_not_granted_by_owner(client: TestClient):
    """
    Org Admin cannot enable a service that the Platform Owner has not enabled for them.
    QuickCart admin (chat+whatsapp) attempting to enable 'voice' gets 403 Forbidden.
    """
    token_quickcart = get_token(client, "rohan@quickcart.com", "DemoPass123!")

    # Find QuickCart ID
    owner_token = get_token(client, "owner@test.com", "Password123!")
    orgs = client.get("/api/v1/admin/organisations", headers={"Authorization": f"Bearer {owner_token}"}).json()
    quickcart = next(o for o in orgs if o["slug"] == "quickcart-store")

    res = client.patch(
        f"/api/v1/organisations/{quickcart['id']}",
        headers={"Authorization": f"Bearer {token_quickcart}"},
        json={"enabled_channels": ["voice", "chat", "whatsapp"]}
    )
    assert res.status_code == 403
    assert "not granted" in res.json()["detail"].lower()

