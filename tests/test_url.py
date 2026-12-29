import os
import sys
import io
import json

sys.path.append(os.path.dirname(os.path.dirname(__file__)))

os.environ['SECRET_KEY'] = 'test'
os.environ['SESSION_TYPE'] = 'filesystem'
os.environ['DB_ENGINE'] = 'sqlite'
os.environ['DB'] = 'testdb'

import pytest

from main import (
    utc_now,
    ACCESS_NO_ACCESS,
    ACCESS_READ_WRITE,
    ACCESS_VIEW_ONLY,
    Application,
    ApplicationDeployment,
    ApplicationMembership,
    ChangeLog,
    PLATFORM_ADMIN,
    PLATFORM_SUPER_ADMIN,
    PLATFORM_USER,
    PROJECT_ADMIN,
    PROJECT_USER,
    Project,
    ProjectMembership,
    User,
    Version,
    VersionIncrement,
    app,
    db,
    decrypt_backup_payload,
    encrypt_backup_payload,
    is_valid_datetime_format,
    is_valid_timezone,
    is_valid_url,
)
from datetime import datetime, timedelta


@pytest.fixture
def client():
    app.config['TESTING'] = True
    app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///:memory:'
    with app.app_context():
        # The engine is bound when core is imported; refuse to wipe anything but the test database.
        database = str(db.engine.url)
        assert database.endswith('/testdb.db') or ':memory:' in database, f'Tests must not run against {database}'
        db.drop_all()
        db.create_all()
        yield app.test_client()
        db.session.remove()
        db.drop_all()


def create_user(username, role=PLATFORM_USER):
    user = User(username=username, full_name=username.title(), platform_role=role)
    user.set_password('password')
    db.session.add(user)
    db.session.commit()
    return user


def login_as(client, user):
    with client.session_transaction() as sess:
        sess.clear()
        sess['user_id'] = user.id
        sess['username'] = user.username
        sess['platform_role'] = user.platform_role


def make_backup_payload():
    admin = User(username='restored-admin', full_name='Restored Admin', platform_role=PLATFORM_ADMIN)
    admin.set_password('password')
    member = User(username='restored-member', full_name='Restored Member', platform_role=PLATFORM_USER)
    member.set_password('password')
    return {
        'format': 'vermicelli-backup',
        'version': 1,
        'exported_at': '2026-04-29T10:00:00Z',
        'data': {
            'users': [
                {
                    'id': 1,
                    'username': admin.username,
                    'full_name': admin.full_name,
                    'timezone': 'UTC',
                    'datetime_format': 'iso_24',
                    'email': 'admin@example.com',
                    'is_active': True,
                    'can_create_projects': False,
                    'last_login_at': None,
                    'password_hash': admin.password_hash,
                    'platform_role': PLATFORM_ADMIN,
                    'created_at': '2026-04-29T10:00:00',
                    'updated_at': '2026-04-29T10:00:00',
                },
                {
                    'id': 2,
                    'username': member.username,
                    'full_name': member.full_name,
                    'timezone': 'Asia/Baku',
                    'datetime_format': 'eu_numeric_24',
                    'email': 'member@example.com',
                    'is_active': True,
                    'can_create_projects': True,
                    'last_login_at': None,
                    'password_hash': member.password_hash,
                    'platform_role': PLATFORM_USER,
                    'created_at': '2026-04-29T10:00:00',
                    'updated_at': '2026-04-29T10:00:00',
                },
            ],
            'projects': [
                {
                    'id': 1,
                    'name': 'Restored Project',
                    'description': 'From backup',
                    'source_link': 'https://example.com/project',
                    'status': 'In Progress',
                    'created_at': '2026-04-29T10:00:00',
                    'start_date': '2026-04-29T10:00:00',
                }
            ],
            'applications': [
                {
                    'id': 1,
                    'name': 'Restored Application',
                    'created_at': '2026-04-29T10:00:00',
                    'updated_at': '2026-04-29T10:00:00',
                    'link': 'https://example.com/app',
                    'label': 'restored',
                }
            ],
            'versions': [
                {
                    'id': 1,
                    'application_id': 1,
                    'number': '1.2.3',
                    'version_type': 'release',
                    'change_date': '2026-04-29T10:00:00',
                    'notes': 'Restored release',
                }
            ],
            'project_applications': [
                {'project_id': 1, 'application_id': 1}
            ],
            'project_memberships': [
                {
                    'id': 1,
                    'user_id': 2,
                    'project_id': 1,
                    'project_role': PROJECT_ADMIN,
                    'access_level': ACCESS_READ_WRITE,
                    'created_at': '2026-04-29T10:00:00',
                    'updated_at': '2026-04-29T10:00:00',
                }
            ],
            'application_memberships': [
                {
                    'id': 1,
                    'user_id': 2,
                    'application_id': 1,
                    'access_level': ACCESS_READ_WRITE,
                    'created_at': '2026-04-29T10:00:00',
                    'updated_at': '2026-04-29T10:00:00',
                }
            ],
        }
    }


def make_encrypted_backup_payload(password='backup-password'):
    payload, error = encrypt_backup_payload(make_backup_payload(), password)
    assert error is None
    return payload


def test_is_valid_url():
    assert is_valid_url('http://example.com')
    assert is_valid_url('https://example.com')
    assert not is_valid_url('ftp://example.com')
    assert is_valid_url('')


def test_is_valid_timezone():
    assert is_valid_timezone('UTC')
    assert is_valid_timezone('Asia/Baku')
    assert not is_valid_timezone('Invalid/Timezone')


def test_datetime_format_validator():
    assert is_valid_datetime_format('iso_24')
    assert is_valid_datetime_format('eu_numeric_24')
    assert not is_valid_datetime_format('invalid-format')


def test_first_super_admin_can_register_when_none_exists(client):
    response = client.post('/register', data={
        'username': 'root',
        'full_name': 'Root User',
        'password': 'password',
        'password_confirmation': 'password',
    })

    assert response.status_code == 302
    user = User.query.filter_by(username='root').one()
    assert user.platform_role == PLATFORM_SUPER_ADMIN


def test_second_public_super_admin_registration_is_blocked(client):
    create_user('root', PLATFORM_SUPER_ADMIN)

    response = client.post('/register', data={
        'username': 'second',
        'full_name': 'Second Root',
        'password': 'password',
        'password_confirmation': 'password',
    })

    assert response.status_code == 403
    assert User.query.filter_by(username='second').first() is None


def test_login_page_links_initial_setup_without_super_admin_language(client):
    response = client.get('/login')

    assert response.status_code == 200
    body = response.data.decode()
    assert 'Start initial setup' in body
    assert 'Register super admin' not in body


def test_register_page_shows_bootstrap_import_only_when_open(client):
    open_response = client.get('/register')

    assert open_response.status_code == 200
    body = open_response.data.decode()
    assert 'Welcome to Vermicelli' in body
    assert 'Start initial setup' in body
    assert 'Database choice' in body
    assert 'Account creation' in body
    assert 'Database configuration' in body
    assert 'Restore from backup' in body
    assert 'Restore target database' in body
    assert 'Type RESTORE to continue' in body
    assert 'Database and application configuration are generated automatically' in body
    assert 'default database name' not in body
    assert 'SECRET_KEY' not in body
    assert 'JWT_SECRET_KEY' not in body
    assert 'SESSION_TYPE' not in body
    assert 'setup-panel' not in body
    assert 'id="databaseConfigStep"' in body
    assert 'id="continueDatabaseChoice"' in body
    assert 'id="continueDatabaseConfig"' in body
    assert 'id="postgresSetupStep"' not in body
    assert body.count('setup-window') >= 8
    assert b'id="bootstrapBackupFile"' in open_response.data
    assert b'id="bootstrapBackupPassword"' in open_response.data
    assert b'id="bootstrapImportButton"' in open_response.data

    create_user('root', PLATFORM_SUPER_ADMIN)
    closed_response = client.get('/register')

    assert closed_response.status_code == 200
    assert b'id="bootstrapBackupFile"' not in closed_response.data


def test_super_admin_can_create_another_super_admin(client):
    root = create_user('root', PLATFORM_SUPER_ADMIN)
    login_as(client, root)

    response = client.post('/api/users', json={
        'username': 'second',
        'full_name': 'Second Root',
        'password': 'password',
        'password_confirmation': 'password',
        'platform_role': PLATFORM_SUPER_ADMIN,
    })

    assert response.status_code == 201
    assert User.query.filter_by(username='second').one().platform_role == PLATFORM_SUPER_ADMIN


def test_last_super_admin_cannot_be_deleted(client):
    root = create_user('root', PLATFORM_SUPER_ADMIN)
    login_as(client, root)

    response = client.delete(f'/api/users/{root.id}')

    assert response.status_code == 400
    assert db.session.get(User, root.id) is not None


def test_last_super_admin_cannot_be_demoted(client):
    root = create_user('root', PLATFORM_SUPER_ADMIN)
    login_as(client, root)

    response = client.put(f'/api/users/{root.id}', json={
        'username': 'root',
        'full_name': 'Root User',
        'platform_role': PLATFORM_USER,
    })

    assert response.status_code == 400
    assert db.session.get(User, root.id).platform_role == PLATFORM_SUPER_ADMIN


def test_admin_can_edit_other_admin(client):
    admin = create_user('admin', PLATFORM_ADMIN)
    target = create_user('other-admin', PLATFORM_ADMIN)
    login_as(client, admin)

    response = client.put(f'/api/users/{target.id}', json={
        'username': 'other-admin',
        'full_name': 'Other Admin Updated',
        'platform_role': PLATFORM_ADMIN,
    })

    assert response.status_code == 200
    assert db.session.get(User, target.id).full_name == 'Other Admin Updated'


def test_admin_can_create_user_with_project_creation_permission(client):
    admin = create_user('admin', PLATFORM_ADMIN)
    login_as(client, admin)

    response = client.post('/api/users', json={
        'username': 'builder',
        'full_name': 'Builder User',
        'password': 'password',
        'password_confirmation': 'password',
        'platform_role': PLATFORM_USER,
        'can_create_projects': True,
    })

    assert response.status_code == 201
    assert User.query.filter_by(username='builder').one().can_create_projects is True


def test_project_admin_can_assign_another_project_admin_in_own_project(client):
    actor = create_user('project-admin')
    target = create_user('project-peer')
    project = Project(name='Project A', status='Draft')
    db.session.add(project)
    db.session.commit()
    db.session.add(ProjectMembership(
        user_id=actor.id,
        project_id=project.id,
        project_role=PROJECT_ADMIN,
        access_level=ACCESS_READ_WRITE,
    ))
    db.session.commit()
    login_as(client, actor)

    response = client.post('/api/project_memberships', json={
        'user_id': target.id,
        'project_id': project.id,
        'project_role': PROJECT_ADMIN,
        'access_level': ACCESS_READ_WRITE,
    })

    assert response.status_code == 201
    membership = ProjectMembership.query.filter_by(user_id=target.id, project_id=project.id).one()
    assert membership.project_role == PROJECT_ADMIN


def test_project_admin_cannot_manage_another_project(client):
    actor = create_user('project-admin')
    target = create_user('project-peer')
    own_project = Project(name='Own Project', status='Draft')
    other_project = Project(name='Other Project', status='Draft')
    db.session.add_all([own_project, other_project])
    db.session.commit()
    db.session.add(ProjectMembership(
        user_id=actor.id,
        project_id=own_project.id,
        project_role=PROJECT_ADMIN,
        access_level=ACCESS_READ_WRITE,
    ))
    db.session.commit()
    login_as(client, actor)

    response = client.post('/api/project_memberships', json={
        'user_id': target.id,
        'project_id': other_project.id,
        'project_role': PROJECT_USER,
        'access_level': ACCESS_VIEW_ONLY,
    })

    assert response.status_code == 403
    assert ProjectMembership.query.filter_by(user_id=target.id, project_id=other_project.id).first() is None


def test_project_admin_cannot_open_users_page(client):
    actor = create_user('project-admin')
    project = Project(name='Project A', status='Draft')
    db.session.add(project)
    db.session.commit()
    db.session.add(ProjectMembership(
        user_id=actor.id,
        project_id=project.id,
        project_role=PROJECT_ADMIN,
        access_level=ACCESS_READ_WRITE,
    ))
    db.session.commit()
    login_as(client, actor)

    response = client.get('/content/users')

    assert response.status_code == 403


def test_main_navigation_uses_overview_label(client):
    user = create_user('member')
    login_as(client, user)

    response = client.get('/')

    assert response.status_code == 200
    body = response.data.decode()
    assert '>Overview<' in body
    assert '>Home<' not in body


