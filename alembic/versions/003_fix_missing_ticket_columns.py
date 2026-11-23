"""Add missing columns to tickets and ticket_audit_logs tables

Revision ID: 003_fix_missing_ticket_columns
Revises: 002_add_organisation_timezone
Create Date: 2026-11-23 05:00:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


revision: str = '003_fix_missing_ticket_columns'
down_revision: Union[str, None] = '002_add_organisation_timezone'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _column_exists(table: str, column: str) -> bool:
    """Check if a column already exists (safe for idempotent runs)."""
    conn = op.get_bind()
    if conn.dialect.name == "postgresql":
        result = conn.execute(sa.text(
            "SELECT 1 FROM information_schema.columns "
            "WHERE table_name = :t AND column_name = :c"
        ), {"t": table, "c": column}).fetchone()
        return result is not None
    # SQLite: PRAGMA table_info
    result = conn.execute(sa.text(f"PRAGMA table_info({table})")).fetchall()
    return any(row[1] == column for row in result)


def upgrade() -> None:
    conn = op.get_bind()
    is_pg = conn.dialect.name == "postgresql"

    # ── tickets: add department_id ─────────────────────────────────────────────
    if not _column_exists("tickets", "department_id"):
        # Add plain column first (works on both SQLite and PG)
        op.add_column(
            "tickets",
            sa.Column("department_id", sa.String(length=36), nullable=True),
        )
        # On PostgreSQL, add the FK constraint separately
        if is_pg:
            op.create_foreign_key(
                "fk_tickets_department_id",
                "tickets", "departments",
                ["department_id"], ["id"],
                ondelete="SET NULL",
            )
        op.create_index("ix_tickets_department_id", "tickets", ["department_id"])

    # ── tickets: sla_due_date ─────────────────────────────────────────────────
    if not _column_exists("tickets", "sla_due_date"):
        op.add_column(
            "tickets",
            sa.Column("sla_due_date", sa.DateTime(timezone=True), nullable=True),
        )
        op.create_index("ix_tickets_sla_due_date", "tickets", ["sla_due_date"])

    # ── tickets: is_escalated ─────────────────────────────────────────────────
    if not _column_exists("tickets", "is_escalated"):
        op.add_column(
            "tickets",
            sa.Column(
                "is_escalated",
                sa.Boolean(),
                nullable=False,
                server_default=sa.false(),
            ),
        )
        op.create_index("ix_tickets_is_escalated", "tickets", ["is_escalated"])

    # ── tickets: escalation_reason ────────────────────────────────────────────
    if not _column_exists("tickets", "escalation_reason"):
        op.add_column(
            "tickets",
            sa.Column("escalation_reason", sa.String(length=255), nullable=True),
        )

    # ── tickets: escalated_at ─────────────────────────────────────────────────
    if not _column_exists("tickets", "escalated_at"):
        op.add_column(
            "tickets",
            sa.Column("escalated_at", sa.DateTime(timezone=True), nullable=True),
        )

    # ── tickets: repeat_contact_count ─────────────────────────────────────────
    if not _column_exists("tickets", "repeat_contact_count"):
        op.add_column(
            "tickets",
            sa.Column(
                "repeat_contact_count",
                sa.Integer(),
                nullable=False,
                server_default="1",
            ),
        )

    # ── ticket_audit_logs: actor_name ─────────────────────────────────────────
    if not _column_exists("ticket_audit_logs", "actor_name"):
        op.add_column(
            "ticket_audit_logs",
            sa.Column(
                "actor_name",
                sa.String(length=255),
                nullable=False,
                server_default="System",
            ),
        )

    # ── ticket_audit_logs: details ────────────────────────────────────────────
    if not _column_exists("ticket_audit_logs", "details"):
        op.add_column(
            "ticket_audit_logs",
            sa.Column("details", sa.Text(), nullable=True),
        )


def downgrade() -> None:
    conn = op.get_bind()
    is_pg = conn.dialect.name == "postgresql"

    for col in ["details", "actor_name"]:
        try:
            op.drop_column("ticket_audit_logs", col)
        except Exception:
            pass

    if is_pg:
        try:
            op.drop_index("ix_tickets_department_id", table_name="tickets")
        except Exception:
            pass
        try:
            op.drop_constraint("fk_tickets_department_id", "tickets", type_="foreignkey")
        except Exception:
            pass

    for col in ["repeat_contact_count", "escalated_at", "escalation_reason",
                "is_escalated", "sla_due_date", "department_id"]:
        try:
            op.drop_column("tickets", col)
        except Exception:
            pass
