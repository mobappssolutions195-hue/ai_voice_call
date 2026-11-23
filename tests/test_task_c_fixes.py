import pytest
from fastapi.testclient import TestClient
from tests.conftest import TestingSessionLocal
from app.models.organisation import Organisation
from app.models.call import CallSession, CallStatus
from app.core.rate_limiter import login_rate_limiter


def test_org_admin_cannot_invite_platform_owner_or_org_admin(
    client: TestClient,
    token_admin_a: str,
    token_owner: str
):
    """
    Item 1:
    An org_admin cannot create a platform_owner or org_admin through /auth/invite (returns 403).
    Only platform_owner may create platform_owner or org_admin.
    org_admin may create only supervisor and agent in their own organisation (returns 201).
    """
    # 1. Org admin attempts to invite platform_owner -> 403 Forbidden
    res_rogue_owner = client.post(
        "/api/v1/auth/invite",
        headers={"Authorization": f"Bearer {token_admin_a}"},
        json={
            "email": "rogue_owner@meridianbank.com",
            "full_name": "Rogue Platform Owner",
            "role": "platform_owner",
            "password": "Password123!"
        }
    )
    assert res_rogue_owner.status_code == 403
    assert "may only create Supervisors or Agents" in res_rogue_owner.json()["detail"]

    # 2. Org admin attempts to invite org_admin -> 403 Forbidden
    res_rogue_admin = client.post(
        "/api/v1/auth/invite",
        headers={"Authorization": f"Bearer {token_admin_a}"},
        json={
            "email": "rogue_admin@meridianbank.com",
            "full_name": "Rogue Org Admin",
            "role": "org_admin",
            "password": "Password123!"
        }
    )
    assert res_rogue_admin.status_code == 403
    assert "may only create Supervisors or Agents" in res_rogue_admin.json()["detail"]

    # 3. Org admin invites supervisor -> 201 Created
    res_sup = client.post(
        "/api/v1/auth/invite",
        headers={"Authorization": f"Bearer {token_admin_a}"},
        json={
            "email": "valid_supervisor@meridianbank.com",
            "full_name": "Valid Supervisor",
            "role": "supervisor",
            "password": "Password123!"
        }
    )
    assert res_sup.status_code == 201
    assert res_sup.json()["role"] == "supervisor"

    # 4. Org admin invites agent -> 201 Created
    res_agent = client.post(
        "/api/v1/auth/invite",
        headers={"Authorization": f"Bearer {token_admin_a}"},
        json={
            "email": "valid_agent@meridianbank.com",
            "full_name": "Valid Agent",
            "role": "agent",
            "password": "Password123!"
        }
    )
    assert res_agent.status_code == 201
    assert res_agent.json()["role"] == "agent"

    # 5. Platform Owner can invite org_admin -> 201 Created
    res_owner_invites_admin = client.post(
        "/api/v1/auth/invite",
        headers={"Authorization": f"Bearer {token_owner}"},
        json={
            "email": "legit_org_admin@newco.com",
            "full_name": "Legit Org Admin",
            "role": "org_admin",
            "password": "Password123!"
        }
    )
    assert res_owner_invites_admin.status_code == 201
    assert res_owner_invites_admin.json()["role"] == "org_admin"


def test_max_concurrent_calls_and_ai_minutes_quota_enforced(
    client: TestClient,
    token_admin_a: str,
    token_agent_a: str
):
    """
    Item 2:
    max_concurrent_calls is enforced: return 429 when the limit is reached.
    ai_minutes_quota is enforced: return 429 when quota is exceeded.
    """
    db = TestingSessionLocal()
    bank_org = db.query(Organisation).filter(Organisation.slug == "bank-alpha").first()
    assert bank_org is not None

    # Clean up any leftover active calls for clean test state
    db.query(CallSession).filter(
        CallSession.organisation_id == bank_org.id,
        CallSession.status.in_([CallStatus.IN_PROGRESS.value, CallStatus.RINGING.value, CallStatus.QUEUED.value])
    ).update({"status": CallStatus.COMPLETED.value})
    
    # Configure limit = 1 concurrent call, and quota = 100 with 0 used
    bank_org.max_concurrent_calls = 1
    bank_org.ai_minutes_quota = 100
    bank_org.ai_minutes_used = 0
    db.commit()
    db.close()

    # Call 1: Should succeed with 201
    call1_res = client.post(
        "/api/v1/voice/call/start",
        headers={"Authorization": f"Bearer {token_agent_a}"},
        json={"caller_number": "+15551000001", "customer_name": "Customer One"}
    )
    assert call1_res.status_code == 201
    call1_id = call1_res.json()["id"]

    # Call 2: Limit is 1, so 2nd call must return 429
    call2_res = client.post(
        "/api/v1/voice/call/start",
        headers={"Authorization": f"Bearer {token_agent_a}"},
        json={"caller_number": "+15551000002", "customer_name": "Customer Two"}
    )
    assert call2_res.status_code == 429
    assert "Maximum concurrent calls limit (1) reached" in call2_res.json()["detail"]

    # End Call 1
    end_res = client.post(
        f"/api/v1/voice/call/{call1_id}/end",
        headers={"Authorization": f"Bearer {token_agent_a}"},
        json={"reason": "completed"}
    )
    assert end_res.status_code == 200

    # Call 3: Now that call 1 ended, call 3 should succeed with 201
    call3_res = client.post(
        "/api/v1/voice/call/start",
        headers={"Authorization": f"Bearer {token_agent_a}"},
        json={"caller_number": "+15551000003", "customer_name": "Customer Three"}
    )
    assert call3_res.status_code == 201
    call3_id = call3_res.json()["id"]
    client.post(
        f"/api/v1/voice/call/{call3_id}/end",
        headers={"Authorization": f"Bearer {token_agent_a}"},
        json={"reason": "completed"}
    )

    # Now verify ai_minutes_quota enforcement
    db = TestingSessionLocal()
    bank_org = db.query(Organisation).filter(Organisation.slug == "bank-alpha").first()
    bank_org.ai_minutes_quota = 50
    bank_org.ai_minutes_used = 50  # Quota exhausted
    db.commit()
    db.close()

    call_quota_res = client.post(
        "/api/v1/voice/call/start",
        headers={"Authorization": f"Bearer {token_agent_a}"},
        json={"caller_number": "+15551000004", "customer_name": "Customer Four"}
    )
    assert call_quota_res.status_code == 429
    assert "AI minutes quota" in call_quota_res.json()["detail"]

    # Restore bank_org defaults
    db = TestingSessionLocal()
    bank_org = db.query(Organisation).filter(Organisation.slug == "bank-alpha").first()
    bank_org.max_concurrent_calls = 10
    bank_org.ai_minutes_quota = 5000
    bank_org.ai_minutes_used = 0
    db.commit()
    db.close()


