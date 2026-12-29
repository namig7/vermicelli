"""Personal access keys and the read-only MCP address for AI assistants."""
import json
from datetime import timedelta

import pytest

import test_url  # first: it points the app at the test database
from test_url import create_user, login_as

import core
from main import (
    PLATFORM_ADMIN, PROJECT_USER, AccessToken, Application, ApplicationDeployment, ApplicationMembership,
    ApplicationRepositoryBranch, ChangeLog, DeploymentCheck, DeploymentVersionEvent, Project, ProjectMembership, Version, app, db,
    set_system_setting, utc_now,
)
from blueprints.assistants import MODERN_VERSION, TOOLS

client = test_url.client

SHA = {number: (str(index) * 7 + 'abcdef0' * 5)[:40] for index, number in enumerate(('1.0.0', '1.1.0', '1.2.0', '1.3.0'), 1)}


def make_app(name='payments-api', project='Payments', versions=('1.0.0', '1.1.0', '1.2.0', '1.3.0'), runs=None):
    now = utc_now()
    home = Project.query.filter_by(name=project).first() or Project(name=project)
    app_obj = Application(name=name, link='https://github.com/acme/' + name)
    app_obj.projects.append(home)
    db.session.add(app_obj)
    db.session.flush()
    for index, number in enumerate(versions):
        db.session.add(Version(application_id=app_obj.id, number=number, version_type='semver', change_date=now - timedelta(days=len(versions) - index),
                               notes=f'- Work for {number} (c{index}c{index}c{index}c)', actor_username='ci', commit_sha=SHA.get(number)))
    for environment, version in (runs or {'testing': '1.3.0', 'production': '1.1.0'}).items():
        db.session.add(ApplicationDeployment(
            application_id=app_obj.id, name=environment[:4], deployment_type=environment, base_url='https://' + environment + '.example.com',
            version_response=json.dumps({'version': version, 'commit': SHA.get(version)}), health_status='healthy', last_checked_at=now))
    db.session.commit()
    return app_obj


def make_key(user, days=30):
    _row, key = core.create_access_token(user, 'laptop', days)
    db.session.commit()
    return key


def rpc(client, key, method, params=None, headers=None, request_id=1, **extra):
    body = {'jsonrpc': '2.0', 'method': method, 'id': request_id}
    if params is not None:
        body['params'] = params
    if request_id is None:
        del body['id']
    return client.post('/mcp', json=body, headers={'Authorization': f'Bearer {key}', **(headers or {})}, **extra)


def ask(client, key, tool, **arguments):
    result = rpc(client, key, 'tools/call', {'name': tool, 'arguments': arguments}).get_json()['result']
    if result['isError']:
        return result['content'][0]['text']
    assert json.loads(result['content'][0]['text']) == result['structuredContent']
    return result['structuredContent']


def modern(method, name=None, **params):
    params['_meta'] = {'io.modelcontextprotocol/protocolVersion': MODERN_VERSION, 'io.modelcontextprotocol/clientCapabilities': {}}
    headers = {'MCP-Protocol-Version': MODERN_VERSION, 'Mcp-Method': method}
    if name:
        params['name'] = name
        headers['Mcp-Name'] = name
    return params, headers


@pytest.fixture
def admin(client):
    return create_user('root', PLATFORM_ADMIN)


@pytest.fixture
def key(admin):
    return make_key(admin)


# --- Keys ---

def test_a_key_is_shown_once_and_stored_as_a_hash(client, admin):
    admin.set_password('secret password')
    db.session.commit()
    login_as(client, admin)
    wrong = client.post('/api/me/access-keys', json={'name': 'laptop', 'days': 30, 'password': 'no'})
    assert wrong.status_code == 400 and AccessToken.query.count() == 0
    for bad in ({'name': '', 'days': 30}, {'name': 'x' * 81, 'days': 30}, {'name': 'laptop', 'days': 9999}, {'name': 'laptop'}):
        assert client.post('/api/me/access-keys', json={**bad, 'password': 'secret password'}).status_code == 400
    made = client.post('/api/me/access-keys', json={'name': 'laptop', 'days': 90, 'password': 'secret password'})
    raw = made.get_json()['key']
    row = AccessToken.query.one()
    assert made.status_code == 201 and made.get_json()['url'].endswith('/mcp')
    assert raw not in (row.token_hash, row.name) and row.last4 == raw[-4:] and 89 <= (row.expires_at - utc_now()).days <= 90
    listed = client.get('/api/me/access-keys')
    assert raw not in listed.get_data(as_text=True) and listed.get_json()['keys'][0]['last_used_display'] is None
    assert raw not in ' '.join(entry.details or '' for entry in ChangeLog.query)
    assert rpc(client, raw, 'ping').status_code == 200
    assert client.get('/api/me/access-keys').get_json()['keys'][0]['last_used_display']
    assert client.delete(f'/api/me/access-keys/{row.id}').status_code == 200
    assert rpc(client, raw, 'ping').status_code == 401


