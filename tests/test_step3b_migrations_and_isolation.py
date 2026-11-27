"""Tests for Step 3B new models, per-table tenant isolation, and platform_owner preservation."""
import os
import pytest
from app.core.tenant import scoped_query, set_current_tenant_id, get_current_tenant_id
from app.models.base import Base
from app.models.organisation import Organisation
from app.models.user import User, UserRole
from app.models.customer import Customer, CustomerConsentStatus
from app.models.whatsapp_template import WhatsAppTemplate
from app.models.routing import RoutingQueue, IVROption
from app.models.campaign import TenantOptOut
from tests.conftest import TestingSessionLocal, engine


def _get_two_orgs(db):
    orgs = db.query(Organisation).all()
    assert len(orgs) >= 2
    return orgs[0], orgs[1]


def test_customers_tenant_isolation():
    db = TestingSessionLocal()
    try:
        org_a, org_b = _get_two_orgs(db)
        cust_a = Customer(
            organisation_id=org_a.id,
            full_name="Customer A",
            phone="+911111100011",
            consent_status=CustomerConsentStatus.AVAILABLE.value,
        )
        cust_b = Customer(
            organisation_id=org_b.id,
            full_name="Customer B",
            phone="+912222200022",
            consent_status=CustomerConsentStatus.BLOCKED.value,
        )
        db.add_all([cust_a, cust_b])
        db.commit()

        prev = get_current_tenant_id()
        set_current_tenant_id(org_a.id)
        try:
            ids = {c.id for c in scoped_query(db, Customer).all()}
            assert cust_a.id in ids
            assert cust_b.id not in ids
        finally:
            set_current_tenant_id(prev)
    finally:
        db.close()


def test_whatsapp_templates_tenant_isolation():
    db = TestingSessionLocal()
    try:
        org_a, org_b = _get_two_orgs(db)
        tpl_a = WhatsAppTemplate(organisation_id=org_a.id, name="tpl_a", body="Hello A")
        tpl_b = WhatsAppTemplate(organisation_id=org_b.id, name="tpl_b", body="Hello B")
        db.add_all([tpl_a, tpl_b])
        db.commit()

        prev = get_current_tenant_id()
        set_current_tenant_id(org_a.id)
        try:
            ids = {t.id for t in scoped_query(db, WhatsAppTemplate).all()}
            assert tpl_a.id in ids
            assert tpl_b.id not in ids
        finally:
            set_current_tenant_id(prev)
    finally:
        db.close()


def test_routing_queues_tenant_isolation():
    db = TestingSessionLocal()
    try:
        org_a, org_b = _get_two_orgs(db)
        q_a = RoutingQueue(organisation_id=org_a.id, name="Queue A", sla_minutes=10)
        q_b = RoutingQueue(organisation_id=org_b.id, name="Queue B", sla_minutes=20)
        db.add_all([q_a, q_b])
        db.commit()

        prev = get_current_tenant_id()
        set_current_tenant_id(org_a.id)
        try:
            ids = {q.id for q in scoped_query(db, RoutingQueue).all()}
            assert q_a.id in ids
            assert q_b.id not in ids
        finally:
            set_current_tenant_id(prev)
    finally:
        db.close()


def test_ivr_options_tenant_isolation():
    db = TestingSessionLocal()
    try:
        org_a, org_b = _get_two_orgs(db)
        q_a = RoutingQueue(organisation_id=org_a.id, name="IVR Queue A", sla_minutes=10)
        q_b = RoutingQueue(organisation_id=org_b.id, name="IVR Queue B", sla_minutes=20)
        db.add_all([q_a, q_b])
        db.flush()

        ivr_a = IVROption(organisation_id=org_a.id, digit="1", label="Support A", target_type="queue", target_queue_id=q_a.id)
        ivr_b = IVROption(organisation_id=org_b.id, digit="1", label="Support B", target_type="queue", target_queue_id=q_b.id)
        db.add_all([ivr_a, ivr_b])
        db.commit()

        prev = get_current_tenant_id()
        set_current_tenant_id(org_a.id)
        try:
            ids = {i.id for i in scoped_query(db, IVROption).all()}
            assert ivr_a.id in ids
            assert ivr_b.id not in ids
        finally:
            set_current_tenant_id(prev)
    finally:
        db.close()


def test_tenant_opt_outs_tenant_isolation():
    db = TestingSessionLocal()
    try:
        org_a, org_b = _get_two_orgs(db)
        opt_a = TenantOptOut(organisation_id=org_a.id, phone_number="+911111100099", channel="whatsapp", opted_in=True)
        opt_b = TenantOptOut(organisation_id=org_b.id, phone_number="+912222200099", channel="voice", opted_in=False)
        db.add_all([opt_a, opt_b])
        db.commit()

        prev = get_current_tenant_id()
        set_current_tenant_id(org_a.id)
        try:
            ids = {o.id for o in scoped_query(db, TenantOptOut).all()}
            assert opt_a.id in ids
            assert opt_b.id not in ids
        finally:
            set_current_tenant_id(prev)
    finally:
        db.close()


def test_platform_owner_unchanged_after_migration():
    db = TestingSessionLocal()
    try:
        before = (
            db.query(User)
            .filter(User.role == UserRole.PLATFORM_OWNER.value)
            .order_by(User.id.asc())
            .all()
        )
        assert len(before) >= 1
        snapshot = [(u.id, u.email, u.role, u.organisation_id, u.is_active) for u in before]
        assert any(row[1] == "owner@test.com" and row[3] is None and row[4] is True for row in snapshot)

        # Re-run metadata sync (idempotent schema check)
        Base.metadata.create_all(bind=engine)

        after = (
            db.query(User)
            .filter(User.role == UserRole.PLATFORM_OWNER.value)
            .order_by(User.id.asc())
            .all()
        )
        assert [(u.id, u.email, u.role, u.organisation_id, u.is_active) for u in after] == snapshot
    finally:
        db.close()
