"""Scheduled checks, uptime, changelog, timeline, commits, status pages, update feed and bulk actions."""
from datetime import timedelta

import test_url  # first: it points the app at the test database
import core
from test_url import create_user, login_as

from main import (
    ACCESS_READ_WRITE,
    ACCESS_VIEW_ONLY,
    PLATFORM_ADMIN,
    PROJECT_USER,
    Application,
    ApplicationDeployment,
    ApplicationMembership,
    DeploymentCheck,
    DeploymentVersionEvent,
    Project,
    ProjectMembership,
    UserFavorite,
    Version,
    db,
    deployment_uptime,
    run_scheduled_checks,
    set_system_setting,
    utc_now,
)

client = test_url.client  # reuse the in-memory database fixture


def make_app(name, project=None, link=None, versions=(), start=None):
    app_obj = Application(name=name, link=link)
    db.session.add(app_obj)
    db.session.flush()
    if project is not None:
        app_obj.projects.append(project)
    start = start or utc_now() - timedelta(days=len(versions) + 1)
    for index, number in enumerate(versions):
        db.session.add(Version(application_id=app_obj.id, number=number, notes=f'Notes for {number}',
                               change_date=start + timedelta(days=index), actor_username='ci',
                               commit_sha=('abcdef1234567' + str(index)) if index else None))
    db.session.flush()
    return app_obj


def give_access(user, app_obj, project, level=ACCESS_READ_WRITE):
    db.session.add(ProjectMembership(user_id=user.id, project_id=project.id, project_role=PROJECT_USER, access_level=level))
    db.session.add(ApplicationMembership(user_id=user.id, application_id=app_obj.id, access_level=level))


def fake_endpoint(version='1.0.1', healthy=True):
    def fetch(url):
        if url.endswith('/version'):
            return 200, '{"version": "%s"}' % version, None
        if url.endswith('/health'):
            return (200, '{"status": "ok"}', None) if healthy else (503, '{"status": "down"}', None)
        return 200, 'ok', None
    return fetch


# Scheduled checks and uptime ---------------------------------------------

def test_scheduled_checks_run_once_per_interval_and_store_history(client, monkeypatch):
    monkeypatch.setattr(core, 'fetch_deployment_endpoint', fake_endpoint())
    app_obj = make_app('api', versions=['1.0.0', '1.0.1'])
    db.session.add(ApplicationDeployment(application_id=app_obj.id, name='Production', base_url='https://prod.example.com', deployment_type='production'))
    db.session.commit()

    assert run_scheduled_checks() == 1
    assert run_scheduled_checks() == 0  # not due again yet
    assert DeploymentCheck.query.count() == 1
    assert run_scheduled_checks(force=True) == 1
    assert DeploymentCheck.query.count() == 2


def test_scheduled_checks_are_off_when_interval_is_zero(client, monkeypatch):
    monkeypatch.setattr(core, 'fetch_deployment_endpoint', fake_endpoint())
    app_obj = make_app('api')
    db.session.add(ApplicationDeployment(application_id=app_obj.id, name='Production', base_url='https://prod.example.com'))
    set_system_setting('deployment_check_interval', '0')
    db.session.commit()

    assert run_scheduled_checks() == 0
    assert DeploymentCheck.query.count() == 0


def test_uptime_counts_passing_checks_per_day(client):
    app_obj = make_app('api')
    deployment = ApplicationDeployment(application_id=app_obj.id, name='Production', base_url='https://prod.example.com')
    db.session.add(deployment)
    db.session.flush()
    now = utc_now()
    for status in ('healthy', 'healthy', 'unhealthy', 'healthy'):
        db.session.add(DeploymentCheck(deployment_id=deployment.id, checked_at=now - timedelta(minutes=5), health_status=status))
    db.session.add(DeploymentCheck(deployment_id=deployment.id, checked_at=now - timedelta(days=2), health_status='unhealthy'))
    db.session.commit()

    uptime = deployment_uptime(deployment, now=now)

    assert uptime['checks'] == 5
    assert uptime['percent'] == 60.0
    assert uptime['cells'][-1]['state'] == 'partial'
    assert uptime['cells'][-3]['state'] == 'down'
    assert uptime['cells'][0]['state'] == 'none'


# Changelog, timeline and commits ------------------------------------------

