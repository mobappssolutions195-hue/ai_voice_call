"""Initial migration for multi-tenant call centre platform with KB module

Revision ID: 001_initial_schema
Revises: 
Create Date: 2026-11-20 14:40:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = '001_initial_schema'
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 0. Enable pgvector extension on PostgreSQL
    conn = op.get_bind()
    if conn.dialect.name == "postgresql":
        op.execute("CREATE EXTENSION IF NOT EXISTS vector;")

    # 1. Organisations table
    op.create_table(
        'organisations',
        sa.Column('id', sa.String(length=36), primary_key=True),
        sa.Column('name', sa.String(length=255), nullable=False, unique=True),
        sa.Column('slug', sa.String(length=100), nullable=False, unique=True),
        sa.Column('status', sa.String(length=20), nullable=False, server_default='active'),
        sa.Column('is_active', sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column('branding', sa.JSON(), nullable=True),
        sa.Column('business_hours', sa.JSON(), nullable=True),
        sa.Column('phone_numbers', sa.JSON(), nullable=True),
        sa.Column('languages', sa.JSON(), nullable=True),
        sa.Column('ai_voice_id', sa.String(length=100), nullable=False, server_default='aura-asteria-en'),
        sa.Column('limits', sa.JSON(), nullable=True),
        sa.Column('max_concurrent_calls', sa.Integer(), nullable=False, server_default='10'),
        sa.Column('ai_minutes_quota', sa.Integer(), nullable=False, server_default='5000'),
        sa.Column('ai_minutes_used', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index('ix_organisations_slug', 'organisations', ['slug'])
    op.create_index('ix_organisations_status', 'organisations', ['status'])

    # 2. Departments table
    op.create_table(
        'departments',
        sa.Column('id', sa.String(length=36), primary_key=True),
        sa.Column('organisation_id', sa.String(length=36), sa.ForeignKey('organisations.id', ondelete='CASCADE'), nullable=False),
        sa.Column('name', sa.String(length=100), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index('ix_departments_organisation_id', 'departments', ['organisation_id'])

    # 3. Users table
    op.create_table(
        'users',
        sa.Column('id', sa.String(length=36), primary_key=True),
        sa.Column('email', sa.String(length=255), nullable=False, unique=True),
        sa.Column('hashed_password', sa.String(length=255), nullable=False),
        sa.Column('full_name', sa.String(length=255), nullable=False),
        sa.Column('role', sa.String(length=50), nullable=False),
        sa.Column('presence_status', sa.String(length=50), nullable=False, server_default='available'),
        sa.Column('is_active', sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column('organisation_id', sa.String(length=36), sa.ForeignKey('organisations.id', ondelete='CASCADE'), nullable=True),
        sa.Column('department_id', sa.String(length=36), sa.ForeignKey('departments.id', ondelete='SET NULL'), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index('ix_users_email', 'users', ['email'])
    op.create_index('ix_users_organisation_id', 'users', ['organisation_id'])
    op.create_index('ix_users_department_id', 'users', ['department_id'])

    # 4. KB Categories table
    op.create_table(
        'kb_categories',
        sa.Column('id', sa.String(length=36), primary_key=True),
        sa.Column('organisation_id', sa.String(length=36), sa.ForeignKey('organisations.id', ondelete='CASCADE'), nullable=False),
        sa.Column('name', sa.String(length=100), nullable=False),
        sa.Column('slug', sa.String(length=100), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index('ix_kb_categories_organisation_id', 'kb_categories', ['organisation_id'])
    op.create_index('ix_kb_categories_slug', 'kb_categories', ['slug'])

    # 5. Documents table
    op.create_table(
        'documents',
        sa.Column('id', sa.String(length=36), primary_key=True),
        sa.Column('organisation_id', sa.String(length=36), sa.ForeignKey('organisations.id', ondelete='CASCADE'), nullable=False),
        sa.Column('title', sa.String(length=255), nullable=False),
        sa.Column('source_type', sa.String(length=50), nullable=False, server_default='policy'),
        sa.Column('category_id', sa.String(length=36), sa.ForeignKey('kb_categories.id', ondelete='SET NULL'), nullable=True),
        sa.Column('category', sa.String(length=100), nullable=False, server_default='General'),
        sa.Column('content', sa.Text(), nullable=False),
        sa.Column('file_path', sa.String(length=500), nullable=True),
        sa.Column('status', sa.String(length=20), nullable=False, server_default='draft'),
        sa.Column('version', sa.Integer(), nullable=False, server_default='1'),
        sa.Column('is_published', sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index('ix_documents_organisation_id', 'documents', ['organisation_id'])
    op.create_index('ix_documents_status', 'documents', ['status'])
    op.create_index('ix_documents_is_published', 'documents', ['is_published'])

    # 6. Document Versions table
    op.create_table(
        'document_versions',
        sa.Column('id', sa.String(length=36), primary_key=True),
        sa.Column('organisation_id', sa.String(length=36), sa.ForeignKey('organisations.id', ondelete='CASCADE'), nullable=False),
        sa.Column('document_id', sa.String(length=36), sa.ForeignKey('documents.id', ondelete='CASCADE'), nullable=False),
        sa.Column('version_number', sa.Integer(), nullable=False),
        sa.Column('title', sa.String(length=255), nullable=False),
        sa.Column('content', sa.Text(), nullable=False),
        sa.Column('status', sa.String(length=20), nullable=False),
        sa.Column('changed_by_id', sa.String(length=36), nullable=True),
        sa.Column('change_summary', sa.String(length=255), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index('ix_document_versions_document_id', 'document_versions', ['document_id'])

    # 7. FAQ Items table
    op.create_table(
        'faq_items',
        sa.Column('id', sa.String(length=36), primary_key=True),
        sa.Column('organisation_id', sa.String(length=36), sa.ForeignKey('organisations.id', ondelete='CASCADE'), nullable=False),
        sa.Column('question', sa.String(length=500), nullable=False),
        sa.Column('answer', sa.Text(), nullable=False),
        sa.Column('category_id', sa.String(length=36), sa.ForeignKey('kb_categories.id', ondelete='SET NULL'), nullable=True),
        sa.Column('category', sa.String(length=100), nullable=False, server_default='FAQ'),
        sa.Column('status', sa.String(length=20), nullable=False, server_default='draft'),
        sa.Column('version', sa.Integer(), nullable=False, server_default='1'),
        sa.Column('is_published', sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index('ix_faq_items_organisation_id', 'faq_items', ['organisation_id'])
    op.create_index('ix_faq_items_status', 'faq_items', ['status'])

    # 8. Document Chunks table
    vector_col = sa.Column('embedding', sa.Text(), nullable=True)
    if conn.dialect.name == "postgresql":
        from sqlalchemy.types import UserDefinedType
        class PGVector(UserDefinedType):
            def get_col_spec(self, **kw):
                return "vector(1536)"
        vector_col = sa.Column('embedding', PGVector(), nullable=True)

    op.create_table(
        'document_chunks',
        sa.Column('id', sa.String(length=36), primary_key=True),
        sa.Column('organisation_id', sa.String(length=36), sa.ForeignKey('organisations.id', ondelete='CASCADE'), nullable=False),
        sa.Column('document_id', sa.String(length=36), sa.ForeignKey('documents.id', ondelete='CASCADE'), nullable=True),
        sa.Column('faq_id', sa.String(length=36), sa.ForeignKey('faq_items.id', ondelete='CASCADE'), nullable=True),
        sa.Column('chunk_index', sa.Integer(), nullable=False),
        sa.Column('content', sa.Text(), nullable=False),
        vector_col,
        sa.Column('metadata_json', sa.JSON(), nullable=True),
        sa.Column('is_active', sa.Boolean(), nullable=False, server_default=sa.true()),
    )
    op.create_index('ix_document_chunks_organisation_id', 'document_chunks', ['organisation_id'])
    op.create_index('ix_document_chunks_document_id', 'document_chunks', ['document_id'])
    op.create_index('ix_document_chunks_faq_id', 'document_chunks', ['faq_id'])
    op.create_index('ix_document_chunks_is_active', 'document_chunks', ['is_active'])

    # 9. Unanswered Questions table
    op.create_table(
        'unanswered_questions',
        sa.Column('id', sa.String(length=36), primary_key=True),
        sa.Column('organisation_id', sa.String(length=36), sa.ForeignKey('organisations.id', ondelete='CASCADE'), nullable=False),
        sa.Column('question', sa.Text(), nullable=False),
        sa.Column('channel', sa.String(length=50), nullable=False, server_default='voice'),
        sa.Column('caller_identifier', sa.String(length=100), nullable=True),
        sa.Column('confidence_score', sa.Float(), nullable=False, server_default='0.0'),
        sa.Column('detected_category', sa.String(length=100), nullable=True),
        sa.Column('status', sa.String(length=30), nullable=False, server_default='unresolved'),
        sa.Column('resolution_notes', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index('ix_unanswered_questions_organisation_id', 'unanswered_questions', ['organisation_id'])
    op.create_index('ix_unanswered_questions_status', 'unanswered_questions', ['status'])

    # 10. Tickets table
    op.create_table(
        'tickets',
        sa.Column('id', sa.String(length=36), primary_key=True),
        sa.Column('organisation_id', sa.String(length=36), sa.ForeignKey('organisations.id', ondelete='CASCADE'), nullable=False),
        sa.Column('ticket_number', sa.String(length=50), nullable=False),
        sa.Column('customer_name', sa.String(length=255), nullable=False),
        sa.Column('customer_phone', sa.String(length=50), nullable=False),
        sa.Column('customer_email', sa.String(length=255), nullable=True),
        sa.Column('category', sa.String(length=50), nullable=False),
        sa.Column('priority', sa.String(length=50), nullable=False),
        sa.Column('status', sa.String(length=50), nullable=False),
        sa.Column('subject', sa.String(length=255), nullable=False),
        sa.Column('description', sa.Text(), nullable=False),
        sa.Column('resolution_notes', sa.Text(), nullable=True),
        sa.Column('assigned_to_id', sa.String(length=36), sa.ForeignKey('users.id', ondelete='SET NULL'), nullable=True),
        sa.Column('source_channel', sa.String(length=50), nullable=False, server_default='voice'),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index('ix_tickets_organisation_id', 'tickets', ['organisation_id'])
    op.create_index('ix_tickets_ticket_number', 'tickets', ['ticket_number'])

    # 11. Ticket Comments table
    op.create_table(
        'ticket_comments',
        sa.Column('id', sa.String(length=36), primary_key=True),
        sa.Column('organisation_id', sa.String(length=36), sa.ForeignKey('organisations.id', ondelete='CASCADE'), nullable=False),
        sa.Column('ticket_id', sa.String(length=36), sa.ForeignKey('tickets.id', ondelete='CASCADE'), nullable=False),
        sa.Column('author_id', sa.String(length=36), nullable=True),
        sa.Column('author_name', sa.String(length=255), nullable=False, server_default='System'),
        sa.Column('is_internal', sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column('content', sa.Text(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index('ix_ticket_comments_ticket_id', 'ticket_comments', ['ticket_id'])

    # 12. Ticket Audit Logs table
    op.create_table(
        'ticket_audit_logs',
        sa.Column('id', sa.String(length=36), primary_key=True),
        sa.Column('organisation_id', sa.String(length=36), sa.ForeignKey('organisations.id', ondelete='CASCADE'), nullable=False),
        sa.Column('ticket_id', sa.String(length=36), sa.ForeignKey('tickets.id', ondelete='CASCADE'), nullable=False),
        sa.Column('actor_id', sa.String(length=36), nullable=True),
        sa.Column('action', sa.String(length=100), nullable=False),
        sa.Column('old_value', sa.String(length=255), nullable=True),
        sa.Column('new_value', sa.String(length=255), nullable=True),
        sa.Column('created_at', sa.String(length=50), nullable=False),
    )
    op.create_index('ix_ticket_audit_logs_ticket_id', 'ticket_audit_logs', ['ticket_id'])

    # 13. Call Sessions table
    op.create_table(
        'call_sessions',
        sa.Column('id', sa.String(length=36), primary_key=True),
        sa.Column('organisation_id', sa.String(length=36), sa.ForeignKey('organisations.id', ondelete='CASCADE'), nullable=False),
        sa.Column('call_sid', sa.String(length=100), nullable=False, unique=True),
        sa.Column('direction', sa.String(length=20), nullable=False),
        sa.Column('caller_number', sa.String(length=50), nullable=False),
        sa.Column('customer_name', sa.String(length=255), nullable=False, server_default='Caller'),
        sa.Column('callee_number', sa.String(length=50), nullable=False),
        sa.Column('status', sa.String(length=50), nullable=False),
        sa.Column('outcome', sa.String(length=50), nullable=True),
        sa.Column('ai_handled', sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column('department_id', sa.String(length=36), sa.ForeignKey('departments.id', ondelete='SET NULL'), nullable=True),
        sa.Column('department_queue_name', sa.String(length=100), nullable=True),
        sa.Column('transferred_to_agent_id', sa.String(length=36), nullable=True),
        sa.Column('is_queued', sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column('queue_entered_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('ticket_id', sa.String(length=36), sa.ForeignKey('tickets.id', ondelete='SET NULL'), nullable=True),
        sa.Column('ticket_number', sa.String(length=50), nullable=True),
        sa.Column('follow_up_ticket_created', sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column('duration_seconds', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('ai_latency_ms', sa.Float(), nullable=False, server_default='1250.0'),
        sa.Column('silence_count', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('transcript_summary', sa.Text(), nullable=True),
        sa.Column('full_transcript', sa.Text(), nullable=True),
        sa.Column('recording_url', sa.String(length=500), nullable=True),
        sa.Column('escalation_reason', sa.String(length=255), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index('ix_call_sessions_call_sid', 'call_sessions', ['call_sid'])
    op.create_index('ix_call_sessions_organisation_id', 'call_sessions', ['organisation_id'])

    # 14. Chat Sessions table
    op.create_table(
        'chat_sessions',
        sa.Column('id', sa.String(length=36), primary_key=True),
        sa.Column('organisation_id', sa.String(length=36), sa.ForeignKey('organisations.id', ondelete='CASCADE'), nullable=False),
        sa.Column('session_token', sa.String(length=100), nullable=False, unique=True),
        sa.Column('customer_name', sa.String(length=255), nullable=False),
        sa.Column('customer_phone', sa.String(length=50), nullable=True),
        sa.Column('channel', sa.String(length=30), nullable=False, server_default='web'),
        sa.Column('status', sa.String(length=30), nullable=False),
        sa.Column('department_id', sa.String(length=36), sa.ForeignKey('departments.id', ondelete='SET NULL'), nullable=True),
        sa.Column('assigned_agent_id', sa.String(length=36), sa.ForeignKey('users.id', ondelete='SET NULL'), nullable=True),
        sa.Column('is_queued', sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column('queue_entered_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('ticket_id', sa.String(length=36), sa.ForeignKey('tickets.id', ondelete='SET NULL'), nullable=True),
        sa.Column('ticket_number', sa.String(length=50), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index('ix_chat_sessions_session_token', 'chat_sessions', ['session_token'])
    op.create_index('ix_chat_sessions_organisation_id', 'chat_sessions', ['organisation_id'])

    # 15. Chat Messages table
    op.create_table(
        'chat_messages',
        sa.Column('id', sa.String(length=36), primary_key=True),
        sa.Column('organisation_id', sa.String(length=36), sa.ForeignKey('organisations.id', ondelete='CASCADE'), nullable=False),
        sa.Column('session_id', sa.String(length=36), sa.ForeignKey('chat_sessions.id', ondelete='CASCADE'), nullable=False),
        sa.Column('sender', sa.String(length=20), nullable=False),
        sa.Column('content', sa.Text(), nullable=False),
        sa.Column('confidence_score', sa.Float(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index('ix_chat_messages_session_id', 'chat_messages', ['session_id'])

    # 16. Campaigns table
    op.create_table(
        'campaigns',
        sa.Column('id', sa.String(length=36), primary_key=True),
        sa.Column('organisation_id', sa.String(length=36), sa.ForeignKey('organisations.id', ondelete='CASCADE'), nullable=False),
        sa.Column('name', sa.String(length=255), nullable=False),
        sa.Column('channel', sa.String(length=20), nullable=False),
        sa.Column('status', sa.String(length=30), nullable=False),
        sa.Column('script_template', sa.Text(), nullable=False),
        sa.Column('whatsapp_template_name', sa.String(length=100), nullable=True),
        sa.Column('calling_hours_start', sa.String(length=10), nullable=False, server_default='09:00'),
        sa.Column('calling_hours_end', sa.String(length=10), nullable=False, server_default='18:00'),
        sa.Column('timezone', sa.String(length=50), nullable=False, server_default='UTC'),
        sa.Column('max_retries', sa.Integer(), nullable=False, server_default='3'),
        sa.Column('retry_interval_minutes', sa.Integer(), nullable=False, server_default='60'),
        sa.Column('daily_limit', sa.Integer(), nullable=False, server_default='100'),
        sa.Column('dispatched_today', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('total_contacts', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('completed_contacts', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('opted_out_contacts', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index('ix_campaigns_organisation_id', 'campaigns', ['organisation_id'])

    # 17. Campaign Contacts table
    op.create_table(
        'campaign_contacts',
        sa.Column('id', sa.String(length=36), primary_key=True),
        sa.Column('organisation_id', sa.String(length=36), sa.ForeignKey('organisations.id', ondelete='CASCADE'), nullable=False),
        sa.Column('campaign_id', sa.String(length=36), sa.ForeignKey('campaigns.id', ondelete='CASCADE'), nullable=False),
        sa.Column('phone_number', sa.String(length=50), nullable=False),
        sa.Column('contact_name', sa.String(length=255), nullable=False),
        sa.Column('email', sa.String(length=255), nullable=True),
        sa.Column('has_opted_out', sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column('consent_given', sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column('status', sa.String(length=30), nullable=False),
        sa.Column('retry_count', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('last_attempt_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('call_sid', sa.String(length=100), nullable=True),
        sa.Column('message_id', sa.String(length=100), nullable=True),
        sa.Column('outcome_notes', sa.String(length=255), nullable=True),
        sa.Column('template_parameters', sa.JSON(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index('ix_campaign_contacts_campaign_id', 'campaign_contacts', ['campaign_id'])

    # 18. Audit Logs table
    op.create_table(
        'audit_logs',
        sa.Column('id', sa.String(length=36), primary_key=True),
        sa.Column('organisation_id', sa.String(length=36), sa.ForeignKey('organisations.id', ondelete='CASCADE'), nullable=False),
        sa.Column('user_id', sa.String(length=36), nullable=True),
        sa.Column('user_email', sa.String(length=255), nullable=True),
        sa.Column('action', sa.String(length=100), nullable=False),
        sa.Column('resource_type', sa.String(length=100), nullable=False),
        sa.Column('resource_id', sa.String(length=100), nullable=True),
        sa.Column('details', sa.JSON(), nullable=True),
        sa.Column('ip_address', sa.String(length=50), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index('ix_audit_logs_organisation_id', 'audit_logs', ['organisation_id'])

    # 19. Tenant Opt-outs table
    op.create_table(
        'tenant_opt_outs',
        sa.Column('id', sa.String(length=36), primary_key=True),
        sa.Column('organisation_id', sa.String(length=36), sa.ForeignKey('organisations.id', ondelete='CASCADE'), nullable=False),
        sa.Column('phone_number', sa.String(length=50), nullable=False),
        sa.Column('reason', sa.String(length=255), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index('ix_tenant_opt_outs_phone_number', 'tenant_opt_outs', ['phone_number'])
    op.create_index('ix_tenant_opt_outs_organisation_id', 'tenant_opt_outs', ['organisation_id'])

    # 20. Billing records table
    op.create_table(
        'billing_records',
        sa.Column('id', sa.String(length=36), primary_key=True),
        sa.Column('organisation_id', sa.String(length=36), sa.ForeignKey('organisations.id', ondelete='CASCADE'), nullable=False),
        sa.Column('invoice_number', sa.String(length=50), nullable=False, unique=True),
        sa.Column('billing_period', sa.String(length=20), nullable=False),
        sa.Column('ai_minutes_consumed', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('ai_minutes_quota', sa.Integer(), nullable=False, server_default='5000'),
        sa.Column('calls_processed', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('tickets_logged', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('chat_sessions', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('base_fee', sa.Float(), nullable=False, server_default='299.0'),
        sa.Column('overage_fee', sa.Float(), nullable=False, server_default='0.0'),
        sa.Column('total_amount', sa.Float(), nullable=False, server_default='299.0'),
        sa.Column('currency', sa.String(length=10), nullable=False, server_default='USD'),
        sa.Column('payment_status', sa.String(length=20), nullable=False, server_default='pending'),
        sa.Column('due_date', sa.DateTime(timezone=True), nullable=False),
        sa.Column('paid_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index('ix_billing_records_invoice_number', 'billing_records', ['invoice_number'])
    op.create_index('ix_billing_records_billing_period', 'billing_records', ['billing_period'])
    op.create_index('ix_billing_records_organisation_id', 'billing_records', ['organisation_id'])


def downgrade() -> None:
    op.drop_table('billing_records')
    op.drop_table('tenant_opt_outs')
    op.drop_table('audit_logs')
    op.drop_table('campaign_contacts')
    op.drop_table('campaigns')
    op.drop_table('chat_messages')
    op.drop_table('chat_sessions')
    op.drop_table('call_sessions')
    op.drop_table('ticket_audit_logs')
    op.drop_table('ticket_comments')
    op.drop_table('tickets')
    op.drop_table('unanswered_questions')
    op.drop_table('document_chunks')
    op.drop_table('faq_items')
    op.drop_table('document_versions')
    op.drop_table('documents')
    op.drop_table('kb_categories')
    op.drop_table('users')
    op.drop_table('departments')
    op.drop_table('organisations')
