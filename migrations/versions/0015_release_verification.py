"""Releases remember when a healthy deployment first reported them (release verification).

Revision ID: 0015
Revises: 0014
"""
from alembic import op
import sqlalchemy as sa

revision = '0015'
down_revision = '0014'
branch_labels = None
depends_on = None


def _columns(table):
    return {column['name'] for column in sa.inspect(op.get_bind()).get_columns(table)}


def _normal(value):
    value = (value or '').strip()
    return value[1:] if value[:1] in ('v', 'V') else value


def upgrade():
    existing = _columns('version')
    with op.batch_alter_table('version') as batch:
        if 'verified_at' not in existing:
            batch.add_column(sa.Column('verified_at', sa.DateTime(), nullable=True))
        if 'verified_in' not in existing:
            batch.add_column(sa.Column('verified_in', sa.String(length=160), nullable=True))

    # Backfill from the check history that is already stored.
    bind = op.get_bind()
    rows = bind.execute(sa.text(
        "SELECT d.application_id, d.name, d.deployment_type, c.version, MIN(c.checked_at) "
        "FROM deployment_checks c JOIN application_deployments d ON d.id = c.deployment_id "
        "WHERE c.version IS NOT NULL AND c.health_status IN ('healthy', 'reachable') "
        "GROUP BY d.application_id, d.name, d.deployment_type, c.version"
    )).fetchall()
    first = {}
    for app_id, name, deployment_type, version, checked_at in rows:
        key = (app_id, _normal(version).lower())
        if key not in first or checked_at < first[key][0]:
            first[key] = (checked_at, f"{(deployment_type or 'other').capitalize()} · {name}"[:160])
    if not first:
        return
    versions = bind.execute(sa.text("SELECT id, application_id, number FROM version WHERE verified_at IS NULL")).fetchall()
    for version_id, app_id, number in versions:
        found = first.get((app_id, _normal(number).lower()))
        if found:
            bind.execute(sa.text("UPDATE version SET verified_at = :at, verified_in = :where WHERE id = :id"),
                         {'at': found[0], 'where': found[1], 'id': version_id})


def downgrade():
    with op.batch_alter_table('version') as batch:
        batch.drop_column('verified_in')
        batch.drop_column('verified_at')
