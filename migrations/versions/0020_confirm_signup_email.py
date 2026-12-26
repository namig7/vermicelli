"""When a person signed up and has not confirmed the email address yet.

Revision ID: 0020
Revises: 0019
"""
from alembic import op
import sqlalchemy as sa

revision = '0020'
down_revision = '0019'
branch_labels = None
depends_on = None


def upgrade():
    columns = {column['name'] for column in sa.inspect(op.get_bind()).get_columns('users')}
    if 'email_pending_at' not in columns:
        with op.batch_alter_table('users') as batch:
            batch.add_column(sa.Column('email_pending_at', sa.DateTime(), nullable=True))


def downgrade():
    with op.batch_alter_table('users') as batch:
        batch.drop_column('email_pending_at')