def test_changes_lists_releases_after_the_deployed_version(client):
    admin = create_user('admin', role=PLATFORM_ADMIN)
    app_obj = make_app('api', link='https://github.com/acme/api', versions=['1.0.0', '1.0.1', '1.1.0', '2.0.0'])
    db.session.commit()
    login_as(client, admin)

    data = client.get(f'/api/application/{app_obj.id}/changes?from=1.0.1').get_json()

    assert [item['number'] for item in data['versions']] == ['2.0.0', '1.1.0']
    assert data['versions'][0]['segment'] == 'major'
    assert data['versions'][0]['commit_url'] == 'https://github.com/acme/api/commit/abcdef12345673'
    assert '## 2.0.0' in data['markdown'] or '2.0.0' in data['markdown']
    assert 'Notes for 1.1.0' in data['markdown']
    assert data['compare_url'].startswith('https://github.com/acme/api/compare/')


def test_timeline_has_lanes_with_version_segments(client):
    admin = create_user('admin', role=PLATFORM_ADMIN)
    app_obj = make_app('api', versions=['1.0.0', '1.1.0'])
    deployment = ApplicationDeployment(application_id=app_obj.id, name='Staging', base_url='https://staging.example.com', deployment_type='staging')
    db.session.add(deployment)
    db.session.flush()
    db.session.add(DeploymentVersionEvent(deployment_id=deployment.id, application_id=app_obj.id, deployment_type='staging', version='1.0.0', observed_at=utc_now() - timedelta(days=200)))
    db.session.add(DeploymentVersionEvent(deployment_id=deployment.id, application_id=app_obj.id, deployment_type='staging', version='1.1.0', observed_at=utc_now() - timedelta(days=1)))
    db.session.commit()
    login_as(client, admin)

    data = client.get(f'/api/application/{app_obj.id}/timeline?days=90').get_json()

    assert data['latest'] == '1.1.0'
    assert len(data['releases']) == 2
    segments = data['lanes'][0]['segments']
    assert [segment['version'] for segment in segments] == ['1.0.0', '1.1.0']
    assert segments[0]['carried'] is True


def test_api_release_stores_the_commit(client):
    user = create_user('release-user')
    app_obj = make_app('api', link='https://gitlab.com/acme/api', versions=['1.2.3'])
    db.session.add(ApplicationMembership(user_id=user.id, application_id=app_obj.id, access_level=ACCESS_READ_WRITE))
    db.session.commit()
    login_as(client, user)
    key = client.post(f'/api/app/{app_obj.id}/increments', json={'name': 'Patch CI', 'version_part': 'patch'}).get_json()['increment']['api_key']

    response = client.post(f'/app/{app_obj.id}/update_version', headers={'X-API-Key': key},
                           json={'releasenotes': 'Automated release', 'commit': 'ABCDEF1234567890'})

    assert response.status_code == 200
    version = Version.query.filter_by(application_id=app_obj.id, number='1.2.4').one()
    assert version.commit_sha == 'abcdef1234567890'
    listed = client.get(f'/app/{app_obj.id}/versions').get_json()[0]
    assert listed['commit_short'] == 'abcdef12'
    assert listed['commit_url'] == 'https://gitlab.com/acme/api/-/commit/abcdef1234567890'


def test_normalize_commit_sha_accepts_hex_only():
    assert core.normalize_commit_sha(' ABCDEF1 ') == 'abcdef1'
    assert core.normalize_commit_sha('not-a-sha') is None
    assert core.normalize_commit_sha('abc') is None


# Public status page --------------------------------------------------------

def test_status_page_can_be_turned_on_and_is_public(client):
    admin = create_user('admin', role=PLATFORM_ADMIN)
    project = Project(name='Payments', status='In Progress')
    db.session.add(project)
    db.session.flush()
    app_obj = make_app('checkout', project=project, versions=['1.0.0'])
    db.session.add(ApplicationDeployment(application_id=app_obj.id, name='Production', base_url='https://secret-host.internal', deployment_type='production'))
    db.session.commit()
    login_as(client, admin)

    data = client.put(f'/api/projects/{project.id}/release-settings', json={'status_page': 'enable'}).get_json()
    url = data['status_page_url']
    assert data['status_page_enabled'] is True and '/status/' in url

    with client.session_transaction() as sess:
        sess.clear()
    page = client.get(url[url.index('/status/'):])
    html = page.get_data(as_text=True)
    assert page.status_code == 200
    assert 'Payments' in html and 'checkout' in html
    assert 'secret-host.internal' not in html
    assert page.headers['X-Robots-Tag'] == 'noindex, nofollow'


