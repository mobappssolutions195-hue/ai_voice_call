from fastapi.testclient import TestClient


def test_platform_owner_can_manage_organisations(client: TestClient, token_owner: str, token_admin_a: str):
    """
    RBAC Test:
    Only platform_owner can create or list all organisations.
    org_admin and lower roles must receive HTTP 403 Forbidden.
    """
    # 1. Platform Owner lists organisations -> 200 OK
    res_owner = client.get(
        "/api/v1/organisations/",
        headers={"Authorization": f"Bearer {token_owner}"}
    )
    assert res_owner.status_code == 200
    assert len(res_owner.json()) >= 2

    # 2. Org Admin attempts to list all organisations -> 403 Forbidden
    res_admin = client.get(
        "/api/v1/organisations/",
        headers={"Authorization": f"Bearer {token_admin_a}"}
    )
    assert res_admin.status_code == 403


def test_agent_cannot_upload_knowledge_base(client: TestClient, token_agent_a: str, token_admin_a: str):
    """
    RBAC Test:
    Agent role cannot upload knowledge base documents (must be org_admin or platform_owner).
    """
    # 1. Agent attempts upload -> 403 Forbidden
    res_agent = client.post(
        "/api/v1/kb/documents",
        headers={"Authorization": f"Bearer {token_agent_a}"},
        json={
            "title": "Agent Unauthorized Policy",
            "content": "This policy should not be uploadable by an agent.",
            "source_type": "policy"
        }
    )
    assert res_agent.status_code == 403

    # 2. Org Admin uploads -> 201 Created
    res_admin = client.post(
        "/api/v1/kb/documents",
        headers={"Authorization": f"Bearer {token_admin_a}"},
        json={
            "title": "Admin Authorized Policy",
            "content": "Approved document uploaded by authorized administrator.",
            "source_type": "policy"
        }
    )
    assert res_admin.status_code == 201

