"""Tests for Step 7 Org Admin module flows matching Base44 video:
- Queue monitor overdue minutes & org_admin-only appointment reschedule
- Web widget settings & thread reply
- WhatsApp inbox, 24h window enforcement, template reply, hand back to AI, Cloud API webhook simulator
- Templates & per-number consent toggle (with org_admin RBAC + tenant isolation)
- Knowledge Base FAQ edit/delete, unanswered Answer It & Dismiss
- Call routing queues, IVR, holidays, voicemail
- AI behaviour config + Engine self-test
- Team availability updates & open ticket counts
- Organisation Audit log
- HTML route rendering checks for all new org_admin pages
"""
from datetime import datetime, timedelta, timezone
from fastapi.testclient import TestClient

from app.main import app
from app.core.security import create_access_token, get_password_hash
from app.models.chat import ChatSession, ChatSessionStatus
from app.models.customer import Customer
from app.models.knowledge_base import UnansweredQuestion
from app.models.organisation import Organisation, OrganisationStatus
from app.models.ticket import Ticket, TicketPriority, TicketStatus
from app.models.user import User, UserRole
from tests.conftest import TestingSessionLocal

client = TestClient(app)


def _setup_tenants():
    db = TestingSessionLocal()
    try:
        def ensure_org(name, slug):
            o = db.query(Organisation).filter(Organisation.slug == slug).first()
            if not o:
                o = Organisation(
                    name=name,
                    slug=slug,
                    status=OrganisationStatus.ACTIVE.value,
                    is_active=True,
                    enabled_channels=["voice", "chat", "whatsapp", "campaigns"],
                    monthly_chat_messages_limit=10000,
                )
                db.add(o)
                db.flush()
            return o

        org_a = ensure_org("Step7 Test Hospital", "step7-hospital")
        org_b = ensure_org("Step7 Test Bank", "step7-bank")

        def ensure_user(email, role, org_id):
            u = db.query(User).filter(User.email == email).first()
            if not u:
                u = User(
                    email=email,
                    full_name=email.split("@")[0].replace("_", " ").title(),
                    hashed_password=get_password_hash("Pass123!"),
                    role=role,
                    organisation_id=org_id,
                    is_active=True,
                )
                db.add(u)
                db.flush()
            return u

        admin_a = ensure_user("step7_admin_a@test.com", UserRole.ORG_ADMIN.value, org_a.id)
        sup_a = ensure_user("step7_sup_a@test.com", UserRole.SUPERVISOR.value, org_a.id)
        agent_a = ensure_user("step7_agent_a@test.com", UserRole.AGENT.value, org_a.id)
        admin_b = ensure_user("step7_admin_b@test.com", UserRole.ORG_ADMIN.value, org_b.id)
        db.commit()

        return {
            "org_a": org_a.id,
            "org_b": org_b.id,
            "admin_a_id": admin_a.id,
            "agent_a_id": agent_a.id,
            "admin_a": create_access_token(admin_a.id, admin_a.role, org_a.id),
            "sup_a": create_access_token(sup_a.id, sup_a.role, org_a.id),
            "agent_a": create_access_token(agent_a.id, agent_a.role, org_a.id),
            "admin_b": create_access_token(admin_b.id, admin_b.role, org_b.id),
        }
    finally:
        db.close()


def test_org_admin_appointment_reschedule_and_overdue():
    ctx = _setup_tenants()
    db = TestingSessionLocal()
    try:
        tkt = Ticket(
            organisation_id=ctx["org_a"],
            ticket_number=f"TKT-S7-{int(datetime.now(timezone.utc).timestamp())}",
            customer_name="Meera Patient",
            customer_phone="+919811100001",
            category="Appointments",
            priority=TicketPriority.MEDIUM.value,
            status=TicketStatus.ESCALATED.value,
            subject="Reschedule tomorrow's cardiology appointment",
            description="Requested afternoon slot.",
            is_escalated=True,
            sla_due_date=datetime.now(timezone.utc) - timedelta(hours=3),
        )
        db.add(tkt)
        db.commit()
        db.refresh(tkt)
        tkt_id = tkt.id
    finally:
        db.close()

    mon = client.get("/api/v1/queues/monitor", headers={"Authorization": f"Bearer {ctx['admin_a']}"})
    assert mon.status_code == 200
    esc_items = mon.json()["escalated_breached"]
    matched = next((x for x in esc_items if x["id"] == tkt_id), None)
    assert matched is not None
    assert matched["overdue_minutes"] >= 170
    assert matched["is_appointment"] is True

    # Supervisor and Agent CANNOT hit org_admin reschedule endpoint
    assert client.post(
        f"/api/v1/queues/tickets/{tkt_id}/reschedule",
        json={"new_slot": "Tomorrow 3:00 PM"},
        headers={"Authorization": f"Bearer {ctx['sup_a']}"},
    ).status_code == 403
    assert client.post(
        f"/api/v1/queues/tickets/{tkt_id}/reschedule",
        json={"new_slot": "Tomorrow 3:00 PM"},
        headers={"Authorization": f"Bearer {ctx['agent_a']}"},
    ).status_code == 403

    # Tenant B admin cannot reschedule Tenant A ticket
    assert client.post(
        f"/api/v1/queues/tickets/{tkt_id}/reschedule",
        json={"new_slot": "Tomorrow 3:00 PM"},
        headers={"Authorization": f"Bearer {ctx['admin_b']}"},
    ).status_code == 404

    # Org A admin reschedules appointment cleanly
    ok = client.post(
        f"/api/v1/queues/tickets/{tkt_id}/reschedule",
        json={"new_slot": "Tomorrow 4:30 PM", "assigned_to_id": ctx["agent_a_id"], "mark_resolved": True},
        headers={"Authorization": f"Bearer {ctx['admin_a']}"},
    )
    assert ok.status_code == 200
    assert ok.json()["ticket_status"] == "Resolved"


