"""Deployment checks: health without a /health endpoint, confirming failures, timing, reasons,
recovery webhooks and parallel scheduled checks."""
import threading
import time

import test_url  # first: it points the app at the test database
import core
from test_release_insights import make_app

from main import ApplicationDeployment, DeploymentCheck, db, run_scheduled_checks

client = test_url.client


def endpoints(base=(200, 'ok', None), version=(200, '{"version": "1.0.0"}', None), health=(200, '{"status": "ok"}', None)):
    """A fake fetch_deployment_endpoint; each value may be a list, answered in turn."""
    answers = {'base': base, 'version': version, 'health': health}
    calls = []

    def fetch(url):
        key = 'version' if url.endswith('/version') else 'health' if url.endswith('/health') else 'base'
        calls.append(key)
        answer = answers[key]
        if isinstance(answer, list):
            return answer.pop(0) if len(answer) > 1 else answer[0]
        return answer
    fetch.calls = calls
    return fetch


def add_deployment(name='Production', url='https://prod.example.com'):
    app_obj = make_app('api', versions=['1.0.0'])
    deployment = ApplicationDeployment(application_id=app_obj.id, name=name, base_url=url, deployment_type='production')
    db.session.add(deployment)
    db.session.commit()
    return deployment


def test_missing_health_endpoint_falls_back_to_the_base_url(client, monkeypatch):
    deployment = add_deployment()
    monkeypatch.setattr(core, 'fetch_deployment_endpoint', endpoints(health=(404, 'Not Found', None)))
    core.check_application_deployment(deployment)
    assert deployment.health_status == 'reachable'
    assert deployment.last_error is None

    monkeypatch.setattr(core, 'fetch_deployment_endpoint', endpoints(base=(502, 'Bad gateway', None), health=(404, 'Not Found', None)))
    core.check_application_deployment(deployment)
    assert deployment.health_status == 'unhealthy'
    assert deployment.last_error == 'Base URL returned HTTP 502'


def test_a_single_failed_request_is_confirmed_before_the_deployment_is_down(client, monkeypatch):
    deployment = add_deployment()
    flaky = endpoints(health=[(503, '{"status": "down"}', None), (200, '{"status": "ok"}', None)])
    monkeypatch.setattr(core, 'fetch_deployment_endpoint', flaky)
    sent = []
    monkeypatch.setattr(core, 'notify_health_failure', lambda dep: sent.append(dep.name))
    core.check_application_deployment(deployment)
    assert deployment.health_status == 'healthy'
    assert flaky.calls.count('health') == 2
    assert sent == []


def test_a_down_deployment_says_why_and_skips_the_other_requests(client, monkeypatch):
    deployment = add_deployment()
    refused = endpoints(base=(None, '', 'Connection refused'))
    monkeypatch.setattr(core, 'fetch_deployment_endpoint', refused)
    ok, error = core.check_application_deployment(deployment)
    assert not ok and error == 'base: Connection refused'
    assert deployment.health_status == 'unhealthy'
    assert deployment.last_error == 'Base URL: Connection refused'
    assert refused.calls == ['base', 'base']  # checked twice to confirm; /version and /health never requested


def test_health_status_reason_and_response_time_are_stored(client, monkeypatch):
    deployment = add_deployment()

    def slow(url):
        time.sleep(0.02)
        return endpoints(health=(503, '{"status": "degraded"}', None))(url)
    monkeypatch.setattr(core, 'fetch_deployment_endpoint', slow)
    core.check_application_deployment(deployment)
    db.session.commit()
    assert deployment.last_error == 'Health returned HTTP 503 (degraded)'
    assert deployment.response_ms >= 20
    check = DeploymentCheck.query.filter_by(deployment_id=deployment.id).one()
    assert check.response_ms == deployment.response_ms
    with core.app.test_request_context():
        payload = core.serialize_application_deployment(deployment)
    assert payload['response_ms'] == deployment.response_ms and payload['last_error'] == deployment.last_error


