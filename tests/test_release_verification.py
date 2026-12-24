"""Release verification: a release counts once a healthy deployment reports it, and CI can ask."""
from datetime import timedelta

import test_url  # first: it points the app at the test database
import core
from test_url import create_user, login_as
from test_release_insights import make_app

from core import PLATFORM_ADMIN
from main import Application, ApplicationDeployment, Project, Version, db, utc_now

client = test_url.client


def answers(version, healthy=True):
    def fetch(url):
        if url.endswith('/version'):
            return 200, '{"version": "%s"}' % version, None
        if url.endswith('/health'):
            return (200, '{"status": "ok"}', None) if healthy else (503, '{"status": "down"}', None)
        return 200, 'ok', None
    return fetch


def setup_app(versions=('1.0.0', '1.1.0'), released_hours_ago=None):
    app_obj = make_app('shop', versions=versions)
    if released_hours_ago is not None:
        latest = Version.query.filter_by(application_id=app_obj.id, number=versions[-1]).one()
        latest.change_date = utc_now() - timedelta(hours=released_hours_ago)
    prod = ApplicationDeployment(application_id=app_obj.id, name='prod-eu', base_url='https://prod.example.com', deployment_type='production')
    stage = ApplicationDeployment(application_id=app_obj.id, name='stage', base_url='https://stage.example.com', deployment_type='staging')
    db.session.add_all([prod, stage])
    db.session.commit()
    return app_obj, prod, stage


def statuses(app_obj, **kwargs):
    versions = Version.query.filter_by(application_id=app_obj.id).all()
    found = core.release_verifications(app_obj.id, versions, **kwargs)
    return {v.number: found[v.id]['status'] for v in versions}


def test_a_healthy_deployment_reporting_the_version_verifies_it(client, monkeypatch):
    app_obj, prod, _stage = setup_app(released_hours_ago=0.5)
    assert statuses(app_obj)['1.1.0'] == 'pending'

    monkeypatch.setattr(core, 'fetch_deployment_endpoint', answers('v1.1.0'))
    core.check_application_deployment(prod)
    db.session.commit()

    latest = Version.query.filter_by(application_id=app_obj.id, number='1.1.0').one()
    assert latest.verified_at is not None
    assert latest.verified_in == 'Production · prod-eu'
    # 1.0.0 was replaced before the deployments were ever checked: nothing to say about it.
    assert statuses(app_obj) == {'1.0.0': 'untracked', '1.1.0': 'verified'}


def test_a_release_replaced_while_monitored_was_skipped(client, monkeypatch):
    app_obj, prod, _stage = setup_app(versions=('1.0.0',), released_hours_ago=0)
    monkeypatch.setattr(core, 'fetch_deployment_endpoint', answers('0.9.0'))
    core.check_application_deployment(prod)     # monitoring starts; prod still runs an older build
    Version.query.filter_by(application_id=app_obj.id, number='1.0.0').one().change_date = utc_now() + timedelta(seconds=1)
    db.session.add(Version(application_id=app_obj.id, number='1.0.1', change_date=utc_now() + timedelta(seconds=5)))
    db.session.commit()
    monkeypatch.setattr(core, 'fetch_deployment_endpoint', answers('1.0.1'))
    core.check_application_deployment(prod)
    db.session.commit()
    assert statuses(app_obj) == {'1.0.0': 'skipped', '1.0.1': 'verified'}


def test_an_unhealthy_deployment_does_not_verify(client, monkeypatch):
    app_obj, prod, _stage = setup_app(released_hours_ago=0.5)
    monkeypatch.setattr(core, 'fetch_deployment_endpoint', answers('1.1.0', healthy=False))
    core.check_application_deployment(prod)
    db.session.commit()
    assert Version.query.filter_by(application_id=app_obj.id, number='1.1.0').one().verified_at is None
    assert statuses(app_obj)['1.1.0'] == 'failing'