def test_keys_of_others_cannot_be_seen_or_deleted(client, admin, key):
    login_as(client, create_user('anna'))
    assert client.get('/api/me/access-keys').get_json()['keys'] == []
    assert client.delete(f'/api/me/access-keys/{AccessToken.query.one().id}').status_code == 404


def test_a_key_stops_when_it_expires_or_its_owner_is_disabled(client, admin, key):
    row = AccessToken.query.one()
    row.expires_at = utc_now() - timedelta(seconds=1)
    db.session.commit()
    assert rpc(client, key, 'ping').status_code == 401
    row.expires_at = utc_now() + timedelta(days=1)
    db.session.commit()
    assert rpc(client, key, 'ping').status_code == 200
    admin.is_active = False
    db.session.commit()
    assert rpc(client, key, 'ping').status_code == 401


def test_keys_do_not_survive_a_restore_or_a_deleted_account(client, admin, key):
    anna = create_user('anna')
    make_key(anna)
    db.session.delete(anna)
    db.session.commit()
    assert AccessToken.query.count() == 1
    assert 'access_tokens' not in json.dumps(core.serialize_backup_payload()) and key[-4:] not in json.dumps(core.serialize_backup_payload())
    core.clear_application_data()
    db.session.commit()
    assert AccessToken.query.count() == 0


def test_a_password_link_deletes_the_keys(client, admin, key):
    admin.email = 'root@example.com'
    db.session.commit()
    token = core.password_reset_token(admin)
    done = client.post(f'/reset-password/{token}', data={'password': 'new password 1', 'password_confirmation': 'new password 1'})
    assert done.status_code == 302 and AccessToken.query.count() == 0


# --- Who may ask ---

def test_only_a_valid_key_opens_the_address(client, admin, key):
    login_as(client, admin)     # a signed-in browser is not enough
    refused = client.post('/mcp', json={'jsonrpc': '2.0', 'id': 1, 'method': 'tools/list'})
    assert refused.status_code == 401 and refused.headers['WWW-Authenticate'].startswith('Bearer')
    assert rpc(client, 'vmr_wrong', 'tools/list').status_code == 401
    assert rpc(client, key[:-1], 'tools/list').status_code == 401
    assert client.post(f'/mcp?key={key}', json={}).status_code == 401
    assert client.get('/mcp').status_code == 405 and client.delete('/mcp').status_code == 405


def test_a_key_opens_nothing_else_and_makes_no_session(client, admin, key):
    answer = rpc(client, key, 'ping')
    assert 'Set-Cookie' not in answer.headers
    assert client.get('/api/me', headers={'Authorization': f'Bearer {key}'}).status_code == 401
    app_obj = make_app()
    assert client.post(f'/app/{app_obj.id}/update_version', json={}, headers={'Authorization': f'Bearer {key}'}).status_code == 401
    assert Version.query.count() == 4


def test_pages_of_other_sites_are_refused(client, key):
    assert rpc(client, key, 'ping', headers={'Origin': 'https://evil.example'}).status_code == 403
    assert rpc(client, key, 'ping', headers={'Origin': 'null'}).status_code == 403
    assert rpc(client, key, 'ping', headers={'Origin': 'http://localhost'}).status_code == 200


def test_an_admin_can_turn_it_off(client, admin, key):
    login_as(client, admin)
    assert client.put('/api/system/settings', json={'assistant_access': False}).get_json()['assistant_access'] is False
    assert rpc(client, key, 'tools/list').status_code == 403
    assert client.post('/api/me/access-keys', json={'name': 'x', 'days': 30, 'password': 'x'}).status_code == 403
    client.put('/api/system/settings', json={'assistant_access': True})
    assert rpc(client, key, 'tools/list').status_code == 200


