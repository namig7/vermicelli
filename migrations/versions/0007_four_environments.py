"""Deployment environments are Development, Testing, Staging and Production.

QA becomes Testing; Preview becomes Development; other aliases are folded the same way.

Revision ID: 0007
Revises: 0006
"""
from alembic import op
import sqlalchemy as sa

revision = '0007'
down_revision = '0006'
branch_labels = None
depends_on = None

MAPPING = {
    'qa': 'testing', 'test': 'testing', 'uat': 'testing',
    'preview': 'development', 'dev': 'development',
    'stage': 'staging', 'prod': 'production',
}


def upgrade():
    bind = op.get_bind()
    tables = sa.inspect(bind).get_table_names()
    for table in ('application_deployments', 'deployment_version_events'):
        if table not in tables:
            continue
        for old, new in MAPPING.items():
            bind.execute(sa.text(f'UPDATE {table} SET deployment_type = :new WHERE lower(deployment_type) = :old'), {'new': new, 'old': old})


def downgrade():
    pass  # the old values are not needed: QA / Preview read as Testing / Development
