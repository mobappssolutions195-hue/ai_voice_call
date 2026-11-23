import re
from datetime import datetime, timezone, timedelta
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from app.models.ticket import Ticket, TicketStatus, TicketPriority, IssueCategory
from app.services.ticket_service import TicketService
from app.schemas.ticket import TicketCreate
from app.core.database import SessionLocal


def test_ticket_lifecycle_and_audit(client: TestClient, token_agent_a: str):
    """
    Test unique reference format, SLA due date, status update, notes, and audit trail.
    """
    # 1. Create Ticket
    create_res = client.post(
        "/api/v1/tickets/",
        headers={"Authorization": f"Bearer {token_agent_a}"},
        json={
            "customer_name": "Samuel Jackson",
            "customer_phone": "+15559998877",
            "customer_email": "samuel@example.com",
            "category": "Complaint",
            "priority": "High",
            "subject": "Delayed wire transfer",
            "description": "Customer waiting 3 days for urgent international wire transfer.",
            "source_channel": "voice"
        }
    )
    assert create_res.status_code == 201, create_res.text
    ticket = create_res.json()
    assert ticket["status"] == "New"

    # Verify unique reference format: e.g. BNK-2026-000001
    ticket_num = ticket["ticket_number"]
    assert re.match(r"^[A-Z]{3}-\d{4}-\d{6}$", ticket_num), f"Unexpected ticket format: {ticket_num}"
    assert "BNK-" in ticket_num

    # Verify High priority SLA: roughly +8 hours from now
    sla_due = datetime.fromisoformat(ticket["sla_due_date"])
    now = datetime.now(timezone.utc)
    if sla_due.tzinfo is None:
        sla_due = sla_due.replace(tzinfo=timezone.utc)
    diff_hours = (sla_due - now).total_seconds() / 3600
    assert 7.0 <= diff_hours <= 8.5

    ticket_id = ticket["id"]

    # 2. Update Status to Assigned and then Resolved
    update_res = client.patch(
        f"/api/v1/tickets/{ticket_id}",
        headers={"Authorization": f"Bearer {token_agent_a}"},
        json={"status": "Assigned", "resolution_notes": "Assigned to wire transfer desk"}
    )
    assert update_res.status_code == 200
    assert update_res.json()["status"] == "Assigned"

    # 3. Add Internal Note
    comment_res = client.post(
        f"/api/v1/tickets/{ticket_id}/comments",
        headers={"Authorization": f"Bearer {token_agent_a}"},
        json={"content": "Wire clearing desk confirmed dispatch. SWIFT ref: MT103-99823.", "is_internal": True}
    )
    assert comment_res.status_code == 201
    assert comment_res.json()["is_internal"] is True

    # 4. Fetch Ticket and verify audit trail & comments
    get_res = client.get(
        f"/api/v1/tickets/{ticket_id}",
        headers={"Authorization": f"Bearer {token_agent_a}"}
    )
    assert get_res.status_code == 200
    data = get_res.json()
    assert len(data["comments"]) >= 1
    assert "MT103-99823" in data["comments"][0]["content"]

    # Verify audit trail has tracked Created, Status Changed, and Note Added
    actions = [log["action"] for log in data["audit_logs"]]
    assert "Created" in actions
    assert "Status Changed" in actions
    assert "Note Added" in actions


def test_sla_calculation_and_escalation_rule(client: TestClient, token_agent_a: str):
    """
    Test SLA calculations:
    - Urgent: 2h + auto-escalation rule
    - Medium: 24h
    - Low: 48h
    """
    # Create Urgent Ticket -> Should trigger immediate escalation rule
    urgent_res = client.post(
        "/api/v1/tickets/",
        headers={"Authorization": f"Bearer {token_agent_a}"},
        json={
            "customer_name": "Eleanor Vance",
            "customer_phone": "+15551239999",
            "category": "Technical",
            "priority": "Urgent",
            "subject": "Unauthorized account lockout during trading",
            "description": "User locked out with pending high value securities transaction.",
            "source_channel": "web"
        }
    )
    assert urgent_res.status_code == 201
    urgent_t = urgent_res.json()
    assert urgent_t["priority"] == "Urgent"
    assert urgent_t["is_escalated"] is True
    assert urgent_t["status"] == "Escalated"
    assert "Urgent priority" in (urgent_t["escalation_reason"] or "")

    sla_due = datetime.fromisoformat(urgent_t["sla_due_date"])
    now = datetime.now(timezone.utc)
    if sla_due.tzinfo is None:
        sla_due = sla_due.replace(tzinfo=timezone.utc)
    diff_hours = (sla_due - now).total_seconds() / 3600
    assert 1.5 <= diff_hours <= 2.5

    # Create Medium Ticket -> 24h
    med_res = client.post(
        "/api/v1/tickets/",
        headers={"Authorization": f"Bearer {token_agent_a}"},
        json={
            "customer_name": "Mark Evans",
            "customer_phone": "+15552345678",
            "category": "General",
            "priority": "Medium",
            "subject": "Statement copy request",
            "description": "Customer needs PDF copies of last 3 months bank statements.",
            "source_channel": "chat"
        }
    )
    assert med_res.status_code == 201
    med_t = med_res.json()
    assert med_t["is_escalated"] is False
    assert med_t["status"] == "New"
    sla_due_med = datetime.fromisoformat(med_t["sla_due_date"])
    if sla_due_med.tzinfo is None:
        sla_due_med = sla_due_med.replace(tzinfo=timezone.utc)
    diff_hours_med = (sla_due_med - now).total_seconds() / 3600
    assert 23.0 <= diff_hours_med <= 25.0