# --- The protocol ---

def test_clients_with_a_handshake(client, key):
    hello = rpc(client, key, 'initialize', {'protocolVersion': '2025-06-18', 'capabilities': {}, 'clientInfo': {'name': 'x', 'version': '1'}}).get_json()['result']
    assert hello['protocolVersion'] == '2025-06-18' and hello['serverInfo']['version'] == core.APP_VERSION and 'tools' in hello['capabilities']
    assert rpc(client, key, 'initialize', {'protocolVersion': '1999-01-01'}).get_json()['result']['protocolVersion'] == '2025-11-25'
    note = rpc(client, key, 'notifications/initialized', request_id=None)
    assert note.status_code == 202 and note.data == b''
    tools = rpc(client, key, 'tools/list', headers={'MCP-Protocol-Version': '2025-06-18'}).get_json()['result']
    assert [tool['name'] for tool in tools['tools']] == list(TOOLS) and 'resultType' not in tools
    assert all(tool['annotations']['readOnlyHint'] and tool['inputSchema']['type'] == 'object' for tool in tools['tools'])
    assert rpc(client, key, 'resources/list').get_json()['error']['code'] == -32601


def test_clients_without_a_handshake(client, key):
    params, headers = modern('server/discover')
    found = rpc(client, key, 'server/discover', params, headers).get_json()['result']
    assert found['resultType'] == 'complete' and MODERN_VERSION in found['supportedVersions'] and found['cacheScope'] == 'private'
    params, headers = modern('tools/list')
    assert rpc(client, key, 'tools/list', params, headers).get_json()['result']['ttlMs'] > 0
    params, headers = modern('tools/call', 'list_applications', arguments={})
    assert rpc(client, key, 'tools/call', params, headers).get_json()['result']['structuredContent']['total'] == 0
    params, headers = modern('nothing/here')
    missing = rpc(client, key, 'nothing/here', params, headers)
    assert missing.status_code == 404 and missing.get_json()['error']['code'] == -32601


def test_headers_must_match_the_body(client, key):
    def code(params, headers, method='tools/call'):
        answer = rpc(client, key, method, params, headers)
        return answer.status_code, answer.get_json()['error']['code']

    params, headers = modern('tools/call', 'list_applications')
    assert code(params, {**headers, 'Mcp-Name': 'get_attention'}) == (400, -32020)
    assert code(params, {**headers, 'Mcp-Method': 'tools/list'}) == (400, -32020)
    assert code(params, {}) == (400, -32020)
    assert rpc(client, key, 'tools/call', params, {**headers, 'Mcp-Name': '=?base64?bGlzdF9hcHBsaWNhdGlvbnM=?='}).status_code == 200
    assert code(params, {**headers, 'Mcp-Name': '=?base64?%%%?='}) == (400, -32020)
    assert code({}, headers) == (400, -32602)
    assert code({}, {'MCP-Protocol-Version': '1900-01-01'}) == (400, -32022)
    params['_meta']['io.modelcontextprotocol/protocolVersion'] = '2030-01-01'
    assert code(params, headers) == (400, -32022)


def test_broken_requests(client, key):
    auth = {'Authorization': f'Bearer {key}'}
    assert client.post('/mcp', data='{', headers=auth).get_json()['error']['code'] == -32700
    for body in ([], [{'jsonrpc': '2.0', 'id': 1, 'method': 'ping'}], {'id': 1, 'method': 'ping'}, {'jsonrpc': '2.0', 'id': None, 'method': 'ping'},
                 {'jsonrpc': '2.0', 'id': 1, 'method': 5}, {'jsonrpc': '2.0', 'id': 1, 'method': 'ping', 'params': []}):
        assert client.post('/mcp', json=body, headers=auth).status_code == 400
    assert client.post('/mcp', data='x' * 70000, headers=auth).status_code == 413
    assert rpc(client, key, 'tools/call', {'name': 'drop_everything'}).get_json()['error']['code'] == -32602
    assert 'Unknown argument "sql"' in ask(client, key, 'list_applications', sql='x')
    for wrong in (0, 101, True, 'ten', None):
        assert 'whole number' in ask(client, key, 'list_applications', limit=wrong)