def test_status_page_link_stops_working_when_regenerated_or_off(client):
    admin = create_user('admin', role=PLATFORM_ADMIN)
    project = Project(name='Payments', status='In Progress')
    db.session.add(project)
    db.session.commit()
    login_as(client, admin)
    first = client.put(f'/api/projects/{project.id}/release-settings', json={'status_page': 'enable'}).get_json()['status_page_url']
    second = client.put(f'/api/projects/{project.id}/release-settings', json={'status_page': 'regenerate'}).get_json()['status_page_url']

    assert first != second
    assert client.get(first[first.index('/status/'):]).status_code == 404
    client.put(f'/api/projects/{project.id}/release-settings', json={'status_page': 'disable'})
    assert client.get(second[second.index('/status/'):]).status_code == 404


def test_only_project_admins_manage_the_status_page(client):
    user = create_user('viewer')
    project = Project(name='Payments', status='In Progress')
    db.session.add(project)
    db.session.flush()
    app_obj = make_app('checkout', project=project)
    give_access(user, app_obj, project, ACCESS_VIEW_ONLY)
    db.session.commit()
    login_as(client, user)

    assert client.put(f'/api/projects/{project.id}/release-settings', json={'status_page': 'enable'}).status_code == 403
    assert client.get(f'/api/projects/{project.id}/release-settings').get_json()['status_page_url'] == ''


# Update feed ---------------------------------------------------------------

def test_feed_follows_starred_apps_and_marks_new_items(client):
    user = create_user('alice')
    project = Project(name='Payments', status='In Progress')
    db.session.add(project)
    db.session.flush()
    starred = make_app('checkout', project=project, versions=['1.0.0', '1.1.0'], start=utc_now() - timedelta(days=2))
    other = make_app('ledger', project=project, versions=['3.0.0'], start=utc_now() - timedelta(days=1))
    give_access(user, starred, project)
    db.session.add(ApplicationMembership(user_id=user.id, application_id=other.id, access_level=ACCESS_READ_WRITE))
    db.session.add(UserFavorite(user_id=user.id, application_id=starred.id))
    deployment = ApplicationDeployment(application_id=starred.id, name='Production', base_url='https://prod.example.com', deployment_type='production')
    db.session.add(deployment)
    db.session.flush()
    now = utc_now()
    db.session.add(DeploymentCheck(deployment_id=deployment.id, checked_at=now - timedelta(hours=3), health_status='healthy'))
    db.session.add(DeploymentCheck(deployment_id=deployment.id, checked_at=now - timedelta(hours=2), health_status='unhealthy'))
    db.session.add(DeploymentCheck(deployment_id=deployment.id, checked_at=now - timedelta(hours=1), health_status='healthy'))
    db.session.add(DeploymentVersionEvent(deployment_id=deployment.id, application_id=starred.id, deployment_type='production', version='1.1.0', observed_at=now - timedelta(minutes=30)))
    db.session.commit()
    login_as(client, user)

    feed = client.get('/api/me/feed').get_json()

    assert feed['scope'] == 'starred'
    assert {item['application_name'] for item in feed['items']} == {'checkout'}
    assert [item['kind'] for item in feed['items']][:3] == ['deployed', 'recovered', 'down']
    assert feed['unseen'] == len(feed['items'])

    client.post('/api/me/feed/seen')
    assert client.get('/api/me/feed').get_json()['unseen'] == 0

    # The All scope of the Activity card covers every application the user can open.
    everything = client.get('/api/me/feed?scope=all').get_json()
    assert everything['scope'] == 'all'
    assert {item['application_name'] for item in everything['items']} == {'checkout', 'ledger'}
    release = [item for item in everything['items'] if item['kind'] == 'release' and item['version'] == '1.1.0'][0]
    assert release['previous'] == '1.0.0'


# Bulk actions --------------------------------------------------------------