def test_user_can_belong_to_multiple_projects_with_different_rights(client):
    root = create_user('root', PLATFORM_SUPER_ADMIN)
    target = create_user('member')
    project_a = Project(name='Project A', status='Draft')
    project_b = Project(name='Project B', status='Draft')
    db.session.add_all([project_a, project_b])
    db.session.commit()
    login_as(client, root)

    response_a = client.post('/api/project_memberships', json={
        'user_id': target.id,
        'project_id': project_a.id,
        'project_role': PROJECT_USER,
        'access_level': ACCESS_VIEW_ONLY,
    })
    response_b = client.post('/api/project_memberships', json={
        'user_id': target.id,
        'project_id': project_b.id,
        'project_role': PROJECT_ADMIN,
        'access_level': ACCESS_READ_WRITE,
    })

    assert response_a.status_code == 201
    assert response_b.status_code == 201
    memberships = ProjectMembership.query.filter_by(user_id=target.id).order_by(ProjectMembership.project_id).all()
    assert len(memberships) == 2
    assert {membership.project_role for membership in memberships} == {PROJECT_USER, PROJECT_ADMIN}
    assert {membership.access_level for membership in memberships} == {ACCESS_VIEW_ONLY, ACCESS_READ_WRITE}


def test_user_can_update_full_name_and_timezone_without_changing_id_or_username(client):
    user = create_user('member')
    original_id = user.id
    login_as(client, user)

    response = client.put('/api/me', json={
        'username': 'ignored-change',
        'full_name': 'Member Renamed',
        'timezone': 'Asia/Baku',
        'datetime_format': 'eu_numeric_24',
    })

    assert response.status_code == 200
    updated = db.session.get(User, original_id)
    assert updated.id == original_id
    assert updated.username == 'member'
    assert updated.full_name == 'Member Renamed'
    assert updated.timezone == 'Asia/Baku'
    assert updated.datetime_format == 'eu_numeric_24'
    assert response.get_json()['datetime_format_label'] == '28/04/2026 14:30'


def test_user_cannot_save_invalid_datetime_format(client):
    user = create_user('member')
    login_as(client, user)

    response = client.put('/api/me', json={'datetime_format': 'moon-clock'})

    assert response.status_code == 400
    assert db.session.get(User, user.id).datetime_format == 'iso_24'


def test_account_settings_payload_includes_nested_assignments_and_metadata(client):
    user = create_user('member')
    user.email = 'member@example.com'
    user.last_login_at = datetime(2026, 1, 2, 9, 15)
    project = Project(name='Settings Project', status='Draft')
    read_only_app = Application(name='Settings Read Only App')
    writable_app = Application(name='Settings Writable App')
    read_only_app.projects.append(project)
    writable_app.projects.append(project)
    db.session.add_all([project, read_only_app, writable_app])
    db.session.flush()
    db.session.add_all([
        Version(application_id=read_only_app.id, number='1.0.0'),
        Version(application_id=writable_app.id, number='1.0.0'),
        ProjectMembership(
            user_id=user.id,
            project_id=project.id,
            project_role=PROJECT_USER,
            access_level=ACCESS_VIEW_ONLY,
        ),
        ApplicationMembership(
            user_id=user.id,
            application_id=read_only_app.id,
            access_level=ACCESS_VIEW_ONLY,
        ),
        ApplicationMembership(
            user_id=user.id,
            application_id=writable_app.id,
            access_level=ACCESS_READ_WRITE,
        ),
    ])
    db.session.commit()
    login_as(client, user)

    response = client.get('/api/me')

    assert response.status_code == 200
    payload = response.get_json()
    assert payload['email'] == 'member@example.com'
    assert payload['datetime_format'] == 'iso_24'
    assert payload['datetime_format_label'] == '2026-04-28 14:30'
    assert payload['last_login_at'] is not None
    assert payload['status'] == 'Active'
    assert len(payload['assigned_projects']) == 1
    assert payload['assigned_projects'][0]['name'] == 'Settings Project'
    apps = {app['name']: app for app in payload['assigned_projects'][0]['applications']}
    assert apps['Settings Read Only App']['access_code'] == 'RO'
    assert apps['Settings Writable App']['access_code'] == 'RW'


def test_account_settings_content_combines_general_and_shows_datetime_format(client):
    user = create_user('member')
    login_as(client, user)

    response = client.get('/content/settings')

    assert response.status_code == 200
    body = response.data.decode()
    assert 'data-settings-tab="generalTab"' not in body
    assert 'id="settingsDatetimeFormat"' in body
    assert 'Date and time format' in body
    # Top tabs: Profile (with access), Preferences, Security (password + sessions), My activity.
    for tab in ('profileTab', 'preferencesTab', 'securityTab', 'assistantsTab', 'activityTab'):
        assert f'data-settings-tab="{tab}"' in body
    for gone in ('accessTab', 'sessionsTab', 'overviewTab'):
        assert f'data-settings-tab="{gone}"' not in body
    assert 'id="settingsSignOutAll"' in body and 'data-edit-field="password"' in body


def test_system_settings_page_is_admin_only_and_linked_from_avatar_menu(client):
    admin = create_user('admin', PLATFORM_ADMIN)
    login_as(client, admin)

    shell_response = client.get('/')
    assert shell_response.status_code == 200
    assert b'System settings' in shell_response.data
    assert b'data-page="system-settings"' in shell_response.data

    admin_response = client.get('/content/system-settings')
    assert admin_response.status_code == 200
    admin_body = admin_response.data.decode()
    assert 'Admin-only backup export and restore controls.' not in admin_body
    assert 'Applications' in admin_body
    assert 'data-system-tab="backupTab"' in admin_body
    assert 'data-system-tab="logsTab"' in admin_body
    assert 'Change logs' in admin_body
    assert 'Export backup' in admin_body
    assert 'Restore backup' in admin_body

    user = create_user('member')
    login_as(client, user)

    shell_user_response = client.get('/')
    assert b'System settings' not in shell_user_response.data
    user_response = client.get('/content/system-settings')
    assert user_response.status_code == 403


def test_admin_can_view_and_download_system_change_logs(client):
    admin = create_user('admin', PLATFORM_ADMIN)
    db.session.add(ChangeLog(
        action='created',
        entity_type='project',
        entity_id=7,
        entity_name='Logged Project',
        details='Created project.',
        actor_user_id=admin.id,
        actor_username=admin.username,
    ))
    db.session.commit()
    login_as(client, admin)

    response = client.get('/api/system/logs')
    assert response.status_code == 200
    payload = response.get_json()
    assert payload['total_items'] == 1
    assert payload['page'] == 1
    assert payload['logs'][0]['entity_name'] == 'Logged Project'
    assert payload['logs'][0]['actor_username'] == 'admin'

    search_response = client.get('/api/system/logs?search=Logged')
    assert search_response.status_code == 200
    assert search_response.get_json()['total_items'] == 1

    empty_search_response = client.get('/api/system/logs?search=Missing')
    assert empty_search_response.status_code == 200
    assert empty_search_response.get_json()['total_items'] == 0

    download_response = client.get('/api/system/logs/download')
    assert download_response.status_code == 200
    assert download_response.mimetype == 'text/csv'
    assert b'Logged Project' in download_response.data


def test_account_settings_no_longer_contains_system_tab(client):
    admin = create_user('admin', PLATFORM_ADMIN)
    login_as(client, admin)

    response = client.get('/content/settings')

    assert response.status_code == 200
    body = response.data.decode()
    assert 'data-settings-tab="systemTab"' not in body
    assert 'Export backup' not in body


def test_admin_can_export_encrypted_system_backup(client):
    admin = create_user('admin', PLATFORM_ADMIN)
    project = Project(name='Backup Project', status='Draft')
    app_obj = Application(name='Backup App')
    app_obj.projects.append(project)
    db.session.add_all([project, app_obj])
    db.session.flush()
    db.session.add(Version(application_id=app_obj.id, number='1.0.0'))
    db.session.commit()
    login_as(client, admin)

    response = client.post('/api/system/backup', json={'backup_password': 'backup-password'})

    assert response.status_code == 200
    assert response.mimetype == 'application/json'
    assert 'attachment' in response.headers['Content-Disposition']
    assert response.headers['Content-Disposition'].endswith('.vmbak"')
    encrypted_payload = json.loads(response.data.decode())
    assert encrypted_payload['format'] == 'vermicelli-encrypted-backup'
    assert 'ciphertext' in encrypted_payload
    assert 'data' not in encrypted_payload
    payload, error = decrypt_backup_payload(encrypted_payload, 'backup-password')
    assert error is None
    assert payload['format'] == 'vermicelli-backup'
    assert payload['data']['users'][0]['username'] == 'admin'
    assert payload['data']['projects'][0]['name'] == 'Backup Project'
    assert payload['data']['applications'][0]['name'] == 'Backup App'
    assert payload['data']['project_applications'] == [{'application_id': app_obj.id, 'project_id': project.id}]


def test_export_system_backup_requires_encryption_password(client):
    admin = create_user('admin', PLATFORM_ADMIN)
    login_as(client, admin)

    response = client.post('/api/system/backup', json={})

    assert response.status_code == 400
    assert b'encryption password is required' in response.data


def test_regular_user_cannot_export_or_import_system_backup(client):
    user = create_user('member')
    login_as(client, user)

    export_response = client.post('/api/system/backup', json={'backup_password': 'backup-password'})
    import_response = client.post('/api/system/backup/import', json={
        'backup': make_encrypted_backup_payload(),
        'admin_password': 'password',
        'backup_password': 'backup-password',
    })

    assert export_response.status_code == 403
    assert import_response.status_code == 403


def test_admin_can_import_system_backup_and_replaces_data(client):
    admin = create_user('admin', PLATFORM_ADMIN)
    old_project = Project(name='Old Project', status='Draft')
    db.session.add(old_project)
    db.session.commit()
    login_as(client, admin)
    payload = make_encrypted_backup_payload()

    response = client.post(
        '/api/system/backup/import',
        data={
            'backup': (io.BytesIO(json.dumps(payload).encode('utf-8')), 'backup.vmbak'),
            'admin_password': 'password',
            'backup_password': 'backup-password',
        },
        content_type='multipart/form-data'
    )

    assert response.status_code == 200
    assert Project.query.filter_by(name='Old Project').first() is None
    assert Project.query.filter_by(name='Restored Project').one()
    assert Application.query.filter_by(name='Restored Application').one()
    restored_admin = User.query.filter_by(username='restored-admin').one()
    assert restored_admin.platform_role == PLATFORM_ADMIN
    assert restored_admin.check_password('password')
    restored_member = User.query.filter_by(username='restored-member').one()
    assert restored_member.can_create_projects is True
    assert ProjectMembership.query.filter_by(user_id=restored_member.id).one().project_role == PROJECT_ADMIN
    with client.session_transaction() as sess:
        assert 'user_id' not in sess


def test_admin_import_requires_current_admin_password_before_backup_password(client):
    admin = create_user('admin', PLATFORM_ADMIN)
    login_as(client, admin)

    response = client.post('/api/system/backup/import', json={
        'backup': make_encrypted_backup_payload(),
        'admin_password': 'wrong',
        'backup_password': 'backup-password',
    })

    assert response.status_code == 400
    assert b'Current admin password is incorrect' in response.data
    assert User.query.filter_by(username='admin').one()


def test_admin_import_rejects_wrong_backup_password(client):
    admin = create_user('admin', PLATFORM_ADMIN)
    login_as(client, admin)

    response = client.post('/api/system/backup/import', json={
        'backup': make_encrypted_backup_payload(),
        'admin_password': 'password',
        'backup_password': 'wrong',
    })

    assert response.status_code == 400
    assert b'Backup password is incorrect' in response.data
    assert User.query.filter_by(username='admin').one()


def test_admin_password_verification_endpoint(client):
    admin = create_user('admin', PLATFORM_ADMIN)
    login_as(client, admin)

    failed_response = client.post('/api/system/verify-admin-password', json={'admin_password': 'wrong'})
    ok_response = client.post('/api/system/verify-admin-password', json={'admin_password': 'password'})

    assert failed_response.status_code == 400
    assert ok_response.status_code == 200


def test_bootstrap_backup_import_allowed_only_when_database_is_empty(client):
    payload = make_encrypted_backup_payload()

    response = client.post('/api/bootstrap/backup/import', json={
        'backup': payload,
        'backup_password': 'backup-password',
        'restore_confirmation': 'RESTORE',
    })

    assert response.status_code == 200
    restored_admin = User.query.filter_by(username='restored-admin').one()
    assert restored_admin.platform_role == PLATFORM_ADMIN
    assert restored_admin.check_password('password')
    assert Application.query.filter_by(name='Restored Application').one()

    blocked_response = client.post('/api/bootstrap/backup/import', json={
        'backup': payload,
        'backup_password': 'backup-password',
        'restore_confirmation': 'RESTORE',
    })

    assert blocked_response.status_code == 403


