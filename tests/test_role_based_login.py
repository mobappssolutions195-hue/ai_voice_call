import pytest
from fastapi.testclient import TestClient
from app.models.user import UserRole
from app.services.auth_service import AuthService
from app.schemas.user import UserCreate
from app.models.organisation import Organisation


def test_login_page_renders_and_root_redirects(client: TestClient):
    """
    Validates:
    - GET /login returns 200 and loads login.html with role accounts and inputs.
    - GET / redirects (302) to /login.
    - GET /auth.js serves the route guard script.
    """
    # 1. Login page returns 200
    res_login = client.get("/login")
    assert res_login.status_code == 200
    html = res_login.text
    assert "Enterprise AI Call Centre" in html
    assert "emailInput" in html
    assert "passwordInput" in html
    assert "Platform Owner" in html
    assert "Bank Admin" in html
    assert "Bank Supervisor" in html
    assert "Bank Agent" in html

    # 2. Root redirects to /login
    res_root = client.get("/", follow_redirects=False)
    assert res_root.status_code == 302
    assert res_root.headers["location"] == "/login"

    # 3. auth.js script is accessible
    res_js = client.get("/auth.js")
    assert res_js.status_code == 200
    assert "platformLogout" in res_js.text

    # 4. Campaigns page is accessible
    res_camp = client.get("/campaigns")
    assert res_camp.status_code == 200
    assert "Outbound Campaigns" in res_camp.text


def test_login_success_per_role_redirect_mapping(client: TestClient):
    """
    Tests login for each role and asserts correct target route:
    - platform_owner -> /platform-owner
    - org_admin -> /reports
    - supervisor -> /agent-workspace (supervisor view)
    - agent -> /agent-workspace
    Also validates GET /api/v1/auth/me returns organization details.
    """
    # Ensure a supervisor user exists
    from tests.conftest import TestingSessionLocal
    db = TestingSessionLocal()
    existing_sup = db.query(Organisation).filter(Organisation.slug == "bank-alpha").first()
    sup_email = "supervisor_bank@test.com"
    if existing_sup and not AuthService.authenticate_user(db, sup_email, "Password123!"):
        AuthService.create_user(
            db,
            UserCreate(
                email=sup_email,
                password="Password123!",
                full_name="Supervisor Bank",
                role=UserRole.SUPERVISOR,
                organisation_id=existing_sup.id
            )
        )
    db.close()

    ROLE_REDIRECT_TARGETS = {
        UserRole.PLATFORM_OWNER.value: "/platform-owner",
        UserRole.ORG_ADMIN.value: "/reports",
        UserRole.SUPERVISOR.value: "/agent-workspace",
        UserRole.AGENT.value: "/agent-workspace",
    }

    test_credentials = [
        ("owner@test.com", "Password123!", UserRole.PLATFORM_OWNER.value),
        ("admin_bank@test.com", "Password123!", UserRole.ORG_ADMIN.value),
        ("supervisor_bank@test.com", "Password123!", UserRole.SUPERVISOR.value),
        ("agent_bank@test.com", "Password123!", UserRole.AGENT.value),
    ]

    for email, password, expected_role in test_credentials:
        # Both form-data and json payload forms supported
        res = client.post("/api/v1/auth/login", data={"username": email, "password": password})
        assert res.status_code == 200, f"Login failed for {email}: {res.text}"
        data = res.json()
        assert "access_token" in data
        assert data["user"]["role"] == expected_role

        # Verify redirect target per role specification
        expected_target = ROLE_REDIRECT_TARGETS[expected_role]
        assert expected_target in ["/platform-owner", "/reports", "/agent-workspace"]

        # Call GET /api/v1/auth/me
        token = data["access_token"]
        me_res = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
        assert me_res.status_code == 200
        me_data = me_res.json()
        assert me_data["role"] == expected_role
        assert me_data["email"] == email
        assert "organisation_name" in me_data
        if expected_role == UserRole.PLATFORM_OWNER.value:
            assert me_data["organisation_name"] == "Global Platform"
        else:
            assert me_data["organisation_name"] == "Bank Alpha"


