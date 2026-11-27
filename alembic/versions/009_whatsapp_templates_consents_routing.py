"""add whatsapp_templates, routing_queues, ivr_options, extend tenant_opt_outs and session/campaign columns

Revision ID: 009_wa_templates_consents_routing
Revises: 008_customers_and_links
Create Date: 2026-11-25 15:26:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '009_templates_consents_routing'
down_revision = '008_customers_and_links'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'whatsapp_templates',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('organisation_id', sa.String(length=36), nullable=False),
        sa.Column('name', sa.String(length=120), nullable=False),
        sa.Column('category', sa.String(length=50), nullable=False, server_default='UTILITY'),
        sa.Column('status', sa.String(length=30), nullable=False, server_default='APPROVED'),
        sa.Column('body', sa.Text(), nullable=False),
        sa.Column('language', sa.String(length=20), nullable=False, server_default='en'),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['organisation_id'], ['organisations.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_whatsapp_templates_organisation_id', 'whatsapp_templates', ['organisation_id'])

    # Extend tenant_opt_outs in-place as single source of truth for per-channel consent
    op.add_column('tenant_opt_outs', sa.Column('channel', sa.String(length=20), nullable=False, server_default='all'))
    op.add_column('tenant_opt_outs', sa.Column('opted_in', sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column('tenant_opt_outs', sa.Column('customer_id', sa.String(length=36), nullable=True))
    op.add_column('tenant_opt_outs', sa.Column('updated_by', sa.String(length=36), nullable=True))
    op.create_index('ix_tenant_opt_outs_customer_id', 'tenant_opt_outs', ['customer_id'])
    op.create_foreign_key(
        'fk_tenant_opt_outs_customer_id',
        'tenant_opt_outs',
        'customers',
        ['customer_id'],
        ['id'],
        ondelete='SET NULL',
    )
    op.create_foreign_key(
        'fk_tenant_opt_outs_updated_by',
        'tenant_opt_outs',
        'users',
        ['updated_by'],
        ['id'],
        ondelete='SET NULL',
    )
    op.create_unique_constraint(
        'uq_tenant_opt_outs_org_phone_channel',
        'tenant_opt_outs',
        ['organisation_id', 'phone_number', 'channel'],
    )

    op.create_table(
        'routing_queues',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('organisation_id', sa.String(length=36), nullable=False),
        sa.Column('name', sa.String(length=150), nullable=False),
        sa.Column('department_id', sa.String(length=36), nullable=True),
        sa.Column('sla_minutes', sa.Integer(), nullable=False, server_default='15'),
        sa.Column('is_active', sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['organisation_id'], ['organisations.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['department_id'], ['departments.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_routing_queues_organisation_id', 'routing_queues', ['organisation_id'])
    op.create_index('ix_routing_queues_department_id', 'routing_queues', ['department_id'])

    op.create_table(
        'ivr_options',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('organisation_id', sa.String(length=36), nullable=False),
        sa.Column('digit', sa.String(length=4), nullable=False),
        sa.Column('label', sa.String(length=255), nullable=False),
        sa.Column('target_type', sa.String(length=30), nullable=False, server_default='queue'),
        sa.Column('target_queue_id', sa.String(length=36), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['organisation_id'], ['organisations.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['target_queue_id'], ['routing_queues.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_ivr_options_organisation_id', 'ivr_options', ['organisation_id'])

    op.add_column('chat_sessions', sa.Column('last_customer_message_at', sa.DateTime(timezone=True), nullable=True))

    op.add_column('campaigns', sa.Column('template_id', sa.String(length=36), nullable=True))
    op.create_index('ix_campaigns_template_id', 'campaigns', ['template_id'])
    op.create_foreign_key(
        'fk_campaigns_template_id',
        'campaigns',
        'whatsapp_templates',
        ['template_id'],
        ['id'],
        ondelete='SET NULL',
    )


def downgrade() -> None:
    op.drop_constraint('fk_campaigns_template_id', 'campaigns', type_='foreignkey')
    op.drop_index('ix_campaigns_template_id', table_name='campaigns')
    op.drop_column('campaigns', 'template_id')

    op.drop_column('chat_sessions', 'last_customer_message_at')

    op.drop_index('ix_ivr_options_organisation_id', table_name='ivr_options')
    op.drop_table('ivr_options')

    op.drop_index('ix_routing_queues_department_id', table_name='routing_queues')
    op.drop_index('ix_routing_queues_organisation_id', table_name='routing_queues')
    op.drop_table('routing_queues')

    op.drop_constraint('uq_tenant_opt_outs_org_phone_channel', 'tenant_opt_outs', type_='unique')
    op.drop_constraint('fk_tenant_opt_outs_updated_by', 'tenant_opt_outs', type_='foreignkey')
    op.drop_constraint('fk_tenant_opt_outs_customer_id', 'tenant_opt_outs', type_='foreignkey')
    op.drop_index('ix_tenant_opt_outs_customer_id', table_name='tenant_opt_outs')
    op.drop_column('tenant_opt_outs', 'updated_by')
    op.drop_column('tenant_opt_outs', 'customer_id')
    op.drop_column('tenant_opt_outs', 'opted_in')
    op.drop_column('tenant_opt_outs', 'channel')

    op.drop_index('ix_whatsapp_templates_organisation_id', table_name='whatsapp_templates')
    op.drop_table('whatsapp_templates')