def test_bootstrap_backup_can_be_verified_before_restore(client):
    response = client.post('/api/bootstrap/backup/verify', json={
        'backup': make_encrypted_backup_payload(),
        'backup_password': 'backup-password',
    })

    assert response.status_code == 200
    payload = response.get_json()
    assert payload['message'] == 'Backup is valid.'
    assert payload['summary']['users'] == 2
    assert payload['summary']['projects'] == 1
    assert payload['summary']['applications'] == 1


def test_bootstrap_backup_import_requires_restore_confirmation(client):
    response = client.post('/api/bootstrap/backup/import', json={
        'backup': make_encrypted_backup_payload(),
        'backup_password': 'backup-password',
    })

    assert response.status_code == 400
    assert b'Type RESTORE' in response.data
    assert User.query.count() == 0


def test_bootstrap_backup_import_rejects_non_empty_database_without_admin(client):
    db.session.add(Project(name='Orphan Project', status='Draft'))
    db.session.commit()

    response = client.post('/api/bootstrap/backup/import', json={
        'backup': make_encrypted_backup_payload(),
        'backup_password': 'backup-password',
        'restore_confirmation': 'RESTORE',
    })

    assert response.status_code == 403
    assert User.query.count() == 0


def test_backup_import_rejects_payload_without_admin(client):
    admin = create_user('admin', PLATFORM_ADMIN)
    login_as(client, admin)
    payload = make_backup_payload()
    payload['data']['users'][0]['platform_role'] = PLATFORM_USER
    encrypted_payload, error = encrypt_backup_payload(payload, 'backup-password')
    assert error is None

    response = client.post('/api/system/backup/import', json={
        'backup': encrypted_payload,
        'admin_password': 'password',
        'backup_password': 'backup-password',
    })

    assert response.status_code == 400
    assert b'at least one admin user' in response.data


def test_deleted_projects_and_applications_are_not_shown_in_user_access(client):
    user = create_user('member')
    project = Project(name='Deleted Access Project', status='Draft')
    app_obj = Application(name='Deleted Access App')
    app_obj.projects.append(project)
    db.session.add_all([project, app_obj])
    db.session.flush()
    db.session.add_all([
        Version(application_id=app_obj.id, number='1.0.0'),
        ProjectMembership(
            user_id=user.id,
            project_id=project.id,
            project_role=PROJECT_USER,
            access_level=ACCESS_VIEW_ONLY,
        ),
        ApplicationMembership(
            user_id=user.id,
            application_id=app_obj.id,
            access_level=ACCESS_VIEW_ONLY,
        ),
    ])
    db.session.commit()
    login_as(client, user)

    db.session.delete(app_obj)
    db.session.delete(project)
    db.session.commit()

    response = client.get('/api/me')

    assert response.status_code == 200
    payload = response.get_json()
    assert payload['assigned_projects'] == []
    assert payload['assigned_applications'] == []


def test_user_password_change_requires_current_password(client):
    user = create_user('member')
    login_as(client, user)

    response = client.post('/api/me/password', json={
        'current_password': 'wrong',
        'new_password': 'new-password',
        'password_confirmation': 'new-password',
    })

    assert response.status_code == 400
    assert not db.session.get(User, user.id).check_password('new-password')


def test_user_can_change_password_with_current_password(client):
    user = create_user('member')
    login_as(client, user)

    response = client.post('/api/me/password', json={
        'current_password': 'password',
        'new_password': 'new-password',
        'password_confirmation': 'new-password',
    })

    assert response.status_code == 200
    assert db.session.get(User, user.id).check_password('new-password')


def test_application_release_date_uses_user_timezone(client):
    root = create_user('root', PLATFORM_SUPER_ADMIN)
    root.timezone = 'Asia/Baku'
    app_obj = Application(name='Timezone App')
    db.session.add(app_obj)
    db.session.flush()
    db.session.add(Version(
        application_id=app_obj.id,
        number='1.0.0',
        change_date=datetime(2026, 1, 1, 22, 30)
    ))
    db.session.commit()
    login_as(client, root)

    response = client.get('/get_applications_data')

    assert response.status_code == 200
    payload = response.get_json()[0]
    assert payload['change_date'] == '2026-01-02'
    assert payload['change_datetime'].startswith('2026-01-02 02:30')


def test_application_release_date_uses_user_datetime_format(client):
    root = create_user('root', PLATFORM_SUPER_ADMIN)
    root.timezone = 'Asia/Baku'
    root.datetime_format = 'eu_numeric_24'
    app_obj = Application(name='Formatted App')
    db.session.add(app_obj)
    db.session.flush()
    db.session.add(Version(
        application_id=app_obj.id,
        number='1.0.0',
        change_date=datetime(2026, 1, 1, 22, 30)
    ))
    db.session.commit()
    login_as(client, root)

    response = client.get('/get_applications_data')

    assert response.status_code == 200
    payload = response.get_json()[0]
    assert payload['change_date'] == '02/01/2026'
    assert payload['change_datetime'] == '02/01/2026 02:30'


def test_project_start_date_uses_user_timezone(client):
    root = create_user('root', PLATFORM_SUPER_ADMIN)
    root.timezone = 'Asia/Baku'
    project = Project(
        name='Timezone Project',
        status='Draft',
        start_date=datetime(2026, 1, 1, 22, 30)
    )
    db.session.add(project)
    db.session.commit()
    login_as(client, root)

    response = client.get('/get_projects_data')

    assert response.status_code == 200
    assert response.get_json()['projects'][0]['start_date'] == '2026-01-02'


def test_project_start_date_uses_user_datetime_format(client):
    root = create_user('root', PLATFORM_SUPER_ADMIN)
    root.timezone = 'Asia/Baku'
    root.datetime_format = 'eu_numeric_24'
    project = Project(
        name='Formatted Project',
        status='Draft',
        start_date=datetime(2026, 1, 1, 22, 30)
    )
    db.session.add(project)
    db.session.commit()
    login_as(client, root)

    response = client.get('/get_projects_data')

    assert response.status_code == 200
    assert response.get_json()['projects'][0]['start_date'] == '02/01/2026'


def test_regular_user_cannot_create_project(client):
    user = create_user('member')
    login_as(client, user)

    response = client.post('/create_project', json={
        'name': 'User Project',
        'description': '',
        'source_link': '',
        'status': 'Draft',
        'applications': [],
    })

    assert response.status_code == 403
    assert Project.query.filter_by(name='User Project').first() is None


def test_regular_user_projects_page_hides_new_project_button(client):
    user = create_user('member')
    login_as(client, user)

    response = client.get('/content/projects')

    assert response.status_code == 200
    assert b'<button onclick="openNewProjectModal()"' not in response.data


def test_read_only_user_applications_page_hides_new_application_button(client):
    user = create_user('member')
    project = Project(name='Read Only Project', status='Draft')
    db.session.add(project)
    db.session.commit()
    db.session.add(ProjectMembership(
        user_id=user.id,
        project_id=project.id,
        project_role=PROJECT_USER,
        access_level=ACCESS_VIEW_ONLY,
    ))
    db.session.commit()
    login_as(client, user)

    response = client.get('/content/applications')

    assert response.status_code == 200
    assert b'onclick="openModal()"' not in response.data


def test_read_write_user_applications_page_shows_new_application_button(client):
    user = create_user('member')
    project = Project(name='Writable Project', status='Draft')
    db.session.add(project)
    db.session.commit()
    db.session.add(ProjectMembership(
        user_id=user.id,
        project_id=project.id,
        project_role=PROJECT_ADMIN,
        access_level=ACCESS_READ_WRITE,
    ))
    db.session.commit()
    login_as(client, user)

    response = client.get('/content/applications')

    assert response.status_code == 200
    assert b'onclick="openModal()"' in response.data


def test_read_only_user_can_view_application_but_cannot_edit_details(client):
    user = create_user('member')
    project = Project(name='Read Only Project', status='Draft')
    app_obj = Application(name='Read Only App')
    app_obj.projects.append(project)
    db.session.add_all([project, app_obj])
    db.session.flush()
    db.session.add_all([
        Version(application_id=app_obj.id, number='1.0.0'),
        ProjectMembership(
            user_id=user.id,
            project_id=project.id,
            project_role=PROJECT_USER,
            access_level=ACCESS_VIEW_ONLY,
        ),
        ApplicationMembership(
            user_id=user.id,
            application_id=app_obj.id,
            access_level=ACCESS_VIEW_ONLY,
        ),
    ])
    db.session.commit()
    login_as(client, user)

    details_response = client.get(f'/content/application_details/{app_obj.id}')
    edit_response = client.post(f'/edit_application/{app_obj.id}', json={
        'name': 'Renamed App',
        'link': '',
        'project_id': project.id,
    })

    assert details_response.status_code == 200
    assert b'Access level:</strong> View only' in details_response.data
    assert b'id="editAppModal"' not in details_response.data
    assert f'openEditAppModal({app_obj.id})'.encode() not in details_response.data
    assert f'deleteApplication({app_obj.id})'.encode() not in details_response.data
    assert edit_response.status_code == 403
    assert db.session.get(Application, app_obj.id).name == 'Read Only App'


def test_read_write_user_application_details_show_edit_controls_and_access(client):
    user = create_user('member')
    project = Project(name='Writable Project', status='Draft')
    app_obj = Application(name='Writable Details App')
    app_obj.projects.append(project)
    db.session.add_all([project, app_obj])
    db.session.flush()
    db.session.add_all([
        Version(application_id=app_obj.id, number='1.0.0'),
        ProjectMembership(
            user_id=user.id,
            project_id=project.id,
            project_role=PROJECT_USER,
            access_level=ACCESS_VIEW_ONLY,
        ),
        ApplicationMembership(
            user_id=user.id,
            application_id=app_obj.id,
            access_level=ACCESS_READ_WRITE,
        ),
    ])
    db.session.commit()
    login_as(client, user)

    response = client.get(f'/content/application_details/{app_obj.id}')

    assert response.status_code == 200
    assert b'Access level:</strong> Can change' in response.data
    assert b'id="editAppModal"' in response.data
    assert f'openEditAppModal({app_obj.id})'.encode() in response.data
    assert f'deleteApplication({app_obj.id})'.encode() in response.data


def test_version_increment_api_key_updates_application_version(client):
    user = create_user('release-user')
    app_obj = Application(name='API Key Release App')
    db.session.add(app_obj)
    db.session.flush()
    db.session.add_all([
        Version(application_id=app_obj.id, number='1.2.3', version_type='semver'),
        ApplicationMembership(
            user_id=user.id,
            application_id=app_obj.id,
            access_level=ACCESS_READ_WRITE,
        ),
    ])
    db.session.commit()
    login_as(client, user)

    create_response = client.post(f'/api/app/{app_obj.id}/increments', json={
        'name': 'Patch CI',
        'version_part': 'patch',
    })

    assert create_response.status_code == 201
    increment_payload = create_response.get_json()['increment']
    assert increment_payload['api_key'].startswith('vmc_')
    assert increment_payload['can_copy_key'] is True
    assert increment_payload['is_enabled'] is True

    update_response = client.post(
        f'/app/{app_obj.id}/update_version',
        headers={'X-API-Key': increment_payload['api_key']},
        json={'releasenotes': 'Automated release'},
    )

    assert update_response.status_code == 200
    assert update_response.get_json()['new_version'] == '1.2.4'
    latest_version = Version.query.filter_by(application_id=app_obj.id).order_by(Version.change_date.desc()).first()
    increment = VersionIncrement.query.one()
    assert latest_version.number == '1.2.4'
    assert latest_version.notes == 'Automated release'
    assert increment.last_used_at is not None


def test_build_increment_defaults_to_release_count(client):
    user = create_user('release-count-user')
    app_obj = Application(name='Release Count Build App')
    db.session.add(app_obj)
    db.session.flush()
    db.session.add_all([
        Version(
            application_id=app_obj.id,
            number='0.1.0',
            version_type='semver',
            change_date=datetime(2026, 1, 1, 12, 0),
        ),
        Version(
            application_id=app_obj.id,
            number='0.2.0',
            version_type='semver',
            change_date=datetime(2026, 1, 2, 12, 0),
        ),
        Version(
            application_id=app_obj.id,
            number='1.0.0',
            version_type='semver',
            change_date=datetime(2026, 1, 3, 12, 0),
        ),
        ApplicationMembership(
            user_id=user.id,
            application_id=app_obj.id,
            access_level=ACCESS_READ_WRITE,
        ),
    ])
    db.session.commit()
    login_as(client, user)

    details_response = client.get(f'/content/application_details/{app_obj.id}')
    assert details_response.status_code == 200
    assert b'"releaseCount": 3' in details_response.data

    create_response = client.post(f'/api/app/{app_obj.id}/increments', json={
        'name': 'Patch builds',
        'version_part': 'patch',
        'enable_build': True,
    })

    assert create_response.status_code == 201
    increment_payload = create_response.get_json()['increment']
    assert increment_payload['build_number'] == 3
    assert increment_payload['next_release'] == '1.0.1.4'


