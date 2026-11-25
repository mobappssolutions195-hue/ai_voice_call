import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from app.main import app
from app.models.organisation import Organisation
from app.models.user import User, UserRole
from app.models.department import Department
from app.models.ticket import Ticket
from app.models.call import CallSession
from app.core.security import get_password_hash, create_access_token

client = TestClient(app)


def test_navigation_org_admin_with_all_services(db: Session):
    org = Organisation(
        name="Omni Enterprise",
        slug="omni-ent",
        enabled_channels=["voice", "chat", "whatsapp", "campaigns"],
        is_active=True
    )
    db.add(org)
    db.commit()
    db.refresh(org)

    admin = User(
        email="admin@omni.com",
        full_name="Omni Admin",
        hashed_password=get_password_hash("Pass123!"),
        role=UserRole.ORG_ADMIN.value,
        organisation_id=org.id,
        is_active=True
    )
    db.add(admin)
    db.commit()

    token = create_access_token(subject=admin.id, role=admin.role, organisation_id=org.id)
    resp = client.get("/api/v1/me/navigation", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 200
    data = resp.json()
    titles = [i["title"] for i in data["items"]]
    paths = [i["path"] for i in data["items"]]

    # org_admin: Dashboard, Team & Staff, Knowledge Base, Tickets, Voice Calls*, Chat & WhatsApp*, Campaigns*, Reports, Settings
    expected_titles = [
        "Dashboard",
        "Team & Staff",
        "Knowledge Base",
        "Tickets",
        "Voice Calls",
        "Chat & WhatsApp",
        "Campaigns",
        "Reports",
        "Settings"
    ]
    assert titles == expected_titles
    assert "/agent-workspace#settings" in paths
    assert "/agent-workspace#kb" in paths
    assert "/agent-workspace#tickets" in paths
    assert "/agent-workspace#voice-calls" in paths
    assert "/agent-workspace#chat" in paths


def test_navigation_supervisor_service_hiding(db: Session):
    # Chat-only company (no voice)
    org = Organisation(
        name="Chat Only Co",
        slug="chat-only-co",
        enabled_channels=["chat", "whatsapp"],
        is_active=True
    )
    db.add(org)
    db.commit()

    sup = User(
        email="supervisor@chatonly.com",
        full_name="Chat Supervisor",
        hashed_password=get_password_hash("Pass123!"),
        role=UserRole.SUPERVISOR.value,
        organisation_id=org.id,
        is_active=True
    )
    db.add(sup)
    db.commit()

    token = create_access_token(subject=sup.id, role=sup.role, organisation_id=org.id)
    resp = client.get("/api/v1/me/navigation", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 200
    data = resp.json()
    titles = [i["title"] for i in data["items"]]

    # supervisor: Dashboard, Live Calls*, Chat & WhatsApp*, Tickets, Team Status, Reports (*hide if company lacks service)
    assert "Live Calls" not in titles  # Halted because voice is not in channels
    assert "Chat & WhatsApp" in titles
    assert "Dashboard" in titles
    assert "Tickets" in titles
    assert "Team Status" in titles
    assert "Reports" in titles


def test_navigation_agent_items(db: Session):
    org = Organisation(
        name="Care Clinic",
        slug="care-clinic",
        enabled_channels=["voice"],
        is_active=True
    )
    db.add(org)
    db.commit()

    agent = User(
        email="agent@careclinic.com",
        full_name="Care Agent",
        hashed_password=get_password_hash("Pass123!"),
        role=UserRole.AGENT.value,
        organisation_id=org.id,
        is_active=True
    )
    db.add(agent)
    db.commit()

    token = create_access_token(subject=agent.id, role=agent.role, organisation_id=org.id)
    resp = client.get("/api/v1/me/navigation", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 200
    data = resp.json()
    titles = [i["title"] for i in data["items"]]

    # agent: My Workspace, My Tickets, Knowledge Base (read-only), My Performance
    expected_titles = [
        "My Workspace",
        "My Tickets",
        "Knowledge Base (read-only)",
        "My Performance"
    ]
    assert titles == expected_titles


def test_workspace_custom_views_endpoints(db: Session):
    org = Organisation(
        name="Alpha Corp",
        slug="alpha-corp",
        enabled_channels=["voice", "chat"],
        business_hours={"mon": "09:00 - 18:00"},
        timezone="America/New_York",
        call_settings={"greeting_text": "Hello Alpha Corp"},
        is_active=True
    )
    db.add(org)
    db.commit()

    admin = User(
        email="admin@alpha.com",
        full_name="Alpha Admin",
        hashed_password=get_password_hash("Pass123!"),
        role=UserRole.ORG_ADMIN.value,
        organisation_id=org.id,
        is_active=True
    )
    agent = User(
        email="agent@alpha.com",
        full_name="Alpha Agent",
        hashed_password=get_password_hash("Pass123!"),
        role=UserRole.AGENT.value,
        organisation_id=org.id,
        is_active=True,
        presence_status="available"
    )
    db.add_all([admin, agent])
    db.commit()

    admin_token = create_access_token(subject=admin.id, role=admin.role, organisation_id=org.id)
    agent_token = create_access_token(subject=agent.id, role=agent.role, organisation_id=org.id)

    # 1. Company Settings (Admin only)
    s_resp = client.get("/api/v1/workspace/company-settings", headers={"Authorization": f"Bearer {admin_token}"})
    assert s_resp.status_code == 200
    s_data = s_resp.json()
    assert s_data["operating_timezone"] == "America/New_York"
    assert s_data["call_settings"]["greeting_text"] == "Hello Alpha Corp"
    assert "urgent" in s_data["sla_threshold_hours"]

    # Agent cannot access company-settings (403)
    s_agent_resp = client.get("/api/v1/workspace/company-settings", headers={"Authorization": f"Bearer {agent_token}"})
    assert s_agent_resp.status_code == 403

    # 2. Team Status
    t_resp = client.get("/api/v1/workspace/team-status", headers={"Authorization": f"Bearer {admin_token}"})
    assert t_resp.status_code == 200
    t_data = t_resp.json()
    assert t_data["summary"]["total"] >= 2
    assert t_data["summary"]["available"] >= 1
    staff_names = [r["full_name"] for r in t_data["roster"]]
    assert "Alpha Admin" in staff_names
    assert "Alpha Agent" in staff_names

    # 3. Agent Performance (Agent own metrics)
    # Add a handled call and ticket for agent
    call = CallSession(
        call_sid="CALL-12345",
        caller_number="+15551234567",
        customer_name="John Doe",
        callee_number="+18005550199",
        transferred_to_agent_id=agent.id,
        status="completed",
        outcome="transferred",
        duration_seconds=120,
        organisation_id=org.id
    )
    ticket = Ticket(
        ticket_number="TCK-9999",
        customer_name="John Doe",
        customer_phone="+15551234567",
        subject="Billing question",
        description="Assistance needed",
        priority="Medium",
        status="Resolved",
        assigned_to_id=agent.id,
        organisation_id=org.id
    )
    db.add_all([call, ticket])
    db.commit()

    p_resp = client.get("/api/v1/workspace/performance", headers={"Authorization": f"Bearer {agent_token}"})
    assert p_resp.status_code == 200
    p_data = p_resp.json()
    assert p_data["agent_id"] == agent.id
    assert p_data["total_calls_handled"] == 1
    assert p_data["total_tickets_assigned"] == 1
    assert p_data["resolved_tickets"] == 1
    assert p_data["resolution_rate"] == 100.0
    assert len(p_data["recent_calls"]) == 1
    assert len(p_data["recent_tickets"]) == 1


def test_org_admin_calls_and_chat_sessions_endpoints(db: Session):
    from app.models.chat import ChatSession

    org1 = Organisation(
        name="Org Beta Calls",
        slug="org-beta-calls",
        enabled_channels=["voice", "chat", "whatsapp"],
        is_active=True
    )
    org2 = Organisation(
        name="Org Other Calls",
        slug="org-other-calls",
        enabled_channels=["voice", "chat"],
        is_active=True
    )
    db.add_all([org1, org2])
    db.commit()

    admin1 = User(
        email="admin@beta.com",
        full_name="Beta Admin",
        hashed_password=get_password_hash("Pass123!"),
        role=UserRole.ORG_ADMIN.value,
        organisation_id=org1.id,
        is_active=True
    )
    db.add(admin1)
    db.commit()

    token1 = create_access_token(subject=admin1.id, role=admin1.role, organisation_id=org1.id)

    # Add calls for org1 and org2
    c1 = CallSession(
        call_sid="CALL-BETA-001",
        caller_number="+15551112233",
        customer_name="Alice Beta",
        callee_number="+18005550100",
        status="completed",
        outcome="contained_ai",
        duration_seconds=95,
        organisation_id=org1.id
    )
    c2 = CallSession(
        call_sid="CALL-OTHER-002",
        caller_number="+15559998877",
        customer_name="Other Caller",
        callee_number="+18005550100",
        status="completed",
        outcome="transferred",
        duration_seconds=40,
        organisation_id=org2.id
    )
    db.add_all([c1, c2])

    # Add chat sessions for org1 and org2
    ch1 = ChatSession(
        session_token="CHAT-BETA-001",
        customer_name="Charlie Beta",
        customer_phone="+15552223344",
        channel="whatsapp",
        status="active",
        organisation_id=org1.id
    )
    ch2 = ChatSession(
        session_token="CHAT-OTHER-002",
        customer_name="Other Chat Customer",
        customer_phone="+15558887766",
        channel="web",
        status="active",
        organisation_id=org2.id
    )
    db.add_all([ch1, ch2])
    db.commit()

    # 1. Test GET /api/v1/voice/calls
    resp_calls = client.get("/api/v1/voice/calls", headers={"Authorization": f"Bearer {token1}"})
    assert resp_calls.status_code == 200
    calls_data = resp_calls.json()
    assert len(calls_data) == 1
    assert calls_data[0]["call_sid"] == "CALL-BETA-001"
    assert calls_data[0]["customer_name"] == "Alice Beta"

    # 2. Test GET /api/v1/chat/sessions
    resp_chats = client.get("/api/v1/chat/sessions", headers={"Authorization": f"Bearer {token1}"})
    assert resp_chats.status_code == 200
    chats_data = resp_chats.json()
    assert len(chats_data) == 1
    assert chats_data[0]["session_token"] == "CHAT-BETA-001"
    assert chats_data[0]["channel"] == "whatsapp"
    assert chats_data[0]["customer_name"] == "Charlie Beta"

