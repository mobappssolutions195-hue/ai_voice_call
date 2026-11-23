from fastapi.testclient import TestClient


def test_outbound_campaign_lifecycle(client: TestClient, token_admin_a: str):
    """
    Campaigns Test:
    Creates an outbound campaign, triggers execution, and verifies delivery & opt-out reporting.
    Calling hours 00:00-23:59 ensure deterministic execution at any time of day.
    """
    # 1. Create Campaign
    create_res = client.post(
        "/api/v1/campaigns/",
        headers={"Authorization": f"Bearer {token_admin_a}"},
        json={
            "name": "Winter Checkup Campaign",
            "channel": "whatsapp",
            "script_template": "Hello {name}, your annual checkup is due.",
            "calling_hours_start": "00:00",
            "calling_hours_end": "23:59",
            "contacts": [
                {"contact_name": "Patient One", "phone_number": "+15551234567"},
                {"contact_name": "Patient OptOut", "phone_number": "+15550000000"}
            ]
        }
    )
    assert create_res.status_code == 201
    camp_id = create_res.json()["id"]

    # 2. Trigger Campaign
    trigger_res = client.post(
        f"/api/v1/campaigns/{camp_id}/trigger",
        headers={"Authorization": f"Bearer {token_admin_a}"}
    )
    assert trigger_res.status_code == 200
    data = trigger_res.json()
    assert data["dialed_count"] == 2
    assert data["successful_count"] == 1
    assert data["opted_out_count"] == 1  # Recognizes opted out number


def test_campaign_outside_calling_hours_stopped(client: TestClient, token_admin_a: str):
    """
    Calling Hours Compliance Test:
    Ensures that when current time in Organisation timezone is outside calling hours,
    dispatch is halted with dialed_count=0 and outside_hours_stopped=True, unless force_dispatch=True.
    """
    from datetime import datetime
    from zoneinfo import ZoneInfo
    now_kolkata = datetime.now(ZoneInfo("Asia/Kolkata"))
    # Choose a 1-hour window strictly in the past or opposite half of day
    past_hour = (now_kolkata.hour + 12) % 24
    start_str = f"{past_hour:02d}:00"
    end_str = f"{past_hour:02d}:30"

    # 1. Create Campaign outside current time window
    create_res = client.post(
        "/api/v1/campaigns/",
        headers={"Authorization": f"Bearer {token_admin_a}"},
        json={
            "name": "Restricted Hours Reminder",
            "channel": "voice",
            "script_template": "Hello {name}, this is an urgent reminder.",
            "calling_hours_start": start_str,
            "calling_hours_end": end_str,
            "contacts": [
                {"contact_name": "Customer Restricted", "phone_number": "+15559876543"}
            ]
        }
    )
    assert create_res.status_code == 201
    camp_id = create_res.json()["id"]

    # 2. Trigger Campaign without force_dispatch -> must stop due to outside calling hours
    trigger_res = client.post(
        f"/api/v1/campaigns/{camp_id}/trigger",
        headers={"Authorization": f"Bearer {token_admin_a}"},
        json={"force_dispatch": False}
    )
    assert trigger_res.status_code == 200
    data = trigger_res.json()
    assert data["outside_hours_stopped"] is True
    assert data["dialed_count"] == 0
    assert data["status"] == "outside_hours"

    # 3. Force dispatch bypasses outside-hours restriction
    force_res = client.post(
        f"/api/v1/campaigns/{camp_id}/trigger",
        headers={"Authorization": f"Bearer {token_admin_a}"},
        json={"force_dispatch": True}
    )
    assert force_res.status_code == 200
    force_data = force_res.json()
    assert force_data["outside_hours_stopped"] is False
    assert force_data["dialed_count"] == 1
    assert force_data["successful_count"] == 1


def test_reports_and_analytics(client: TestClient, token_admin_a: str):
    """
    Reports Test:
    Tests analytics KPI summary and CSV export.
    """
    summary_res = client.get(
        "/api/v1/reports/summary",
        headers={"Authorization": f"Bearer {token_admin_a}"}
    )
    assert summary_res.status_code == 200
    s = summary_res.json()
    assert "ai_containment_rate_percent" in s
    assert "sla_compliance_rate_percent" in s

    # CSV Export
    csv_res = client.get(
        "/api/v1/reports/export-calls",
        headers={"Authorization": f"Bearer {token_admin_a}"}
    )
    assert csv_res.status_code == 200
    assert "Call SID,Caller Number" in csv_res.text

