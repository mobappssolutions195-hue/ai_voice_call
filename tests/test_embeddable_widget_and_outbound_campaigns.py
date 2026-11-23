import pytest
from datetime import datetime, timezone
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from app.models.campaign import Campaign, CampaignContact, ContactStatus, ChannelType, CampaignStatus
from app.schemas.campaign import CampaignCreate, ContactInput, CampaignTriggerRequest, OptOutRequest
from app.core.database import SessionLocal


# =============================================================================
# 1. Embeddable Chat Widget Tests (Single script tag per organisation)
# =============================================================================

def test_widget_config_and_branding(client: TestClient):
    """
    Verify public widget config returns organization-specific branding, colors,
    and greeting messages for both demo organizations.
    """
    # 1. Bank Alpha config
    res_bank = client.get("/api/v1/chat/widget/config?org=bank-alpha")
    assert res_bank.status_code == 200
    bank_cfg = res_bank.json()
    assert "Bank Alpha" in bank_cfg["name"]
    assert bank_cfg["branding"]["primary_color"] is not None
    assert "Hello!" in bank_cfg["greeting_message"]

    # 2. Clinic Beta config
    res_clinic = client.get("/api/v1/chat/widget/config?org=clinic-beta")
    assert res_clinic.status_code == 200
    clinic_cfg = res_clinic.json()
    assert "Clinic Beta" in clinic_cfg["name"]
    assert clinic_cfg["branding"]["primary_color"] is not None
    assert clinic_cfg["organisation_id"] != bank_cfg["organisation_id"]


def test_widget_session_and_grounded_kb_answering(
    client: TestClient,
    token_admin_a: str
):
    """
    Verify embeddable chat widget:
    - Starts a visitor session.
    - Uses the exact same approved KB and AI service to answer questions grounded in docs.
    """
    # 1. Upload approved knowledge base document for Bank Alpha
    client.post(
        "/api/v1/kb/documents",
        headers={"Authorization": f"Bearer {token_admin_a}"},
        json={
            "title": "Bank Mobile App Transfer Limits",
            "source_type": "policy",
            "category": "Transfers",
            "content": "Daily mobile banking transfer limit is $5,000 per business day for standard checking accounts.",
            "status": "published"
        }
    )

    # 2. Start public widget session
    sess_res = client.post(
        "/api/v1/chat/widget/session",
        json={"org": "bank-alpha", "customer_name": "Jane Visitor"}
    )
    assert sess_res.status_code == 201
    sess_data = sess_res.json()
    token = sess_data["session_token"]
    assert token.startswith("wgt_")
    assert "Bank Alpha" in sess_data["greeting_message"]

    # 3. Send message asking about transfer limit
    msg_res = client.post(
        "/api/v1/chat/widget/message",
        json={
            "session_token": token,
            "content": "What is the daily mobile banking transfer limit?"
        }
    )
    assert msg_res.status_code == 200
    msg_data = msg_res.json()
    assert "$5,000" in msg_data["answer"]
    assert msg_data["confidence_score"] >= 0.75
    assert msg_data["is_escalated"] is False


def test_widget_human_escalation_and_ticket_creation(client: TestClient):
    """
    Verify that when a website visitor expresses a complaint in the widget:
    - AI service escalates the session.
    - Automatically creates a case ticket with unique reference (e.g. BNK-2026-...).
    - Enters the session into the human agent queue.
    """
    sess_res = client.post(
        "/api/v1/chat/widget/session",
        json={"org": "bank-alpha", "customer_name": "Frustrated Customer"}
    )
    token = sess_res.json()["session_token"]

    # Visitor sends complaint message
    msg_res = client.post(
        "/api/v1/chat/widget/message",
        json={
            "session_token": token,
            "content": "I was charged an unexpected overdraft penalty and want to file a formal complaint!"
        }
    )
    assert msg_res.status_code == 200
    msg_data = msg_res.json()
    assert msg_data["is_escalated"] is True
    assert msg_data["ticket_number"] is not None
    assert "BNK-" in msg_data["ticket_number"]


# =============================================================================
# 2. Outbound Campaigns & Strict Opt-out Enforcement Tests
# =============================================================================

