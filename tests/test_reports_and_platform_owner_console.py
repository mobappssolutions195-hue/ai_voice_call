import pytest
from fastapi.testclient import TestClient
from tests.conftest import TestingSessionLocal
from app.models.organisation import Organisation
from app.models.call import CallSession, CallStatus, CallOutcome
from app.models.ticket import Ticket, TicketStatus, IssueCategory, TicketPriority
from app.models.billing import BillingRecord, PaymentStatus


def test_comprehensive_reports_structure_and_metrics(
    client: TestClient,
    token_admin_a: str
):
    """
    Test comprehensive reports endpoint (/api/v1/reports/comprehensive):
    Verifies all required metric domains: calls, tickets, complaints, KB gaps, chat, campaigns, usage.
    """
    res = client.get(
        "/api/v1/reports/comprehensive",
        headers={"Authorization": f"Bearer {token_admin_a}"}
    )
    assert res.status_code == 200, res.text
    data = res.json()

    # Core identity
    assert "organisation_name" in data
    assert "organisation_slug" in data
    assert data["organisation_slug"] == "bank-alpha"

    # Calls Domain
    calls = data["calls"]
    assert "total_calls" in calls
    assert "ai_answered" in calls
    assert "transferred" in calls
    assert "abandoned" in calls
    assert "ai_resolution_rate" in calls
    assert "escalation_rate" in calls
    assert isinstance(calls["ai_resolution_rate"], float)
    assert isinstance(calls["escalation_rate"], float)

    # Tickets Domain
    tickets = data["tickets"]
    assert "total_tickets" in tickets
    assert "open_tickets" in tickets
    assert "escalated_tickets" in tickets
    assert "resolved_tickets" in tickets
    assert "avg_resolution_time_hours" in tickets
    assert "sla_compliance_rate_percent" in tickets

    # Top Complaints
    complaints = data["top_complaints"]
    assert "by_category" in complaints
    assert "top_subjects" in complaints
    assert isinstance(complaints["by_category"], list)

    # KB Gaps & Unanswered Questions
    kb_gaps = data["kb_gaps"]
    assert "total_gaps_identified" in kb_gaps
    assert "unanswered_questions" in kb_gaps

    # Chat Activity
    chat = data["chat_activity"]
    assert "total_chat_sessions" in chat
    assert "ai_containment_rate_percent" in chat

    # Campaigns
    campaigns = data["campaigns"]
    assert "total_campaigns" in campaigns
    assert "dispatched" in campaigns
    assert "skipped_opt_out" in campaigns

    # Usage
    usage = data["usage"]
    assert usage["organisation_name"] == "Bank Alpha"
    assert "ai_minutes_used" in usage
    assert "ai_minutes_quota" in usage
    assert "max_concurrent_calls" in usage


def test_reports_date_filtering(
    client: TestClient,
    token_admin_a: str
):
    """
    Test date filtering on comprehensive report and summary endpoints.
    """
    res = client.get(
        "/api/v1/reports/comprehensive?start_date=2026-01-01&end_date=2026-12-31",
        headers={"Authorization": f"Bearer {token_admin_a}"}
    )
    assert res.status_code == 200
    data = res.json()
    assert data["start_date"] == "2026-01-01"
    assert data["end_date"] == "2026-12-31"

    # Summary endpoint also accepts date filters
    sum_res = client.get(
        "/api/v1/reports/summary?start_date=2026-01-01&end_date=2026-12-31",
        headers={"Authorization": f"Bearer {token_admin_a}"}
    )
    assert sum_res.status_code == 200
    assert "ai_containment_rate_percent" in sum_res.json()


def test_reports_csv_exports(
    client: TestClient,
    token_admin_a: str
):
    """
    Test CSV Exports: calls CSV, tickets CSV, summary KPI CSV.
    """
    # 1. Calls CSV Export
    calls_csv = client.get(
        "/api/v1/reports/export/calls?start_date=2026-01-01",
        headers={"Authorization": f"Bearer {token_admin_a}"}
    )
    assert calls_csv.status_code == 200
    assert "text/csv" in calls_csv.headers["content-type"]
    assert "attachment; filename=calls_bank-alpha.csv" in calls_csv.headers["content-disposition"]
    assert "Call SID,Caller Number" in calls_csv.text

    # 2. Tickets CSV Export
    tickets_csv = client.get(
        "/api/v1/reports/export/tickets",
        headers={"Authorization": f"Bearer {token_admin_a}"}
    )
    assert tickets_csv.status_code == 200
    assert "text/csv" in tickets_csv.headers["content-type"]
    assert "attachment; filename=tickets_bank-alpha.csv" in tickets_csv.headers["content-disposition"]
    assert "Ticket Number,Customer Name" in tickets_csv.text

    # 3. KPI Summary CSV Export
    summary_csv = client.get(
        "/api/v1/reports/export/summary",
        headers={"Authorization": f"Bearer {token_admin_a}"}
    )
    assert summary_csv.status_code == 200
    assert "text/csv" in summary_csv.headers["content-type"]
    assert "attachment; filename=summary_bank-alpha.csv" in summary_csv.headers["content-disposition"]
    assert "Metric Category,Metric Name,Value" in summary_csv.text
    assert "AI Answered & Resolved" in summary_csv.text


