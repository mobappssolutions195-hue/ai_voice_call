import pytest
from fastapi.testclient import TestClient
from app.core.config import settings
from app.models.organisation import Organisation, OrganisationStatus


def test_company_lookup_capitals_spaces_and_slug(client: TestClient):
    """
    1. The Company Login box accepts the company code OR name, case-insensitive;
       trim spaces and turn spaces into hyphens before lookup ('Sunrise Clinic' opens sunrise-clinic).
       The public lookup returns only branding.
    """
    # Lookup by exact slug
    res1 = client.get("/api/v1/public/organisations/sunrise-clinic/branding")
    assert res1.status_code == 200
    data1 = res1.json()
    assert data1["name"] == "Sunrise Clinic"
    assert "logo_url" in data1
    assert "primary_color" in data1
    assert "id" not in data1
    assert "status" not in data1

    # Lookup by name with spaces and capital letters: "Sunrise Clinic"
    res2 = client.get("/api/v1/public/organisations/Sunrise%20Clinic/branding")
    assert res2.status_code == 200
    assert res2.json()["name"] == "Sunrise Clinic"

    # Lookup by lowercase with space: "sunrise clinic"
    res3 = client.get("/api/v1/public/organisations/sunrise%20clinic/branding")
    assert res3.status_code == 200
    assert res3.json()["name"] == "Sunrise Clinic"

    # Lookup by name with extra leading/trailing whitespace
    res4 = client.get("/api/v1/public/organisations/%20%20Sunrise%20Clinic%20%20/branding")
    assert res4.status_code == 200
    assert res4.json()["name"] == "Sunrise Clinic"

    # Second company: "QuickCart Store" / "QUICKCART STORE"
    res5 = client.get("/api/v1/public/organisations/QUICKCART%20STORE/branding")
    assert res5.status_code == 200
    assert res5.json()["name"] == "QuickCart Store"


def test_unknown_code_and_suspended_company_error(client: TestClient, db):
    """
    2. Not found: 'No company with this code. Check the code your platform owner gave you.'
       Never reveal that a company exists but is suspended.
    """
    expected_msg = "No company with this code. Check the code your platform owner gave you."

    # Unknown company
    res_unknown = client.get("/api/v1/public/organisations/non-existent-company-xyz/branding")
    assert res_unknown.status_code == 404
    assert res_unknown.json()["detail"] == expected_msg

    # Create a suspended company to verify suspension is hidden
    suspended_org = Organisation(
        name="Hidden Suspended Corp",
        slug="hidden-suspended-corp",
        status=OrganisationStatus.SUSPENDED.value,
        is_active=False
    )
    db.add(suspended_org)
    db.commit()

    # Query suspended company -> Must return 404 with exact same message, never revealing it exists
    res_susp_slug = client.get("/api/v1/public/organisations/hidden-suspended-corp/branding")
    assert res_susp_slug.status_code == 404
    assert res_susp_slug.json()["detail"] == expected_msg

    res_susp_name = client.get("/api/v1/public/organisations/Hidden%20Suspended%20Corp/branding")
    assert res_susp_name.status_code == 404
    assert res_susp_name.json()["detail"] == expected_msg


def test_public_company_directory_endpoint(client: TestClient):
    """
    3. Endpoint GET /api/v1/public/organisations returns only name, slug, colour, logo,
       active companies only, sorted by name.
    """
    res = client.get("/api/v1/public/organisations")
    assert res.status_code == 200
    cards = res.json()
    assert len(cards) >= 2

    # Verify only name, slug, colour, logo are exposed
    for c in cards:
        assert set(c.keys()) == {"name", "slug", "colour", "logo"}
        assert c["name"]
        assert c["slug"]
        # Ensure suspended org is NOT in list
        assert c["slug"] != "hidden-suspended-corp"

    # Verify sorted alphabetically by name
    names = [c["name"] for c in cards]
    assert names == sorted(names)


def test_public_company_directory_flag_false_returns_404(client: TestClient, monkeypatch):
    """
    When PUBLIC_COMPANY_DIRECTORY is false, endpoint returns 404.
    """
    monkeypatch.setattr(settings, "PUBLIC_COMPANY_DIRECTORY", False)

    res = client.get("/api/v1/public/organisations")
    assert res.status_code == 404
    assert "disabled" in res.json()["detail"].lower()
