"""Tests for Step 6 APIs: customers CRUD/isolation, dashboard/queues/SLA sweep, softphone, calls, and HTML routes."""
from datetime import datetime, timedelta, timezone
from fastapi.testclient import TestClient
from app.main import app
from app.core.security import create_access_token, get_password_hash
from app.models.organisation import Organisation
from app.models.ticket import Ticket, TicketPriority, TicketStatus
from app.models.user import User, UserRole
from tests.conftest import TestingSessionLocal

client = TestClient(app)


def _setup_two_tenants():
    db = TestingSessionLocal()
    try:
        orgs = db.query(Organisation).filter(Organisation.is_active == True).order_by(Organisation.id.asc()).all()
        assert len(orgs) >= 2
        org_a, org_b = orgs[0], orgs[1]

        def ensure_user(email, role, org_id):
            u = db.query(User).filter(User.email == email).first()
            if not u:
                u = User(
                    email=email,
                    full_name=email.split("@")[0],
                    hashed_password=get_password_hash("Pass123!"),
                    role=role,
                    organisation_id=org_id,
                    is_active=True,
                )
                db.add(u)
                db.flush()
            return u

        admin_a = ensure_user("step6_admin_a@test.com", UserRole.ORG_ADMIN.value, org_a.id)
        sup_a = ensure_user("step6_sup_a@test.com", UserRole.SUPERVISOR.value, org_a.id)
        agent_a = ensure_user("step6_agent_a@test.com", UserRole.AGENT.value, org_a.id)
        admin_b = ensure_user("step6_admin_b@test.com", UserRole.ORG_ADMIN.value, org_b.id)
        db.commit()

        return {
            "org_a": org_a.id,
            "org_b": org_b.id,
            "admin_a": create_access_token(admin_a.id, admin_a.role, org_a.id),
            "sup_a": create_access_token(sup_a.id, sup_a.role, org_a.id),
            "agent_a": create_access_token(agent_a.id, agent_a.role, org_a.id),
            "admin_b": create_access_token(admin_b.id, admin_b.role, org_b.id),
        }
    finally:
        db.close()


def test_customers_crud_and_tenant_isolation():
    ctx = _setup_two_tenants()
    res = client.post(
        "/api/v1/customers/",
        json={"full_name": "Step6 Cust A", "phone": "+919988776655", "consent_status": "AVAILABLE"},
        headers={"Authorization": f"Bearer {ctx['admin_a']}"},
    )
    assert res.status_code == 201
    cust_id = res.json()["id"]

    # Org A sees it, Org B does NOT
    list_a = client.get("/api/v1/customers/?q=Step6", headers={"Authorization": f"Bearer {ctx['admin_a']}"})
    assert list_a.status_code == 200
    assert any(c["id"] == cust_id for c in list_a.json())

    list_b = client.get("/api/v1/customers/?q=Step6", headers={"Authorization": f"Bearer {ctx['admin_b']}"})
    assert list_b.status_code == 200
    assert not any(c["id"] == cust_id for c in list_b.json())

    # Toggle consent to BLOCKED in Org A; Org B cannot patch it
    patch_b = client.patch(
        f"/api/v1/customers/{cust_id}",
        json={"consent_status": "BLOCKED"},
        headers={"Authorization": f"Bearer {ctx['admin_b']}"},
    )
    assert patch_b.status_code == 404

    patch_a = client.patch(
        f"/api/v1/customers/{cust_id}",
        json={"consent_status": "BLOCKED"},
        headers={"Authorization": f"Bearer {ctx['agent_a']}"},
    )
    assert patch_a.status_code == 200
    assert patch_a.json()["consent_status"] == "BLOCKED"


def test_dashboard_queues_sla_sweep_and_softphone():
    ctx = _setup_two_tenants()

    # Dashboard & Queue monitor allowed for admin/supervisor, blocked for agent
    assert client.get("/api/v1/queues/dashboard", headers={"Authorization": f"Bearer {ctx['admin_a']}"}).status_code == 200
    assert client.get("/api/v1/queues/dashboard", headers={"Authorization": f"Bearer {ctx['sup_a']}"}).status_code == 200
    assert client.get("/api/v1/queues/dashboard", headers={"Authorization": f"Bearer {ctx['agent_a']}"}).status_code == 403
    assert client.get("/api/v1/queues/monitor", headers={"Authorization": f"Bearer {ctx['sup_a']}"}).status_code == 200
    assert client.get("/api/v1/queues/monitor", headers={"Authorization": f"Bearer {ctx['agent_a']}"}).status_code == 403

    # Softphone endpoint allowed for agent
    sp = client.get("/api/v1/queues/softphone", headers={"Authorization": f"Bearer {ctx['agent_a']}"})
    assert sp.status_code == 200
    assert "taking_calls" in sp.json()

    # Create a breached Open ticket and run SLA sweep
    db = TestingSessionLocal()
    try:
        t = Ticket(
            organisation_id=ctx["org_a"],
            ticket_number="TKT-STEP6-SWEEP",
            customer_name="Sweep Caller",
            customer_phone="+919900001122",
            category="Billing",
            priority=TicketPriority.HIGH.value,
            status=TicketStatus.OPEN.value,
            subject="SLA Sweep Test",
            description="Past due SLA",
            sla_due_date=datetime.now(timezone.utc) - timedelta(hours=3),
            is_escalated=False,
        )
        db.add(t)
        db.commit()
        tid = t.id
    finally:
        db.close()

    sweep = client.post("/api/v1/queues/sla-sweep", headers={"Authorization": f"Bearer {ctx['sup_a']}"})
    assert sweep.status_code == 200
    assert sweep.json()["breached_count"] >= 1
    assert sweep.json()["escalated_count"] >= 1

    t_res = client.get(f"/api/v1/tickets/{tid}", headers={"Authorization": f"Bearer {ctx['sup_a']}"})
    assert t_res.status_code == 200
    assert t_res.json()["status"] == TicketStatus.ESCALATED.value
    assert t_res.json()["is_sla_breached"] is True


def test_step6_html_pages_served():
    for path in ("/dashboard", "/queues", "/softphone", "/tickets", "/tickets/test-id", "/customers", "/calls"):
        r = client.get(path)
        assert r.status_code == 200
        assert "Helix" in r.text