def test_bulk_add_and_remove_label_skips_apps_without_write_access(client):
    user = create_user('alice')
    project = Project(name='Payments', status='In Progress')
    db.session.add(project)
    db.session.flush()
    mine = make_app('checkout', project=project)
    mine.label = 'web'
    readonly = make_app('ledger')
    give_access(user, mine, project)
    db.session.add(ApplicationMembership(user_id=user.id, application_id=readonly.id, access_level=ACCESS_VIEW_ONLY))
    db.session.commit()
    login_as(client, user)

    result = client.post('/api/applications/bulk', json={'action': 'add_label', 'ids': [mine.id, readonly.id], 'label': 'backend'}).get_json()
    assert result['updated'] == 1 and result['skipped'] == 1
    assert db.session.get(Application, mine.id).label == 'web, backend'
    assert db.session.get(Application, readonly.id).label is None

    client.post('/api/applications/bulk', json={'action': 'remove_label', 'ids': [mine.id], 'label': 'WEB'})
    assert db.session.get(Application, mine.id).label == 'backend'


def test_bulk_move_project_is_admin_only(client):
    admin = create_user('admin', role=PLATFORM_ADMIN)
    user = create_user('alice')
    source = Project(name='Old', status='In Progress')
    target = Project(name='New', status='In Progress')
    db.session.add_all([source, target])
    db.session.flush()
    app_obj = make_app('checkout', project=source)
    give_access(user, app_obj, source)
    db.session.commit()

    login_as(client, user)
    assert client.post('/api/applications/bulk', json={'action': 'move_project', 'ids': [app_obj.id], 'project_id': target.id}).status_code == 403

    login_as(client, admin)
    result = client.post('/api/applications/bulk', json={'action': 'move_project', 'ids': [app_obj.id], 'project_id': target.id}).get_json()
    assert result['updated'] == 1
    assert [project.name for project in db.session.get(Application, app_obj.id).projects] == ['New']


# Environments, bulk delete, project bulk ---------------------------------

def test_environment_aliases_fold_into_four_environments():
    assert core.normalize_deployment_type('QA') == 'testing'
    assert core.normalize_deployment_type('preview') == 'development'
    assert core.normalize_deployment_type('prod') == 'production'
    assert core.normalize_deployment_type('stage') == 'staging'
    assert core.normalize_deployment_type('something') == 'other'
    assert core.DEPLOYMENT_TYPES[:4] == ('development', 'testing', 'staging', 'production')


def test_applications_list_has_health_and_starred_flag(client):
    user = create_user('alice')
    project = Project(name='Payments', status='In Progress')
    db.session.add(project)
    db.session.flush()
    app_obj = make_app('checkout', project=project)
    give_access(user, app_obj, project)
    db.session.add(ApplicationDeployment(application_id=app_obj.id, name='Production', base_url='https://p.example.com', health_status='unhealthy'))
    db.session.add(UserFavorite(user_id=user.id, application_id=app_obj.id))
    db.session.commit()
    login_as(client, user)

    row = client.get('/get_applications_data').get_json()[0]

    assert row['favorite'] is True
    assert row['health'] == 'down'


def test_bulk_delete_applications(client):
    admin = create_user('admin', role=PLATFORM_ADMIN)
    first, second = make_app('one'), make_app('two')
    db.session.commit()
    login_as(client, admin)

    result = client.post('/api/applications/bulk', json={'action': 'delete', 'ids': [first.id, second.id]}).get_json()

    assert result['updated'] == 2
    assert Application.query.count() == 0


def test_bulk_project_status_and_delete(client):
    admin = create_user('admin', role=PLATFORM_ADMIN)
    viewer = create_user('viewer')
    first = Project(name='One', status='Draft')
    second = Project(name='Two', status='Draft')
    db.session.add_all([first, second])
    db.session.commit()

    login_as(client, viewer)
    assert client.post('/api/projects/bulk', json={'action': 'delete', 'ids': [first.id]}).get_json()['updated'] == 0

    login_as(client, admin)
    assert client.post('/api/projects/bulk', json={'action': 'set_status', 'ids': [first.id, second.id], 'status': 'Nope'}).status_code == 400
    result = client.post('/api/projects/bulk', json={'action': 'set_status', 'ids': [first.id, second.id], 'status': 'Completed'}).get_json()
    assert result['updated'] == 2
    assert {project.status for project in Project.query.all()} == {'Completed'}
    client.post('/api/projects/bulk', json={'action': 'delete', 'ids': [first.id]})
    assert [project.name for project in Project.query.all()] == ['Two']


