"""Account sessions, preferences, activity, favourites, overview sections and translations."""
import json
from datetime import timedelta
from pathlib import Path

import test_url
from test_url import create_user, login_as

from main import (
    ACCESS_READ_WRITE,
    ACCESS_VIEW_ONLY,
    PLATFORM_ADMIN,
    PROJECT_USER,
    Application,
    ApplicationDeployment,
    ApplicationMembership,
    ChangeLog,
    DeploymentVersionEvent,
    Project,
    ProjectMembership,
    UserSession,
    Version,
    VersionIncrement,
    db,
    describe_user_agent,
    record_deployment_version,
    utc_now,
)

ROOT = Path(__file__).resolve().parent.parent
client = test_url.client  # reuse the in-memory database fixture


def sign_in(client, username, user_agent='Mozilla/5.0 (X11; Linux x86_64) Chrome/130.0 Safari/537.36'):
    return client.post('/login', data={'username': username, 'password': 'password'}, headers={'User-Agent': user_agent})


def make_app(name, project=None):
    app_obj = Application(name=name)
    db.session.add(app_obj)
    db.session.flush()
    if project is not None:
        app_obj.projects.append(project)
    return app_obj


def give_access(user, app_obj, project, level=ACCESS_READ_WRITE):
    db.session.add(ProjectMembership(user_id=user.id, project_id=project.id, project_role=PROJECT_USER, access_level=level))
    db.session.add(ApplicationMembership(user_id=user.id, application_id=app_obj.id, access_level=level))


# Sessions -----------------------------------------------------------------

def test_login_records_a_session_with_device(client):
    create_user('alice')
    sign_in(client, 'alice')

    data = client.get('/api/me/sessions').get_json()

    assert len(data['sessions']) == 1
    assert data['sessions'][0]['current'] is True
    assert data['sessions'][0]['device'] == 'Chrome on Linux'


def test_sign_out_everywhere_ends_this_session_too(client):
    create_user('alice')
    sign_in(client, 'alice')

    response = client.post('/api/me/sessions/sign-out-all', json={'keep_current': False})

    assert response.get_json()['signed_out_current'] is True
    assert UserSession.query.count() == 0
    assert client.get('/api/me').status_code == 401


def test_sign_out_other_sessions_keeps_this_browser(client):
    alice = create_user('alice')
    sign_in(client, 'alice')
    db.session.add(UserSession(user_id=alice.id, token_hash='x' * 64, user_agent='curl/8.0'))
    db.session.commit()

    response = client.post('/api/me/sessions/sign-out-all', json={'keep_current': True})

    assert response.get_json()['count'] == 1
    assert client.get('/api/me').status_code == 200
    assert UserSession.query.count() == 1


def test_revoked_session_is_rejected_and_legacy_sessions_are_adopted(client):
    alice = create_user('alice')
    login_as(client, alice)  # session from before tracking existed: no sid
    assert client.get('/api/me').status_code == 200
    assert UserSession.query.filter_by(user_id=alice.id).count() == 1

    UserSession.query.delete()
    db.session.commit()

    assert client.get('/api/me').status_code == 401


def test_user_cannot_end_someone_elses_session(client):
    create_user('alice')
    bob = create_user('bob')
    other = UserSession(user_id=bob.id, token_hash='y' * 64)
    db.session.add(other)
    db.session.commit()
    sign_in(client, 'alice')

    assert client.delete(f'/api/me/sessions/{other.id}').status_code == 404


def test_logout_removes_the_session_row(client):
    create_user('alice')
    sign_in(client, 'alice')
    client.get('/logout')
    assert UserSession.query.count() == 0


def test_describe_user_agent():
    assert describe_user_agent('Mozilla/5.0 (Macintosh; Intel Mac OS X 14_0) AppleWebKit Safari/605') == 'Safari on macOS'
    assert describe_user_agent('Mozilla/5.0 (Windows NT 10.0) Chrome/130 Edg/130') == 'Edge on Windows'
    assert describe_user_agent('') == 'Unknown device'


# Preferences ----------------------------------------------------------------