def test_a_failure_inside_tells_nothing(client, key, monkeypatch):
    monkeypatch.setitem(TOOLS, 'get_attention', (lambda user, arguments: 1 / 0,) + TOOLS['get_attention'][1:])
    assert 'division' not in ask(client, key, 'get_attention') and 'server log' in ask(client, key, 'get_attention')


# --- The answers ---

def test_an_assistant_sees_only_what_its_owner_sees(client, admin):
    mine, other = make_app(), make_app('secret-app', 'Secret')
    anna = create_user('anna')
    db.session.add(ProjectMembership(user_id=anna.id, project_id=mine.projects[0].id, project_role=PROJECT_USER))
    db.session.add(ApplicationMembership(user_id=anna.id, application_id=mine.id, access_level=core.ACCESS_VIEW_ONLY))
    db.session.commit()
    key = make_key(anna)
    assert [item['name'] for item in ask(client, key, 'list_applications')['applications']] == ['payments-api']
    for tool in ('get_application', 'compare_environments', 'list_releases', 'list_events'):
        for wanted in ('secret-app', str(other.id), 'Secret/secret-app'):
            assert ask(client, key, tool, application=wanted).startswith(f'No application "{wanted}"'), tool
    assert 'Secret' not in ask(client, key, 'list_applications', project='Secret').split('Projects:')[1]
    found = ask(client, key, 'find_commit', commit=SHA['1.2.0'])
    assert [item['application'] for item in found['releases']] == ['payments-api']
    assert ask(client, key, 'get_attention') == {'total': 0, 'hidden_by_people': 0, 'items': [], 'about': 'Only applications the owner of this key can change are covered.'}
    assert 'secret' not in json.dumps(ask(client, key, 'list_events')).lower()


def test_applications_and_one_in_detail(client, key):
    app_obj = make_app()
    row = ask(client, key, 'list_applications', search='PAY')['applications'][0]
    assert row['latest_release'] == '1.3.0' and [(d['environment'], d['version'], d['state']) for d in row['deployments']] == [
        ('testing', '1.3.0', 'current'), ('production', '1.1.0', 'behind')]
    assert ask(client, key, 'list_applications', search='nothing')['total'] == 0
    db.session.add(ApplicationRepositoryBranch(application_id=app_obj.id, provider='github', branch_name='main', branch_url='https://github.com/acme/x', is_default=True, commit_sha='f' * 40, commit_note='Next', build_status='success'))
    db.session.commit()
    detail = ask(client, key, 'get_application', application='payments/PAYMENTS-api')
    assert detail['deployments'][1]['commit_check'] == 'match' and detail['default_branch']['build'] == 'success'
    assert detail['latest_release']['commit'] == SHA['1.3.0'] and 'status_text' in detail['latest_release']
    assert ask(client, key, 'get_application', application='pay').endswith('Similar: payments-api.')
    assert ask(client, key, 'get_application') == '"application" is required.'
    make_app('Payments-API', 'Other')
    assert ask(client, key, 'get_application', application='payments-api')['id'] == app_obj.id
    assert 'Several applications' in ask(client, key, 'get_application', application='PAYMENTS-API')


def test_comparing_environments(client, key):
    make_app()
    diff = ask(client, key, 'compare_environments', application='payments-api', **{'from': 'qa', 'to': 'prod'})
    assert [release['version'] for release in diff['releases_missing']] == ['1.3.0', '1.2.0'] and '2 release(s)' in diff['summary']
    assert diff['compare_url'].endswith(f'{SHA["1.1.0"]}...{SHA["1.3.0"]}')
    assert ask(client, key, 'compare_environments', application='payments-api') == diff     # testing is the closest one
    swapped = ask(client, key, 'compare_environments', application='payments-api', **{'from': 'production', 'to': 'testing'})
    assert swapped['releases_missing'] == [] and 'testing is ahead' in swapped['summary']
    assert 'has no staging deployment. It has: testing, production.' in ask(client, key, 'compare_environments', application='payments-api', to='stage')
    assert 'same environment' in ask(client, key, 'compare_environments', application='payments-api', **{'from': 'prod'})
    assert 'Unknown environment' in ask(client, key, 'compare_environments', application='payments-api', to='moon')
    make_app('same', runs={'testing': '1.2.0', 'production': '1.2.0'})
    assert ask(client, key, 'compare_environments', application='same')['summary'] == 'Both run 1.2.0.'
    make_app('odd', runs={'testing': '9.9.9', 'production': '1.2.0'})
    assert 'never released' in ask(client, key, 'compare_environments', application='odd')['summary']