def test_version_increment_details_can_be_updated(client):
    user = create_user('release-edit-user')
    app_obj = Application(name='Editable Increment App')
    db.session.add(app_obj)
    db.session.flush()
    db.session.add_all([
        Version(application_id=app_obj.id, number='1.2.3', version_type='semver'),
        ApplicationMembership(
            user_id=user.id,
            application_id=app_obj.id,
            access_level=ACCESS_READ_WRITE,
        ),
    ])
    db.session.commit()
    login_as(client, user)

    create_response = client.post(f'/api/app/{app_obj.id}/increments', json={
        'name': 'Patch CI',
        'version_part': 'patch',
    })
    assert create_response.status_code == 201
    increment_payload = create_response.get_json()['increment']
    increment_id = increment_payload['id']
    api_key = increment_payload['api_key']

    update_response = client.patch(f'/api/app/{app_obj.id}/increments/{increment_id}', json={
        'name': 'Patch RC builds',
        'enable_prerelease': True,
        'prerelease_identifier': 'rc',
        'enable_build': True,
        'build_number': 7,
        'build_pattern': 'parentheses',
    })

    assert update_response.status_code == 200
    updated_increment = update_response.get_json()['increment']
    assert updated_increment['name'] == 'Patch RC builds'
    assert updated_increment['uses_prerelease'] is True
    assert updated_increment['prerelease_identifier'] == 'rc'
    assert updated_increment['uses_build'] is True
    assert updated_increment['build_number'] == 7
    assert updated_increment['build_pattern'] == 'parentheses'
    assert updated_increment['next_release'] == '1.2.4 (008)-rc'

    release_response = client.post(
        f'/app/{app_obj.id}/update_version',
        headers={'X-API-Key': api_key},
        json={'releasenotes': 'Edited increment release'},
    )

    assert release_response.status_code == 200
    assert release_response.get_json()['new_version'] == '1.2.4 (008)-rc'
    increment = db.session.get(VersionIncrement, increment_id)
    assert increment.name == 'Patch RC builds'
    assert increment.build_number == 8


def test_version_increment_prerelease_pattern_formats_next_release(client):
    user = create_user('release-prerelease-pattern-user')
    app_obj = Application(name='Prerelease Pattern Increment App')
    db.session.add(app_obj)
    db.session.flush()
    db.session.add_all([
        Version(application_id=app_obj.id, number='2.0.0', version_type='semver'),
        ApplicationMembership(
            user_id=user.id,
            application_id=app_obj.id,
            access_level=ACCESS_READ_WRITE,
        ),
    ])
    db.session.commit()
    login_as(client, user)

    create_response = client.post(f'/api/app/{app_obj.id}/increments', json={
        'name': 'Patch stable',
        'version_part': 'patch',
        'enable_prerelease': True,
        'prerelease_identifier': 'stable',
        'prerelease_pattern': 'space',
    })

    assert create_response.status_code == 201
    increment_payload = create_response.get_json()['increment']
    assert increment_payload['prerelease_pattern'] == 'space'
    assert increment_payload['next_release'] == '2.0.1 stable'

    update_response = client.patch(f'/api/app/{app_obj.id}/increments/{increment_payload["id"]}', json={
        'prerelease_identifier': 'unstable',
        'prerelease_pattern': 'parentheses',
    })

    assert update_response.status_code == 200
    updated_increment = update_response.get_json()['increment']
    assert updated_increment['prerelease_identifier'] == 'unstable'
    assert updated_increment['prerelease_pattern'] == 'parentheses'
    assert updated_increment['next_release'] == '2.0.1 (unstable)'

    release_response = client.post(
        f'/app/{app_obj.id}/update_version',
        headers={'X-API-Key': increment_payload['api_key']},
        json={'releasenotes': 'Parenthesized prerelease'},
    )

    assert release_response.status_code == 200
    assert release_response.get_json()['new_version'] == '2.0.1 (unstable)'
    assert db.session.get(VersionIncrement, increment_payload['id']).build_number is None

    next_response = client.post(
        f'/app/{app_obj.id}/update_version',
        headers={'X-API-Key': increment_payload['api_key']},
        json={'releasenotes': 'Next parenthesized prerelease'},
    )

    assert next_response.status_code == 200
    assert next_response.get_json()['new_version'] == '2.0.2 (unstable)'


def test_version_increment_build_zero_pattern_uses_named_build(client):
    user = create_user('release-build-zero-user')
    app_obj = Application(name='Named Build Increment App')
    db.session.add(app_obj)
    db.session.flush()
    db.session.add_all([
        Version(application_id=app_obj.id, number='1.0.1', version_type='semver'),
        ApplicationMembership(
            user_id=user.id,
            application_id=app_obj.id,
            access_level=ACCESS_READ_WRITE,
        ),
    ])
    db.session.commit()
    login_as(client, user)

    create_response = client.post(f'/api/app/{app_obj.id}/increments', json={
        'name': 'Patch named build',
        'version_part': 'patch',
        'enable_build': True,
        'build_number': 2,
        'build_pattern': 'dot_padded',
    })

    assert create_response.status_code == 201
    increment_payload = create_response.get_json()['increment']
    assert increment_payload['build_pattern'] == 'dot_padded'
    assert increment_payload['next_release'] == '1.0.2 Build 3'

    release_response = client.post(
        f'/app/{app_obj.id}/update_version',
        headers={'X-API-Key': increment_payload['api_key']},
        json={'releasenotes': 'Named build release'},
    )

    assert release_response.status_code == 200
    assert release_response.get_json()['new_version'] == '1.0.2 Build 3'
    increment = db.session.get(VersionIncrement, increment_payload['id'])
    assert increment.build_number == 3


def test_versioning_build_default_uses_release_count(client):
    user = create_user('versioning-build-user')
    app_obj = Application(name='Versioning Build Count App')
    db.session.add(app_obj)
    db.session.flush()
    db.session.add_all([
        Version(
            application_id=app_obj.id,
            number='0.1.0',
            version_type='semver',
            change_date=datetime(2026, 1, 1, 12, 0),
        ),
        Version(
            application_id=app_obj.id,
            number='0.2.0',
            version_type='semver',
            change_date=datetime(2026, 1, 2, 12, 0),
        ),
        Version(
            application_id=app_obj.id,
            number='1.0.0',
            version_type='semver',
            change_date=datetime(2026, 1, 3, 12, 0),
        ),
        ApplicationMembership(
            user_id=user.id,
            application_id=app_obj.id,
            access_level=ACCESS_READ_WRITE,
        ),
    ])
    db.session.commit()
    login_as(client, user)

    response = client.put(f'/app/{app_obj.id}/versioning', json={
        'enable_build': True,
    })

    assert response.status_code == 200
    payload = response.get_json()
    assert payload['latest_version']['number'] == '1.0.0.3'
    assert payload['latest_build_number'] == 3


def test_version_increment_keys_are_only_returned_to_owner(client):
    owner = create_user('release-owner')
    manager = create_user('release-manager')
    project = Project(name='Release Project', status='Draft')
    app_obj = Application(name='Manager Hidden Key App')
    app_obj.projects.append(project)
    db.session.add_all([project, app_obj])
    db.session.flush()
    db.session.add_all([
        Version(application_id=app_obj.id, number='2.0.0', version_type='semver'),
        ApplicationMembership(
            user_id=owner.id,
            application_id=app_obj.id,
            access_level=ACCESS_READ_WRITE,
        ),
        ProjectMembership(
            user_id=manager.id,
            project_id=project.id,
            project_role=PROJECT_ADMIN,
            access_level=ACCESS_READ_WRITE,
        ),
    ])
    db.session.commit()

    login_as(client, owner)
    create_response = client.post(f'/api/app/{app_obj.id}/increments', json={
        'name': 'Major CI',
        'version_part': 'major',
    })
    assert create_response.status_code == 201
    owner_key = create_response.get_json()['increment']['api_key']
    increment_id = create_response.get_json()['increment']['id']

    login_as(client, manager)
    manager_list_response = client.get(f'/api/app/{app_obj.id}/increments')
    assert manager_list_response.status_code == 200
    manager_increment = manager_list_response.get_json()[0]
    assert manager_increment['generated_by'] == owner.username
    assert manager_increment['api_key'] is None
    assert manager_increment['can_copy_key'] is False
    assert manager_increment['can_manage'] is True
    assert manager_increment['is_enabled'] is True

    regenerate_response = client.post(f'/api/app/{app_obj.id}/increments/{increment_id}/regenerate')
    assert regenerate_response.status_code == 200
    assert regenerate_response.get_json()['increment']['api_key'] is None

    login_as(client, owner)
    owner_list_response = client.get(f'/api/app/{app_obj.id}/increments')
    assert owner_list_response.status_code == 200
    regenerated_key = owner_list_response.get_json()[0]['api_key']
    assert regenerated_key.startswith('vmc_')
    assert regenerated_key != owner_key


def test_version_increment_enabled_state_is_managed_and_enforced(client):
    owner = create_user('toggle-owner')
    manager = create_user('toggle-manager')
    project = Project(name='Toggle Project', status='Draft')
    app_obj = Application(name='Toggle Increment App')
    app_obj.projects.append(project)
    db.session.add_all([project, app_obj])
    db.session.flush()
    db.session.add_all([
        Version(application_id=app_obj.id, number='3.4.5', version_type='semver'),
        ApplicationMembership(
            user_id=owner.id,
            application_id=app_obj.id,
            access_level=ACCESS_READ_WRITE,
        ),
        ProjectMembership(
            user_id=manager.id,
            project_id=project.id,
            project_role=PROJECT_ADMIN,
            access_level=ACCESS_READ_WRITE,
        ),
    ])
    db.session.commit()

    login_as(client, owner)
    create_response = client.post(f'/api/app/{app_obj.id}/increments', json={
        'name': 'Patch toggle',
        'version_part': 'patch',
    })
    assert create_response.status_code == 201
    increment_payload = create_response.get_json()['increment']
    increment_id = increment_payload['id']
    api_key = increment_payload['api_key']

    login_as(client, manager)
    disable_response = client.patch(f'/api/app/{app_obj.id}/increments/{increment_id}', json={
        'is_enabled': False,
    })
    assert disable_response.status_code == 200
    assert disable_response.get_json()['increment']['is_enabled'] is False

    update_response = client.post(
        f'/app/{app_obj.id}/update_version',
        headers={'X-API-Key': api_key},
        json={'releasenotes': 'Disabled release'},
    )
    assert update_response.status_code == 403
    assert update_response.get_json()['error'] == 'This release increment is disabled.'

    enable_response = client.patch(f'/api/app/{app_obj.id}/increments/{increment_id}', json={
        'is_enabled': True,
    })
    assert enable_response.status_code == 200
    assert enable_response.get_json()['increment']['is_enabled'] is True

    update_response = client.post(
        f'/app/{app_obj.id}/update_version',
        headers={'X-API-Key': api_key},
        json={'releasenotes': 'Enabled release'},
    )
    assert update_response.status_code == 200
    assert update_response.get_json()['new_version'] == '3.4.6'


def test_read_write_user_can_configure_and_check_deployment(client, monkeypatch):
    user = create_user('member')
    project = Project(name='Deployment Project', status='Draft')
    app_obj = Application(name='Deployment App')
    app_obj.projects.append(project)
    db.session.add_all([project, app_obj])
    db.session.flush()
    db.session.add_all([
        Version(application_id=app_obj.id, number='1.0.0'),
        ApplicationMembership(
            user_id=user.id,
            application_id=app_obj.id,
            access_level=ACCESS_READ_WRITE,
        ),
    ])
    db.session.commit()
    login_as(client, user)

    create_response = client.post(f'/api/application/{app_obj.id}/deployments', json={
        'name': 'Deployment App Production',
        'base_url': 'http://deployment.example.test',
    })

    assert create_response.status_code == 201
    deployment_id = create_response.get_json()['deployment']['id']

    class FakeResponse:
        def __init__(self, url):
            self.url = url

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def getcode(self):
            return 200

        def read(self, _limit):
            if self.url.endswith('/version'):
                return json.dumps({
                    'name': 'nginx',
                    'version': '1.4.12',
                    'environment': 'production',
                }).encode()
            if self.url.endswith('/health'):
                return json.dumps({
                    'status': 'ok',
                    'service': 'nginx',
                    'version': '1.4.12',
                }).encode()
            return b'nginx'

    monkeypatch.setattr('core.urlopen', lambda request_obj, timeout=8: FakeResponse(request_obj.full_url))

    check_response = client.post(f'/api/application_deployments/{deployment_id}/check')
    details_response = client.get(f'/content/application_details/{app_obj.id}')

    assert check_response.status_code == 200
    deployment = check_response.get_json()['deployment']
    assert deployment['health_status'] == 'healthy'
    assert deployment['deployment_type'] == 'production'
    assert deployment['version_response']['json']['version'] == '1.4.12'
    assert b'Deployments' in details_response.data
    assert b'Deployment App Production' in details_response.data


