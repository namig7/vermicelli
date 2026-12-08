"""Drop release freeze columns.

The release freeze feature was removed. Databases that ran it carry three
unused project columns; this removes them.

Revision ID: 0002
Revises: 0001
"""
from alembic import op
import sqlalchemy as sa

revision = '0002'
down_revision = '0001'
branch_labels = None
depends_on = None

FREEZE_COLUMNS = ('freeze_from', 'freeze_until', 'freeze_reason')


def upgrade():
    existing = {column['name'] for column in sa.inspect(op.get_bind()).get_columns('project')}
    present = [name for name in FREEZE_COLUMNS if name in existing]
    if not present:
        return
    with op.batch_alter_table('project') as batch_op:
        for name in present:
            batch_op.drop_column(name)


def downgrade():
    with op.batch_alter_table('project') as batch_op:
        batch_op.add_column(sa.Column('freeze_from', sa.DateTime(), nullable=True))
        batch_op.add_column(sa.Column('freeze_until', sa.DateTime(), nullable=True))
        batch_op.add_column(sa.Column('freeze_reason', sa.String(255), nullable=True))
