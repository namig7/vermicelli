"""Overview cards each user has switched off.

Revision ID: 0005
Revises: 0004
"""
from alembic import op
import sqlalchemy as sa

revision = '0005'
down_revision = '0004'
branch_labels = None
depends_on = None


def upgrade():
    existing = {column['name'] for column in sa.inspect(op.get_bind()).get_columns('users')}
    if 'overview_hidden' not in existing:
        with op.batch_alter_table('users') as batch_op:
            batch_op.add_column(sa.Column('overview_hidden', sa.String(length=255), nullable=True))


def downgrade():
    with op.batch_alter_table('users') as batch_op:
        batch_op.drop_column('overview_hidden')
