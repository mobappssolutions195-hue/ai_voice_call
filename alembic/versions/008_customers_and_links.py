"""add customers table and customer_id links

Revision ID: 008_customers_and_links
Revises: 007_user_channels_perms
Create Date: 2026-11-25 15:25:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '008_customers_and_links'
down_revision = '007_user_channels_perms'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'customers',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('organisation_id', sa.String(length=36), nullable=False),
        sa.Column('full_name', sa.String(length=255), nullable=False),
        sa.Column('email', sa.String(length=255), nullable=True),
        sa.Column('phone', sa.String(length=50), nullable=False),
        sa.Column('language', sa.String(length=50), nullable=False, server_default='English'),
        sa.Column('consent_status', sa.String(length=20), nullable=False, server_default='AVAILABLE'),
        sa.Column('notes', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['organisation_id'], ['organisations.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_customers_organisation_id', 'customers', ['organisation_id'])
    op.create_index('ix_customers_phone', 'customers', ['phone'])

    for table in ('tickets', 'call_sessions', 'chat_sessions'):
        op.add_column(table, sa.Column('customer_id', sa.String(length=36), nullable=True))
        op.create_index(f'ix_{table}_customer_id', table, ['customer_id'])
        op.create_foreign_key(
            f'fk_{table}_customer_id',
            table,
            'customers',
            ['customer_id'],
            ['id'],
            ondelete='SET NULL',
        )


def downgrade() -> None:
    for table in ('chat_sessions', 'call_sessions', 'tickets'):
        op.drop_constraint(f'fk_{table}_customer_id', table, type_='foreignkey')
        op.drop_index(f'ix_{table}_customer_id', table_name=table)
        op.drop_column(table, 'customer_id')

    op.drop_index('ix_customers_phone', table_name='customers')
    op.drop_index('ix_customers_organisation_id', table_name='customers')
    op.drop_table('customers')

