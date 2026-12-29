"""Failed sign-ins, the webhook delivery log with signing, and alerts sent for Needs attention items.

Revision ID: 0021
Revises: 0020
"""
from alembic import op
import sqlalchemy as sa

revision = '0021'
down_revision = '0020'
branch_labels = None
depends_on = None


def upgrade():
    inspector = sa.inspect(op.get_bind())
    tables = inspector.get_table_names()
    if 'webhook_secret' not in {column['name'] for column in inspector.get_columns('project')}:
        with op.batch_alter_table('project') as batch:
            batch.add_column(sa.Column('webhook_secret', sa.Text(), nullable=True))
    if 'sign_in_failures' not in tables:
        op.create_table(
            'sign_in_failures',
            sa.Column('id', sa.Integer(), primary_key=True),
            sa.Column('account', sa.String(length=80), nullable=False),
            sa.Column('address', sa.String(length=64), nullable=False),
            sa.Column('created_at', sa.DateTime(), nullable=False),
        )
        op.create_index('ix_sign_in_failures_account', 'sign_in_failures', ['account'])
        op.create_index('ix_sign_in_failures_address', 'sign_in_failures', ['address'])
        op.create_index('ix_sign_in_failures_created_at', 'sign_in_failures', ['created_at'])
    if 'webhook_deliveries' not in tables:
        op.create_table(
            'webhook_deliveries',
            sa.Column('id', sa.Integer(), primary_key=True),
            sa.Column('project_id', sa.Integer(), sa.ForeignKey('project.id', ondelete='CASCADE'), nullable=False),
            sa.Column('event', sa.String(length=20), nullable=False),
            sa.Column('payload', sa.Text(), nullable=False),
            sa.Column('status', sa.String(length=10), nullable=False),
            sa.Column('attempts', sa.Integer(), nullable=False),
            sa.Column('response_status', sa.Integer(), nullable=True),
            sa.Column('error', sa.String(length=300), nullable=True),
            sa.Column('created_at', sa.DateTime(), nullable=False),
            sa.Column('next_attempt_at', sa.DateTime(), nullable=True),
            sa.Column('last_attempt_at', sa.DateTime(), nullable=True),
        )
        op.create_index('ix_webhook_deliveries_project_id', 'webhook_deliveries', ['project_id'])
        op.create_index('ix_webhook_deliveries_due', 'webhook_deliveries', ['status', 'next_attempt_at'])
    if 'attention_alerts' not in tables:
        op.create_table(
            'attention_alerts',
            sa.Column('id', sa.Integer(), primary_key=True),
            sa.Column('application_id', sa.Integer(), sa.ForeignKey('application.id', ondelete='CASCADE'), nullable=False),
            sa.Column('kind', sa.String(length=20), nullable=False),
            sa.Column('deployment_id', sa.Integer(), nullable=True),
            sa.Column('version', sa.String(length=64), nullable=False),
            sa.Column('first_seen_at', sa.DateTime(), nullable=False),
            sa.Column('last_seen_at', sa.DateTime(), nullable=False),
            sa.Column('notified_at', sa.DateTime(), nullable=True),
        )
        op.create_index('ix_attention_alerts_application_id', 'attention_alerts', ['application_id'])


def downgrade():
    op.drop_table('attention_alerts')
    op.drop_table('webhook_deliveries')
    op.drop_table('sign_in_failures')
    with op.batch_alter_table('project') as batch:
        batch.drop_column('webhook_secret')