def test_read_only_user_cannot_configure_deployment(client):
    user = create_user('member')
    app_obj = Application(name='Read Only Deployment App')
    db.session.add(app_obj)
    db.session.flush()
    db.session.add_all([
        Version(application_id=app_obj.id, number='1.0.0'),
        ApplicationMembership(
            user_id=user.id,
            application_id=app_obj.id,
            access_level=ACCESS_VIEW_ONLY,
        ),
    ])
    db.session.commit()
    login_as(client, user)

    response = client.post(f'/api/application/{app_obj.id}/deployments', json={
        'name': 'Production',
        'deployment_type': 'production',
        'base_url': 'http://deployment.example.test',
    })

    assert response.status_code == 403
    assert ApplicationDeployment.query.count() == 0


def test_read_write_user_api_cannot_change_project_from_edit_modal(client):
    user = create_user('member')
    project = Project(name='Writable Project', status='Draft')
    app_obj = Application(name='Writable Modal App')
    app_obj.projects.append(project)
    db.session.add_all([project, app_obj])
    db.session.flush()
    db.session.add(ProjectMembership(
        user_id=user.id,
        project_id=project.id,
        project_role=PROJECT_USER,
        access_level=ACCESS_VIEW_ONLY,
    ))
    db.session.add(ApplicationMembership(
        user_id=user.id,
        application_id=app_obj.id,
        access_level=ACCESS_READ_WRITE,
    ))
    db.session.commit()
    login_as(client, user)

    response = client.get(f'/api/application/{app_obj.id}')

    assert response.status_code == 200
    assert response.get_json()['can_change_project'] is False


def test_super_admin_api_can_change_project_from_edit_modal(client):
    root = create_user('root', PLATFORM_SUPER_ADMIN)
    project = Project(name='Project A', status='Draft')
    app_obj = Application(name='System Admin Modal App')
    app_obj.projects.append(project)
    db.session.add_all([project, app_obj])
    db.session.commit()
    login_as(client, root)

    response = client.get(f'/api/application/{app_obj.id}')

    assert response.status_code == 200
    assert response.get_json()['can_change_project'] is True


def test_read_write_user_can_create_application_for_assigned_project(client):
    user = create_user('member')
    project = Project(name='Writable Project', status='Draft')
    db.session.add(project)
    db.session.commit()
    db.session.add(ProjectMembership(
        user_id=user.id,
        project_id=project.id,
        project_role=PROJECT_ADMIN,
        access_level=ACCESS_READ_WRITE,
    ))
    db.session.commit()
    login_as(client, user)

    response = client.post('/create_application', json={
        'name': 'Writable App',
        'link': '',
        'label': '',
        'project_ids': [project.id],
    })

    assert response.status_code == 201
    assert Application.query.filter_by(name='Writable App').one()


def test_create_application_sets_owner_and_on_call_from_the_dialog(client):
    manager = create_user('manager')
    outsider = create_user('outsider')
    project = Project(name='Owned Project', status='Draft')
    db.session.add(project)
    db.session.commit()
    db.session.add(ProjectMembership(user_id=manager.id, project_id=project.id, project_role=PROJECT_ADMIN, access_level=ACCESS_READ_WRITE))
    db.session.commit()
    login_as(client, manager)

    candidates = client.get(f'/api/projects/{project.id}/owner-candidates')
    assert candidates.status_code == 200
    body = candidates.get_json()
    assert body['me'] == manager.id
    ids = [person['id'] for person in body['candidates']]
    assert manager.id in ids and outsider.id not in ids

    refused = client.post('/create_application', json={
        'name': 'Owned App', 'project_ids': [project.id], 'owner_user_id': outsider.id,
    })
    assert refused.status_code == 400
    assert Application.query.filter_by(name='Owned App').first() is None

    created = client.post('/create_application', json={
        'name': 'Owned App', 'project_ids': [project.id],
        'owner_user_id': manager.id, 'oncall_contact': ' oncall@example.test ',
    })
    assert created.status_code == 201
    app_obj = Application.query.filter_by(name='Owned App').one()
    assert app_obj.owner_user_id == manager.id
    assert app_obj.oncall_contact == 'oncall@example.test'

    login_as(client, outsider)
    assert client.get(f'/api/projects/{project.id}/owner-candidates').status_code == 403


def test_read_write_user_can_edit_application_link_and_label(client):
    user = create_user('member')
    project = Project(name='Writable Project', status='Draft')
    app_obj = Application(name='Writable App', link='https://old.example.com', label='old')
    app_obj.projects.append(project)
    db.session.add_all([project, app_obj])
    db.session.flush()
    db.session.add(ProjectMembership(
        user_id=user.id,
        project_id=project.id,
        project_role=PROJECT_USER,
        access_level=ACCESS_VIEW_ONLY,
    ))
    db.session.add(ApplicationMembership(
        user_id=user.id,
        application_id=app_obj.id,
        access_level=ACCESS_READ_WRITE,
    ))
    db.session.commit()
    login_as(client, user)

    response = client.post(f'/edit_application/{app_obj.id}', json={
        'name': 'Writable App',
        'link': 'https://new.example.com',
        'label': 'new-label',
    })

    assert response.status_code == 200
    updated = db.session.get(Application, app_obj.id)
    assert updated.link == 'https://new.example.com'
    assert updated.label == 'new-label'
    assert updated.projects[0].id == project.id


def test_read_write_user_cannot_change_application_project(client):
    user = create_user('member')
    original_project = Project(name='Original Project', status='Draft')
    other_project = Project(name='Other Project', status='Draft')
    app_obj = Application(name='Writable App')
    app_obj.projects.append(original_project)
    db.session.add_all([original_project, other_project, app_obj])
    db.session.flush()
    db.session.add_all([
        ProjectMembership(
            user_id=user.id,
            project_id=original_project.id,
            project_role=PROJECT_USER,
            access_level=ACCESS_READ_WRITE,
        ),
        ProjectMembership(
            user_id=user.id,
            project_id=other_project.id,
            project_role=PROJECT_USER,
            access_level=ACCESS_READ_WRITE,
        ),
    ])
    db.session.commit()
    login_as(client, user)

    response = client.post(f'/edit_application/{app_obj.id}', json={
        'name': 'Writable App',
        'link': '',
        'label': '',
        'project_id': other_project.id,
    })

    assert response.status_code == 403
    assert db.session.get(Application, app_obj.id).projects[0].id == original_project.id


def test_project_and_application_data_include_access_codes(client):
    user = create_user('member')
    read_only_project = Project(name='Read Only Project', status='Draft')
    writable_project = Project(name='Writable Project', status='Draft')
    read_only_app = Application(name='Read Only App')
    writable_app = Application(name='Writable App')
    read_only_app.projects.append(read_only_project)
    writable_app.projects.append(writable_project)
    db.session.add_all([read_only_project, writable_project, read_only_app, writable_app])
    db.session.flush()
    db.session.add_all([
        Version(application_id=read_only_app.id, number='1.0.0'),
        Version(application_id=writable_app.id, number='1.0.0'),
        ProjectMembership(
            user_id=user.id,
            project_id=read_only_project.id,
            project_role=PROJECT_USER,
            access_level=ACCESS_VIEW_ONLY,
        ),
        ProjectMembership(
            user_id=user.id,
            project_id=writable_project.id,
            project_role=PROJECT_ADMIN,
            access_level=ACCESS_READ_WRITE,
        ),
        ApplicationMembership(
            user_id=user.id,
            application_id=read_only_app.id,
            access_level=ACCESS_VIEW_ONLY,
        ),
    ])
    db.session.commit()
    login_as(client, user)

    projects_response = client.get('/get_projects_data')
    applications_response = client.get('/get_applications_data')

    assert projects_response.status_code == 200
    assert applications_response.status_code == 200
    project_access = {item['name']: item for item in projects_response.get_json()['projects']}
    application_access = {item['name']: item for item in applications_response.get_json()}
    assert project_access['Read Only Project']['access_code'] == 'RO'
    assert project_access['Read Only Project']['can_edit'] is False
    assert project_access['Writable Project']['access_code'] == 'RW'
    assert project_access['Writable Project']['can_edit'] is True
    assert application_access['Read Only App']['access_code'] == 'RO'
    assert application_access['Read Only App']['can_edit'] is False
    assert application_access['Writable App']['access_code'] == 'RW'
    assert application_access['Writable App']['can_edit'] is True


def test_user_can_have_different_application_access_in_same_project(client):
    user = create_user('member')
    project = Project(name='Mixed Access Project', status='Draft')
    read_only_app = Application(name='Mixed Read Only App')
    writable_app = Application(name='Mixed Writable App')
    read_only_app.projects.append(project)
    writable_app.projects.append(project)
    db.session.add_all([project, read_only_app, writable_app])
    db.session.flush()
    db.session.add_all([
        Version(application_id=read_only_app.id, number='1.0.0'),
        Version(application_id=writable_app.id, number='1.0.0'),
        ProjectMembership(
            user_id=user.id,
            project_id=project.id,
            project_role=PROJECT_USER,
            access_level=ACCESS_VIEW_ONLY,
        ),
        ApplicationMembership(
            user_id=user.id,
            application_id=read_only_app.id,
            access_level=ACCESS_VIEW_ONLY,
        ),
        ApplicationMembership(
            user_id=user.id,
            application_id=writable_app.id,
            access_level=ACCESS_READ_WRITE,
        ),
    ])
    db.session.commit()
    login_as(client, user)

    applications_response = client.get('/get_applications_data')
    edit_read_only_response = client.post(f'/edit_application/{read_only_app.id}', json={
        'name': 'Mixed Read Only App',
        'link': 'https://readonly.example.com',
        'label': 'ro',
    })
    edit_writable_response = client.post(f'/edit_application/{writable_app.id}', json={
        'name': 'Mixed Writable App',
        'link': 'https://rw.example.com',
        'label': 'rw',
    })

    assert applications_response.status_code == 200
    app_access = {item['name']: item for item in applications_response.get_json()}
    assert app_access['Mixed Read Only App']['access_code'] == 'RO'
    assert app_access['Mixed Read Only App']['can_edit'] is False
    assert app_access['Mixed Writable App']['access_code'] == 'RW'
    assert app_access['Mixed Writable App']['can_edit'] is True
    assert edit_read_only_response.status_code == 403
    assert edit_writable_response.status_code == 200
    assert db.session.get(Application, writable_app.id).link == 'https://rw.example.com'


def test_bulk_application_membership_assignment_supports_mixed_access(client):
    supervisor = create_user('supervisor', PLATFORM_ADMIN)
    target = create_user('member')
    project = Project(name='Bulk Mixed Project', status='Draft')
    read_only_app = Application(name='Bulk Read Only App')
    writable_app = Application(name='Bulk Writable App')
    read_only_app.projects.append(project)
    writable_app.projects.append(project)
    db.session.add_all([project, read_only_app, writable_app])
    db.session.flush()
    db.session.add(ProjectMembership(
        user_id=supervisor.id,
        project_id=project.id,
        project_role=PROJECT_ADMIN,
        access_level=ACCESS_READ_WRITE,
    ))
    db.session.commit()
    login_as(client, supervisor)

    response = client.post('/api/application_memberships/bulk', json={
        'project_id': project.id,
        'user_ids': [target.id],
        'applications': [
            {'application_id': read_only_app.id, 'access_level': ACCESS_VIEW_ONLY},
            {'application_id': writable_app.id, 'access_level': ACCESS_READ_WRITE},
        ],
    })

    assert response.status_code == 200
    project_membership = ProjectMembership.query.filter_by(user_id=target.id, project_id=project.id).one()
    read_only_membership = ApplicationMembership.query.filter_by(user_id=target.id, application_id=read_only_app.id).one()
    writable_membership = ApplicationMembership.query.filter_by(user_id=target.id, application_id=writable_app.id).one()
    assert project_membership.project_role == PROJECT_USER
    assert project_membership.access_level == ACCESS_VIEW_ONLY
    assert read_only_membership.access_level == ACCESS_VIEW_ONLY
    assert writable_membership.access_level == ACCESS_READ_WRITE


