"""Add setup_checklist to organisations

Revision ID: 006_add_setup_checklist
Revises: 005_multi_tenant_platform_gaps
Create Date: 2026-11-24 11:15:00.000000

"""
from typing import Sequence, Union
import json
from alembic import op
import sqlalchemy as sa


revision: str = '006_add_setup_checklist'
down_revision: Union[str, None] = '005_multi_tenant_platform_gaps'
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


def upgrade() -> None:
    if not _column_exists("organisations", "setup_checklist"):
        op.add_column("organisations", sa.Column("setup_checklist", sa.JSON(), nullable=True))


def downgrade() -> None:
    if _column_exists("organisations", "setup_checklist"):
        op.drop_column("organisations", "setup_checklist")