def test_overview_carries_release_details_and_structured_attention(client):
    admin = test_url.create_user('boss', PLATFORM_ADMIN)
    project = Project(name='Shop')
    db.session.add(project)
    app_obj = make_app('cart', project, link='https://github.com/acme/cart', versions=('1.0.0', '1.1.0'))
    db.session.add(ApplicationDeployment(application_id=app_obj.id, name='prod-eu', deployment_type='prod',
                                         base_url='https://cart.example.com', health_status='unhealthy',
                                         last_checked_at=utc_now()))
    db.session.commit()
    login_as(client, admin)
    data = client.get('/api/overview').get_json()
    newest = data['recent_releases'][0]
    assert newest['version'] == '1.1.0' and newest['actor'] == 'ci'
    assert newest['notes'] == 'Notes for 1.1.0'
    assert newest['commit_short'] == 'abcdef12'
    assert newest['commit_url'].startswith('https://github.com/acme/cart/commit/')
    health = [item for item in data['attention']['items'] if item['type'] == 'health'][0]
    assert health['environment'] == 'Production' and health['deployment'] == 'prod-eu'
    assert 'deployments_unknown' in data['stats']
    assert set(data['uptime']) >= {'days', 'checks', 'percent', 'daily'}
    assert data['uptime']['days'] == 30


def test_deployments_follow_their_own_check_interval(client, monkeypatch):
    admin = test_url.create_user('boss2', PLATFORM_ADMIN)
    app_obj = make_app('svc', versions=('1.0.0',))
    now = utc_now()
    fast = ApplicationDeployment(application_id=app_obj.id, name='fast', deployment_type='staging', base_url='https://fast.example.com',
                                 check_interval=5, last_checked_at=now - timedelta(minutes=10))
    default = ApplicationDeployment(application_id=app_obj.id, name='default', deployment_type='production', base_url='https://default.example.com',
                                    last_checked_at=now - timedelta(minutes=10))
    manual = ApplicationDeployment(application_id=app_obj.id, name='manual', deployment_type='testing', base_url='https://manual.example.com',
                                   check_interval=0, last_checked_at=None)
    db.session.add_all([fast, default, manual])
    set_system_setting('deployment_check_interval', '60')
    db.session.commit()
    checked = []
    monkeypatch.setattr(core, 'check_application_deployment', lambda deployment, probe=None: checked.append(deployment.name) or (True, None))
    assert run_scheduled_checks(now=now) == 1
    assert checked == ['fast']

    login_as(client, admin)
    response = client.put(f'/api/application_deployments/{default.id}', json={'name': 'default', 'base_url': 'https://default.example.com', 'check_interval': 30})
    assert response.status_code == 200 and response.get_json()['deployment']['check_interval'] == 30
    assert client.put(f'/api/application_deployments/{default.id}', json={'name': 'default', 'base_url': 'https://default.example.com', 'check_interval': 7}).status_code == 400
    response = client.put(f'/api/application_deployments/{default.id}', json={'name': 'default', 'base_url': 'https://default.example.com', 'check_interval': None})
    assert response.get_json()['deployment']['check_interval'] is None
    assert response.get_json()['deployment']['effective_check_interval'] == 60


def test_overview_modules_after_the_merge():
    from core import OVERVIEW_MODULES
    assert set(OVERVIEW_MODULES) == {'stats', 'my_apps', 'feed', 'attention', 'drift', 'lead_time', 'heatmap'}