def test_a_release_nobody_runs_becomes_overdue_and_needs_attention(client, monkeypatch):
    admin = create_user('verify-admin', core.PLATFORM_ADMIN)
    app_obj, prod, _stage = setup_app(released_hours_ago=5)
    monkeypatch.setattr(core, 'fetch_deployment_endpoint', answers('1.0.0'))
    core.check_application_deployment(prod)
    db.session.commit()
    assert statuses(app_obj)['1.1.0'] == 'pending'  # monitoring just started: give the deployment time

    # Monitoring has run for 4 hours and still nobody reports 1.1.0.
    for check in core.DeploymentCheck.query.all():
        check.checked_at -= timedelta(hours=4)
    for event in core.DeploymentVersionEvent.query.all():
        event.observed_at -= timedelta(hours=4)
    db.session.commit()
    assert statuses(app_obj) == {'1.0.0': 'verified', '1.1.0': 'overdue'}

    login_as(client, admin)
    items = [item for item in client.get('/api/overview').get_json()['attention']['items'] if item['type'] == 'unverified']
    assert len(items) == 1 and items[0]['version'] == '1.1.0' and items[0]['status'] == 'overdue'

    history = client.get(f'/app/{app_obj.id}/versions').get_json()
    assert history[0]['number'] == '1.1.0' and history[0]['verification']['status'] == 'overdue'
    assert history[1]['verification']['verified_in'] == 'Production · prod-eu'


def test_environment_filter_only_counts_that_environment(client, monkeypatch):
    app_obj, _prod, stage = setup_app(released_hours_ago=0.5)
    monkeypatch.setattr(core, 'fetch_deployment_endpoint', answers('1.1.0'))
    core.check_application_deployment(stage)
    db.session.commit()
    assert statuses(app_obj)['1.1.0'] == 'verified'
    assert statuses(app_obj, environment='production')['1.1.0'] == 'pending'
    assert statuses(app_obj, environment='staging')['1.1.0'] == 'verified'


def test_without_deployments_a_release_cannot_be_verified(client):
    app_obj = make_app('lonely', versions=('1.0.0',))
    db.session.commit()
    assert statuses(app_obj) == {'1.0.0': 'unmonitored'}


def test_ci_can_ask_for_the_release_status_with_its_api_key(client, monkeypatch):
    owner = create_user('verify-ci', core.PLATFORM_ADMIN)
    app_obj, prod, _stage = setup_app(released_hours_ago=0.5)
    db.session.add(core.VersionIncrement(application_id=app_obj.id, user_id=owner.id, name='ci', api_key_hash=core.api_key_hash('vm_secret'),
                                         api_key_prefix='vm_', api_key_last4='cret'))
    db.session.commit()
    url = f'/app/{app_obj.id}/release_status'

    assert client.get(url).status_code == 401
    assert client.get(url, headers={'X-API-Key': 'wrong'}).status_code == 401

    pending = client.get(url, headers={'X-API-Key': 'vm_secret'}).get_json()
    assert pending['version'] == '1.1.0' and pending['status'] == 'pending' and pending['verified'] is False
    assert {d['name'] for d in pending['deployments']} == {'prod-eu', 'stage'}

    monkeypatch.setattr(core, 'fetch_deployment_endpoint', answers('1.1.0'))
    core.check_application_deployment(prod)
    db.session.commit()
    done = client.get(url + '?version=v1.1.0&environment=prod', headers={'X-API-Key': 'vm_secret'}).get_json()
    assert done['status'] == 'verified' and done['verified_in'] == 'Production · prod-eu'
    assert 'verified' in done['message']

    assert client.get(url + '?version=9.9.9', headers={'X-API-Key': 'vm_secret'}).status_code == 404
    assert client.get(url + '?environment=moon', headers={'X-API-Key': 'vm_secret'}).status_code == 400


