"""
tests/test_separate_login_urls.py

Task A acceptance tests:
- GET /platform/login          → 200
- GET /c/meridian-bank/login   → 200
- GET /c/does-not-exist/login  → 404
- Branding endpoint returns only name, logo_url, primary_color
- Login owner with org_slug=meridian-bank        → 403
- Login bank admin with org_slug=healthfirst-clinic → 403
- Login bank agent with portal=platform          → 403
- Login bank admin with org_slug=meridian-bank   → 200 (success)

Existing tests must still pass.
"""
import pytest
from fastapi.testclient import TestClient


# ─── Page Routes ──────────────────────────────────────────────────────────────

def test_platform_login_page_200(client: TestClient):
    """GET /platform/login → 200"""
    res = client.get("/platform/login")
    assert res.status_code == 200, f"Expected 200, got {res.status_code}"
    assert "Platform Owner" in res.text or "platform" in res.text.lower()


def test_company_login_page_200(client: TestClient):
    """GET /c/meridian-bank/login → 200"""
    res = client.get("/c/meridian-bank/login")
    assert res.status_code == 200, f"Expected 200, got {res.status_code}"
    assert "login" in res.text.lower() or "meridian" in res.text.lower()


def test_company_login_page_404_unknown(client: TestClient):
    """GET /c/does-not-exist/login → 404"""
    res = client.get("/c/does-not-exist/login")
    assert res.status_code == 404, f"Expected 404, got {res.status_code}"


# ─── Branding Endpoint ────────────────────────────────────────────────────────

def test_branding_endpoint_meridian_bank(client: TestClient):
    """GET /api/v1/public/organisations/meridian-bank/branding returns ONLY name, logo_url, primary_color"""
    res = client.get("/api/v1/public/organisations/meridian-bank/branding")
    assert res.status_code == 200, f"Expected 200, got {res.status_code}: {res.text}"
    data = res.json()
    # Only these three fields must be present
    assert "name" in data
    assert "logo_url" in data
    assert "primary_color" in data
    # Must NOT expose internal data
    forbidden_keys = {"id", "slug", "status", "is_active", "branding", "limits",
                      "max_concurrent_calls", "ai_minutes_quota", "users", "departments"}
    for k in forbidden_keys:
        assert k not in data, f"Internal field '{k}' was exposed in branding response"


def test_branding_endpoint_404_unknown(client: TestClient):
    """GET /api/v1/public/organisations/does-not-exist/branding → 404"""
    res = client.get("/api/v1/public/organisations/does-not-exist/branding")
    assert res.status_code == 404


# ─── Login Enforcement ────────────────────────────────────────────────────────

def _login(client: TestClient, email, password, org_slug=None, portal=None):
    """Helper: POST /api/v1/auth/login with optional org_slug / portal."""
    form = {"username": email, "password": password}
    if org_slug:
        form["org_slug"] = org_slug
    if portal:
        form["portal"] = portal
    return client.post(
        "/api/v1/auth/login",
        data=form,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )


def test_owner_login_with_org_slug_is_403(client: TestClient):
    """Platform owner logging in with org_slug=meridian-bank → 403"""
    res = _login(client, "owner@callcentre.platform", "OwnerPass123!", org_slug="meridian-bank")
    assert res.status_code == 403, f"Expected 403, got {res.status_code}: {res.text}"


def test_bank_admin_login_wrong_org_is_403(client: TestClient):
    """Bank admin (meridian-bank) logging in with org_slug=healthfirst-clinic → 403"""
    res = _login(client, "admin@meridianbank.com", "AdminPass123!", org_slug="healthfirst-clinic")
    assert res.status_code == 403, f"Expected 403, got {res.status_code}: {res.text}"


def test_bank_agent_login_with_portal_platform_is_403(client: TestClient):
    """Bank agent logging in with portal=platform → 403"""
    res = _login(client, "agent.john@meridianbank.com", "AgentPass123!", portal="platform")
    assert res.status_code == 403, f"Expected 403, got {res.status_code}: {res.text}"


def test_bank_admin_login_correct_org_is_200(client: TestClient):
    """Bank admin (meridian-bank) logging in with org_slug=meridian-bank → 200"""
    res = _login(client, "admin@meridianbank.com", "AdminPass123!", org_slug="meridian-bank")
    assert res.status_code == 200, f"Expected 200, got {res.status_code}: {res.text}"
    data = res.json()
    assert "access_token" in data
    assert data["user"]["role"] == "org_admin"