def test_preferences_are_saved_and_used(client):
    create_user('alice')
    sign_in(client, 'alice')

    response = client.put('/api/me', json={'language': 'ru', 'start_page': 'projects', 'table_density': 'compact'})
    assert response.status_code == 200
    assert response.get_json()['table_density'] == 'compact'

    html = client.get('/').get_data(as_text=True)
    assert 'data-initial-page="projects"' in html
    assert 'data-density="compact"' in html
    assert '<html lang="ru">' in html
    assert 'window.VM_I18N' in html


def test_invalid_preferences_are_rejected(client):
    create_user('alice')
    sign_in(client, 'alice')
    assert client.put('/api/me', json={'language': 'de'}).status_code == 400
    assert client.put('/api/me', json={'start_page': 'users'}).status_code == 400
    assert client.put('/api/me', json={'table_density': 'tiny'}).status_code == 400


def test_login_page_language_from_browser_and_switch(client):
    html = client.get('/login', headers={'Accept-Language': 'es-ES,es;q=0.9'}).get_data(as_text=True)
    assert '<html lang="es">' in html

    response = client.get('/language/ru?next=/login')
    assert response.status_code == 302
    assert response.headers['Location'].endswith('/login')
    assert 'vm_lang=ru' in response.headers['Set-Cookie']

    unsafe = client.get('/language/ru?next=//evil.example')
    assert unsafe.headers['Location'].endswith('/login')


def test_translation_files_have_matching_keys():
    es = json.loads((ROOT / 'static/i18n/es.json').read_text(encoding='utf-8'))
    ru = json.loads((ROOT / 'static/i18n/ru.json').read_text(encoding='utf-8'))
    assert set(es) == set(ru)
    assert es['Overview'] == 'Resumen'
    assert ru['Sign out everywhere'] == 'Выйти везде'


# Activity -------------------------------------------------------------------

def test_my_activity_lists_my_releases_and_changes(client):
    alice = create_user('alice', PLATFORM_ADMIN)
    app_obj = make_app('Payments')
    now = utc_now()
    db.session.add_all([
        Version(application_id=app_obj.id, number='1.0.0', change_date=now - timedelta(days=2), actor_username='alice', source='web'),
        Version(application_id=app_obj.id, number='1.1.0', change_date=now, actor_username='bob'),
        ChangeLog(action='updated', entity_type='project', entity_name='Core', details='Renamed.', actor_user_id=alice.id, actor_username='alice', created_at=now - timedelta(days=1)),
    ])
    db.session.commit()
    sign_in(client, 'alice')

    items = client.get('/api/me/activity').get_json()['items']
    titles = [item['title'] for item in items]
    assert 'Payments 1.0.0' in titles
    assert 'Payments 1.1.0' not in titles
    assert 'Core' in titles

    releases = client.get('/api/me/activity?kind=releases').get_json()['items']
    assert all(item['kind'] == 'release' for item in releases)


# Overview -------------------------------------------------------------------

def test_project_filter_respects_membership(client):
    member = create_user('member')
    mine = Project(name='Mine')
    theirs = Project(name='Theirs')
    db.session.add_all([mine, theirs])
    db.session.flush()
    app_mine = make_app('Mine App', mine)
    make_app('Their App', theirs)
    give_access(member, app_mine, mine, ACCESS_VIEW_ONLY)
    db.session.commit()
    sign_in(client, 'member')

    data = client.get('/api/overview').get_json()
    assert [project['name'] for project in data['projects']] == ['Mine']

    filtered = client.get(f'/api/overview?project_id={mine.id}').get_json()
    assert filtered['project_name'] == 'Mine'
    assert filtered['application_count'] == 1

    assert client.get(f'/api/overview?project_id={theirs.id}').status_code == 404


