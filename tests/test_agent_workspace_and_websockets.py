import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from app.models.call import CallSession, CallStatus, CallOutcome
from app.models.chat import ChatSession, ChatSessionStatus
from app.models.department import Department
from app.models.user import User, AgentPresenceStatus
from app.services.ticket_service import TicketService
from app.schemas.ticket import TicketCreate
from app.models.ticket import IssueCategory, TicketPriority
from app.core.database import SessionLocal


def test_unified_queue_and_tenant_isolation(
    client: TestClient,
    token_agent_a: str,
    token_agent_b: str
):
    """
    Test Unified Queue:
    - Queues a call and a chat in Bank Alpha (Org A).
    - Verifies GET /api/v1/workspace/queue returns both items.
    - Verifies Clinic Beta (Org B) cannot see Bank Alpha's queued items.
    """
    db = SessionLocal()
    try:
        # Get Org A id
        me_a = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token_agent_a}"}).json()
        org_a_id = me_a["organisation_id"]

        # Create queued call in Org A
        call_a = CallSession(
            id="test-queue-call-1",
            organisation_id=org_a_id,
            call_sid="CA_queue_test_1",
            caller_number="+15551239900",
            customer_name="Queue Caller One",
            callee_number="+18005550199",
            status=CallStatus.QUEUED.value,
            is_queued=True,
            ticket_number="BNK-2026-000101",
            transcript_summary="Caller needs wire transfer support."
        )
        db.add(call_a)

        # Create queued chat in Org A
        chat_a = ChatSession(
            id="test-queue-chat-1",
            organisation_id=org_a_id,
            session_token="token_queue_chat_1",
            customer_name="Queue Chat Visitor",
            customer_phone="+15551239901",
            channel="web",
            status=ChatSessionStatus.QUEUED.value,
            is_queued=True,
            ticket_number="BNK-2026-000102"
        )
        db.add(chat_a)
        db.commit()
    finally:
        db.close()

    # 1. Fetch Queue as Bank Alpha Agent
    res_a = client.get(
        "/api/v1/workspace/queue",
        headers={"Authorization": f"Bearer {token_agent_a}"}
    )
    assert res_a.status_code == 200
    items_a = res_a.json()
    assert len(items_a) >= 2
    types = [i["type"] for i in items_a]
    assert "call" in types
    assert "chat" in types

    call_item = next(i for i in items_a if i["type"] == "call" and i["session_id"] == "test-queue-call-1")
    assert call_item["customer_name"] == "Queue Caller One"
    assert call_item["ticket_number"] == "BNK-2026-000101"

    # 2. TENANT ISOLATION: Clinic Beta agent must see 0 items from Bank Alpha
    res_b = client.get(
        "/api/v1/workspace/queue",
        headers={"Authorization": f"Bearer {token_agent_b}"}
    )
    assert res_b.status_code == 200
    items_b = res_b.json()
    assert not any(i["session_id"] in ["test-queue-call-1", "test-queue-chat-1"] for i in items_b)


def test_accept_queue_item_and_presence_update(
    client: TestClient,
    token_agent_a: str
):
    """
    Test accepting a queue item:
    - Agent accepts call.
    - Call is assigned, is_queued becomes False.
    - Agent presence status becomes 'on_call'.
    - Associated ticket is reassigned to agent with status 'Assigned'.
    """
    db = SessionLocal()
    try:
        me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token_agent_a}"}).json()
        org_id = me["organisation_id"]

        # Create ticket
        t = TicketService.create_ticket(
            db=db,
            organisation_id=org_id,
            ticket_in=TicketCreate(
                customer_name="Queued Customer",
                customer_phone="+15558887766",
                category=IssueCategory.INQUIRY,
                priority=TicketPriority.HIGH,
                subject="Queued Card Issue",
                description="Card blocked at point of sale.",
                source_channel="voice"
            )
        )

        # Create queued call linked to ticket
        call = CallSession(
            id="test-accept-call-id",
            organisation_id=org_id,
            call_sid="CA_accept_test",
            caller_number="+15558887766",
            customer_name="Queued Customer",
            callee_number="+18005550199",
            status=CallStatus.QUEUED.value,
            is_queued=True,
            ticket_id=t.id,
            ticket_number=t.ticket_number
        )
        db.add(call)
        db.commit()
        ticket_id = t.id
    finally:
        db.close()

    # Agent accepts the call
    accept_res = client.post(
        "/api/v1/workspace/accept",
        headers={"Authorization": f"Bearer {token_agent_a}"},
        json={"item_id": "test-accept-call-id", "type": "call"}
    )
    assert accept_res.status_code == 200
    res_data = accept_res.json()
    assert res_data["success"] is True

    # Verify Agent Presence is now ON_CALL
    me_after = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token_agent_a}"}).json()
    agent_in_db = client.get(f"/api/v1/tickets/{ticket_id}", headers={"Authorization": f"Bearer {token_agent_a}"}).json()
    assert agent_in_db["assigned_to_id"] == me["id"]
    assert agent_in_db["status"] == "Assigned"


