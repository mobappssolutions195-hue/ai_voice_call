"""Add timezone field to organisations table

Revision ID: 002_add_organisation_timezone
Revises: 001_initial_schema
Create Date: 2026-11-21 09:50:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


revision: str = '002_add_organisation_timezone'
down_revision: Union[str, None] = '001_initial_schema'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        'organisations',
        sa.Column('timezone', sa.String(length=50), nullable=False, server_default='Asia/Kolkata')
    )


def downgrade() -> None:
    op.drop_column('organisations', 'timezone')

