from fastapi.testclient import TestClient


def test_platform_owner_lifecycle_create_activate_suspend(client: TestClient, token_owner: str):
    """
    Foundation & Platform Owner Test:
    1. Platform owner creates an organisation without code changes.
    2. Platform owner invites admin to the new organisation.
    3. Admin logs in and performs actions.
    4. Platform owner suspends the organisation without code changes.
    5. Admin is immediately blocked with HTTP 403 Forbidden.
    6. Platform owner activates the organisation.
    7. Admin access is restored.
    """
    # 1. Platform owner creates new organisation "Delta Logistics"
    create_res = client.post(
        "/api/v1/organisations/",
        headers={"Authorization": f"Bearer {token_owner}"},
        json={
            "name": "Delta Logistics",
            "slug": "delta-logistics",
            "status": "active",
            "branding": {"primary_color": "#ff9900"},
            "business_hours": {"mon_fri": "08:00-20:00"},
            "phone_numbers": ["+18009990000"],
            "languages": ["en"],
            "limits": {"max_concurrent_calls": 15, "ai_minutes_quota": 8000}
        }
    )
    assert create_res.status_code == 201
    delta_org = create_res.json()
    delta_org_id = delta_org["id"]
    assert delta_org["status"] == "active"
    assert delta_org["is_active"] is True

    # 2. Platform owner invites an admin for Delta Logistics
    invite_res = client.post(
        "/api/v1/auth/invite",
        headers={
            "Authorization": f"Bearer {token_owner}",
            "X-Organisation-ID": delta_org_id
        },
        json={
            "email": "admin@deltalogistics.com",
            "full_name": "Delta Operations Admin",
            "role": "org_admin",
            "password": "DeltaPassword123!"
        }
    )
    assert invite_res.status_code == 201

    # 3. Delta Admin logs in
    login_res = client.post(
        "/api/v1/auth/login",
        data={"username": "admin@deltalogistics.com", "password": "DeltaPassword123!"}
    )
    assert login_res.status_code == 200
    delta_token = login_res.json()["access_token"]

    # Delta Admin queries departments (initially empty)
    depts_res = client.get(
        "/api/v1/departments/",
        headers={"Authorization": f"Bearer {delta_token}"}
    )
    assert depts_res.status_code == 200
    assert len(depts_res.json()) == 0

    # 4. Platform owner suspends Delta Logistics without code changes
    suspend_res = client.post(
        f"/api/v1/organisations/{delta_org_id}/suspend",
        headers={"Authorization": f"Bearer {token_owner}"}
    )
    assert suspend_res.status_code == 200
    assert suspend_res.json()["status"] == "suspended"
    assert suspend_res.json()["is_active"] is False

    # 5. Delta Admin attempts to query -> IMMEDIATELY BLOCKED with 403 Forbidden!
    blocked_res = client.get(
        "/api/v1/departments/",
        headers={"Authorization": f"Bearer {delta_token}"}
    )
    assert blocked_res.status_code == 403
    assert "suspended" in blocked_res.json()["detail"].lower()

    # 6. Platform owner activates Delta Logistics
    activate_res = client.post(
        f"/api/v1/organisations/{delta_org_id}/activate",
        headers={"Authorization": f"Bearer {token_owner}"}
    )
    assert activate_res.status_code == 200
    assert activate_res.json()["status"] == "active"
    assert activate_res.json()["is_active"] is True

    # 7. Delta Admin access restored
    restored_res = client.get(
        "/api/v1/departments/",
        headers={"Authorization": f"Bearer {delta_token}"}
    )
    assert restored_res.status_code == 200