def test_my_applications_lists_every_visible_app_starred_first(client):
    member = create_user('member')
    project = Project(name='Core')
    db.session.add(project)
    db.session.flush()
    readable = make_app('Readable', project)
    writable = make_app('Writable', project)
    hidden = make_app('Hidden')
    db.session.add(ProjectMembership(user_id=member.id, project_id=project.id, project_role=PROJECT_USER, access_level=ACCESS_VIEW_ONLY))
    db.session.add(ApplicationMembership(user_id=member.id, application_id=readable.id, access_level=ACCESS_VIEW_ONLY))
    db.session.add(ApplicationMembership(user_id=member.id, application_id=writable.id, access_level=ACCESS_READ_WRITE))
    db.session.commit()
    sign_in(client, 'member')

    # Read-only applications are listed too; hidden ones are not.
    items = client.get('/api/overview').get_json()['my_applications']['items']
    assert sorted(item['application_name'] for item in items) == ['Readable', 'Writable']
    assert {item['application_name']: item['can_write'] for item in items} == {'Readable': False, 'Writable': True}

    assert client.put(f'/api/me/favorites/{writable.id}').status_code == 200
    assert client.put(f'/api/me/favorites/{hidden.id}').status_code == 404
    items = client.get('/api/overview').get_json()['my_applications']['items']
    assert [item['application_name'] for item in items] == ['Writable', 'Readable']
    assert items[0]['favorite'] is True

    client.delete(f'/api/me/favorites/{writable.id}')
    assert client.get('/api/overview').get_json()['my_applications']['items'][0]['favorite'] is False


def test_needs_attention_lists_problems_in_writable_apps(client):
    admin = create_user('admin', PLATFORM_ADMIN)
    gone = create_user('gone')
    gone.is_active = False
    app_obj = make_app('Billing')
    now = utc_now()
    db.session.add_all([
        Version(application_id=app_obj.id, number='2.0.0', change_date=now),
        ApplicationDeployment(application_id=app_obj.id, name='Prod', deployment_type='production', base_url='https://p.example.test',
                              health_status='unhealthy', last_checked_at=now),
        ApplicationDeployment(application_id=app_obj.id, name='Stage', deployment_type='staging', base_url='https://s.example.test',
                              version_response='1.0.0', health_status='healthy', last_checked_at=now),
        VersionIncrement(application_id=app_obj.id, user_id=admin.id, name='old-ci', api_key_hash='h1', api_key_prefix='vm_', api_key_last4='1111', created_at=now - timedelta(days=200), last_used_at=now - timedelta(days=120)),
        VersionIncrement(application_id=app_obj.id, user_id=gone.id, name='orphan', api_key_hash='h2', api_key_prefix='vm_', api_key_last4='2222'),
    ])
    db.session.commit()
    sign_in(client, 'admin')

    attention = client.get('/api/overview').get_json()['attention']

    # 2.0.0 was released just now, so nothing is behind yet; Stage runs 1.0.0, which was never released.
    assert attention['counts'] == {'health': 1, 'unverified': 0, 'unreleased': 1, 'commit': 0, 'behind': 0, 'owner': 1, 'key': 1}
    assert attention['items'][0]['type'] == 'health'
    assert 'behind' not in {item['type'] for item in attention['items']}


def test_promotion_time_and_heatmap(client):
    create_user('admin', PLATFORM_ADMIN)
    app_obj = make_app('Search')
    now = utc_now()
    staging = ApplicationDeployment(application_id=app_obj.id, name='Stage', deployment_type='staging', base_url='https://s.example.test')
    production = ApplicationDeployment(application_id=app_obj.id, name='Prod', deployment_type='production', base_url='https://p.example.test')
    db.session.add_all([staging, production])
    db.session.flush()
    db.session.add_all([
        DeploymentVersionEvent(deployment_id=staging.id, application_id=app_obj.id, deployment_type='staging', version='1.0.0', observed_at=now - timedelta(hours=10)),
        DeploymentVersionEvent(deployment_id=production.id, application_id=app_obj.id, deployment_type='production', version='1.0.0', observed_at=now - timedelta(hours=5)),
        Version(application_id=app_obj.id, number='1.0.0', change_date=now - timedelta(days=3)),
        Version(application_id=app_obj.id, number='1.0.1', change_date=now),
        Version(application_id=app_obj.id, number='0.9.0', change_date=now - timedelta(days=200)),
    ])
    db.session.commit()
    sign_in(client, 'admin')

    data = client.get('/api/overview').get_json()

    assert data['promotion']['rows'][0]['average_hours'] == 5.0
    heatmap = data['heatmap']
    assert heatmap['days'] == 90
    assert heatmap['rows'][0]['total'] == 2
    assert heatmap['totals'][-1] == 1


