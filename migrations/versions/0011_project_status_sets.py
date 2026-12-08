"""Projects use one of several status sets.

The old flat status list stays readable: its default statuses become the Standard set, and if it had
statuses of its own they become a "Custom" set that the projects using them are moved to.

Revision ID: 0011
Revises: 0010
"""
import json

from alembic import op
import sqlalchemy as sa

revision = '0011'
down_revision = '0010'
branch_labels = None
depends_on = None

DEFAULT_NAMES = {'Draft', 'Planned', 'In Progress', 'Completed'}


def upgrade():
    bind = op.get_bind()
    columns = {column['name'] for column in sa.inspect(bind).get_columns('project')}
    if 'status_set' not in columns:
        with op.batch_alter_table('project') as batch:
            batch.add_column(sa.Column('status_set', sa.String(length=40), nullable=True))

    tables = sa.inspect(bind).get_table_names()
    if 'system_settings' not in tables:
        return
    settings = sa.table('system_settings', sa.column('key', sa.String), sa.column('value', sa.Text))
    # Built with SQLAlchemy so "key" is quoted for every database (it is reserved in MySQL).
    row = bind.execute(sa.select(settings.c.value).where(settings.c.key == 'project_statuses')).fetchone()
    if not row or not row[0]:
        return
    try:
        old = [item for item in json.loads(row[0]) if isinstance(item, dict) and str(item.get('name', '')).strip()]
    except (ValueError, TypeError):
        return
    custom = [str(item['name']).strip() for item in old if str(item['name']).strip() not in DEFAULT_NAMES]
    if not custom:
        return
    project = sa.table('project', sa.column('status', sa.String), sa.column('status_set', sa.String))
    bind.execute(project.update().where(project.c.status_set.is_(None), project.c.status.in_(custom)).values(status_set='custom'))


def downgrade():
    with op.batch_alter_table('project') as batch:
        batch.drop_column('status_set')
