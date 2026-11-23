from fastapi.testclient import TestClient
from app.core.tenant import scoped_query
from app.models.department import Department
from app.models.user import User
from tests.conftest import TestingSessionLocal


def test_tenant_scoping_helper_direct_query():
    """
    Test tenant-scoping helper directly:
    Verifies that scoped_query(db, Model, tenant_id) automatically appends
    .filter(Model.organisation_id == tenant_id) and returns ONLY rows for that tenant.
    """
    db = TestingSessionLocal()
    try:
        # Get all users in system
        all_users = db.query(User).filter(User.organisation_id.isnot(None)).all()
        assert len(all_users) >= 4

        # Pick Org A's ID from one of the users
        org_a_id = all_users[0].organisation_id

        # Use scoped_query helper for Org A
        scoped_users_a = scoped_query(db, User, tenant_id=org_a_id).all()
        assert len(scoped_users_a) >= 2
        # Verify 100% of returned users belong strictly to org_a_id
        for u in scoped_users_a:
            assert str(u.organisation_id) == str(org_a_id)

        # Scoped query for departments
        scoped_depts_a = scoped_query(db, Department, tenant_id=org_a_id).all()
        for d in scoped_depts_a:
            assert str(d.organisation_id) == str(org_a_id)
    finally:
        db.close()


def test_tenant_isolation_departments(client: TestClient, token_admin_a: str, token_admin_b: str):
    """
    Tenant Isolation Test:
    Org A (Bank) and Org B (Clinic) query departments.
    Each must receive strictly their own departments. Zero leakage.
    """
    # 1. Admin A lists departments
    res_a = client.get(
        "/api/v1/departments/",
        headers={"Authorization": f"Bearer {token_admin_a}"}
    )
    assert res_a.status_code == 200
    depts_a = res_a.json()
    names_a = [d["name"] for d in depts_a]
    assert "Bank Fraud Dept" in names_a
    assert "Clinic Triage Dept" not in names_a

    # 2. Admin B lists departments
    res_b = client.get(
        "/api/v1/departments/",
        headers={"Authorization": f"Bearer {token_admin_b}"}
    )
    assert res_b.status_code == 200
    depts_b = res_b.json()
    names_b = [d["name"] for d in depts_b]
    assert "Clinic Triage Dept" in names_b
    assert "Bank Fraud Dept" not in names_b

    # 3. Direct access rejection: Org A tries to fetch Org B's department by ID
    clinic_dept_id = depts_b[0]["id"]
    res_cross = client.get(
        f"/api/v1/departments/{clinic_dept_id}",
        headers={"Authorization": f"Bearer {token_admin_a}"}
    )
    assert res_cross.status_code == 404
    assert res_cross.json()["detail"] == "Department not found"


def test_tenant_isolation_users(client: TestClient, token_admin_a: str, token_admin_b: str):
    """
    Tenant Isolation Test:
    Org A staff listing returns ONLY Org A users, never Org B users.
    """
    res_a = client.get(
        "/api/v1/users/",
        headers={"Authorization": f"Bearer {token_admin_a}"}
    )
    assert res_a.status_code == 200
    emails_a = [u["email"] for u in res_a.json()]
    assert "admin_bank@test.com" in emails_a
    assert "admin_clinic@test.com" not in emails_a
    assert "agent_clinic@test.com" not in emails_a


def test_tenant_isolation_documents(client: TestClient, token_admin_a: str, token_admin_b: str):
    """
    Tenant Isolation Test:
    Org A uploads a document. Org B must NEVER be able to view, list, or search it.
    """
    # 1. Admin A uploads a confidential policy for Org A
    doc_res = client.post(
        "/api/v1/kb/documents",
        headers={"Authorization": f"Bearer {token_admin_a}"},
        json={
            "title": "Bank Alpha Wire Security Rules",
            "source_type": "policy",
            "category": "Confidential",
            "content": "Wire transfers exceeding $10,000 require dual signature authorization.",
            "is_published": True
        }
    )
    assert doc_res.status_code == 201
    doc_id = doc_res.json()["id"]

    # 2. Admin A lists documents -> sees Org A document
    docs_a = client.get(
        "/api/v1/kb/documents",
        headers={"Authorization": f"Bearer {token_admin_a}"}
    )
    assert docs_a.status_code == 200
    ids_a = [d["id"] for d in docs_a.json()]
    assert doc_id in ids_a

    # 3. Admin B lists documents -> MUST NOT see Org A document
    docs_b = client.get(
        "/api/v1/kb/documents",
        headers={"Authorization": f"Bearer {token_admin_b}"}
    )
    assert docs_b.status_code == 200
    ids_b = [d["id"] for d in docs_b.json()]
    assert doc_id not in ids_b

    # 4. Admin B searches for Org A's confidential topic -> MUST NOT find it
    search_b = client.post(
        "/api/v1/kb/search",
        headers={"Authorization": f"Bearer {token_admin_b}"},
        json={"query": "dual signature wire transfer", "top_k": 3}
    )
    assert search_b.status_code == 200
    matches_b = search_b.json()["matches"]
    assert len(matches_b) == 0


def test_cross_tenant_spoofing_rejected(client: TestClient, token_admin_a: str):
    """
    Security Test:
    Attempting to spoof X-Organisation-ID header when token belongs to another org
    must be strictly rejected with HTTP 403 Forbidden.
    """
    fake_header = {"Authorization": f"Bearer {token_admin_a}", "X-Organisation-ID": "fake-org-b-id"}
    res = client.get("/api/v1/kb/documents", headers=fake_header)
    assert res.status_code == 403
    assert "Cross-tenant access attempted" in res.json()["detail"]