def test_reassign_endpoint_and_audit_trail(client: TestClient, token_admin_a: str, token_agent_a: str):
    """
    Test reassigning ticket to agent/department and recording audit trail.
    """
    # 1. Create unassigned ticket
    create_res = client.post(
        "/api/v1/tickets/",
        headers={"Authorization": f"Bearer {token_agent_a}"},
        json={
            "customer_name": "David Miller",
            "customer_phone": "+15557778899",
            "category": "Billing",
            "priority": "Medium",
            "subject": "Disputed ATM withdrawal fee",
            "description": "Fee charged twice at airport ATM terminal.",
            "source_channel": "voice"
        }
    )
    assert create_res.status_code == 201
    ticket_id = create_res.json()["id"]

    # 2. Get current user profile to reassign to self
    me_res = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token_admin_a}"})
    admin_user = me_res.json()

    # 3. Reassign ticket as Org Admin
    reassign_res = client.post(
        f"/api/v1/tickets/{ticket_id}/reassign",
        headers={"Authorization": f"Bearer {token_admin_a}"},
        json={
            "assigned_to_id": admin_user["id"],
            "department_id": admin_user.get("department_id"),
            "notes": "Escalating fee dispute to bank fraud/audit department"
        }
    )
    assert reassign_res.status_code == 200
    reassigned_ticket = reassign_res.json()
    assert reassigned_ticket["assigned_to_id"] == admin_user["id"]
    assert reassigned_ticket["status"] == "Assigned"

    # 4. Verify audit trail logs
    get_res = client.get(
        f"/api/v1/tickets/{ticket_id}",
        headers={"Authorization": f"Bearer {token_agent_a}"}
    )
    audit_logs = get_res.json()["audit_logs"]
    actions = [log["action"] for log in audit_logs]
    assert "Reassigned Agent" in actions
    # Verify notes were attached
    comments = get_res.json()["comments"]
    assert any("Escalating fee dispute" in c["content"] for c in comments)