def test_admin_can_create_update_and_delete_application_membership(client):
    admin = create_user('admin', PLATFORM_ADMIN)
    target = create_user('operator')
    project = Project(name='Single Application Access Project', status='Draft')
    app_obj = Application(name='Single Access App')
    app_obj.projects.append(project)
    db.session.add_all([project, app_obj])
    db.session.commit()
    login_as(client, admin)

    create_response = client.post('/api/application_memberships', json={
        'user_id': target.id,
        'project_id': project.id,
        'application_id': app_obj.id,
        'access_level': ACCESS_VIEW_ONLY,
    })

    assert create_response.status_code == 201
    membership = ApplicationMembership.query.filter_by(user_id=target.id, application_id=app_obj.id).one()
    assert membership.access_level == ACCESS_VIEW_ONLY

    update_response = client.put(f'/api/application_memberships/{membership.id}', json={
        'project_id': project.id,
        'access_level': ACCESS_READ_WRITE,
    })

    assert update_response.status_code == 200
    assert db.session.get(ApplicationMembership, membership.id).access_level == ACCESS_READ_WRITE

    delete_response = client.delete(f'/api/application_memberships/{membership.id}')

    assert delete_response.status_code == 200
    assert db.session.get(ApplicationMembership, membership.id) is None


def test_project_admin_can_create_application_membership_for_own_project(client):
    actor = create_user('project-admin')
    target = create_user('operator')
    project = Project(name='Delegated Application Access Project', status='Draft')
    app_obj = Application(name='Delegated Access App')
    app_obj.projects.append(project)
    db.session.add_all([project, app_obj])
    db.session.flush()
    db.session.add(ProjectMembership(
        user_id=actor.id,
        project_id=project.id,
        project_role=PROJECT_ADMIN,
        access_level=ACCESS_READ_WRITE,
    ))
    db.session.commit()
    login_as(client, actor)

    response = client.post('/api/application_memberships', json={
        'user_id': target.id,
        'project_id': project.id,
        'application_id': app_obj.id,
        'access_level': ACCESS_NO_ACCESS,
    })

    assert response.status_code == 201
    membership = ApplicationMembership.query.filter_by(user_id=target.id, application_id=app_obj.id).one()
    assert membership.access_level == ACCESS_NO_ACCESS


def test_admin_can_disable_user_and_details_show_status(client):
    root = create_user('root', PLATFORM_SUPER_ADMIN)
    target = create_user('member')
    login_as(client, root)

    status_response = client.put(f'/api/users/{target.id}/status', json={'is_active': False})
    details_response = client.get(f'/api/users/{target.id}')

    assert status_response.status_code == 200
    assert details_response.status_code == 200
    assert db.session.get(User, target.id).is_active is False
    assert status_response.get_json()['status'] == 'Disabled'
    assert details_response.get_json()['status'] == 'Disabled'


def test_user_project_details_are_plain_access_without_project_edit(client):
    user = create_user('member')
    project = Project(name='Read Only Project', status='Draft')
    db.session.add(project)
    db.session.commit()
    db.session.add(ProjectMembership(
        user_id=user.id,
        project_id=project.id,
        project_role=PROJECT_USER,
        access_level=ACCESS_VIEW_ONLY,
    ))
    db.session.commit()
    login_as(client, user)

    response = client.get(f'/project/{project.id}')

    assert response.status_code == 200
    project_data = response.get_json()
    assert project_data['access_label'] == 'View only'
    assert project_data['access_code'] == 'RO'
    assert project_data['can_edit'] is False


def test_enabled_user_can_create_project_and_is_auto_assigned_manager(client):
    user = create_user('builder')
    user.can_create_projects = True
    db.session.commit()
    login_as(client, user)

    response = client.post('/create_project', json={
        'name': 'Builder Created Project',
        'description': '',
        'source_link': '',
        'status': 'Draft',
        'applications': [],
    })

    assert response.status_code == 201
    project = Project.query.filter_by(name='Builder Created Project').one()
    membership = ProjectMembership.query.filter_by(user_id=user.id, project_id=project.id).one()
    assert membership.project_role == PROJECT_ADMIN
    assert membership.access_level == ACCESS_READ_WRITE


def test_create_project_takes_a_start_date(client):
    user = create_user('builder')
    user.can_create_projects = True
    db.session.commit()
    login_as(client, user)

    bad = client.post('/create_project', json={'name': 'Dated', 'status': 'Draft', 'start_date': '31/01/2026'})
    assert bad.status_code == 400
    response = client.post('/create_project', json={'name': 'Dated', 'status': 'Draft', 'start_date': '2026-01-31'})
    assert response.status_code == 201
    project = Project.query.filter_by(name='Dated').one()
    assert project.start_date.date().isoformat() == '2026-01-31'


def test_project_creator_manager_can_edit_and_delete_assigned_project(client):
    user = create_user('builder')
    user.can_create_projects = True
    project = Project(name='Managed Project', status='Draft')
    db.session.add(project)
    db.session.commit()
    db.session.add(ProjectMembership(
        user_id=user.id,
        project_id=project.id,
        project_role=PROJECT_ADMIN,
        access_level=ACCESS_READ_WRITE,
    ))
    db.session.commit()
    login_as(client, user)

    edit_response = client.post(f'/edit_project/{project.id}', json={
        'name': 'Manager Renamed Project',
        'description': 'Updated',
        'source_link': '',
        'status': 'In Progress',
    })
    delete_response = client.delete(f'/delete_project/{project.id}')

    assert edit_response.status_code == 200
    assert delete_response.status_code == 200
    assert db.session.get(Project, project.id) is None


def test_admin_has_platform_wide_rw_access_to_applications(client):
    admin = create_user('admin', PLATFORM_ADMIN)
    project = Project(name='Admin Project', status='Draft')
    app_obj = Application(name='Admin App')
    app_obj.projects.append(project)
    db.session.add_all([project, app_obj])
    db.session.flush()
    db.session.add_all([
        Version(application_id=app_obj.id, number='1.0.0'),
    ])
    db.session.commit()
    login_as(client, admin)

    applications_response = client.get('/get_applications_data')
    details_response = client.get(f'/content/application_details/{app_obj.id}')
    project_response = client.get('/get_projects_data')

    assert applications_response.status_code == 200
    assert details_response.status_code == 200
    assert project_response.status_code == 200
    app_data = applications_response.get_json()[0]
    project_data = project_response.get_json()['projects'][0]
    assert app_data['access_code'] == 'RW'
    assert app_data['can_edit'] is True
    assert project_data['access_code'] == 'RW'
    assert project_data['can_edit'] is True
    assert b'Access level:</strong> Can change' in details_response.data
    assert f'openEditAppModal({app_obj.id})'.encode() in details_response.data
    assert f'deleteApplication({app_obj.id})'.encode() in details_response.data


def test_operator_can_have_different_application_access_within_same_project(client):
    root = create_user('root', PLATFORM_SUPER_ADMIN)
    operator = create_user('operator')
    project = Project(name='Mixed Access Project', status='Draft')
    app_ro = Application(name='Read Only App')
    app_rw = Application(name='Read Write App')
    app_none = Application(name='Hidden App')
    app_ro.projects.append(project)
    app_rw.projects.append(project)
    app_none.projects.append(project)
    db.session.add_all([project, app_ro, app_rw, app_none])
    db.session.commit()
    login_as(client, root)

    response = client.post('/api/application_memberships/bulk', json={
        'project_id': project.id,
        'project_role': PROJECT_USER,
        'user_ids': [operator.id],
        'applications': [
            {'application_id': app_ro.id, 'access_level': ACCESS_VIEW_ONLY},
            {'application_id': app_rw.id, 'access_level': ACCESS_READ_WRITE},
            {'application_id': app_none.id, 'access_level': 'no_access'},
        ],
    })

    assert response.status_code == 200
    project_membership = ProjectMembership.query.filter_by(user_id=operator.id, project_id=project.id).one()
    assert project_membership.project_role == PROJECT_USER
    assert project_membership.access_level == ACCESS_VIEW_ONLY

    memberships = {
        membership.application_id: membership.access_level
        for membership in ApplicationMembership.query.filter_by(user_id=operator.id).all()
    }
    assert memberships[app_ro.id] == ACCESS_VIEW_ONLY
    assert memberships[app_rw.id] == ACCESS_READ_WRITE
    assert memberships[app_none.id] == 'no_access'


def test_operator_only_sees_applications_with_explicit_access_inside_project(client):
    root = create_user('root', PLATFORM_SUPER_ADMIN)
    operator = create_user('operator')
    project = Project(name='Operator Project', status='Draft')
    visible_app = Application(name='Visible App')
    hidden_app = Application(name='Hidden App')
    visible_app.projects.append(project)
    hidden_app.projects.append(project)
    db.session.add_all([project, visible_app, hidden_app])
    db.session.flush()
    db.session.add_all([
        Version(application_id=visible_app.id, number='1.0.0'),
        Version(application_id=hidden_app.id, number='1.0.0'),
    ])
    db.session.commit()
    login_as(client, root)

    assignment_response = client.post('/api/application_memberships/bulk', json={
        'project_id': project.id,
        'project_role': PROJECT_USER,
        'user_ids': [operator.id],
        'applications': [
            {'application_id': visible_app.id, 'access_level': ACCESS_VIEW_ONLY},
            {'application_id': hidden_app.id, 'access_level': 'no_access'},
        ],
    })

    assert assignment_response.status_code == 200

    login_as(client, operator)
    applications_response = client.get('/get_applications_data')
    visible_details = client.get(f'/content/application_details/{visible_app.id}')
    hidden_details = client.get(f'/content/application_details/{hidden_app.id}')

    assert applications_response.status_code == 200
    assert [item['name'] for item in applications_response.get_json()] == ['Visible App']
    assert visible_details.status_code == 200
    assert hidden_details.status_code == 403


def test_admin_cannot_be_assigned_to_project_membership(client):
    root = create_user('root', PLATFORM_ADMIN)
    admin = create_user('other-admin', PLATFORM_ADMIN)
    project = Project(name='Admin Project', status='Draft')
    db.session.add(project)
    db.session.commit()
    login_as(client, root)

    response = client.post('/api/project_memberships', json={
        'user_id': admin.id,
        'project_id': project.id,
        'project_role': PROJECT_USER,
        'access_level': ACCESS_VIEW_ONLY,
    })

    assert response.status_code == 400
    assert ProjectMembership.query.filter_by(user_id=admin.id, project_id=project.id).first() is None


def test_manager_can_manage_memberships_in_assigned_project(client):
    manager = create_user('manager')
    target = create_user('member')
    project = Project(name='Managed Project', status='Draft')
    db.session.add(project)
    db.session.commit()
    db.session.add(ProjectMembership(
        user_id=manager.id,
        project_id=project.id,
        project_role=PROJECT_ADMIN,
        access_level=ACCESS_READ_WRITE,
    ))
    db.session.commit()
    login_as(client, manager)

    response = client.post('/api/project_memberships', json={
        'user_id': target.id,
        'project_id': project.id,
        'project_role': PROJECT_USER,
        'access_level': ACCESS_READ_WRITE,
    })

    assert response.status_code == 201
    membership = ProjectMembership.query.filter_by(user_id=target.id, project_id=project.id).one()
    assert membership.project_role == PROJECT_USER
    assert membership.access_level == ACCESS_VIEW_ONLY


def test_overview_routes_require_login(client):
    for path in ('/overview', '/content/overview', '/api/overview'):
        response = client.get(path)
        assert response.status_code in (302, 401)


def test_overview_reports_releases_and_environment_drift(client):
    admin = create_user('admin', PLATFORM_ADMIN)
    app_obj = Application(name='Drift App')
    db.session.add(app_obj)
    db.session.flush()
    now = utc_now()
    db.session.add_all([
        Version(application_id=app_obj.id, number='1.2.0', change_date=now - timedelta(days=1)),
        Version(application_id=app_obj.id, number='1.3.0', change_date=now),
        ApplicationDeployment(application_id=app_obj.id, name='Prod', deployment_type='production',
                              base_url='https://prod.example.test', version_response='{"version": "1.2.0"}',
                              health_status='healthy', last_checked_at=now),
        ApplicationDeployment(application_id=app_obj.id, name='Staging', deployment_type='staging',
                              base_url='https://staging.example.test', version_response='1.3.0',
                              health_status='reachable', last_checked_at=now),
        ApplicationDeployment(application_id=app_obj.id, name='QA', deployment_type='qa',
                              base_url='https://qa.example.test', version_response='',
                              health_status='unhealthy', last_checked_at=now),
    ])
    db.session.commit()
    login_as(client, admin)

    data = client.get('/api/overview').get_json()

    assert data['stats']['releases_this_week'] == 2
    assert data['stats']['deployments_total'] == 3
    assert data['stats']['deployments_healthy'] == 2
    assert data['stats']['deployments_down'] == 1
    assert data['stats']['environments_behind'] == 1
    assert data['recent_releases'][0]['version'] == '1.3.0'
    assert data['recent_releases'][0]['previous'] == '1.2.0'
    assert data['recent_releases'][0]['segment'] == 'minor'
    row = data['drift']['rows'][0]
    assert [(dep['type'], dep['state']) for dep in row['deployments']] == [
        ('testing', 'down'), ('staging', 'current'), ('production', 'behind')]
    assert (row['current'], row['total'], row['worst']) == (1, 3, 'down')
    assert data['drift']['drifting'] == 1


