"""Users get optional work details: job title, organization, department and location.

Revision ID: 0013
Revises: 0012
"""
from alembic import op
import sqlalchemy as sa

revision = '0013'
down_revision = '0012'
branch_labels = None
depends_on = None

FIELDS = ('job_title', 'organization', 'department', 'location')


def upgrade():
    columns = {column['name'] for column in sa.inspect(op.get_bind()).get_columns('users')}
    missing = [name for name in FIELDS if name not in columns]
    if missing:
        with op.batch_alter_table('users') as batch:
            for name in missing:
                batch.add_column(sa.Column(name, sa.String(length=120), nullable=True))


def downgrade():
    with op.batch_alter_table('users') as batch:
        for name in reversed(FIELDS):
            batch.drop_column(name)