def test_platform_owner_overview_and_charts_data(
    client: TestClient,
    token_owner: str
):
    """
    Test Platform Owner Centralized Overview (/api/v1/admin/overview):
    Returns platform-wide totals, call outcomes, quotas vs usage, and tenant list.
    """
    res = client.get(
        "/api/v1/admin/overview",
        headers={"Authorization": f"Bearer {token_owner}"}
    )
    assert res.status_code == 200, res.text
    data = res.json()

    assert data["total_organisations"] >= 2
    assert data["active_organisations"] >= 2
    assert "call_outcomes" in data
    assert "ai_resolution_rate" in data["call_outcomes"]
    assert "organisations" in data
    assert len(data["organisations"]) >= 2

    # Check organisation details
    bank_org = next((o for o in data["organisations"] if o["slug"] == "bank-alpha"), None)
    assert bank_org is not None
    assert bank_org["is_active"] is True
    assert "ai_minutes_quota" in bank_org
    assert "max_concurrent_calls" in bank_org


def test_platform_owner_manage_limits(
    client: TestClient,
    token_owner: str
):
    """
    Test Platform Owner updating limits: max concurrent calls and monthly AI minutes quota.
    """
    db = TestingSessionLocal()
    bank = db.query(Organisation).filter(Organisation.slug == "bank-alpha").first()
    bank_id = bank.id
    db.close()

    res = client.post(
        f"/api/v1/admin/organisations/{bank_id}/limits",
        headers={"Authorization": f"Bearer {token_owner}"},
        json={
            "max_concurrent_calls": 50,
            "ai_minutes_quota": 25000
        }
    )
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["max_concurrent_calls"] == 50
    assert data["ai_minutes_quota"] == 25000

    # Verify DB persistence
    db = TestingSessionLocal()
    refreshed_bank = db.query(Organisation).filter(Organisation.id == bank_id).first()
    assert refreshed_bank.max_concurrent_calls == 50
    assert refreshed_bank.ai_minutes_quota == 25000
    db.close()


def test_platform_owner_toggle_organisation_status(
    client: TestClient,
    token_owner: str
):
    """
    Test Platform Owner suspending and re-activating an organisation.
    """
    db = TestingSessionLocal()
    clinic = db.query(Organisation).filter(Organisation.slug == "clinic-beta").first()
    clinic_id = clinic.id
    db.close()

    # 1. Suspend
    t1 = client.post(
        f"/api/v1/admin/tenant/{clinic_id}/toggle-status",
        headers={"Authorization": f"Bearer {token_owner}"}
    )
    assert t1.status_code == 200
    assert t1.json()["is_active"] is False
    assert t1.json()["status"] == "suspended"

    # 2. Re-activate
    t2 = client.post(
        f"/api/v1/admin/tenant/{clinic_id}/toggle-status",
        headers={"Authorization": f"Bearer {token_owner}"}
    )
    assert t2.status_code == 200
    assert t2.json()["is_active"] is True
    assert t2.json()["status"] == "active"


def test_platform_owner_billing_records_lifecycle(
    client: TestClient,
    token_owner: str
):
    """
    Test Usage and Billing Records Lifecycle:
    - Generate invoice for period
    - List invoices across tenants
    - Update payment status to paid
    """
    db = TestingSessionLocal()
    bank = db.query(Organisation).filter(Organisation.slug == "bank-alpha").first()
    bank_id = bank.id
    db.close()

    # 1. Generate Invoice
    gen_res = client.post(
        "/api/v1/admin/billing/generate",
        headers={"Authorization": f"Bearer {token_owner}"},
        json={
            "organisation_id": bank_id,
            "billing_period": "2026-12",
            "base_fee": 399.0,
            "overage_rate_per_minute": 0.05
        }
    )
    assert gen_res.status_code == 201, gen_res.text
    inv = gen_res.json()
    assert inv["billing_period"] == "2026-12"
    assert inv["total_amount"] >= 399.0
    assert inv["payment_status"] == "pending"
    inv_id = inv["id"]

    # 2. List Invoices
    list_res = client.get(
        "/api/v1/admin/billing",
        headers={"Authorization": f"Bearer {token_owner}"}
    )
    assert list_res.status_code == 200
    invoices = list_res.json()
    assert any(i["id"] == inv_id for i in invoices)

    # 3. Update Payment Status to Paid
    pay_res = client.patch(
        f"/api/v1/admin/billing/{inv_id}/status",
        headers={"Authorization": f"Bearer {token_owner}"},
        json={"payment_status": "paid"}
    )
    assert pay_res.status_code == 200
    assert pay_res.json()["payment_status"] == "paid"
    assert pay_res.json()["paid_at"] is not None


