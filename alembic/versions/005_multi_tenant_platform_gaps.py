"""Add multi-tenant platform gaps: services, usage events, audit logs, alerts, call settings, holidays, and billing status

Revision ID: 005_multi_tenant_platform_gaps
Revises: 004_add_must_change_password
Create Date: 2026-11-23 12:00:00.000000

"""
from typing import Sequence, Union
import json
from alembic import op
import sqlalchemy as sa


revision: str = '005_multi_tenant_platform_gaps'
down_revision: Union[str, None] = '004_add_must_change_password'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _column_exists(table: str, column: str) -> bool:
    conn = op.get_bind()
    if conn.dialect.name == "postgresql":
        result = conn.execute(sa.text(
            "SELECT 1 FROM information_schema.columns "
            "WHERE table_name = :t AND column_name = :c"
        ), {"t": table, "c": column}).fetchone()
        return result is not None
    result = conn.execute(sa.text(f"PRAGMA table_info({table})")).fetchall()
    return any(row[1] == column for row in result)


def _table_exists(table: str) -> bool:
    conn = op.get_bind()
    if conn.dialect.name == "postgresql":
        result = conn.execute(sa.text(
            "SELECT 1 FROM information_schema.tables "
            "WHERE table_name = :t"
        ), {"t": table}).fetchone()
        return result is not None
    result = conn.execute(sa.text(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name = :t"
    ), {"t": table}).fetchone()
    return result is not None


