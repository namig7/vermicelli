"""Withdrawn releases and acknowledged Needs attention items.

Revision ID: 0016
Revises: 0015
"""
from alembic import op
import sqlalchemy as sa

revision = '0016'
down_revision = '0015'
branch_labels = None
depends_on = None


def upgrade():
    inspector = sa.inspect(op.get_bind())
    existing = {column['name'] for column in inspector.get_columns('version')}
    with op.batch_alter_table('version') as batch:
        if 'withdrawn_at' not in existing:
            batch.add_column(sa.Column('withdrawn_at', sa.DateTime(), nullable=True))
        if 'withdrawn_reason' not in existing:
            batch.add_column(sa.Column('withdrawn_reason', sa.String(length=300), nullable=True))
        if 'withdrawn_by' not in existing:
            batch.add_column(sa.Column('withdrawn_by', sa.String(length=80), nullable=True))
    if 'attention_acknowledgements' not in inspector.get_table_names():
        op.create_table(
            'attention_acknowledgements',
            sa.Column('id', sa.Integer(), primary_key=True),
            sa.Column('application_id', sa.Integer(), sa.ForeignKey('application.id', ondelete='CASCADE'), nullable=False),
            sa.Column('deployment_id', sa.Integer(), sa.ForeignKey('application_deployments.id', ondelete='CASCADE'), nullable=True),
            sa.Column('kind', sa.String(length=20), nullable=False),
            sa.Column('version', sa.String(length=64), nullable=False),
            sa.Column('action', sa.String(length=20), nullable=False),
            sa.Column('until', sa.DateTime(), nullable=True),
            sa.Column('note', sa.String(length=300), nullable=True),
            sa.Column('created_by', sa.String(length=80), nullable=True),
            sa.Column('created_at', sa.DateTime(), nullable=False),
        )
        op.create_index('ix_attention_acknowledgements_application_id', 'attention_acknowledgements', ['application_id'])


def downgrade():
    op.drop_index('ix_attention_acknowledgements_application_id', table_name='attention_acknowledgements')
    op.drop_table('attention_acknowledgements')
    with op.batch_alter_table('version') as batch:
        batch.drop_column('withdrawn_by')
        batch.drop_column('withdrawn_reason')
        batch.drop_column('withdrawn_at')
