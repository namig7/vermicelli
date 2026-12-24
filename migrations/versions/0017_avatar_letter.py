"""Users can show one letter of their choice on their avatar instead of their initials.

Revision ID: 0017
Revises: 0016
"""
from alembic import op
import sqlalchemy as sa

revision = '0017'
down_revision = '0016'
branch_labels = None
depends_on = None


def upgrade():
    columns = {column['name'] for column in sa.inspect(op.get_bind()).get_columns('users')}
    if 'avatar_letter' not in columns:
        with op.batch_alter_table('users') as batch:
            batch.add_column(sa.Column('avatar_letter', sa.String(length=1), nullable=True))


def downgrade():
    with op.batch_alter_table('users') as batch:
        batch.drop_column('avatar_letter')