def test_opted_out_contacts_never_contacted(
    client: TestClient,
    token_admin_a: str
):
    """
    CRITICAL RULE: Opted-out contacts must NEVER be contacted!
    - Contact with has_opted_out=True is strictly skipped.
    - Contact with consent_given=False is strictly skipped.
    - Phone number registered in Tenant Opt-out DNC registry is strictly skipped.
    - Only consented contacts receive mock call / message.
    """
    # 1. Register a DNC phone number via opt-out endpoint
    dnc_phone = "+15559990099"
    client.post(
        "/api/v1/campaigns/opt-out",
        headers={"Authorization": f"Bearer {token_admin_a}"},
        json={"phone_number": dnc_phone, "reason": "Customer text reply STOP"}
    )

    # 2. Create campaign with mixed consent list
    camp_res = client.post(
        "/api/v1/campaigns/",
        headers={"Authorization": f"Bearer {token_admin_a}"},
        json={
            "name": "Consent Enforcement Campaign",
            "channel": "voice",
            "script_template": "Hello {contact_name}, your balance statement is ready.",
            "contacts": [
                {
                    "contact_name": "Consented Alice",
                    "phone_number": "+15551110001",
                    "has_opted_out": False,
                    "consent_given": True
                },
                {
                    "contact_name": "OptedOut Bob",
                    "phone_number": "+15551110002",
                    "has_opted_out": True,
                    "consent_given": True
                },
                {
                    "contact_name": "NoConsent Charlie",
                    "phone_number": "+15551110003",
                    "has_opted_out": False,
                    "consent_given": False
                },
                {
                    "contact_name": "RegisteredDNC David",
                    "phone_number": dnc_phone,
                    "has_opted_out": False,
                    "consent_given": True
                }
            ]
        }
    )
    assert camp_res.status_code == 201
    camp = camp_res.json()
    camp_id = camp["id"]

    # 3. Trigger execution (with force_dispatch=True to test logic directly)
    trig_res = client.post(
        f"/api/v1/campaigns/{camp_id}/trigger",
        headers={"Authorization": f"Bearer {token_admin_a}"},
        json={"force_dispatch": True}
    )
    assert trig_res.status_code == 200
    res_data = trig_res.json()

    # ONLY 1 consented contact was dialed!
    assert res_data["dialed_count"] == 1
    assert res_data["successful_count"] == 1
    # 3 opted-out / unconsented contacts were strictly skipped!
    assert res_data["opted_out_count"] == 3

    # 4. Verify contact records in DB
    db = SessionLocal()
    try:
        contacts = db.query(CampaignContact).filter(CampaignContact.campaign_id == camp_id).all()
        by_name = {c.contact_name: c for c in contacts}

        # Alice: Answered
        assert by_name["Consented Alice"].status == ContactStatus.ANSWERED.value
        assert by_name["Consented Alice"].call_sid is not None

        # Bob: Skipped
        assert by_name["OptedOut Bob"].status == ContactStatus.SKIPPED_OPT_OUT.value
        assert by_name["OptedOut Bob"].call_sid is None

        # Charlie: Skipped
        assert by_name["NoConsent Charlie"].status == ContactStatus.SKIPPED_OPT_OUT.value
        assert by_name["NoConsent Charlie"].call_sid is None

        # David: Skipped (caught by tenant DNC registry)
        assert by_name["RegisteredDNC David"].status == ContactStatus.SKIPPED_OPT_OUT.value
        assert by_name["RegisteredDNC David"].call_sid is None
    finally:
        db.close()


def test_campaign_daily_limit_enforcement(
    client: TestClient,
    token_admin_a: str
):
    """
    Test Campaign Daily Limit:
    - Campaign with daily_limit=2 and 4 contacts.
    - Dispatches exactly 2 contacts, halts batch, and marks daily_limit_stopped=True.
    """
    camp_res = client.post(
        "/api/v1/campaigns/",
        headers={"Authorization": f"Bearer {token_admin_a}"},
        json={
            "name": "Daily Limit Test Campaign",
            "channel": "voice",
            "daily_limit": 2,
            "script_template": "Customer satisfaction survey.",
            "contacts": [
                {"contact_name": "Contact 1", "phone_number": "+15552220001"},
                {"contact_name": "Contact 2", "phone_number": "+15552220002"},
                {"contact_name": "Contact 3", "phone_number": "+15552220003"},
                {"contact_name": "Contact 4", "phone_number": "+15552220004"}
            ]
        }
    )
    assert camp_res.status_code == 201
    camp_id = camp_res.json()["id"]

    trig_res = client.post(
        f"/api/v1/campaigns/{camp_id}/trigger",
        headers={"Authorization": f"Bearer {token_admin_a}"},
        json={"force_dispatch": True}
    )
    assert trig_res.status_code == 200
    res_data = trig_res.json()

    assert res_data["dialed_count"] == 2
    assert res_data["successful_count"] == 2
    assert res_data["daily_limit_stopped"] is True

    # Check that remaining contacts were not dialed
    db = SessionLocal()
    try:
        contacts = db.query(CampaignContact).filter(CampaignContact.campaign_id == camp_id).all()
        completed = [c for c in contacts if c.status == ContactStatus.ANSWERED.value]
        deferred = [c for c in contacts if c.status == ContactStatus.DAILY_LIMIT_REACHED.value]
        assert len(completed) == 2
        assert len(deferred) == 2
    finally:
        db.close()


