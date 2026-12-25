"""Commit verification: a deployment must report the released version and the commit it was released from."""
import json

import pytest

import test_url  # first: it points the app at the test database
import core
from test_url import create_user, login_as
from test_release_verification import setup_app, statuses

from main import DeploymentCheck, Version, db

client = test_url.client

RELEASED = '4f9c2d1' + 'a' * 33
OTHER = 'b71e003' + 'c' * 33


def answers(version='1.1.0', commit=RELEASED, healthy=True):
    def fetch(url):
        if url.endswith('/version'):
            return 200, json.dumps({'version': version, **({'commit': commit} if commit else {})}), None
        if url.endswith('/health'):
            return (200, '{"status": "ok"}', None) if healthy else (503, '{"status": "down"}', None)
        return 200, 'ok', None
    return fetch


def check(monkeypatch, deployment, **kwargs):
    monkeypatch.setattr(core, 'fetch_deployment_endpoint', answers(**kwargs))
    core.check_application_deployment(deployment)
    db.session.commit()


def released_app(hours=0.5):
    app_obj, prod, stage = setup_app(released_hours_ago=hours)
    latest = Version.query.filter_by(application_id=app_obj.id, number='1.1.0').one()
    latest.commit_sha = RELEASED
    db.session.commit()
    return app_obj, prod, stage, latest


def commit_state(deployment):
    commits = core.release_commits([deployment.application_id]).get(deployment.application_id, {})
    return core.deployment_commit_state(deployment, commits)['commit_check']


def info_of(app_obj, version, **kwargs):
    return core.release_verifications(app_obj.id, [version], **kwargs)[version.id]


@pytest.mark.parametrize('body, expected', [
    ({'version': '1.0.0', 'commit': RELEASED}, RELEASED),
    ({'version': '1.0.0', 'git_sha': RELEASED[:7].upper()}, RELEASED[:7]),
    ({'version': '1.0.0', 'git': {'commit': {'id': RELEASED}}}, RELEASED),
    ({'version': '1.0.0', 'git': {'commit': {'id': {'full': RELEASED, 'abbrev': RELEASED[:7]}}}}, RELEASED),
    ({'version': '1.0.0', 'build': {'revision': RELEASED}}, RELEASED),
    ({'version': '1.0.0', 'commit': 'unknown'}, None),
    ({'version': '1.0.0', 'commit': RELEASED[:7] + '-dirty'}, None),
    ({'version': '1.0.0'}, None),
])
def test_the_commit_is_read_from_the_version_answer(body, expected):
    assert core.reported_deployment_commit(json.dumps(body)) == expected


def test_plain_text_and_errors_have_no_commit():
    assert core.reported_deployment_commit('1.0.0') is None
    assert core.reported_deployment_commit('Connection refused') is None
    assert core.reported_deployment_commit(None) is None


@pytest.mark.parametrize('commit', [RELEASED, RELEASED[:7]])
def test_same_version_and_same_commit_verify_the_release(client, monkeypatch, commit):
    app_obj, prod, _stage, latest = released_app()
    check(monkeypatch, prod, commit=commit)
    assert latest.verified_commit is True and latest.verified_in == 'Production · prod-eu'
    info = info_of(app_obj, latest)
    assert info['status'] == 'verified' and info['commit_verified'] is True
    assert 'runs commit 4f9c2d1a' in core.release_status_message('1.1.0', info)
    assert commit_state(prod) == 'match'


def test_the_same_version_from_another_commit_does_not_verify(client, monkeypatch):
    app_obj, prod, stage, latest = released_app()
    check(monkeypatch, prod, commit=OTHER)
    assert latest.verified_at is None
    assert statuses(app_obj)['1.1.0'] == 'mismatch'
    message = core.release_status_message('1.1.0', info_of(app_obj, latest))
    assert '4f9c2d1a' in message and 'Production · prod-eu runs b71e003c' in message

    # The released build reaches staging: the release is verified there, production still is not.
    check(monkeypatch, stage)
    assert statuses(app_obj)['1.1.0'] == 'verified' and latest.verified_in == 'Staging · stage'
    assert statuses(app_obj, environment='production')['1.1.0'] == 'mismatch'
    check(monkeypatch, prod)
    assert statuses(app_obj, environment='production')['1.1.0'] == 'verified'