def test_application_summary_for_the_overview_tab(client):
    admin = test_url.create_user('summary-admin', PLATFORM_ADMIN)
    outsider = test_url.create_user('summary-outsider')
    project = Project(name='Shop')
    db.session.add(project)
    app_obj = make_app('basket', project, link='https://github.com/acme/basket', versions=('1.0.0', '1.1.0', '1.1.1'))
    staging = ApplicationDeployment(application_id=app_obj.id, name='Staging', deployment_type='staging', base_url='https://s.example.com',
                                    version_response='{"version": "1.1.1"}', health_status='healthy', last_checked_at=utc_now())
    production = ApplicationDeployment(application_id=app_obj.id, name='Production', deployment_type='production', base_url='https://p.example.com',
                                       version_response='{"version": "1.1.0"}', health_status='healthy', last_checked_at=utc_now())
    db.session.add_all([staging, production])
    db.session.flush()
    db.session.add(DeploymentCheck(deployment_id=production.id, checked_at=utc_now() - timedelta(hours=1), health_status='healthy'))
    db.session.add(DeploymentCheck(deployment_id=production.id, checked_at=utc_now() - timedelta(hours=2), health_status='unhealthy'))
    db.session.commit()

    login_as(client, outsider)
    assert client.get(f'/api/application/{app_obj.id}/summary').status_code == 403

    login_as(client, admin)
    data = client.get(f'/api/application/{app_obj.id}/summary').get_json()
    assert data['latest']['version'] == '1.1.1'
    assert data['releases']['total'] == 3
    assert len(data['releases']['weekly']) == 12
    assert [group['type'] for group in data['deployments']['pipeline']] == ['staging', 'production']
    assert data['deployments']['current'] == 1
    assert data['uptime']['percent'] == 50.0
    assert [item['version'] for item in data['recent']] == ['1.1.1', '1.1.0', '1.0.0']
    assert data['recent'][0]['running_on'] == ['Staging']
    assert data['recent'][-1]['segment'] == 'initial'

    page = client.get(f'/content/application_details/{app_obj.id}').get_data(as_text=True)
    assert 'id="appOverview"' in page and 'application-summary.js' in page


def test_summary_lists_versions_for_compare_and_changes_cover_any_range(client):
    admin = test_url.create_user('compare-admin', PLATFORM_ADMIN)
    app_obj = make_app('ledger', versions=('1.0.0', '2.0.0', '2.1.0', '2.2.0', '3.0.0'))
    db.session.commit()
    login_as(client, admin)
    data = client.get(f'/api/application/{app_obj.id}/summary').get_json()
    assert data['versions'] == ['3.0.0', '2.2.0', '2.1.0', '2.0.0', '1.0.0']
    since = client.get(f'/api/application/{app_obj.id}/changes?from=2.0.0').get_json()
    assert [item['number'] for item in since['versions']] == ['3.0.0', '2.2.0', '2.1.0']
    window = client.get(f'/api/application/{app_obj.id}/changes?from=1.0.0&to=2.1.0').get_json()
    assert [item['number'] for item in window['versions']] == ['2.1.0', '2.0.0']


def test_incidents_are_runs_of_failing_checks_with_mttr_per_environment(client):
    admin = test_url.create_user('incident-admin', PLATFORM_ADMIN)
    app_obj = make_app('orders', versions=('1.0.0',))
    staging = ApplicationDeployment(application_id=app_obj.id, name='stage-1', deployment_type='staging', base_url='https://s.example.com')
    production = ApplicationDeployment(application_id=app_obj.id, name='prod-1', deployment_type='production', base_url='https://p.example.com')
    db.session.add_all([staging, production])
    db.session.flush()
    now = utc_now()
    rows = [
        # production: one 2-hour outage (two failing checks, then healthy) and one still going
        (production, 10, 'healthy'), (production, 9, 'unhealthy'), (production, 8, 'unhealthy'), (production, 7, 'healthy'),
        (production, 2, 'unhealthy'),
        # staging: a 1-hour outage; an "unknown" check in between neither starts nor ends it
        (staging, 6, 'unhealthy'), (staging, 5.5, 'unknown'), (staging, 5, 'healthy'),
        # older than 30 days: ignored
        (staging, 24 * 40, 'unhealthy'), (staging, 24 * 40 - 1, 'healthy'),
    ]
    for deployment, hours_ago, status in rows:
        db.session.add(DeploymentCheck(deployment_id=deployment.id, checked_at=now - timedelta(hours=hours_ago), health_status=status))
    db.session.commit()

    with core.app.test_request_context():
        result = core.application_incidents(app_obj, now=now)
    assert result['total'] == 3 and result['ongoing'] == 1
    assert result['items'][0]['ongoing'] and result['items'][0]['deployment'] == 'prod-1'
    by_env = {env['type']: env for env in result['environments']}
    assert [env['type'] for env in result['environments']] == ['staging', 'production']
    assert by_env['staging']['mttr_hours'] == 1.0
    assert by_env['production']['mttr_hours'] == 2.0 and by_env['production']['count'] == 2
    assert result['mttr_hours'] == 1.5

    login_as(client, admin)
    assert client.get(f'/api/application/{app_obj.id}/summary').get_json()['incidents']['total'] == 3


