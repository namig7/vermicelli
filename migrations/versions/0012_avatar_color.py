"""Users choose a background colour for their avatar.

Revision ID: 0012
Revises: 0011
"""
from alembic import op
import sqlalchemy as sa

revision = '0012'
down_revision = '0011'
branch_labels = None
depends_on = None


def upgrade():
    columns = {column['name'] for column in sa.inspect(op.get_bind()).get_columns('users')}
    if 'avatar_color' not in columns:
        with op.batch_alter_table('users') as batch:
            batch.add_column(sa.Column('avatar_color', sa.String(length=20), nullable=True))


def downgrade():
    with op.batch_alter_table('users') as batch:
        batch.drop_column('avatar_color')