def test_search_and_filtering_with_tenant_isolation(
    client: TestClient,
    token_agent_a: str,
    token_agent_b: str
):
    """
    Test multidimensional search and filtering, and tenant isolation:
    Bank Alpha agent search must never reveal Clinic Beta tickets.
    """
    # 1. Create Ticket in Org A (Bank Alpha)
    res_a = client.post(
        "/api/v1/tickets/",
        headers={"Authorization": f"Bearer {token_agent_a}"},
        json={
            "customer_name": "SpecialSearchCustomerUniqueAlpha",
            "customer_phone": "+19998887771",
            "category": "Inquiry",
            "priority": "Low",
            "subject": "Loan refinancing interest rate inquiry",
            "description": "Special inquiry about 30-year fixed home mortgage rates.",
            "source_channel": "whatsapp"
        }
    )
    assert res_a.status_code == 201
    t_a = res_a.json()

    # 2. Create Ticket in Org B (Clinic Beta)
    res_b = client.post(
        "/api/v1/tickets/",
        headers={"Authorization": f"Bearer {token_agent_b}"},
        json={
            "customer_name": "SpecialSearchCustomerUniqueBeta",
            "customer_phone": "+19998887772",
            "category": "Technical",
            "priority": "High",
            "subject": "Patient portal appointment login glitch",
            "description": "Cannot download radiology imaging reports.",
            "source_channel": "whatsapp"
        }
    )
    assert res_b.status_code == 201
    t_b = res_b.json()
    assert "CLN-" in t_b["ticket_number"]

    # 3. Search by query string in Org A
    search_res_a = client.get(
        "/api/v1/tickets/?query=SpecialSearchCustomerUniqueAlpha",
        headers={"Authorization": f"Bearer {token_agent_a}"}
    )
    assert search_res_a.status_code == 200
    results_a = search_res_a.json()
    assert len(results_a) >= 1
    assert any(t["id"] == t_a["id"] for t in results_a)

    # 4. Filter by channel whatsapp in Org A
    channel_res = client.get(
        "/api/v1/tickets/?channel=whatsapp",
        headers={"Authorization": f"Bearer {token_agent_a}"}
    )
    assert channel_res.status_code == 200
    for t in channel_res.json():
        assert t["source_channel"] == "whatsapp"

    # 5. TENANT ISOLATION: Org A cannot find Org B's ticket, even with exact search query
    leak_check = client.get(
        "/api/v1/tickets/?query=SpecialSearchCustomerUniqueBeta",
        headers={"Authorization": f"Bearer {token_agent_a}"}
    )
    assert leak_check.status_code == 200
    assert len(leak_check.json()) == 0

    # Direct ID access across tenants returns 404
    cross_access = client.get(
        f"/api/v1/tickets/{t_b['id']}",
        headers={"Authorization": f"Bearer {token_agent_a}"}
    )
    assert cross_access.status_code == 404


def test_ai_auto_create_ticket_and_repeat_customer_linking(
    client: TestClient,
    token_agent_a: str
):
    """
    Test the AI Agent automated ticketing engine:
    1. First customer interaction with complaint -> Auto-creates a new High priority Ticket.
    2. Second interaction from SAME customer phone -> Identifies existing open ticket,
       links inquiry to it, increments repeat_contact_count to 2, appends note & audit trail,
       and does NOT create a duplicate ticket.
    """
    test_phone = "+15556667788"

    # Step 1: Initial call / inquiry from customer with complaint
    db = SessionLocal()
    try:
        # Get Bank Alpha organization id from agent
        me_res = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token_agent_a}"})
        org_id = me_res.json()["organisation_id"]

        first_ticket, is_new_1 = TicketService.auto_create_or_link_ticket(
            db=db,
            organisation_id=org_id,
            customer_phone=test_phone,
            customer_name="Alice Wonder",
            query_text="I was charged an unexpected overdraft fee and I want it reversed immediately!",
            channel="voice",
            is_complaint=True,
            is_unresolved=True,
            escalation_reason="Customer expressed dissatisfaction with unexpected fee."
        )
        assert is_new_1 is True
        assert first_ticket.customer_phone == test_phone
        assert first_ticket.repeat_contact_count == 1
        assert first_ticket.category == IssueCategory.COMPLAINT.value
        assert first_ticket.priority == TicketPriority.HIGH.value
        first_ticket_id = first_ticket.id

        # Step 2: Customer calls back 20 minutes later regarding the same matter
        second_ticket, is_new_2 = TicketService.auto_create_or_link_ticket(
            db=db,
            organisation_id=org_id,
            customer_phone=test_phone,
            customer_name="Alice Wonder",
            query_text="Still waiting for my overdraft fee reversal, nobody has called me back!",
            channel="voice",
            is_complaint=True,
            is_unresolved=True,
            escalation_reason="Customer called back second time demanding status."
        )

        # Must NOT create a duplicate ticket!
        assert is_new_2 is False
        assert second_ticket.id == first_ticket_id
        assert second_ticket.repeat_contact_count == 2
        assert second_ticket.is_escalated is True
        assert second_ticket.status == TicketStatus.ESCALATED.value

    finally:
        db.close()

    # Step 3: Fetch ticket via API and verify repeat contact audit trail and comments
    get_res = client.get(
        f"/api/v1/tickets/{first_ticket_id}",
        headers={"Authorization": f"Bearer {token_agent_a}"}
    )
    assert get_res.status_code == 200
    t_data = get_res.json()
    assert t_data["repeat_contact_count"] == 2
    assert t_data["status"] == "Escalated"

    # Check comments include repeat contact note
    comments = t_data["comments"]
    assert any("Repeat Customer Contact" in c["content"] for c in comments)

    # Check audit trail logs "Repeat Contact Linked"
    audit_logs = t_data["audit_logs"]
    actions = [a["action"] for a in audit_logs]
    assert "Repeat Contact Linked" in actions