def test_campaign_retry_rules_on_failure(
    client: TestClient,
    token_admin_a: str
):
    """
    Test Retry Rules:
    - Contact that simulates a failure/busy signal has retry_count incremented
      and status set to RETRY_SCHEDULED up to max_retries.
    """
    retry_phone = "+15553330001"
    camp_res = client.post(
        "/api/v1/campaigns/",
        headers={"Authorization": f"Bearer {token_admin_a}"},
        json={
            "name": "Retry Rules Test Campaign",
            "channel": "voice",
            "max_retries": 2,
            "retry_interval_minutes": 30,
            "script_template": "Urgent notification.",
            "contacts": [
                {"contact_name": "Busy Customer", "phone_number": retry_phone}
            ]
        }
    )
    assert camp_res.status_code == 201
    camp_id = camp_res.json()["id"]

    # 1st Dispatch Attempt: Simulated busy signal
    trig_1 = client.post(
        f"/api/v1/campaigns/{camp_id}/trigger",
        headers={"Authorization": f"Bearer {token_admin_a}"},
        json={"force_dispatch": True, "simulate_failure_phone": retry_phone}
    )
    assert trig_1.status_code == 200
    assert trig_1.json()["retried_count"] == 1

    db = SessionLocal()
    try:
        c1 = db.query(CampaignContact).filter(CampaignContact.phone_number == retry_phone).first()
        assert c1.status == ContactStatus.RETRY_SCHEDULED.value
        assert c1.retry_count == 1
    finally:
        db.close()

    # 2nd Dispatch Attempt: Simulated failure again -> Max retries (2) exceeded -> FAILED
    trig_2 = client.post(
        f"/api/v1/campaigns/{camp_id}/trigger",
        headers={"Authorization": f"Bearer {token_admin_a}"},
        json={"force_dispatch": True, "simulate_failure_phone": retry_phone}
    )
    assert trig_2.status_code == 200
    assert trig_2.json()["failed_count"] == 1

    db = SessionLocal()
    try:
        c2 = db.query(CampaignContact).filter(CampaignContact.phone_number == retry_phone).first()
        assert c2.status == ContactStatus.FAILED.value
        assert c2.retry_count == 2
        assert "Max retries" in c2.outcome_notes
    finally:
        db.close()


def test_whatsapp_template_campaign(
    client: TestClient,
    token_admin_a: str
):
    """
    Test Outbound WhatsApp Campaign with Template Mock Adapter.
    """
    camp_res = client.post(
        "/api/v1/campaigns/",
        headers={"Authorization": f"Bearer {token_admin_a}"},
        json={
            "name": "WhatsApp Appointment Reminders",
            "channel": "whatsapp",
            "whatsapp_template_name": "appointment_reminder",
            "script_template": "Your appointment is confirmed.",
            "contacts": [
                {
                    "contact_name": "Maria Garcia",
                    "phone_number": "+15554440001",
                    "template_parameters": {
                        "patient_name": "Maria Garcia",
                        "appointment_date": "Monday at 2:00 PM",
                        "doctor": "Dr. Smith"
                    }
                }
            ]
        }
    )
    assert camp_res.status_code == 201
    camp_id = camp_res.json()["id"]

    trig_res = client.post(
        f"/api/v1/campaigns/{camp_id}/trigger",
        headers={"Authorization": f"Bearer {token_admin_a}"},
        json={"force_dispatch": True}
    )
    assert trig_res.status_code == 200
    res_data = trig_res.json()
    assert res_data["channel"] == "whatsapp"
    assert res_data["successful_count"] == 1

    db = SessionLocal()
    try:
        c = db.query(CampaignContact).filter(CampaignContact.phone_number == "+15554440001").first()
        assert c.status == ContactStatus.DELIVERED.value
        assert c.message_id is not None
        assert "wamid." in c.message_id
        assert "appointment_reminder" in c.outcome_notes
    finally:
        db.close()


def test_widget_static_script_and_demo_page_served(client: TestClient):
    """
    Verify /widget.js is served with application/javascript media type,
    and /demo/widget HTML demo page is accessible.
    """
    js_res = client.get("/widget.js")
    assert js_res.status_code == 200
    assert "application/javascript" in js_res.headers.get("content-type", "")
    assert "Embeddable Multi-Tenant AI Chat Widget" in js_res.text

    html_res = client.get("/demo/widget")
    assert html_res.status_code == 200
    assert "Embeddable AI Chat Widget Demonstration" in html_res.text
    assert "widget.js" in html_res.text