def test_a_deployment_on_a_version_that_was_never_released_needs_attention(client, monkeypatch):
    admin = create_user('mismatch-admin', core.PLATFORM_ADMIN)
    app_obj, prod, stage = setup_app(released_hours_ago=0.1)
    monkeypatch.setattr(core, 'fetch_deployment_endpoint', answers('1.3.0'))
    core.check_application_deployment(stage)
    db.session.commit()

    login_as(client, admin)
    items = [item for item in client.get('/api/overview').get_json()['attention']['items'] if item['type'] == 'unreleased']
    assert len(items) == 1 and items[0]['version'] == '1.3.0' and items[0]['ahead'] is True
    # 1.1.0 -> 1.3.0 skips 1.2.0: rolling back is suggested, recording stays possible with a warning.
    assert items[0]['step']['kind'] == 'jump' and items[0]['resolution'] == 'redeploy'
    options = {option['id']: option for option in items[0]['options']}
    assert set(options) == {'record', 'redeploy', 'accept', 'check'}
    assert options['record']['warning'] and 'skips versions' in options['record']['warning']
    assert options['accept']['warning'] is None          # staging, not production
    # Vermicelli cannot roll back, so the option says what it does and checking is suggested.
    assert options['redeploy']['label'].startswith('Hide for') and options['check']['recommended']

    live = {d['name']: d for d in client.get('/api/deployments/live').get_json()['deployments']}
    assert live['stage']['release_relation'] == 'ahead' and live['stage']['latest'] == '1.1.0'

    # Resolution: record the version; it is verified at once because the deployment is healthy.
    assert client.post(f'/api/application_deployments/{prod.id}/record_version').status_code == 400  # prod reports nothing
    answer = client.post(f'/api/application_deployments/{stage.id}/record_version')
    assert answer.status_code == 200, answer.get_json()
    recorded = Version.query.filter_by(application_id=app_obj.id, number='1.3.0').one()
    assert recorded.verified_in == 'Staging · stage'
    assert not [item for item in client.get('/api/overview').get_json()['attention']['items'] if item['type'] == 'unreleased']


def test_a_deployment_left_on_an_older_release_needs_attention_after_the_window(client, monkeypatch):
    admin = create_user('behind-admin', core.PLATFORM_ADMIN)
    app_obj, prod, stage = setup_app(released_hours_ago=0.1)
    monkeypatch.setattr(core, 'fetch_deployment_endpoint', answers('1.1.0'))
    core.check_application_deployment(stage)
    monkeypatch.setattr(core, 'fetch_deployment_endpoint', answers('1.0.0'))
    core.check_application_deployment(prod)
    db.session.commit()
    login_as(client, admin)

    def behind():
        return [item for item in client.get('/api/overview').get_json()['attention']['items'] if item['type'] == 'behind']

    assert behind() == []                       # released 6 minutes ago: still inside the 60-minute window
    core.set_system_setting(core.SETTING_ROLLOUT_WINDOW, '15')
    Version.query.filter_by(application_id=app_obj.id, number='1.1.0').one().change_date = utc_now() - timedelta(minutes=20)
    db.session.commit()
    items = behind()
    assert len(items) == 1 and items[0]['deployment'] == 'prod-eu'
    assert (items[0]['from'], items[0]['to']) == ('1.0.0', '1.1.0') and items[0]['resolution'] == 'deploy'
    assert [option['id'] for option in items[0]['options']] == ['check', 'deploy', 'hold']
    assert all(option['label'].startswith(('Check', 'Hide')) for option in items[0]['options'])

    assert client.put('/api/system/settings', json={'rollout_window': 7}).status_code == 400
    assert client.put('/api/system/settings', json={'rollout_window': 30}).get_json()['rollout_window'] == 30
    assert behind() == []


def test_release_relation_compares_with_the_history():
    known = {'1.0.0', '1.1.0'}
    assert core.deployment_release_relation('v1.1.0', '1.1.0', known) == 'current'
    assert core.deployment_release_relation('1.0.0', '1.1.0', known) == 'behind'
    assert core.deployment_release_relation('1.2.0', '1.1.0', known) == 'ahead'
    assert core.deployment_release_relation('0.9.9', '1.1.0', known) == 'unreleased'
    assert core.deployment_release_relation(None, '1.1.0', known) is None