def test_releases(client, key):
    app_obj = make_app()
    Version.query.filter_by(application_id=app_obj.id, number='1.2.0').one().withdrawn_at = utc_now()
    Version.query.filter_by(application_id=app_obj.id, number='1.0.0').one().notes = 'x' * 5000
    db.session.commit()
    listed = ask(client, key, 'list_releases', application='payments-api')
    assert listed['total'] == 4 and [r['version'] for r in listed['releases']] == ['1.3.0', '1.2.0', '1.1.0', '1.0.0']
    assert listed['releases'][0]['running_on'] == ['testing: test'] and listed['releases'][1]['withdrawn'] is True
    assert len(listed['releases'][3]['notes']) < 2100
    assert len(ask(client, key, 'list_releases', application='payments-api', version='v1.1.0')['releases']) == 1
    assert ask(client, key, 'list_releases', application='payments-api', version='7.7.7') == 'payments-api has no release 7.7.7. The latest is 1.3.0.'


def test_finding_a_commit(client, key):
    make_app()
    found = ask(client, key, 'find_commit', commit=SHA['1.2.0'][:10].upper())['releases']
    assert len(found) == 1 and found[0]['release']['version'] == '1.2.0' and found[0]['found_as'] == 'released commit'
    assert [(d['environment'], d['has_commit']) for d in found[0]['deployments']] == [('testing', True), ('production', False)]
    named = ask(client, key, 'find_commit', commit='c1c1c1c' + '0' * 33)['releases']
    assert named[0]['release']['version'] == '1.1.0' and named[0]['found_as'] == 'listed in the release notes'
    assert ask(client, key, 'find_commit', commit=SHA['1.2.0'][:8] + 'f' * 32)['releases'] == []     # same start, another commit
    lost = ask(client, key, 'find_commit', commit='deadbeef')
    assert lost['releases'] == [] and 'git merge-base --is-ancestor deadbeef' in lost['about']
    for bad in ('abc', 'zzzzzzz', '%%%%%%%', "1' or 1=1"):
        assert 'at least 7' in ask(client, key, 'find_commit', commit=bad)


def test_attention_and_events(client, key):
    app_obj = make_app()
    deployment = next(d for d in app_obj.deployments if d.deployment_type == 'production')
    now = utc_now()
    db.session.add(DeploymentVersionEvent(deployment_id=deployment.id, application_id=app_obj.id, deployment_type='production', version='1.1.0', observed_at=now - timedelta(hours=5)))
    for minutes, status in ((60, 'healthy'), (40, 'unhealthy'), (20, 'healthy'), (5, 'unhealthy')):
        db.session.add(DeploymentCheck(deployment_id=deployment.id, checked_at=now - timedelta(minutes=minutes), health_status=status))
    deployment.health_status = 'unhealthy'
    db.session.commit()
    problems = ask(client, key, 'get_attention', project='payments')
    assert problems['items'][0]['kind'] == 'health' and problems['items'][0]['application'] == 'payments-api'
    events = ask(client, key, 'list_events', application='payments-api')
    kinds = [event['kind'] for event in events['events']]
    assert kinds[:3] == ['down', 'recovered', 'down'] and {'release', 'deployed'} <= set(kinds)
    assert {event['kind'] for event in ask(client, key, 'list_events', kind='release')['events']} == {'release'}
    assert len(ask(client, key, 'list_events', limit=2)['events']) == 2
    assert 'must be one of' in ask(client, key, 'list_events', kind='party')


def test_asking_changes_nothing(client, admin, key):
    make_app()
    rpc(client, key, 'ping')    # notes the use of the key
    before = json.dumps(core.serialize_backup_payload()['data'] if 'data' in core.serialize_backup_payload() else {}, default=str, sort_keys=True)
    seen = admin.feed_seen_at
    for tool in TOOLS:
        ask(client, key, tool, **{name: {'application': 'payments-api', 'commit': SHA['1.0.0']}[name] for name in TOOLS[tool][4]})
    after = json.dumps(core.serialize_backup_payload()['data'] if 'data' in core.serialize_backup_payload() else {}, default=str, sort_keys=True)
    assert before == after and admin.feed_seen_at == seen
