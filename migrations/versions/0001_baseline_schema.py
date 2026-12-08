"""Baseline schema.

Creates every table on a new database. On a database created before migrations
existed, it creates only missing tables and adds the columns older versions
added at runtime, so both end in the same state.

Revision ID: 0001
Revises: 
Create Date: 2026-12-04 13:11:08.040901
"""
from alembic import op
import sqlalchemy as sa


revision = '0001'
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    tables = set(sa.inspect(bind).get_table_names())

    if 'application' not in tables:
        op.create_table('application',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(length=120), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.Column('updated_at', sa.DateTime(), nullable=True),
        sa.Column('link', sa.String(length=256), nullable=True),
        sa.Column('label', sa.String(length=128), nullable=True),
        sa.Column('badge_public', sa.Boolean(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('name')
        )

    if 'project' not in tables:
        op.create_table('project',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(length=120), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('source_link', sa.String(length=255), nullable=True),
        sa.Column('status', sa.String(length=50), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.Column('updated_at', sa.DateTime(), nullable=True),
        sa.Column('start_date', sa.DateTime(), nullable=False),
        sa.Column('webhook_url', sa.String(length=512), nullable=True),
        sa.Column('webhook_events', sa.String(length=120), nullable=True),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('name')
        )

    if 'users' not in tables:
        op.create_table('users',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('username', sa.String(length=80), nullable=False),
        sa.Column('full_name', sa.String(length=120), nullable=True),
        sa.Column('timezone', sa.String(length=64), nullable=False),
        sa.Column('datetime_format', sa.String(length=32), nullable=False),
        sa.Column('email', sa.String(length=255), nullable=True),
        sa.Column('is_active', sa.Boolean(), nullable=False),
        sa.Column('can_create_projects', sa.Boolean(), nullable=False),
        sa.Column('last_login_at', sa.DateTime(), nullable=True),
        sa.Column('password_hash', sa.String(length=255), nullable=False),
        sa.Column('platform_role', sa.String(length=50), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.Column('updated_at', sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint('id')
        )
        with op.batch_alter_table('users', schema=None) as batch_op:
            batch_op.create_index(batch_op.f('ix_users_platform_role'), ['platform_role'], unique=False)
            batch_op.create_index(batch_op.f('ix_users_username'), ['username'], unique=True)

    if 'application_deployments' not in tables:
        op.create_table('application_deployments',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('application_id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(length=120), nullable=False),
        sa.Column('deployment_type', sa.String(length=50), nullable=False),
        sa.Column('base_url', sa.String(length=512), nullable=False),
        sa.Column('base_status_code', sa.Integer(), nullable=True),
        sa.Column('base_response', sa.Text(), nullable=True),
        sa.Column('version_status_code', sa.Integer(), nullable=True),
        sa.Column('version_response', sa.Text(), nullable=True),
        sa.Column('health_status_code', sa.Integer(), nullable=True),
        sa.Column('health_response', sa.Text(), nullable=True),
        sa.Column('health_status', sa.String(length=50), nullable=False),
        sa.Column('last_checked_at', sa.DateTime(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.Column('updated_at', sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(['application_id'], ['application.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
        )

    if 'application_memberships' not in tables:
        op.create_table('application_memberships',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('application_id', sa.Integer(), nullable=False),
        sa.Column('access_level', sa.String(length=50), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.Column('updated_at', sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(['application_id'], ['application.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('user_id', 'application_id', name='uq_application_membership_user_application')
        )

    if 'application_repository_branches' not in tables:
        op.create_table('application_repository_branches',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('application_id', sa.Integer(), nullable=False),
        sa.Column('provider', sa.String(length=50), nullable=False),
        sa.Column('branch_name', sa.String(length=255), nullable=False),
        sa.Column('branch_url', sa.String(length=512), nullable=True),
        sa.Column('commit_sha', sa.String(length=128), nullable=True),
        sa.Column('commit_note', sa.Text(), nullable=True),
        sa.Column('last_commit_at', sa.DateTime(), nullable=True),
        sa.Column('branch_status', sa.String(length=50), nullable=False),
        sa.Column('build_status', sa.String(length=50), nullable=False),
        sa.Column('is_default', sa.Boolean(), nullable=False),
        sa.Column('last_checked_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['application_id'], ['application.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('application_id', 'branch_name', name='uq_application_repository_branch')
        )

    if 'change_logs' not in tables:
        op.create_table('change_logs',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('action', sa.String(length=50), nullable=False),
        sa.Column('entity_type', sa.String(length=80), nullable=False),
        sa.Column('entity_id', sa.Integer(), nullable=True),
        sa.Column('entity_name', sa.String(length=255), nullable=True),
        sa.Column('details', sa.Text(), nullable=True),
        sa.Column('actor_user_id', sa.Integer(), nullable=True),
        sa.Column('actor_username', sa.String(length=80), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['actor_user_id'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id')
        )
        with op.batch_alter_table('change_logs', schema=None) as batch_op:
            batch_op.create_index(batch_op.f('ix_change_logs_action'), ['action'], unique=False)
            batch_op.create_index(batch_op.f('ix_change_logs_created_at'), ['created_at'], unique=False)
            batch_op.create_index(batch_op.f('ix_change_logs_entity_type'), ['entity_type'], unique=False)

    if 'project_applications' not in tables:
        op.create_table('project_applications',
        sa.Column('project_id', sa.Integer(), nullable=False),
        sa.Column('application_id', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['application_id'], ['application.id'], ),
        sa.ForeignKeyConstraint(['project_id'], ['project.id'], ),
        sa.PrimaryKeyConstraint('project_id', 'application_id')
        )

    if 'project_memberships' not in tables:
        op.create_table('project_memberships',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('project_id', sa.Integer(), nullable=False),
        sa.Column('project_role', sa.String(length=50), nullable=False),
        sa.Column('access_level', sa.String(length=50), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.Column('updated_at', sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(['project_id'], ['project.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('user_id', 'project_id', name='uq_project_membership_user_project')
        )

    if 'version' not in tables:
        op.create_table('version',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('application_id', sa.Integer(), nullable=False),
        sa.Column('number', sa.String(length=20), nullable=False),
        sa.Column('version_type', sa.String(length=20), nullable=True),
        sa.Column('change_date', sa.DateTime(), nullable=True),
        sa.Column('notes', sa.Text(), nullable=True),
        sa.Column('actor_username', sa.String(length=80), nullable=True),
        sa.Column('source', sa.String(length=120), nullable=True),
        sa.ForeignKeyConstraint(['application_id'], ['application.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
        )

    if 'version_increments' not in tables:
        op.create_table('version_increments',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('application_id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(length=120), nullable=False),
        sa.Column('version_part', sa.String(length=20), nullable=False),
        sa.Column('version_type', sa.String(length=20), nullable=False),
        sa.Column('prerelease_identifier', sa.String(length=40), nullable=True),
        sa.Column('prerelease_pattern', sa.String(length=30), nullable=False),
        sa.Column('build_number', sa.Integer(), nullable=True),
        sa.Column('build_pattern', sa.String(length=30), nullable=False),
        sa.Column('is_enabled', sa.Boolean(), nullable=False),
        sa.Column('api_key_hash', sa.String(length=64), nullable=False),
        sa.Column('api_key_prefix', sa.String(length=16), nullable=False),
        sa.Column('api_key_last4', sa.String(length=8), nullable=False),
        sa.Column('api_key_nonce', sa.Text(), nullable=True),
        sa.Column('api_key_ciphertext', sa.Text(), nullable=True),
        sa.Column('api_key_tag', sa.Text(), nullable=True),
        sa.Column('last_used_at', sa.DateTime(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.Column('updated_at', sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(['application_id'], ['application.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('application_id', 'user_id', 'name', name='uq_version_increment_app_user_name')
        )
        with op.batch_alter_table('version_increments', schema=None) as batch_op:
            batch_op.create_index(batch_op.f('ix_version_increments_api_key_hash'), ['api_key_hash'], unique=True)
            batch_op.create_index(batch_op.f('ix_version_increments_application_id'), ['application_id'], unique=False)
            batch_op.create_index(batch_op.f('ix_version_increments_user_id'), ['user_id'], unique=False)

    # Databases created before migrations existed have every table but may lack
    # columns added over time. Add them with the defaults the old code used.
    _add_legacy_columns(bind)


LEGACY_COLUMNS = {
    'users': [
        ('datetime_format', sa.String(32), {'nullable': False, 'server_default': 'iso_24'}),
    ],
    'application_repository_branches': [
        ('branch_url', sa.String(512), {}),
        ('commit_note', sa.Text(), {}),
        ('last_commit_at', sa.DateTime(), {}),
        ('branch_status', sa.String(50), {'nullable': False, 'server_default': 'active'}),
        ('build_status', sa.String(50), {'nullable': False, 'server_default': 'unknown'}),
    ],
    'project': [
        ('updated_at', sa.DateTime(), {}),
        ('webhook_url', sa.String(512), {}),
        ('webhook_events', sa.String(120), {}),
    ],
    'version_increments': [
        ('is_enabled', sa.Boolean(), {'nullable': False, 'server_default': sa.true()}),
        ('build_pattern', sa.String(30), {'nullable': False, 'server_default': 'standard'}),
        ('prerelease_pattern', sa.String(30), {'nullable': False, 'server_default': 'hyphen'}),
    ],
    'version': [
        ('actor_username', sa.String(80), {}),
        ('source', sa.String(120), {}),
    ],
    'application': [
        ('badge_public', sa.Boolean(), {'nullable': False, 'server_default': sa.false()}),
    ],
}


def _add_legacy_columns(bind):
    inspector = sa.inspect(bind)
    for table, columns in LEGACY_COLUMNS.items():
        existing = {column['name'] for column in inspector.get_columns(table)}
        missing = [column for column in columns if column[0] not in existing]
        if not missing:
            continue
        with op.batch_alter_table(table) as batch_op:
            for name, type_, options in missing:
                batch_op.add_column(sa.Column(name, type_, **options))
        if table == 'project' and any(name == 'updated_at' for name, _, _ in missing):
            op.execute('UPDATE project SET updated_at = COALESCE(created_at, start_date)')


def downgrade():
    # ### commands auto generated by Alembic - please adjust! ###
    with op.batch_alter_table('version_increments', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_version_increments_user_id'))
        batch_op.drop_index(batch_op.f('ix_version_increments_application_id'))
        batch_op.drop_index(batch_op.f('ix_version_increments_api_key_hash'))

    op.drop_table('version_increments')
    op.drop_table('version')
    op.drop_table('project_memberships')
    op.drop_table('project_applications')
    with op.batch_alter_table('change_logs', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_change_logs_entity_type'))
        batch_op.drop_index(batch_op.f('ix_change_logs_created_at'))
        batch_op.drop_index(batch_op.f('ix_change_logs_action'))

    op.drop_table('change_logs')
    op.drop_table('application_repository_branches')
    op.drop_table('application_memberships')
    op.drop_table('application_deployments')
    with op.batch_alter_table('users', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_users_username'))
        batch_op.drop_index(batch_op.f('ix_users_platform_role'))

    op.drop_table('users')
    op.drop_table('project')
    op.drop_table('application')
    # ### end Alembic commands ###