def test_release_step_reads_semantic_versioning():
    assert core.release_step('5.2.2', '5.3.0')['kind'] == 'next' and core.release_step('5.2.2', '5.3.0')['part'] == 'minor'
    assert core.release_step('5.2.2', 'v5.2.3')['part'] == 'patch'
    assert core.release_step('5.2.2', '6.0.0')['part'] == 'major'
    jump = core.release_step('5.2.2', '5.4.0')
    assert jump['kind'] == 'jump' and '5.3.0' in jump['text']
    assert core.release_step('5.2.2', '5.2.1')['kind'] == 'older'
    assert core.release_step('5.2.2', '5.3.0-rc')['kind'] == 'prerelease'
    assert core.release_step('5.3.0-rc', '5.3.0')['part'] == 'release'
    assert core.release_step('5.2.2', 'main-abc123')['kind'] == 'unknown'


def unreleased(client):
    return [item for item in client.get('/api/overview').get_json()['attention']['items'] if item['type'] == 'unreleased']


def test_the_next_version_on_a_deployment_suggests_recording_it(client, monkeypatch):
    admin = create_user('next-admin', core.PLATFORM_ADMIN)
    _app_obj, prod, _stage = setup_app(released_hours_ago=0.1)
    monkeypatch.setattr(core, 'fetch_deployment_endpoint', answers('1.2.0'))
    core.check_application_deployment(prod)
    db.session.commit()
    login_as(client, admin)
    item = unreleased(client)[0]
    assert item['step']['part'] == 'minor' and item['resolution'] == 'record'
    accept = next(option for option in item['options'] if option['id'] == 'accept')
    assert accept['warning'] == 'Production should run released versions.'


def test_set_aside_items_come_back_when_the_time_or_version_changes(client, monkeypatch):
    admin = create_user('ack-admin', core.PLATFORM_ADMIN)
    app_obj, _prod, stage = setup_app(released_hours_ago=0.1)
    monkeypatch.setattr(core, 'fetch_deployment_endpoint', answers('1.3.0'))
    core.check_application_deployment(stage)
    db.session.commit()
    login_as(client, admin)
    url = f'/api/application/{app_obj.id}/attention/acknowledge'
    assert client.post(url, json={'kind': 'unreleased', 'action': 'snooze', 'version': '1.3.0', 'deployment_id': stage.id}).status_code == 400
    answer = client.post(url, json={'kind': 'unreleased', 'action': 'accept', 'version': '1.3.0', 'deployment_id': stage.id, 'note': 'QA build'})
    assert answer.status_code == 200
    attention = client.get('/api/overview').get_json()['attention']
    assert not unreleased(client)
    assert attention['hidden'][0]['acknowledgement']['action'] == 'accept' and attention['hidden'][0]['acknowledgement']['until_change']

    # Another unreleased build on the same deployment is a new item.
    monkeypatch.setattr(core, 'fetch_deployment_endpoint', answers('1.4.0'))
    core.check_application_deployment(stage)
    db.session.commit()
    assert unreleased(client)[0]['version'] == '1.4.0'

    # "Rolling back" hides it for the rollout window only.
    client.post(url, json={'kind': 'unreleased', 'action': 'redeploy', 'version': '1.4.0', 'deployment_id': stage.id})
    assert not unreleased(client)
    ack = core.AttentionAcknowledgement.query.filter_by(version='1.4.0').one()
    ack.until = utc_now() - timedelta(minutes=1)
    db.session.commit()
    assert unreleased(client)[0]['version'] == '1.4.0'

    # Undo brings an item back at once.
    client.post(url, json={'kind': 'unreleased', 'action': 'accept', 'version': '1.4.0', 'deployment_id': stage.id})
    ack_id = client.get('/api/overview').get_json()['attention']['hidden'][0]['acknowledgement']['id']
    assert client.delete(f'/api/attention/acknowledgements/{ack_id}').status_code == 200
    assert unreleased(client)[0]['version'] == '1.4.0'