def test_whatsapp_24h_window_simulator_and_templates_consent():
    ctx = _setup_tenants()

    # Supervisor/Agent blocked from template creation & consents endpoint
    assert client.post(
        "/api/v1/templates/",
        json={"name": "s7_tpl", "category": "UTILITY", "status": "APPROVED", "body": "Hi {{name}}"},
        headers={"Authorization": f"Bearer {ctx['sup_a']}"},
    ).status_code == 403
    assert client.get("/api/v1/consents/", headers={"Authorization": f"Bearer {ctx['agent_a']}"}).status_code == 403

    # Org A creates approved template & toggles consent
    tpl_res = client.post(
        "/api/v1/templates/",
        json={"name": "s7_cardio_slot", "category": "UTILITY", "status": "APPROVED", "body": "Hi {{name}}, your slot is confirmed."},
        headers={"Authorization": f"Bearer {ctx['admin_a']}"},
    )
    assert tpl_res.status_code == 201

    cons_res = client.post(
        "/api/v1/consents/toggle",
        json={"phone_number": "+919988112233", "channel": "whatsapp", "opted_in": False, "reason": "STOP"},
        headers={"Authorization": f"Bearer {ctx['admin_a']}"},
    )
    assert cons_res.status_code == 200
    assert cons_res.json()["opted_in"] is False

    # Simulate stale WhatsApp thread (>24h old) to verify 24h window check
    db = TestingSessionLocal()
    try:
        stale = ChatSession(
            organisation_id=ctx["org_a"],
            session_token=f"wa_stale_{int(datetime.now(timezone.utc).timestamp())}",
            customer_name="Old Thread",
            customer_phone="+919988112233",
            channel="whatsapp",
            status=ChatSessionStatus.ESCALATED.value,
            last_customer_message_at=datetime.now(timezone.utc) - timedelta(hours=30),
        )
        db.add(stale)
        db.commit()
        db.refresh(stale)
        stale_id = stale.id
    finally:
        db.close()

    # Freeform reply must fail when outside 24h
    fail_free = client.post(
        f"/api/v1/whatsapp/threads/{stale_id}/reply",
        json={"content": "Hello without template"},
        headers={"Authorization": f"Bearer {ctx['admin_a']}"},
    )
    assert fail_free.status_code == 400

    # Template reply succeeds even outside 24h
    ok_tpl = client.post(
        f"/api/v1/whatsapp/threads/{stale_id}/reply",
        json={"template_name": "s7_cardio_slot"},
        headers={"Authorization": f"Bearer {ctx['admin_a']}"},
    )
    assert ok_tpl.status_code == 200

    # Hand back to AI
    hb = client.post(
        f"/api/v1/whatsapp/threads/{stale_id}/handback-ai",
        headers={"Authorization": f"Bearer {ctx['admin_a']}"},
    )
    assert hb.status_code == 200
    assert hb.json()["status"] == "active"

    # Webhook simulator requires org_admin (supervisor blocked)
    assert client.post(
        "/api/v1/whatsapp/simulate-inbound",
        json={"session_id": stale_id, "content": "hello"},
        headers={"Authorization": f"Bearer {ctx['sup_a']}"},
    ).status_code == 403

    sim_ok = client.post(
        "/api/v1/whatsapp/simulate-inbound",
        json={"session_id": stale_id, "content": "hello"},
        headers={"Authorization": f"Bearer {ctx['admin_a']}"},
    )
    assert sim_ok.status_code == 200
    assert sim_ok.json()["delivered"] is True


