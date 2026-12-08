"""Applications get an owner (a user) and a free-text on-call contact.

Revision ID: 0009
Revises: 0008
"""
from alembic import op
import sqlalchemy as sa

revision = '0009'
down_revision = '0008'
branch_labels = None
depends_on = None


def upgrade():
    inspector = sa.inspect(op.get_bind())
    if 'application' not in inspector.get_table_names():
        return
    columns = {column['name'] for column in inspector.get_columns('application')}
    with op.batch_alter_table('application') as batch_op:
        if 'owner_user_id' not in columns:
            batch_op.add_column(sa.Column('owner_user_id', sa.Integer(), nullable=True))
            batch_op.create_foreign_key('fk_application_owner_user', 'users', ['owner_user_id'], ['id'], ondelete='SET NULL')
        if 'oncall_contact' not in columns:
            batch_op.add_column(sa.Column('oncall_contact', sa.String(length=200), nullable=True))


def downgrade():
    with op.batch_alter_table('application') as batch_op:
        batch_op.drop_constraint('fk_application_owner_user', type_='foreignkey')
        batch_op.drop_column('oncall_contact')
        batch_op.drop_column('owner_user_id')