def test_recovery_sends_a_webhook(client, monkeypatch):
    deployment = add_deployment()
    events = []
    monkeypatch.setattr(core, 'notify_health_failure', lambda dep: events.append('down'))
    monkeypatch.setattr(core, 'notify_health_recovery', lambda dep: events.append('up'))
    monkeypatch.setattr(core, 'fetch_deployment_endpoint', endpoints(health=(503, '{"status": "down"}', None)))
    core.check_application_deployment(deployment)
    core.check_application_deployment(deployment)
    monkeypatch.setattr(core, 'fetch_deployment_endpoint', endpoints())
    core.check_application_deployment(deployment)
    assert events == ['down', 'up']


def test_scheduled_checks_reach_deployments_in_parallel(client, monkeypatch):
    app_obj = make_app('api', versions=['1.0.0'])
    for index in range(4):
        db.session.add(ApplicationDeployment(application_id=app_obj.id, name=f'node-{index}', base_url=f'https://node{index}.example.com', deployment_type='production'))
    db.session.commit()
    running, peak, lock = [0], [0], threading.Lock()

    def fetch(url):
        with lock:
            running[0] += 1
            peak[0] = max(peak[0], running[0])
        time.sleep(0.05)
        with lock:
            running[0] -= 1
        return endpoints()(url)
    monkeypatch.setattr(core, 'fetch_deployment_endpoint', fetch)
    assert run_scheduled_checks(force=True) == 4
    assert peak[0] > 1
    assert {dep.health_status for dep in ApplicationDeployment.query.all()} == {'healthy'}


def test_describe_fetch_error_reads_like_a_reason():
    from urllib.error import URLError
    assert core.describe_fetch_error(URLError(ConnectionRefusedError(111, 'Connection refused'))) == 'Connection refused'
    assert core.describe_fetch_error(TimeoutError('timed out')) == f'Timed out after {core.CHECK_TIMEOUT} s'
    assert core.describe_fetch_error(URLError('[Errno -2] Name or service not known')) == 'Host not found'


def test_plain_text_counts_as_a_version_only_when_it_looks_like_one():
    for text in ('1.2.0', 'v2.3', '2024.05.1', '1.0.0-rc.1'):
        assert core.reported_deployment_version(text) == text
    for text in ('Not Found', 'Connection refused', 'Timed out after 8 s', '<html>1.0</html>'):
        assert core.reported_deployment_version(text) is None


def test_live_endpoint_lists_deployments_and_full_rows_after_a_newer_check(client, monkeypatch):
    from test_url import create_user, login_as
    from main import PLATFORM_ADMIN, utc_now
    admin = create_user('admin', PLATFORM_ADMIN)
    deployment = add_deployment()
    monkeypatch.setattr(core, 'fetch_deployment_endpoint', endpoints(health=(503, '{"status": "down"}', None)))
    core.check_application_deployment(deployment)
    db.session.commit()
    login_as(client, admin)

    data = client.get('/api/deployments/live').get_json()
    assert data['poll_seconds'] == core.LIVE_POLL_SECONDS
    [state] = data['deployments']
    assert state['health_status'] == 'unhealthy' and state['version'] == '1.0.0'
    assert state['last_error'] == 'Health returned HTTP 503 (down)' and state['application_name'] == 'api'
    assert 'application_deployments' not in data

    app_id = deployment.application_id
    full = client.get(f'/api/deployments/live?application_id={app_id}').get_json()
    assert [row['id'] for row in full['application_deployments']] == [deployment.id]
    since = state['last_checked_at']
    assert 'application_deployments' not in client.get(f'/api/deployments/live?application_id={app_id}&since={since}').get_json()
    deployment.last_checked_at = utc_now()
    db.session.commit()
    later = client.get(f'/api/deployments/live?application_id={app_id}&since={since}').get_json()
    assert 'application_deployments' in later


def test_live_endpoint_needs_a_session(client):
    assert client.get('/api/deployments/live').status_code == 401


def test_deployments_can_be_checked_every_minute():
    assert core.normalize_check_interval('1') == 1