def test_owner_and_on_call_are_set_by_writers_and_shown_in_attention(client):
    project = Project(name='Ops')
    db.session.add(project)
    app_obj = make_app('billing', project, versions=('1.0.0',))
    writer = test_url.create_user('billing-writer')
    viewer = test_url.create_user('billing-viewer')
    outsider = test_url.create_user('billing-outsider')
    give_access(writer, app_obj, project)
    give_access(viewer, app_obj, project, ACCESS_VIEW_ONLY)
    db.session.add(ApplicationDeployment(application_id=app_obj.id, name='prod', deployment_type='production',
                                         base_url='https://b.example.com', health_status='unhealthy', last_checked_at=utc_now()))
    db.session.commit()
    url = f'/api/application/{app_obj.id}/ownership'

    login_as(client, viewer)
    assert client.put(url, json={'owner_user_id': viewer.id}).status_code == 403
    summary = client.get(f'/api/application/{app_obj.id}/summary').get_json()['ownership']
    assert summary['can_edit'] is False and 'candidates' not in summary

    login_as(client, writer)
    candidates = client.get(f'/api/application/{app_obj.id}/summary').get_json()['ownership']['candidates']
    names = {item['username'] for item in candidates}
    assert {'billing-writer', 'billing-viewer'} <= names and 'billing-outsider' not in names
    assert client.put(url, json={'owner_user_id': outsider.id}).status_code == 400
    assert client.put(url, json={'oncall': 'x' * 201}).status_code == 400
    response = client.put(url, json={'owner_user_id': viewer.id, 'oncall': ' #billing-oncall '})
    assert response.status_code == 200
    body = response.get_json()
    assert body['owner']['username'] == 'billing-viewer' and body['oncall'] == '#billing-oncall'

    health = [item for item in client.get('/api/overview').get_json()['attention']['items'] if item['type'] == 'health'][0]
    assert health['app_owner'] == 'billing-viewer' and health['oncall'] == '#billing-oncall'

    assert client.put(url, json={'owner_user_id': None, 'oncall': ''}).status_code == 200
    db.session.refresh(app_obj)
    assert app_obj.owner_user_id is None and app_obj.oncall_contact is None


def test_application_events_cover_one_application_only(client):
    admin = test_url.create_user('events-admin', PLATFORM_ADMIN)
    outsider = test_url.create_user('events-outsider')
    mine = make_app('events-mine', versions=('1.0.0', '1.1.0'))
    other = make_app('events-other', versions=('3.0.0',))
    deployment = ApplicationDeployment(application_id=mine.id, name='Production', deployment_type='production', base_url='https://e.example.com')
    db.session.add(deployment)
    db.session.flush()
    now = utc_now()
    db.session.add_all([
        DeploymentCheck(deployment_id=deployment.id, checked_at=now - timedelta(hours=3), health_status='healthy'),
        DeploymentCheck(deployment_id=deployment.id, checked_at=now - timedelta(hours=2), health_status='unhealthy'),
        DeploymentCheck(deployment_id=deployment.id, checked_at=now - timedelta(hours=1), health_status='healthy'),
    ])
    db.session.commit()

    login_as(client, outsider)
    assert client.get(f'/api/app/{mine.id}/events').status_code == 403

    login_as(client, admin)
    data = client.get(f'/api/app/{mine.id}/events').get_json()
    assert data['scope'] == 'application'
    assert {item['application_id'] for item in data['items']} == {mine.id}
    kinds = [item['kind'] for item in data['items']]
    assert 'release' in kinds and kinds.index('recovered') < kinds.index('down')
    assert other.id not in {item['application_id'] for item in data['items']}
    log = client.get(f'/api/app/{mine.id}/activity').get_json()
    assert all('at' in item for item in log)