def test_platform_owner_system_health(
    client: TestClient,
    token_owner: str
):
    """
    Test Platform Infrastructure & Adapter Health check (/api/v1/admin/system-health).
    """
    res = client.get(
        "/api/v1/admin/system-health",
        headers={"Authorization": f"Bearer {token_owner}"}
    )
    assert res.status_code == 200, res.text
    data = res.json()

    assert data["status"] in ["healthy", "operational"]
    assert "database" in data
    assert data["database"]["status"] == "connected"
    assert data["database"]["pgvector_enabled"] is True
    assert "adapters" in data
    assert "telephony" in data["adapters"]
    assert "whatsapp" in data["adapters"]
    assert "llm" in data["adapters"]
    assert "active_resources" in data


def test_html_dashboard_and_printable_pages_served(
    client: TestClient
):
    """
    Test that the Platform Owner Console, Analytics Dashboard,
    and Printable Executive View HTML pages are served correctly.
    """
    # 1. Platform Owner Console
    res_admin = client.get("/platform-owner")
    assert res_admin.status_code == 200
    assert "text/html" in res_admin.headers["content-type"]
    assert "Platform Owner Console" in res_admin.text

    res_alias = client.get("/admin-console")
    assert res_alias.status_code == 200

    # 2. Reports Dashboard
    res_rep = client.get("/reports")
    assert res_rep.status_code == 200
    assert "text/html" in res_rep.headers["content-type"]
    assert "Reports & Operational Analytics" in res_rep.text

    # 3. Printable Executive View
    res_print = client.get("/reports/printable")
    assert res_print.status_code == 200
    assert "text/html" in res_print.headers["content-type"]
    assert "@media print" in res_print.text
    assert "Executive Operational Performance" in res_print.text

    # 4. Client Demo Portal Launchpad
    res_demo = client.get("/demo")
    assert res_demo.status_code == 200
    assert "text/html" in res_demo.headers["content-type"]
    assert "CLIENT DEMO PORTAL" in res_demo.text

    res_root_html = client.get("/", headers={"Accept": "text/html"})
    assert res_root_html.status_code == 200
    assert "text/html" in res_root_html.headers["content-type"]


def test_platform_owner_audit_escape_html_and_company_switcher(
    client: TestClient,
    token_owner: str,
    token_admin_a: str,
    token_admin_b: str
):
    """
    Verify:
    1. escapeHtml is defined in platform_owner.html preventing audit log crash.
    2. reports_dashboard.html contains companySwitcherWrap for platform owner.
    3. Platform Owner can switch company context via X-Organisation-ID to see isolated reports.
    4. Org Admin attempting cross-tenant X-Organisation-ID is rejected.
    """
    # 1. Check escapeHtml defined in platform_owner.html
    res_po = client.get("/platform-owner")
    assert res_po.status_code == 200
    assert "function escapeHtml(str)" in res_po.text
    assert "loadAuditLogs()" in res_po.text

    # 2. Check company switcher in reports_dashboard.html
    res_rep = client.get("/reports")
    assert res_rep.status_code == 200
    assert "companySwitcherWrap" in res_rep.text
    assert "tenant-select" in res_rep.text

    # Get org IDs
    res_orgs = client.get("/api/v1/organisations/", headers={"Authorization": f"Bearer {token_owner}"})
    assert res_orgs.status_code == 200
    orgs = res_orgs.json()
    assert len(orgs) >= 2
    org_a_id = orgs[0]["id"]
    org_b_id = orgs[1]["id"]

    # Platform Owner fetches report for Org A
    rep_a = client.get(
        "/api/v1/reports/comprehensive",
        headers={"Authorization": f"Bearer {token_owner}", "X-Organisation-ID": org_a_id}
    )
    assert rep_a.status_code == 200
    assert rep_a.json()["organisation_id"] == org_a_id

    # Platform Owner switches to Org B
    rep_b = client.get(
        "/api/v1/reports/comprehensive",
        headers={"Authorization": f"Bearer {token_owner}", "X-Organisation-ID": org_b_id}
    )
    assert rep_b.status_code == 200
    assert rep_b.json()["organisation_id"] == org_b_id
    assert rep_b.json()["organisation_id"] != rep_a.json()["organisation_id"]

    # Org Admin A attempts to switch to Org B via X-Organisation-ID -> Rejected
    rep_cross = client.get(
        "/api/v1/reports/comprehensive",
        headers={"Authorization": f"Bearer {token_admin_a}", "X-Organisation-ID": org_b_id}
    )
    assert rep_cross.status_code in [400, 403]