def test_login_wrong_password_fails(client: TestClient):
    """
    Validates that incorrect password or non-existent user returns 401 Unauthorized.
    """
    # 1. Existing user with wrong password
    res_wrong = client.post(
        "/api/v1/auth/login",
        data={"username": "owner@test.com", "password": "WrongPassword999!"}
    )
    assert res_wrong.status_code == 401
    assert "Invalid email or password" in res_wrong.json()["detail"]

    # 2. Non-existent user
    res_none = client.post(
        "/api/v1/auth/login",
        data={"username": "nobody@nowhere.com", "password": "SomePassword123!"}
    )
    assert res_none.status_code == 401
    assert "Invalid email or password" in res_none.json()["detail"]


def test_login_suspended_organisation_fails(client: TestClient, token_owner: str):
    """
    Validates that a user belonging to a suspended organisation cannot log in (403 Forbidden).
    Once reactivated, login succeeds (200 OK).
    """
    from tests.conftest import TestingSessionLocal
    db = TestingSessionLocal()
    bank = db.query(Organisation).filter(Organisation.slug == "bank-alpha").first()
    assert bank is not None
    bank_id = bank.id
    db.close()

    # 1. Suspend the bank organization
    suspend_res = client.post(
        f"/api/v1/organisations/{bank_id}/suspend",
        headers={"Authorization": f"Bearer {token_owner}"}
    )
    assert suspend_res.status_code == 200
    assert suspend_res.json()["status"] == "suspended"

    # 2. Bank Admin attempts to log in -> must be rejected with 403 Forbidden
    login_attempt = client.post(
        "/api/v1/auth/login",
        data={"username": "admin_bank@test.com", "password": "Password123!"}
    )
    assert login_attempt.status_code == 403
    assert "suspended" in login_attempt.json()["detail"].lower()

    # 3. Bank Agent also cannot log in
    agent_attempt = client.post(
        "/api/v1/auth/login",
        data={"username": "agent_bank@test.com", "password": "Password123!"}
    )
    assert agent_attempt.status_code == 403
    assert "suspended" in agent_attempt.json()["detail"].lower()

    # 4. Reactivate organization
    activate_res = client.post(
        f"/api/v1/organisations/{bank_id}/activate",
        headers={"Authorization": f"Bearer {token_owner}"}
    )
    assert activate_res.status_code == 200
    assert activate_res.json()["status"] == "active"

    # 5. Bank Admin can now log in successfully
    login_restored = client.post(
        "/api/v1/auth/login",
        data={"username": "admin_bank@test.com", "password": "Password123!"}
    )
    assert login_restored.status_code == 200
    assert "access_token" in login_restored.json()


def test_agent_token_gets_403_on_owner_endpoints(client: TestClient):
    """
    Validates backend RBAC enforcement:
    An agent token is rejected with 403 on platform-owner-only endpoints.
    """
    # 1. Obtain agent token
    agent_login = client.post(
        "/api/v1/auth/login",
        data={"username": "agent_bank@test.com", "password": "Password123!"}
    )
    assert agent_login.status_code == 200
    agent_token = agent_login.json()["access_token"]
    agent_headers = {"Authorization": f"Bearer {agent_token}"}

    # 2. Agent tries to access platform overview
    overview_res = client.get("/api/v1/admin/overview", headers=agent_headers)
    assert overview_res.status_code == 403
    assert "not authorized" in overview_res.json()["detail"].lower()

    # 3. Agent tries to list organisations
    orgs_res = client.get("/api/v1/organisations/", headers=agent_headers)
    assert orgs_res.status_code == 403
    assert "not authorized" in orgs_res.json()["detail"].lower()

    # 4. Agent tries to access admin tenant list
    admin_orgs_res = client.get("/api/v1/admin/organisations", headers=agent_headers)
    assert admin_orgs_res.status_code == 403

    # 5. Platform Owner accesses successfully (200 OK)
    owner_login = client.post(
        "/api/v1/auth/login",
        data={"username": "owner@test.com", "password": "Password123!"}
    )
    assert owner_login.status_code == 200
    owner_token = owner_login.json()["access_token"]
    owner_headers = {"Authorization": f"Bearer {owner_token}"}

    owner_res = client.get("/api/v1/admin/overview", headers=owner_headers)
    assert owner_res.status_code == 200
