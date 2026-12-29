"""What AI assistants asked through /mcp: when, with which key, which tool and about what.

Revision ID: 0023
Revises: 0022
"""
from alembic import op
import sqlalchemy as sa

revision = '0023'
down_revision = '0022'
branch_labels = None
depends_on = None


def upgrade():
    if 'assistant_calls' in sa.inspect(op.get_bind()).get_table_names():
        return
    op.create_table(
        'assistant_calls',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('key_name', sa.String(length=80), nullable=False),
        sa.Column('key_last4', sa.String(length=4), nullable=False),
        sa.Column('tool', sa.String(length=40), nullable=False),
        sa.Column('subject', sa.String(length=120), nullable=True),
        sa.Column('ok', sa.Boolean(), nullable=False),
        sa.Column('ip_address', sa.String(length=64), nullable=True),
        sa.Column('client', sa.String(length=120), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
    )
    op.create_index('ix_assistant_calls_user_id', 'assistant_calls', ['user_id'])
    op.create_index('ix_assistant_calls_created_at', 'assistant_calls', ['created_at'])


def downgrade():
    op.drop_table('assistant_calls')