def test_a_withdrawn_release_is_no_longer_waited_for(client, monkeypatch):
    admin = create_user('withdraw-admin', core.PLATFORM_ADMIN)
    app_obj, prod, stage = setup_app(released_hours_ago=5)
    monkeypatch.setattr(core, 'fetch_deployment_endpoint', answers('1.0.0'))
    core.check_application_deployment(prod)
    core.check_application_deployment(stage)
    for check in core.DeploymentCheck.query.all():
        check.checked_at -= timedelta(hours=4)
    for event in core.DeploymentVersionEvent.query.all():
        event.observed_at -= timedelta(hours=4)
    db.session.commit()
    login_as(client, admin)
    attention = client.get('/api/overview').get_json()['attention']
    item = next(item for item in attention['items'] if item['type'] == 'unverified')
    assert {option['id'] for option in item['options']} == {'check', 'snooze', 'withdraw'} and item['previous'] == '1.0.0'

    answer = client.post(f'/api/application/{app_obj.id}/versions/withdraw', json={'version': 'v1.1.0', 'reason': 'Broken build'})
    assert answer.status_code == 200 and answer.get_json()['latest'] == '1.0.0'
    assert client.post(f'/api/application/{app_obj.id}/versions/withdraw', json={'version': '1.1.0'}).status_code == 409
    attention = client.get('/api/overview').get_json()['attention']
    assert not [item for item in attention['items'] if item['type'] in ('unverified', 'behind', 'unreleased')]
    assert statuses(app_obj)['1.1.0'] == 'withdrawn'
    versions = client.get(f'/app/{app_obj.id}/versions').get_json()
    withdrawn = next(v for v in versions if v['number'] == '1.1.0')
    assert withdrawn['withdrawn'] and withdrawn['withdrawn_reason'] == 'Broken build'

    # A deployment that still runs the withdrawn release is asked to roll back.
    monkeypatch.setattr(core, 'fetch_deployment_endpoint', answers('1.1.0'))
    core.check_application_deployment(stage)
    db.session.commit()
    item = unreleased(client)[0]
    assert item.get('withdrawn') and item['resolution'] == 'redeploy'
    live = {d['name']: d for d in client.get('/api/deployments/live').get_json()['deployments']}
    assert live['stage']['release_relation'] == 'withdrawn' and live['stage']['latest'] == '1.0.0'

    assert client.post(f'/api/application/{app_obj.id}/versions/restore', json={'version': '1.1.0'}).status_code == 200
    assert not unreleased(client)
    assert Version.query.filter_by(application_id=app_obj.id, number='1.1.0').one().withdrawn_at is None


def test_a_withdrawn_release_is_not_the_latest_in_lists(client):
    app_obj = Application(name='withdrawn-latest')
    project = Project(name='Withdrawn', status='Draft')
    project.applications.append(app_obj)
    db.session.add(project)
    db.session.flush()
    now = utc_now()
    db.session.add(Version(application_id=app_obj.id, number='1.0.0', version_type='semver', change_date=now - timedelta(days=2)))
    db.session.add(Version(application_id=app_obj.id, number='1.1.0', version_type='semver', change_date=now - timedelta(days=1), withdrawn_at=now))
    db.session.commit()
    login_as(client, create_user('lists-admin', PLATFORM_ADMIN))
    listed = next(item for item in client.get('/get_applications_data').get_json() if item['id'] == app_obj.id)
    detailed = client.get(f'/project/{project.id}').get_json()['applications'][0]
    overview = client.get('/api/overview').get_json()['my_applications']['items'][0]
    assert (listed['version_info'], detailed['current_version'], overview['latest']) == ('1.0.0', '1.0.0', '1.0.0')