def upgrade() -> None:
    conn = op.get_bind()
    is_pg = conn.dialect.name == "postgresql"

    # ── 1. Add new columns to organisations ───────────────────────────────────
    default_channels = json.dumps(["voice", "chat", "whatsapp", "campaigns"])
    default_call_settings = json.dumps({
        "greeting_text": "Thank you for calling. How may I assist you today?",
        "recording_enabled": True,
        "transfer_number": "+18005550199",
        "max_call_duration_seconds": 900,
        "silence_timeout_seconds": 10,
        "language_default": "en"
    })
    default_holidays = json.dumps([])

    if not _column_exists("organisations", "enabled_channels"):
        op.add_column("organisations", sa.Column("enabled_channels", sa.JSON(), nullable=True))
    if not _column_exists("organisations", "monthly_chat_messages_limit"):
        op.add_column("organisations", sa.Column("monthly_chat_messages_limit", sa.Integer(), nullable=False, server_default="10000"))
    if not _column_exists("organisations", "monthly_whatsapp_limit"):
        op.add_column("organisations", sa.Column("monthly_whatsapp_limit", sa.Integer(), nullable=False, server_default="5000"))
    if not _column_exists("organisations", "monthly_campaign_messages_limit"):
        op.add_column("organisations", sa.Column("monthly_campaign_messages_limit", sa.Integer(), nullable=False, server_default="5000"))
    if not _column_exists("organisations", "usage_overage_policy"):
        op.add_column("organisations", sa.Column("usage_overage_policy", sa.String(length=20), nullable=False, server_default="block"))
    if not _column_exists("organisations", "chat_messages_used"):
        op.add_column("organisations", sa.Column("chat_messages_used", sa.Integer(), nullable=False, server_default="0"))
    if not _column_exists("organisations", "whatsapp_messages_used"):
        op.add_column("organisations", sa.Column("whatsapp_messages_used", sa.Integer(), nullable=False, server_default="0"))
    if not _column_exists("organisations", "campaign_messages_used"):
        op.add_column("organisations", sa.Column("campaign_messages_used", sa.Integer(), nullable=False, server_default="0"))
    if not _column_exists("organisations", "call_settings"):
        op.add_column("organisations", sa.Column("call_settings", sa.JSON(), nullable=True))
    if not _column_exists("organisations", "holidays"):
        op.add_column("organisations", sa.Column("holidays", sa.JSON(), nullable=True))
    if not _column_exists("organisations", "billing_status"):
        op.add_column("organisations", sa.Column("billing_status", sa.String(length=50), nullable=False, server_default="good_standing"))

    # Backfill existing organisations
    if is_pg:
        conn.execute(sa.text("""
            UPDATE organisations SET
                enabled_channels = COALESCE(enabled_channels, '["voice", "chat", "whatsapp", "campaigns"]'::json),
                monthly_chat_messages_limit = COALESCE(monthly_chat_messages_limit, 10000),
                monthly_whatsapp_limit = COALESCE(monthly_whatsapp_limit, 5000),
                monthly_campaign_messages_limit = COALESCE(monthly_campaign_messages_limit, 5000),
                usage_overage_policy = COALESCE(usage_overage_policy, 'block'),
                chat_messages_used = COALESCE(chat_messages_used, 0),
                whatsapp_messages_used = COALESCE(whatsapp_messages_used, 0),
                campaign_messages_used = COALESCE(campaign_messages_used, 0),
                call_settings = COALESCE(call_settings, '{"greeting_text": "Thank you for calling. How may I assist you today?", "recording_enabled": true, "transfer_number": "+18005550199", "max_call_duration_seconds": 900, "silence_timeout_seconds": 10, "language_default": "en"}'::json),
                holidays = COALESCE(holidays, '[]'::json),
                billing_status = COALESCE(billing_status, 'good_standing')
        """))
    else:
        conn.execute(sa.text(f"""
            UPDATE organisations SET
                enabled_channels = COALESCE(enabled_channels, '{default_channels}'),
                monthly_chat_messages_limit = COALESCE(monthly_chat_messages_limit, 10000),
                monthly_whatsapp_limit = COALESCE(monthly_whatsapp_limit, 5000),
                monthly_campaign_messages_limit = COALESCE(monthly_campaign_messages_limit, 5000),
                usage_overage_policy = COALESCE(usage_overage_policy, 'block'),
                chat_messages_used = COALESCE(chat_messages_used, 0),
                whatsapp_messages_used = COALESCE(whatsapp_messages_used, 0),
                campaign_messages_used = COALESCE(campaign_messages_used, 0),
                call_settings = COALESCE(call_settings, '{default_call_settings}'),
                holidays = COALESCE(holidays, '{default_holidays}'),
                billing_status = COALESCE(billing_status, 'good_standing')
        """))

    # ── 2. Create usage_events table ─────────────────────────────────────────
    if not _table_exists("usage_events"):
        op.create_table(
            "usage_events",
            sa.Column("id", sa.String(length=36), primary_key=True),
            sa.Column("organisation_id", sa.String(length=36), sa.ForeignKey("organisations.id", ondelete="CASCADE"), nullable=False, index=True),
            sa.Column("channel", sa.String(length=50), nullable=False, index=True),
            sa.Column("quantity", sa.Float(), nullable=False, server_default="1.0"),
            sa.Column("unit", sa.String(length=20), nullable=False, server_default="messages"),
            sa.Column("reference_id", sa.String(length=100), nullable=True, index=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now(), index=True),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        )

    # ── 3. Create organisation_audit_logs table ──────────────────────────────
    if not _table_exists("organisation_audit_logs"):
        op.create_table(
            "organisation_audit_logs",
            sa.Column("id", sa.String(length=36), primary_key=True),
            sa.Column("organisation_id", sa.String(length=36), sa.ForeignKey("organisations.id", ondelete="CASCADE"), nullable=False, index=True),
            sa.Column("actor_user_id", sa.String(length=36), nullable=True),
            sa.Column("action", sa.String(length=100), nullable=False, index=True),
            sa.Column("old_value", sa.JSON(), nullable=True),
            sa.Column("new_value", sa.JSON(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now(), index=True),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        )

    # ── 4. Create organisation_alerts table ──────────────────────────────────
    if not _table_exists("organisation_alerts"):
        op.create_table(
            "organisation_alerts",
            sa.Column("id", sa.String(length=36), primary_key=True),
            sa.Column("organisation_id", sa.String(length=36), sa.ForeignKey("organisations.id", ondelete="CASCADE"), nullable=False, index=True),
            sa.Column("channel", sa.String(length=50), nullable=False, index=True),
            sa.Column("threshold_percent", sa.Integer(), nullable=False),
            sa.Column("current_usage", sa.Float(), nullable=False),
            sa.Column("limit_value", sa.Float(), nullable=False),
            sa.Column("message", sa.String(length=255), nullable=False),
            sa.Column("is_dismissed", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now(), index=True),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        )

    # ── 5. Unify billing status: migrate 'paid' -> 'good_standing' ────────────
    if _table_exists("billing_records"):
        conn.execute(sa.text("""
            UPDATE billing_records
            SET payment_status = 'good_standing'
            WHERE payment_status = 'paid'
        """))


def downgrade() -> None:
    try:
        op.drop_table("organisation_alerts")
    except Exception:
        pass
    try:
        op.drop_table("organisation_audit_logs")
    except Exception:
        pass
    try:
        op.drop_table("usage_events")
    except Exception:
        pass