def test_a_deployment_without_a_commit_is_judged_by_its_version_until_one_reports_it(client, monkeypatch):
    app_obj, prod, stage, latest = released_app()
    check(monkeypatch, stage, commit=None)
    info = info_of(app_obj, latest)
    assert info['status'] == 'verified' and info['commit_verified'] is False
    assert 'only the version was compared' in core.release_status_message('1.1.0', info)
    assert commit_state(stage) == 'unreported'
    check(monkeypatch, prod, commit=OTHER)      # does not take the verification away, nor confirm it
    assert latest.verified_in == 'Staging · stage' and latest.verified_commit is False
    check(monkeypatch, prod)
    assert latest.verified_in == 'Production · prod-eu' and latest.verified_commit is True


def test_a_release_without_a_commit_works_as_before(client, monkeypatch):
    app_obj, prod, _stage = setup_app(released_hours_ago=0.5)
    check(monkeypatch, prod, version='1.0.0', commit=OTHER)
    assert statuses(app_obj)['1.0.0'] == 'verified'
    assert commit_state(prod) is None


def test_an_unhealthy_deployment_with_the_right_commit_is_still_failing(client, monkeypatch):
    app_obj, prod, _stage, latest = released_app()
    check(monkeypatch, prod, healthy=False)
    assert latest.verified_at is None and statuses(app_obj)['1.1.0'] == 'failing'


def test_another_commit_needs_attention_and_can_be_set_aside(client, monkeypatch):
    app_obj, prod, _stage, _latest = released_app(hours=5)
    login_as(client, create_user('commit-admin', core.PLATFORM_ADMIN))
    check(monkeypatch, prod, commit=OTHER)

    def attention():
        found = client.get('/api/overview').get_json()['attention']
        return [i for i in found['items'] if i['type'] in core.ACK_KINDS], found['hidden']

    items, _ = attention()
    assert [item['type'] for item in items] == ['commit']
    assert items[0]['commit_short'] == 'b71e003c' and items[0]['released_commit_short'] == '4f9c2d1a'
    answer = client.post(f'/api/application/{app_obj.id}/attention/acknowledge', json={
        'kind': 'commit', 'action': 'accept', 'deployment_id': prod.id, 'version': items[0]['ack_version']})
    assert answer.status_code == 200
    items, hidden = attention()
    assert items == [] and [item['type'] for item in hidden] == ['commit']
    check(monkeypatch, prod, commit='d' * 40)   # a third build under the same number: ask again
    assert [item['type'] for item in attention()[0]] == ['commit']
    check(monkeypatch, prod)
    assert attention() == ([], [])


def test_pages_and_ci_get_the_commits(client, monkeypatch):
    app_obj, prod, _stage, _latest = released_app()
    owner = create_user('commit-ci', core.PLATFORM_ADMIN)
    app_obj.link = 'https://github.com/acme/shop'
    db.session.add(core.VersionIncrement(application_id=app_obj.id, user_id=owner.id, name='ci', api_key_hash=core.api_key_hash('vm_secret'),
                                         api_key_prefix='vm_', api_key_last4='cret', version_part='patch'))
    db.session.commit()
    check(monkeypatch, prod)
    login_as(client, owner)
    url = f'https://github.com/acme/shop/commit/{RELEASED}'
    entry = client.get(f'/api/app/{app_obj.id}/timeline').get_json()['entries'][0]
    assert entry['commit_url'] == url and entry['deployed_in'][0]['commit_check'] == 'match'
    pipeline = client.get(f'/api/application/{app_obj.id}/summary').get_json()['deployments']['pipeline']
    assert next(g for g in pipeline if g['type'] == 'production')['deployments'][0]['commit_url'] == url

    key = {'X-API-Key': 'vm_secret'}
    status = client.get(f'/app/{app_obj.id}/release_status?environment=production', headers=key).get_json()
    assert status['commit'] == RELEASED and status['commit_verified'] is True
    assert next(d for d in status['deployments'] if d['name'] == 'prod-eu')['commit'] == RELEASED
    made = client.post(f'/app/{app_obj.id}/update_version', headers={**key, 'X-Commit-Sha': OTHER}, json={}).get_json()
    assert made['new_version'] == '1.1.1' and made['commit'] == OTHER


