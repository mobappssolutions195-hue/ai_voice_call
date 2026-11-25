"""add work_channels and permissions to users

Revision ID: 007
Revises: 006
Create Date: 2026-11-24 12:20:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '007_user_channels_perms'
down_revision = '006_add_setup_checklist'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        'users',
        sa.Column('work_channels', sa.JSON(), nullable=True, server_default='[]')
    )
    op.add_column(
        'users',
        sa.Column('permissions', sa.JSON(), nullable=True, server_default='{}')
    )


def downgrade() -> None:
    op.drop_column('users', 'permissions')
    op.drop_column('users', 'work_channels')