def test_overview_drift_lists_every_deployment_of_one_environment(client):
    admin = create_user('admin', PLATFORM_ADMIN)
    current_app = Application(name='Aaa current')
    regions = Application(name='Zzz regions')
    db.session.add_all([current_app, regions])
    db.session.flush()
    now = utc_now()
    db.session.add_all([
        Version(application_id=current_app.id, number='1.0.0', change_date=now),
        ApplicationDeployment(application_id=current_app.id, name='Prod', deployment_type='production',
                              base_url='https://a.example.test', version_response='1.0.0', health_status='healthy', last_checked_at=now),
        Version(application_id=regions.id, number='2.1.0', change_date=now),
        ApplicationDeployment(application_id=regions.id, name='prod-us', deployment_type='production',
                              base_url='https://us.example.test', version_response='2.1.0', health_status='healthy', last_checked_at=now),
        ApplicationDeployment(application_id=regions.id, name='prod-eu', deployment_type='production',
                              base_url='https://eu.example.test', version_response='2.0.0', health_status='healthy', last_checked_at=now),
    ])
    db.session.commit()
    login_as(client, admin)

    rows = client.get('/api/overview').get_json()['drift']['rows']

    # Drifting applications come first, and both production deployments are listed.
    assert [row['application_name'] for row in rows] == ['Zzz regions', 'Aaa current']
    assert [(dep['name'], dep['state'], dep['version']) for dep in rows[0]['deployments']] == [
        ('prod-eu', 'behind', '2.0.0'), ('prod-us', 'current', '2.1.0')]


def test_overview_heatmap_periods(client):
    admin = create_user('admin', PLATFORM_ADMIN)
    app_obj = Application(name='Heat')
    db.session.add(app_obj)
    db.session.flush()
    now = utc_now()
    for days_ago in (0, 1, 40, 200):
        db.session.add(Version(application_id=app_obj.id, number=f'1.0.{days_ago}', change_date=now - timedelta(days=days_ago)))
    db.session.commit()
    login_as(client, admin)

    default = client.get('/api/overview').get_json()['heatmap']
    assert (default['days'], default['bucket_days'], default['rows'][0]['total']) == (90, 1, 3)

    month = client.get('/api/overview/heatmap?days=30').get_json()
    assert (month['days'], month['buckets'], month['rows'][0]['total']) == (30, 30, 2)

    year = client.get('/api/overview/heatmap?days=365').get_json()
    assert (year['bucket_days'], year['buckets'], year['rows'][0]['total']) == (7, 53, 4)

    today = now.date()
    custom = client.get(f'/api/overview/heatmap?from={(today - timedelta(days=45)).isoformat()}&to={(today - timedelta(days=30)).isoformat()}').get_json()
    assert (custom['days'], custom['rows'][0]['total']) == (16, 1)

    assert client.get('/api/overview/heatmap?days=7').status_code == 400
    assert client.get('/api/overview/heatmap?from=2026-05-01&to=2026-04-01').status_code == 400
    assert client.get('/api/overview/heatmap?from=2020-01-01&to=2026-01-01').status_code == 400
    assert client.get('/api/overview?days=13').status_code == 400


def test_overview_only_includes_visible_applications(client):
    member = create_user('member')
    hidden = Application(name='Hidden App')
    db.session.add(hidden)
    db.session.flush()
    db.session.add(Version(application_id=hidden.id, number='9.9.9'))
    db.session.commit()
    login_as(client, member)

    data = client.get('/api/overview').get_json()

    assert data['application_count'] == 0
    assert data['recent_releases'] == []
    assert data['drift']['rows'] == []
    assert client.get('/content/overview').status_code == 200


def make_release_app(name, access_level=ACCESS_READ_WRITE, number='1.2.3'):
    user = create_user(name.lower().replace(' ', '-') + '-user')
    app_obj = Application(name=name)
    db.session.add(app_obj)
    db.session.flush()
    db.session.add_all([
        Version(application_id=app_obj.id, number=number, version_type='semver', change_date=utc_now() - timedelta(days=1)),
        ApplicationMembership(user_id=user.id, application_id=app_obj.id, access_level=access_level),
    ])
    db.session.commit()
    return user, app_obj


def test_release_button_is_gone_and_old_web_release_routes_are_removed(client):
    user, app_obj = make_release_app('No Button App')
    login_as(client, user)
    page = client.get(f'/content/application_details/{app_obj.id}').get_data(as_text=True)
    assert 'data-vm-release-button' not in page
    assert 'data-vm-manual-version' not in page
    assert client.post(f'/api/app/{app_obj.id}/versions', json={'segment': 'patch'}).status_code in (404, 405)
    assert client.get(f'/api/app/{app_obj.id}/preview-bump?segment=patch').status_code == 404


def test_platform_admin_sets_version_by_hand_with_password(client):
    _, app_obj = make_release_app('Manual Version App')
    admin = create_user('manual-admin', role=PLATFORM_ADMIN)
    login_as(client, admin)
    assert 'data-vm-manual-version' in client.get(f'/content/application_details/{app_obj.id}').get_data(as_text=True)

    url = f'/api/app/{app_obj.id}/versions/manual'
    wrong = client.post(url, json={'version': '2.0.0', 'password': 'wrong'})
    assert wrong.status_code == 403
    assert client.post(url, json={'version': 'not a version', 'password': 'password'}).status_code == 400
    assert client.post(url, json={'version': '1.2.3', 'password': 'password'}).status_code == 409
    assert Version.query.filter_by(application_id=app_obj.id).count() == 1

    created = client.post(url, json={'version': '2.0.0', 'notes': 'Repair after a broken pipeline', 'password': 'password'})
    assert created.status_code == 201
    assert created.get_json()['from'] == '1.2.3'
    assert created.get_json()['version'] == '2.0.0'
    version = Version.query.filter_by(application_id=app_obj.id, number='2.0.0').one()
    assert version.source == 'Manual'
    assert version.notes == 'Repair after a broken pipeline'


def test_only_platform_admins_can_set_a_version_by_hand(client):
    user, app_obj = make_release_app('Writer Only App')
    login_as(client, user)
    response = client.post(f'/api/app/{app_obj.id}/versions/manual', json={'version': '9.9.9', 'password': 'password'})
    assert response.status_code == 403
    assert Version.query.filter_by(application_id=app_obj.id, number='9.9.9').first() is None


def test_ci_release_records_actor_and_source(client):
    user, app_obj = make_release_app('CI App')
    login_as(client, user)
    increment = client.post(f'/api/app/{app_obj.id}/increments', json={'name': 'CI', 'version_part': 'patch'}).get_json()['increment']
    ci = client.post(f'/app/{app_obj.id}/update_version', headers={'X-API-Key': increment['api_key']}, json={})
    assert ci.status_code == 200
    version = Version.query.filter_by(number=ci.get_json()['new_version']).one()
    assert version.actor_username == user.username
    assert version.source == 'API · CI'


def test_project_webhook_settings_validate_url(client):
    admin = create_user('hook-admin', PLATFORM_ADMIN)
    project = Project(name='Hook Project', status='Draft')
    db.session.add(project)
    db.session.commit()
    login_as(client, admin)

    assert client.put(f'/api/projects/{project.id}/release-settings', json={'webhook_url': 'ftp://nope'}).status_code == 400
    saved = client.put(f'/api/projects/{project.id}/release-settings', json={
        'webhook_url': 'https://hooks.example.com/abc',
        'webhook_events': ['release', 'bogus'],
    }).get_json()
    assert saved['webhook_url'] == 'https://hooks.example.com/abc'
    assert saved['webhook_events'] == ['release']

    member = create_user('hook-member')
    login_as(client, member)
    assert client.get(f'/api/projects/{project.id}/release-settings').status_code == 403


def test_release_notes_are_drafted_from_commits(client):
    from main import release_notes_from_payload
    notes = release_notes_from_payload({'git': {'commits': [
        'Add search to the palette',
        {'message': 'Fix drift matrix\n\nlong body', 'sha': 'abcdef1234'},
        'Merge branch main',
        'Add search to the palette',
    ]}})
    assert notes == '- Add search to the palette\n- Fix drift matrix (abcdef1)'
    assert release_notes_from_payload({'release_notes': 'Explicit', 'commits': ['x']}) == 'Explicit'


def test_version_badge_is_private_until_enabled(client):
    user, app_obj = make_release_app('Badge App', number='3.4.5')

    private = client.get(f'/badge/{app_obj.id}.svg')
    assert private.status_code == 200
    assert private.headers['Content-Type'].startswith('image/svg+xml')
    assert b'unknown' in private.data and b'3.4.5' not in private.data
    assert b'unknown' in client.get('/badge/99999.svg').data

    login_as(client, user)
    assert client.put(f'/api/app/{app_obj.id}/badge', json={'public': True}).get_json() == {'public': True}
    client.get('/logout')

    public = client.get(f'/badge/{app_obj.id}.svg')
    assert b'3.4.5' in public.data
    assert b'Badge App' not in public.data
    assert public.headers['Cache-Control'] == 'public, max-age=300'
    assert b'<script' not in client.get(f'/badge/{app_obj.id}.svg?label=<script>').data


def test_admin_sets_base_url_used_in_api_and_templates(client):
    admin = create_user('admin', PLATFORM_ADMIN)
    app_obj = Application(name='URL App')
    db.session.add(app_obj)
    db.session.commit()
    login_as(client, admin)

    default = client.get('/api/system/settings').get_json()
    assert default['base_url'] == ''
    assert default['effective_base_url'] == 'http://localhost'

    saved = client.put('/api/system/settings', json={'base_url': ' https://vm.example.com/ '})
    assert saved.status_code == 200
    assert saved.get_json()['base_url'] == 'https://vm.example.com'

    urls = client.get(f'/api/application/{app_obj.id}').get_json()['urls']
    assert urls['update_version'] == f'https://vm.example.com/app/{app_obj.id}/update_version'
    assert urls['badge'] == f'https://vm.example.com/badge/{app_obj.id}.svg'

    shell = client.get('/applications').data
    assert b'data-base-url="https://vm.example.com"' in shell
    details = client.get(f'/content/application_details/{app_obj.id}').data
    assert b'"baseUrl": "https://vm.example.com"' in details
    guide = client.get('/content/guide').data
    assert b'POST https://vm.example.com/app/' in guide

    cleared = client.put('/api/system/settings', json={'base_url': ''}).get_json()
    assert cleared['base_url'] == '' and cleared['effective_base_url'] == 'http://localhost'


def test_base_url_rejects_invalid_values_and_non_admins(client):
    admin = create_user('admin', PLATFORM_ADMIN)
    user = create_user('regular')
    login_as(client, admin)
    for bad in ['vm.example.com', 'ftp://vm.example.com', 'https://vm.example.com/?a=1']:
        assert client.put('/api/system/settings', json={'base_url': bad}).status_code == 400
    login_as(client, user)
    assert client.get('/api/system/settings').status_code == 200
    assert client.put('/api/system/settings', json={'base_url': 'https://x.example.com'}).status_code == 403


def test_deployment_environment_chosen_by_hand_is_kept(client):
    from core import deployment_type_from_version_response, PLATFORM_ADMIN
    staging_answer = json.dumps({'version': '1.0.0', 'environment': 'staging'})
    assert deployment_type_from_version_response(staging_answer, 'other') == 'staging'
    assert deployment_type_from_version_response(staging_answer, 'production') == 'production'
    assert deployment_type_from_version_response('{"version": "1.0.0"}', 'other') == 'other'

    admin = create_user('envadmin', PLATFORM_ADMIN)
    app_obj = Application(name='Environment Choice App')
    db.session.add(app_obj)
    db.session.commit()
    login_as(client, admin)

    created = client.post(f'/api/application/{app_obj.id}/deployments', json={
        'name': 'EU', 'base_url': 'https://eu.example.test', 'deployment_type': 'qa',
    })
    assert created.status_code == 201
    deployment = created.get_json()['deployment']
    assert deployment['deployment_type'] == 'testing'

    renamed = client.put(f"/api/application_deployments/{deployment['id']}", json={
        'name': 'EU QA', 'base_url': 'https://eu.example.test',
    })
    assert renamed.get_json()['deployment']['deployment_type'] == 'testing'

    changed = client.put(f"/api/application_deployments/{deployment['id']}", json={
        'name': 'EU QA', 'base_url': 'https://eu.example.test', 'deployment_type': 'staging',
    })
    assert changed.get_json()['deployment']['deployment_type'] == 'staging'