def test_backup_keeps_the_commit_and_the_verification(client, monkeypatch):
    app_obj, prod, _stage, _latest = released_app()
    check(monkeypatch, prod)
    row = next(r for r in core.serialize_backup_payload()['data']['versions'] if r['number'] == '1.1.0')
    assert row['commit_sha'] == RELEASED and row['verified_commit'] is True and row['verified_at']


def test_checks_store_the_commit(client, monkeypatch):
    _app, prod, _stage, _latest = released_app()
    check(monkeypatch, prod, commit=OTHER)
    assert DeploymentCheck.query.one().commit_sha == OTHER


def test_a_deployment_from_another_commit_is_not_counted_as_current(client, monkeypatch):
    app_obj, prod, stage, _latest = released_app()
    check(monkeypatch, prod, commit=OTHER)
    check(monkeypatch, stage)
    login_as(client, create_user('commit-count', core.PLATFORM_ADMIN))
    deployments = client.get(f'/api/application/{app_obj.id}/summary').get_json()['deployments']
    assert (deployments['total'], deployments['current'], deployments['other_commit']) == (2, 1, 1)


def waiting_ci(app_obj):
    owner = create_user('waiting-ci', core.PLATFORM_ADMIN)
    db.session.add(core.VersionIncrement(application_id=app_obj.id, user_id=owner.id, name='ci', api_key_hash=core.api_key_hash('vm_wait'),
                                         api_key_prefix='vm_', api_key_last4='wait'))
    db.session.commit()
    return lambda query='': client_get(f'/app/{app_obj.id}/release_status{query}')


def client_get(url):
    return core.app.test_client().get(url, headers={'X-API-Key': 'vm_wait'}).get_json()


def test_asking_for_a_new_release_checks_the_deployments(client, monkeypatch):
    app_obj, prod, _stage, _latest = released_app()
    ask = waiting_ci(app_obj)
    check(monkeypatch, prod, version='1.0.0', commit=OTHER)
    before = DeploymentCheck.query.count()

    # The old version, and a deployment that is down during its restart, leave no trace.
    assert ask()['status'] == 'pending'
    monkeypatch.setattr(core, 'fetch_deployment_endpoint', lambda url: (None, '', 'Connection refused'))
    assert ask()['status'] == 'pending'
    db.session.refresh(prod)
    assert (DeploymentCheck.query.count(), prod.health_status) == (before, 'healthy')

    # The new version is seen at once, without a scheduled check, and stored once.
    monkeypatch.setattr(core, 'fetch_deployment_endpoint', answers())
    status = ask('?environment=production')
    assert (status['status'], status['commit_verified']) == ('verified', True)
    assert {d['name']: d['version'] for d in status['deployments']} == {'prod-eu': '1.1.0', 'stage': None}
    ask('?environment=production')
    assert DeploymentCheck.query.count() == before + 1


def test_a_wrong_commit_is_seen_and_then_the_right_one(client, monkeypatch):
    app_obj, _prod, _stage, _latest = released_app()
    ask = waiting_ci(app_obj)
    monkeypatch.setattr(core, 'fetch_deployment_endpoint', answers(commit=OTHER))
    assert ask()['status'] == 'mismatch'
    stored = DeploymentCheck.query.count()
    assert ask()['status'] == 'mismatch' and DeploymentCheck.query.count() == stored
    monkeypatch.setattr(core, 'fetch_deployment_endpoint', answers())
    assert ask()['commit_verified'] is True


def test_old_verified_and_manual_only_are_not_checked(client, monkeypatch):
    app_obj, prod, stage, _latest = released_app()
    ask = waiting_ci(app_obj)

    def unexpected(url):
        raise AssertionError(f'{url} was requested')
    monkeypatch.setattr(core, 'fetch_deployment_endpoint', unexpected)
    ask('?version=1.0.0')
    prod.check_interval = stage.check_interval = 0
    db.session.commit()
    assert ask()['status'] == 'pending'
    check(monkeypatch, prod)
    prod.check_interval = None
    db.session.commit()
    monkeypatch.setattr(core, 'fetch_deployment_endpoint', unexpected)
    assert ask()['status'] == 'verified'