def test_deployment_version_is_recorded_once(client):
    app_obj = make_app('Queue')
    deployment = ApplicationDeployment(application_id=app_obj.id, name='Prod', deployment_type='production',
                                       base_url='https://p.example.test', version_response='{"version": "3.1.0"}')
    db.session.add(deployment)
    db.session.flush()

    record_deployment_version(deployment)
    record_deployment_version(deployment)
    db.session.commit()

    assert DeploymentVersionEvent.query.filter_by(deployment_id=deployment.id).count() == 1


def test_migration_env_does_not_import_main():
    # `python main.py` runs main as __main__; importing `main` again re-registers blueprints.
    source = (ROOT / 'migrations/env.py').read_text(encoding='utf-8')
    assert 'from main import' not in source


# Sample data ----------------------------------------------------------------

def test_seed_script_adds_sample_data_once_and_leaves_existing_users_alone(client):
    import importlib.util
    import random
    spec = importlib.util.spec_from_file_location('seed_demo', ROOT / 'scripts' / 'seed_demo.py')
    seed_demo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(seed_demo)

    admin = create_user('admin', PLATFORM_ADMIN)
    before = (admin.password_hash, admin.platform_role, admin.email, admin.full_name, len(admin.favorites), admin.login_sessions.count())

    created = seed_demo.seed(random.Random(1))
    assert created['applications'] == len(seed_demo.APPLICATIONS) and created['users'] == len(seed_demo.USERS)
    assert created['versions'] > 300 and created['deployments'] > 20

    db.session.refresh(admin)
    assert (admin.password_hash, admin.platform_role, admin.email, admin.full_name, len(admin.favorites), admin.login_sessions.count()) == before

    again = seed_demo.seed(random.Random(1))
    assert set(again.values()) == {0}

    # Versions of each application increase over time, so drift and promotion make sense.
    app_obj = Application.query.filter_by(name='payments-api').one()
    numbers = [tuple(int(part) for part in v.number.split('.')) for v in sorted(app_obj.versions, key=lambda v: v.change_date)]
    assert numbers == sorted(numbers)


def test_project_nest_lists_each_application_state(client):
    create_user('admin', PLATFORM_ADMIN)
    project = Project(name='Shop', status='Draft')
    db.session.add(project)
    db.session.flush()
    now = utc_now()
    down = make_app('cart', project)
    behind = make_app('orders', project)
    current = make_app('payments', project)
    make_app('search', project)
    db.session.add_all([
        Version(application_id=down.id, number='1.0.0', change_date=now),
        Version(application_id=behind.id, number='2.0.0', change_date=now),
        Version(application_id=current.id, number='3.0.0', change_date=now),
        ApplicationDeployment(application_id=down.id, name='Prod', deployment_type='production', base_url='https://c.example.test',
                              version_response='1.0.0', health_status='unhealthy', last_checked_at=now),
        ApplicationDeployment(application_id=behind.id, name='Prod', deployment_type='production', base_url='https://o.example.test',
                              version_response='1.0.0', health_status='healthy', last_checked_at=now),
        ApplicationDeployment(application_id=current.id, name='Prod', deployment_type='production', base_url='https://p.example.test',
                              version_response='3.0.0', health_status='healthy', last_checked_at=now),
    ])
    db.session.commit()
    sign_in(client, 'admin')

    projects = client.get('/api/overview').get_json()['projects']
    assert projects == [{'id': project.id, 'name': 'Shop', 'nest': ['down', 'behind', 'ok', 'none']}]
    details = client.get(f'/project/{project.id}').get_json()
    assert [app['nest_state'] for app in details['applications']] == ['down', 'behind', 'ok', 'none']