def test_overview_modules_can_be_switched_off(client):
    user = create_user('modules-user')
    login_as(client, user)

    assert client.get('/api/me').get_json()['overview_hidden'] == []
    totals = client.get('/api/overview').get_json()['totals']
    assert set(totals) == {'projects', 'applications', 'deployments', 'releases'}
    page = client.get('/content/overview').get_data(as_text=True)
    assert 'id="overviewTotals"' in page
    assert 'data-overview-toggle="heatmap" checked' in page

    response = client.put('/api/me', json={'overview_hidden': ['heatmap', 'drift', 'drift']})
    assert response.status_code == 200
    assert response.get_json()['overview_hidden'] == ['drift', 'heatmap']
    page = client.get('/content/overview').get_data(as_text=True)
    assert 'data-overview-module="heatmap" hidden' in page
    assert 'data-overview-module="stats" hidden' not in page
    assert 'id="overviewNone" hidden' in page

    assert client.put('/api/me', json={'overview_hidden': ['nope']}).status_code == 400
    assert client.put('/api/me', json={'overview_hidden': 'heatmap'}).status_code == 400

    # Saving another preference keeps the hidden cards.
    client.put('/api/me', json={'table_density': 'compact'})
    assert client.get('/api/me').get_json()['overview_hidden'] == ['drift', 'heatmap']

    settings = client.get('/content/settings').get_data(as_text=True)
    assert 'data-settings-module="feed"' in settings
    assert 'data-settings-module="promotion"' not in settings

    client.put('/api/me', json={'overview_hidden': []})
    assert client.get('/api/me').get_json()['overview_hidden'] == []


def test_application_names_come_with_their_project(client):
    from core import PLATFORM_ADMIN
    admin = create_user('project-label-admin', PLATFORM_ADMIN)
    project = Project(name='Payments', status='Draft')
    app_obj = Application(name='ledger-api')
    loose = Application(name='no-project-app')
    app_obj.projects.append(project)
    db.session.add_all([project, app_obj, loose])
    db.session.commit()
    login_as(client, admin)

    rows = {row['name']: row for row in client.get('/get_applications_data').get_json()}
    assert rows['ledger-api']['project_name'] == 'Payments'
    assert rows['no-project-app']['project_name'] is None

    overview = client.get('/api/overview').get_json()
    assert overview['app_projects'][str(app_obj.id)] == 'Payments'

    page = client.get(f'/content/application_details/{app_obj.id}').get_data(as_text=True)
    # The project now sits in the breadcrumb above the application name.
    assert 'class="vm-crumbs vm-app-meta-crumbs"' in page and 'data-i18n-skip>Payments</a>' in page


def test_admin_manages_project_status_sets(client):
    from core import PLATFORM_ADMIN
    admin = create_user('status-admin', PLATFORM_ADMIN)
    project = Project(name='Status Project', status='In Progress')
    db.session.add(project)
    db.session.commit()
    login_as(client, admin)

    sets = client.get('/api/system/project-statuses').get_json()['sets']
    assert [item['key'] for item in sets] == ['standard']
    standard = sets[0]
    assert [item['name'] for item in standard['statuses']] == ['Draft', 'Planned', 'In Progress', 'Completed']
    assert next(item for item in standard['statuses'] if item['name'] == 'In Progress')['projects'] == 1
    std = {'key': 'standard', 'name': 'Standard', 'statuses': [
        {'name': item['name'], 'color': item['color'], 'previous': item['name']} for item in standard['statuses']]}

    def put(*extra):
        return client.put('/api/system/project-statuses', json={'sets': [std, *extra]})

    # The Standard set keeps its statuses: no removing, renaming or adding.
    bad = dict(std, statuses=std['statuses'][:1])
    assert 'default status' in client.put('/api/system/project-statuses', json={'sets': [bad]}).get_json()['error']
    renamed = dict(std, statuses=[dict(item, name='Building') if item['name'] == 'In Progress' else item for item in std['statuses']])
    assert 'keeps its name' in client.put('/api/system/project-statuses', json={'sets': [renamed]}).get_json()['error']
    added = dict(std, statuses=std['statuses'] + [{'name': 'On hold', 'color': '#c98a12'}])
    assert client.put('/api/system/project-statuses', json={'sets': [added]}).status_code == 400
    assert client.put('/api/system/project-statuses', json={'sets': []}).status_code == 400

    # A set of your own, picked when the project is created.
    response = put({'name': 'Research', 'statuses': [{'name': 'Idea', 'color': '#6c7ae0'}, {'name': 'On hold', 'color': '#c98a12'}]})
    assert response.status_code == 200
    research = response.get_json()['sets'][1]
    assert research['name'] == 'Research' and research['default'] is False
    key = research['key']
    assert client.post('/create_project', json={'name': 'Wrong set', 'status_set': key, 'status': 'Draft'}).status_code == 400
    assert client.post('/create_project', json={'name': 'No set', 'status_set': 'nope', 'status': 'Draft'}).status_code == 400
    assert client.post('/create_project', json={'name': 'Lab', 'status_set': key, 'status': 'On hold'}).status_code == 201
    lab = Project.query.filter_by(name='Lab').one()
    assert lab.status_set == key

    # Renaming a status renames it on that set's projects only; used statuses and sets stay.
    keep = {'key': key, 'name': 'Research', 'statuses': [{'name': 'Idea', 'color': '#6c7ae0', 'previous': 'Idea'},
                                                         {'name': 'Paused', 'color': '#c98a12', 'previous': 'On hold'}]}
    assert put(keep).status_code == 200
    assert db.session.get(Project, lab.id).status == 'Paused'
    assert 'used by 1 project' in put(dict(keep, statuses=keep['statuses'][:1])).get_json()['error']
    assert 'used by 1 project' in put().get_json()['error']

    data = client.get('/get_projects_data').get_json()
    item = next(entry for entry in data['projects'] if entry['name'] == 'Lab')
    assert item['status_set'] == key and item['status_color'] == '#c98a12'

    # Moving the project to the Standard set frees the set.
    assert client.post(f'/edit_project/{lab.id}', json={'name': 'Lab', 'status_set': 'standard', 'status': 'Paused'}).status_code == 400
    assert client.post(f'/edit_project/{lab.id}', json={'name': 'Lab', 'status_set': 'standard', 'status': 'Draft'}).status_code == 200
    assert put().status_code == 200

    page = client.get('/content/projects').get_data(as_text=True)
    assert 'projectStatusSetData' in page


def test_project_list_shows_applications_with_versions_and_deployments(client):
    from core import PLATFORM_ADMIN
    admin = create_user('cards-admin', PLATFORM_ADMIN)
    project = Project(name='Cards Project', status='Draft')
    app_obj = Application(name='cards-api')
    app_obj.projects.append(project)
    db.session.add_all([project, app_obj])
    db.session.flush()
    db.session.add_all([
        Version(application_id=app_obj.id, number='1.2.0'),
        ApplicationDeployment(application_id=app_obj.id, name='Production', deployment_type='production',
                              base_url='https://cards.example.test', version_response='{"version": "1.1.0"}',
                              health_status='healthy', last_checked_at=datetime.now()),
    ])
    db.session.commit()
    login_as(client, admin)

    data = client.get('/get_projects_data').get_json()
    card = next(item for item in data['projects'] if item['name'] == 'Cards Project')
    app_data = card['applications'][0]
    assert app_data['name'] == 'cards-api' and app_data['latest'] == '1.2.0'
    assert app_data['deployments'][0]['state'] == 'behind'
    assert app_data['deployments'][0]['version'] == '1.1.0'


def test_applications_list_carries_previous_version_and_deployment_signals(client):
    admin = create_user('signals-admin', role=PLATFORM_ADMIN)
    app_obj = Application(name='Signals App')
    db.session.add(app_obj)
    db.session.flush()
    now = utc_now()
    db.session.add_all([
        Version(application_id=app_obj.id, number='1.2.0', change_date=now - timedelta(days=1)),
        Version(application_id=app_obj.id, number='1.3.0', change_date=now),
        ApplicationDeployment(application_id=app_obj.id, name='Prod', deployment_type='production', base_url='https://prod.example.test',
                              version_response='1.2.0', health_status='healthy', last_checked_at=now),
        ApplicationDeployment(application_id=app_obj.id, name='Staging', deployment_type='staging', base_url='https://staging.example.test',
                              version_response='1.3.0', health_status='reachable', last_checked_at=now),
        ApplicationDeployment(application_id=app_obj.id, name='QA', deployment_type='qa', base_url='https://qa.example.test',
                              version_response='', health_status='unhealthy', last_checked_at=now),
    ])
    db.session.commit()
    login_as(client, admin)
    row = next(item for item in client.get('/get_applications_data').get_json() if item['id'] == app_obj.id)
    assert row['version_info'] == '1.3.0'
    assert row['previous_version'] == '1.2.0'
    signals = {item['name']: item for item in row['deployments']}
    assert signals['Prod']['health'] == 'up' and signals['Prod']['on_latest'] is False
    assert signals['Staging']['health'] == 'up' and signals['Staging']['on_latest'] is True
    assert signals['QA']['health'] == 'down' and signals['QA']['on_latest'] is None


def test_projects_can_be_pinned_and_starred_applications_pin_their_project(client):
    from core import UserFavorite
    user = create_user('pin-user', role=PLATFORM_ADMIN)
    alpha, beta, gamma = Project(name='Alpha'), Project(name='Beta'), Project(name='Gamma')
    starred_app = Application(name='Starred Service')
    gamma.applications.append(starred_app)
    db.session.add_all([alpha, beta, gamma, starred_app])
    db.session.commit()
    login_as(client, user)

    def order():
        data = client.get('/get_projects_data?sort_by=name&sort_dir=asc&per_page=50').get_json()['projects']
        return [(item['name'], item['pin']['pinned']) for item in data]

    assert order()[:3] == [('Alpha', False), ('Beta', False), ('Gamma', False)]
    assert client.put(f'/api/me/project-pins/{beta.id}').get_json()['pin']['manual'] is True
    db.session.add(UserFavorite(user_id=user.id, application_id=starred_app.id))
    db.session.commit()
    assert order()[:3] == [('Beta', True), ('Gamma', True), ('Alpha', False)]
    gamma_pin = next(item['pin'] for item in client.get('/get_projects_data?per_page=50').get_json()['projects'] if item['name'] == 'Gamma')
    assert gamma_pin == {'pinned': True, 'manual': False, 'auto': True, 'starred': ['Starred Service']}

    assert client.delete(f'/api/me/project-pins/{beta.id}').status_code == 200
    assert order()[:3] == [('Gamma', True), ('Alpha', False), ('Beta', False)]
    assert client.put('/api/me/project-pins/99999').status_code == 404


def test_old_flat_status_list_becomes_standard_and_custom_sets(client):
    import json as _json
    from core import SETTING_PROJECT_STATUSES, project_status_sets, set_system_setting
    set_system_setting(SETTING_PROJECT_STATUSES, _json.dumps([
        {'name': 'Draft', 'color': '#111111'}, {'name': 'On hold', 'color': '#c98a12'},
    ]))
    db.session.commit()
    sets = project_status_sets()
    assert [item['key'] for item in sets] == ['standard', 'custom']
    assert sets[0]['statuses'][0] == {'name': 'Draft', 'color': '#111111', 'default': True}
    assert [item['name'] for item in sets[0]['statuses']] == ['Draft', 'Planned', 'In Progress', 'Completed']
    assert [item['name'] for item in sets[1]['statuses']] == ['Draft', 'On hold']


def test_releases_behind_counts_newer_versions():
    from types import SimpleNamespace
    from core import releases_behind
    history = [SimpleNamespace(number=n) for n in ('2.0.0', '1.3.0', '1.2.1', '1.2.0')]
    assert releases_behind(history, '2.0.0') == 0
    assert releases_behind(history, '1.2.0') == 3
    assert releases_behind(history, '1.2.5') == 2   # not released here: count what is newer
    assert releases_behind(history, None) is None
    assert releases_behind([], '1.0.0') is None