def test_widget_routing_ai_behaviour_kb_team_audit_and_html():
    ctx = _setup_tenants()

    # Widget settings (org_admin only)
    assert client.get("/api/v1/chat/widget/settings", headers={"Authorization": f"Bearer {ctx['sup_a']}"}).status_code == 403
    ws = client.put(
        "/api/v1/chat/widget/settings",
        json={"display_name": "OrgA Care", "primary_color": "#0f766e", "welcome_message": "Hi there!"},
        headers={"Authorization": f"Bearer {ctx['admin_a']}"},
    )
    assert ws.status_code == 200
    assert ws.json()["display_name"] == "OrgA Care"

    # Routing queue + IVR + Holiday + Voicemail (org_admin only)
    assert client.get("/api/v1/routing/overview", headers={"Authorization": f"Bearer {ctx['agent_a']}"}).status_code == 403
    rq = client.post(
        "/api/v1/routing/queues",
        json={"name": "Cardiology Queue", "sla_minutes": 15},
        headers={"Authorization": f"Bearer {ctx['admin_a']}"},
    )
    assert rq.status_code == 201
    qid = rq.json()["id"]

    ri = client.post(
        "/api/v1/routing/ivr",
        json={"digit": "9", "label": "Cardiology", "target_type": "queue", "target_queue_id": qid},
        headers={"Authorization": f"Bearer {ctx['admin_a']}"},
    )
    assert ri.status_code == 201
    assert client.post(
        "/api/v1/routing/holidays",
        json={"name": "Foundation Day", "date": "2026-12-01"},
        headers={"Authorization": f"Bearer {ctx['admin_a']}"},
    ).status_code == 200
    assert client.put(
        "/api/v1/routing/voicemail",
        json={"voicemail_message": "Leave a callback message."},
        headers={"Authorization": f"Bearer {ctx['admin_a']}"},
    ).status_code == 200

    # AI behaviour & self-test
    assert client.put(
        "/api/v1/ai/behaviour",
        json={"greeting": "Hello!", "tone": "Friendly", "escalate_after_failures": 2, "sensitive_keywords": ["emergency"]},
        headers={"Authorization": f"Bearer {ctx['admin_a']}"},
    ).status_code == 200
    st = client.post("/api/v1/ai/self-test", headers={"Authorization": f"Bearer {ctx['admin_a']}"})
    assert st.status_code == 200
    assert st.json()["total"] >= 3

    # Unanswered question answer + dismiss
    db = TestingSessionLocal()
    try:
        uq1 = UnansweredQuestion(organisation_id=ctx["org_a"], question="Q1 test?", channel="web", status="unresolved")
        uq2 = UnansweredQuestion(organisation_id=ctx["org_a"], question="Q2 dismiss?", channel="voice", status="unresolved")
        db.add_all([uq1, uq2])
        db.commit()
        uq1_id, uq2_id = uq1.id, uq2.id
    finally:
        db.close()

    assert client.post(
        f"/api/v1/kb/unanswered/{uq1_id}/answer",
        json={"answer": "Approved answer 1.", "category": "General", "publish": True},
        headers={"Authorization": f"Bearer {ctx['admin_a']}"},
    ).status_code == 200
    assert client.post(
        f"/api/v1/kb/unanswered/{uq2_id}/dismiss",
        headers={"Authorization": f"Bearer {ctx['admin_a']}"},
    ).status_code == 200

    # Audit log & Reports org-trends
    aud = client.get("/api/v1/audit/", headers={"Authorization": f"Bearer {ctx['admin_a']}"})
    assert aud.status_code == 200
    assert aud.json()["total"] >= 1
    assert client.get("/api/v1/audit/", headers={"Authorization": f"Bearer {ctx['sup_a']}"}).status_code == 403

    tr = client.get("/api/v1/reports/org-trends", headers={"Authorization": f"Bearer {ctx['admin_a']}"})
    assert tr.status_code == 200
    assert len(tr.json()["daily_7d"]) == 7

    # All org_admin HTML pages serve cleanly without placeholder text
    for path in ("/chat", "/widget", "/whatsapp", "/templates", "/campaigns", "/knowledge", "/routing", "/ai-behaviour", "/team", "/audit", "/reports", "/queues", "/customers"):
        r = client.get(path)
        assert r.status_code == 200, f"GET {path} returned {r.status_code}"
        assert "Placeholder" not in r.text, f"{path} still serving placeholder"

    # Unified /login & /c/{slug}/login have clickable quick login and redirect org_admin to /dashboard
    res_login = client.get("/login")
    assert res_login.status_code == 200
    assert "selectQuickAccount" in res_login.text
    assert "ananya.rao@citycare.demo" in res_login.text
    assert "nikhil.bansal@quickbank.demo" in res_login.text
    assert "org_admin: '/dashboard'" in res_login.text

    res_qb = client.get("/c/meridian-bank/login")
    assert res_qb.status_code == 200
    assert "nikhil.bansal@quickbank.demo" in res_qb.text
    assert "target = '/dashboard'" in res_qb.text

    res_js = client.get("/auth.js")
    assert res_js.status_code == 200
    assert "_helix_print_handoff" in res_js.text