def test_uptime_is_split_by_environment_with_production_first(client):
    app_obj = make_app('uptime-envs', versions=('1.0.0',))
    staging = ApplicationDeployment(application_id=app_obj.id, name='stage', deployment_type='staging', base_url='https://s.example.com')
    production = ApplicationDeployment(application_id=app_obj.id, name='prod', deployment_type='production', base_url='https://p.example.com')
    db.session.add_all([staging, production])
    db.session.flush()
    now = utc_now()
    for deployment, statuses in ((production, ('healthy',) * 3 + ('unhealthy',)), (staging, ('healthy', 'unhealthy'))):
        for index, status in enumerate(statuses):
            db.session.add(DeploymentCheck(deployment_id=deployment.id, checked_at=now - timedelta(hours=index + 1), health_status=status))
    db.session.commit()

    result = core.overview_uptime([app_obj], now)
    assert [env['type'] for env in result['environments']] == ['production', 'staging']
    assert result['environments'][0]['percent'] == 75.0 and result['environments'][0]['checks'] == 4
    assert result['environments'][1]['percent'] == 50.0


def test_rollout_shows_which_deployments_run_a_version_or_newer(client):
    admin = test_url.create_user('rollout-admin', PLATFORM_ADMIN)
    app_obj = make_app('rollout', versions=('1.0.0', '1.1.0', '1.2.0'))
    now = utc_now()
    db.session.add_all([
        ApplicationDeployment(application_id=app_obj.id, name='prod', deployment_type='production', base_url='https://p.example.com',
                              version_response='{"version": "1.0.0"}', health_status='healthy', last_checked_at=now),
        ApplicationDeployment(application_id=app_obj.id, name='stage', deployment_type='staging', base_url='https://s.example.com',
                              version_response='{"version": "1.1.0"}', health_status='healthy', last_checked_at=now),
        ApplicationDeployment(application_id=app_obj.id, name='dev', deployment_type='development', base_url='https://d.example.com',
                              version_response='{"version": "1.2.0"}', health_status='healthy', last_checked_at=now),
        ApplicationDeployment(application_id=app_obj.id, name='test', deployment_type='testing', base_url='https://t.example.com'),
    ])
    db.session.commit()

    with core.app.test_request_context():
        result = core.application_rollout(app_obj, '1.1.0', now)
    relations = {item['name']: item['relation'] for item in result['deployments']}
    assert relations == {'prod': 'older', 'stage': 'exact', 'dev': 'newer', 'test': 'unknown'}
    assert (result['reached'], result['older'], result['unknown'], result['total']) == (2, 1, 1, 4)

    login_as(client, admin)
    latest = client.get(f'/api/application/{app_obj.id}/rollout').get_json()
    assert latest['version'] == '1.2.0' and latest['reached'] == 1
    assert client.get(f'/api/application/{app_obj.id}/rollout?version=1.0.0').get_json()['reached'] == 3


def test_release_keys_carry_housekeeping_warnings(client):
    admin = test_url.create_user('keys-admin', PLATFORM_ADMIN)
    gone = test_url.create_user('keys-gone')
    gone.is_active = False
    app_obj = make_app('keys', versions=('1.0.0',))
    now = utc_now()
    db.session.add_all([
        core.VersionIncrement(application_id=app_obj.id, user_id=admin.id, name='old-ci', api_key_hash='k1', api_key_prefix='vm_',
                              api_key_last4='1111', created_at=now - timedelta(days=200), last_used_at=now - timedelta(days=120)),
        core.VersionIncrement(application_id=app_obj.id, user_id=gone.id, name='orphan', api_key_hash='k2', api_key_prefix='vm_', api_key_last4='2222'),
        core.VersionIncrement(application_id=app_obj.id, user_id=admin.id, name='fresh', api_key_hash='k3', api_key_prefix='vm_',
                              api_key_last4='3333', last_used_at=now),
    ])
    db.session.commit()

    login_as(client, admin)
    keys = {item['name']: item['warnings'] for item in client.get(f'/api/app/{app_obj.id}/increments').get_json()}
    assert [w['code'] for w in keys['old-ci']] == ['stale'] and keys['old-ci'][0]['days'] == 120
    assert [w['code'] for w in keys['orphan']] == ['owner'] and keys['orphan'][0]['reason'] == 'disabled'
    assert keys['fresh'] == []