def test_promotion_times_for_every_environment_pair(client):
    create_user('admin', PLATFORM_ADMIN)
    app_obj = make_app('Search')
    now = utc_now()
    deployments = {}
    for kind in ('development', 'testing', 'production'):
        deployments[kind] = ApplicationDeployment(application_id=app_obj.id, name=kind, deployment_type=kind, base_url=f'https://{kind}.example.test')
    db.session.add_all(deployments.values())
    db.session.flush()
    for kind, hours_ago in (('development', 30), ('testing', 20), ('production', 6)):
        db.session.add(DeploymentVersionEvent(deployment_id=deployments[kind].id, application_id=app_obj.id,
                                              deployment_type=kind, version='2.0.0', observed_at=now - timedelta(hours=hours_ago)))
    db.session.commit()
    sign_in(client, 'admin')

    pairs = client.get('/api/overview').get_json()['promotion_pairs']

    assert pairs['development>production']['rows'][0]['average_hours'] == 24.0
    assert pairs['testing>production']['rows'][0]['average_hours'] == 14.0
    assert pairs['development>testing']['rows'][0]['average_hours'] == 10.0
    # No staging deployment, so no pair with staging is reported.
    assert not any('staging' in key for key in pairs)


def test_only_admins_can_look_up_a_person_by_name(client):
    admin = create_user('lookupadmin', PLATFORM_ADMIN)
    person = create_user('person')
    login_as(client, person)
    assert client.get('/api/people/by-name/lookupadmin').status_code == 403
    login_as(client, admin)
    assert client.get('/api/people/by-name/PERSON').get_json() == {'id': person.id, 'username': 'person'}
    assert client.get('/api/people/by-name/nobody').status_code == 404


def test_project_details_list_each_environment_state(client):
    admin = create_user('envadmin', PLATFORM_ADMIN)
    project = Project(name='Envs')
    db.session.add(project)
    db.session.flush()
    app_obj = make_app('svc', project)
    db.session.add(Version(application_id=app_obj.id, number='1.0.0', change_date=utc_now()))
    db.session.add(ApplicationDeployment(application_id=app_obj.id, name='prod-eu', deployment_type='production', base_url='https://p.example.test', health_status='unhealthy', last_checked_at=utc_now()))
    db.session.add(ApplicationDeployment(application_id=app_obj.id, name='stage', deployment_type='staging', base_url='https://s.example.test', health_status='healthy', last_checked_at=utc_now(), version_response='1.0.0'))
    db.session.commit()
    login_as(client, admin)

    details = client.get(f'/project/{project.id}').get_json()
    envs = {env['type']: env for env in details['applications'][0]['environments']}
    assert [env['type'] for env in details['applications'][0]['environments']] == ['staging', 'production']
    assert envs['production']['state'] == 'down'
    assert envs['production']['deployments'] == [{'name': 'prod-eu', 'state': 'down'}]
    assert details['applications'][0]['nest_state'] == 'down'


def test_feedback_is_filed_on_github_without_leaving_the_page(client, monkeypatch):
    """The GitHub call is replaced: no test ever files a real issue."""
    import core

    calls = []

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return b'{"html_url": "https://github.com/namig7/vermicelli/issues/999"}'

    def fake_urlopen(request_obj, timeout=None):
        calls.append(request_obj)
        return FakeResponse()

    monkeypatch.setattr(core, 'urlopen', fake_urlopen)
    monkeypatch.delenv('VERMICELLI_FEEDBACK_TOKEN', raising=False)
    login_as(client, create_user('feedbacker'))

    assert client.get('/api/feedback').get_json() == {'direct': False}
    reply = client.post('/api/feedback', json={'kind': 'idea', 'summary': 'Dark mode'})
    assert reply.status_code == 502 and not calls

    monkeypatch.setenv('VERMICELLI_FEEDBACK_TOKEN', 'test-token')
    assert client.get('/api/feedback').get_json() == {'direct': True}
    assert client.post('/api/feedback', json={'kind': 'idea', 'summary': '  '}).status_code == 400
    reply = client.post('/api/feedback', json={'kind': 'idea', 'summary': 'Dark mode', 'details': 'Please'})
    assert reply.get_json() == {'url': 'https://github.com/namig7/vermicelli/issues/999'}
    assert len(calls) == 1
    sent = json.loads(calls[0].data.decode('utf-8'))
    assert sent['title'] == 'Idea: Dark mode' and sent['body'].startswith('Please')
    assert calls[0].get_header('Authorization') == 'Bearer test-token'

    assert client.post('/api/feedback', json={'kind': 'bug', 'summary': 'Again'}).status_code == 429
    assert len(calls) == 1