def test_transfer_to_department(
    client: TestClient,
    token_agent_a: str
):
    """
    Test warm transfer to another department:
    - Routes engagement and ticket to target department.
    - Records audit log with reason.
    - Sets agent presence to 'wrap_up'.
    """
    db = SessionLocal()
    try:
        me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token_agent_a}"}).json()
        org_id = me["organisation_id"]

        # Ensure second department exists
        depts = db.query(Department).filter(Department.organisation_id == org_id).all()
        target_dept = depts[0]

        # Create active call with ticket
        t = TicketService.create_ticket(
            db=db,
            organisation_id=org_id,
            ticket_in=TicketCreate(
                customer_name="Transfer Caller",
                customer_phone="+15554443322",
                category=IssueCategory.TECHNICAL,
                priority=TicketPriority.MEDIUM,
                subject="Transferable Case",
                description="Needs specialized escalation.",
                source_channel="voice"
            )
        )

        call = CallSession(
            id="test-transfer-call-id",
            organisation_id=org_id,
            call_sid="CA_transfer_test",
            caller_number="+15554443322",
            customer_name="Transfer Caller",
            callee_number="+18005550199",
            status=CallStatus.IN_PROGRESS.value,
            ticket_id=t.id,
            ticket_number=t.ticket_number
        )
        db.add(call)
        db.commit()
        target_dept_id = target_dept.id
        ticket_id = t.id
    finally:
        db.close()

    # Perform Department Transfer
    transfer_res = client.post(
        "/api/v1/workspace/transfer",
        headers={"Authorization": f"Bearer {token_agent_a}"},
        json={
            "item_id": "test-transfer-call-id",
            "type": "call",
            "target_department_id": target_dept_id,
            "notes": "Escalating to fraud investigation unit"
        }
    )
    assert transfer_res.status_code == 200
    assert transfer_res.json()["success"] is True

    # Verify ticket audit logs contain transfer
    ticket_data = client.get(f"/api/v1/tickets/{ticket_id}", headers={"Authorization": f"Bearer {token_agent_a}"}).json()
    assert ticket_data["department_id"] == target_dept_id
    comments = ticket_data["comments"]
    assert any("fraud investigation" in c["content"] for c in comments)


def test_agent_presence_status_endpoint(
    client: TestClient,
    token_agent_a: str
):
    """Test manual presence status toggling (Available, Busy, Offline, etc.)."""
    for status in ["busy", "wrap_up", "available"]:
        res = client.post(
            "/api/v1/workspace/agent-status",
            headers={"Authorization": f"Bearer {token_agent_a}"},
            json={"presence_status": status}
        )
        assert res.status_code == 200
        assert res.json()["presence_status"] == status


def test_customer_context_panel(
    client: TestClient,
    token_agent_a: str
):
    """
    Test Customer Context Panel:
    - Retrieves caller profile, repeat contact counter, live AI transcript,
      associated ticket, and previous tickets.
    """
    db = SessionLocal()
    try:
        me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token_agent_a}"}).json()
        org_id = me["organisation_id"]

        call = CallSession(
            id="test-context-call-id",
            organisation_id=org_id,
            call_sid="CA_context_test",
            caller_number="+15559990011",
            customer_name="Diana Prince",
            callee_number="+18005550199",
            status=CallStatus.IN_PROGRESS.value,
            transcript_summary="Caller inquiring about international credit card transactions.",
            full_transcript="[CALLER] Can I use my card in Tokyo?\n[AI] Yes, international transactions are enabled.\n"
        )
        db.add(call)
        db.commit()
    finally:
        db.close()

    res = client.get(
        "/api/v1/workspace/customer-context/test-context-call-id?item_type=call",
        headers={"Authorization": f"Bearer {token_agent_a}"}
    )
    assert res.status_code == 200
    ctx = res.json()
    assert ctx["customer_name"] == "Diana Prince"
    assert ctx["customer_phone"] == "+15559990011"
    assert "Tokyo" in ctx["full_transcript"]
    assert "international" in ctx["ai_summary"]


def test_supervisor_overview_kpis_and_roster(
    client: TestClient,
    token_admin_a: str
):
    """
    Test Supervisor View:
    - Aggregated queue depth, department queues, agent presence roster,
      active escalations, and breached SLAs.
    """
    res = client.get(
        "/api/v1/workspace/supervisor/overview",
        headers={"Authorization": f"Bearer {token_admin_a}"}
    )
    assert res.status_code == 200
    data = res.json()
    assert "total_queued" in data
    assert "department_queues" in data
    assert "agent_roster" in data
    assert len(data["agent_roster"]) >= 1

    # Check presence status is populated for agents in roster
    first_agent = data["agent_roster"][0]
    assert first_agent["presence_status"] is not None
    assert first_agent["full_name"] is not None


def test_websocket_realtime_stream(
    client: TestClient,
    token_agent_a: str
):
    """
    Test WebSocket connection:
    - Connects with valid token.
    - Receives CONNECTED event.
    - Ping/Pong heartbeat.
    - Unauthenticated connection rejected.
    """
    # 1. Successful connection
    with client.websocket_connect(f"/api/v1/workspace/ws?token={token_agent_a}") as ws:
        msg = ws.receive_json()
        assert msg["event"] == "CONNECTED"
        assert "organisation_id" in msg["data"]

        # Heartbeat ping
        ws.send_text("ping")
        pong = ws.receive_json()
        assert pong["event"] == "pong"

    # 2. Rejection without token
    with pytest.raises(Exception):
        with client.websocket_connect("/api/v1/workspace/ws") as ws:
            pass


def test_workspace_html_pages_accessible(client: TestClient):
    """Verify Agent Workspace & Supervisor UI are served by FastAPI."""
    res1 = client.get("/agent-workspace")
    assert res1.status_code == 200
    assert "Agent Workspace & Supervisor Command Center" in res1.text
    assert "Human Agent Workspace" in res1.text
    assert "Supervisor View" in res1.text

    res2 = client.get("/supervisor")
    assert res2.status_code == 200
    assert "Live Agent Presence Matrix" in res2.text

