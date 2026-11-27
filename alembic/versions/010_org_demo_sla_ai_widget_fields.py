"""add show_in_demo_switcher, sla_policy, ai_behaviour, voicemail_message to organisations

Revision ID: 010_org_demo_sla_ai_widget
Revises: 009_wa_templates_consents_routing
Create Date: 2026-11-25 15:27:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '010_org_demo_sla_ai_widget'
down_revision = '009_templates_consents_routing'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        'organisations',
        sa.Column('show_in_demo_switcher', sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.create_index('ix_organisations_show_in_demo_switcher', 'organisations', ['show_in_demo_switcher'])
    op.add_column('organisations', sa.Column('sla_policy', sa.JSON(), nullable=True))
    op.add_column('organisations', sa.Column('ai_behaviour', sa.JSON(), nullable=True))
    op.add_column('organisations', sa.Column('voicemail_message', sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column('organisations', 'voicemail_message')
    op.drop_column('organisations', 'ai_behaviour')
    op.drop_column('organisations', 'sla_policy')
    op.drop_index('ix_organisations_show_in_demo_switcher', table_name='organisations')
    op.drop_column('organisations', 'show_in_demo_switcher')