def test_login_rate_limiting_and_temporary_lockout(client: TestClient):
    """
    Item 3:
    25 wrong logins never locked out previously.
    Verify that 5 failed logins trigger rate limiting and temporary lockout (429).
    """
    login_rate_limiter.reset()
    target_user = "rate_limit_victim@example.com"

    # Attempts 1 through 4: Should return 401 Unauthorized
    for attempt in range(1, 5):
        res = client.post(
            "/api/v1/auth/login",
            json={"email": target_user, "password": f"WrongPass{attempt}!"}
        )
        assert res.status_code == 401, f"Attempt {attempt} expected 401, got {res.status_code}"

    # Attempt 5: Reaches the limit of 5 failed attempts -> 429 Too Many Requests
    res5 = client.post(
        "/api/v1/auth/login",
        json={"email": target_user, "password": "WrongPass5!"}
    )
    assert res5.status_code == 429
    assert "Too many failed login attempts" in res5.json()["detail"]

    # Attempt 6 (while locked out): Immediately rejected with 429
    res6 = client.post(
        "/api/v1/auth/login",
        json={"email": target_user, "password": "EvenCorrectPassMaybe!"}
    )
    assert res6.status_code == 429
    assert "Too many failed login attempts" in res6.json()["detail"]

    login_rate_limiter.reset()


def test_business_hours_and_greeting_in_voice_and_chat(
    client: TestClient,
    token_admin_a: str,
    token_agent_a: str
):
    """
    Item 4:
    Business hours and greeting are ignored previously.
    Apply the organisation greeting and business hours (in its timezone) in voice and chat.
    """
    custom_greeting = "Welcome to Bank Alpha. How may we assist your banking today?"
    db = TestingSessionLocal()
    bank_org = db.query(Organisation).filter(Organisation.slug == "bank-alpha").first()
    bank_org.branding = {
        "primary_color": "#003366",
        "greeting_message": custom_greeting
    }
    bank_org.business_hours = {"mon_fri": "09:00-17:00"}
    bank_org.timezone = "America/New_York"
    db.commit()
    db.close()

    # 1. Chat Widget Config returns custom greeting and business hours
    cfg_res = client.get("/api/v1/chat/widget/config?org=bank-alpha")
    assert cfg_res.status_code == 200
    cfg_data = cfg_res.json()
    assert cfg_data["greeting_message"] == custom_greeting
    assert cfg_data["business_hours"] == {"mon_fri": "09:00-17:00"}

    # 2. Chat Widget Session initialization returns custom greeting
    sess_res = client.post(
        "/api/v1/chat/widget/session",
        json={"org": "bank-alpha", "customer_name": "Alice Inquirer"}
    )
    assert sess_res.status_code == 201
    sess_data = sess_res.json()
    assert sess_data["greeting_message"] == custom_greeting
    session_token = sess_data["session_token"]

    # 3. Chat Business hours inquiry: AI provides configured business hours
    msg_res = client.post(
        "/api/v1/chat/widget/message",
        json={
            "session_token": session_token,
            "content": "What are your business hours?"
        }
    )
    assert msg_res.status_code == 200
    msg_data = msg_res.json()
    assert msg_data["is_escalated"] is False
    assert "09:00-17:00" in msg_data["answer"] or "business hours" in msg_data["answer"].lower()
    assert "America/New_York" in msg_data["answer"]

    # 4. Voice Call Start returns custom greeting in response and initial transcript
    voice_res = client.post(
        "/api/v1/voice/call/start",
        headers={"Authorization": f"Bearer {token_agent_a}"},
        json={"caller_number": "+15559876543", "customer_name": "Bob Caller"}
    )
    assert voice_res.status_code == 201
    voice_data = voice_res.json()
    assert voice_data["greeting_message"] == custom_greeting
    assert custom_greeting in voice_data["full_transcript"]

    # Clean up call
    client.post(
        f"/api/v1/voice/call/{voice_data['id']}/end",
        headers={"Authorization": f"Bearer {token_agent_a}"},
        json={"reason": "completed"}
    )
