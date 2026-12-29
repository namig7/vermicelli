"""Sign-in limit, scheduled backups, the webhook delivery log and alerts about Needs attention items."""
import hashlib
import hmac
import json
from datetime import timedelta

import pytest

import test_url  # first: it points the app at the test database
from test_url import create_user, login_as

import core
import mailer
from main import (
    PLATFORM_ADMIN, Application, ApplicationDeployment, AttentionAlert, ChangeLog, Project, SignInFailure, User, UserSession,
    Version, WebhookDelivery, app, db, get_system_setting, set_system_setting, utc_now,
)

client = test_url.client


# --- Sign-in limit ---

def try_sign_in(client, username='anna', password='wrong', address='203.0.113.5'):
    return client.post('/login', data={'username': username, 'password': password}, headers={'X-Forwarded-For': address})


def make_anna(email='anna@example.com'):
    user = create_user('anna')
    user.email = email
    user.set_password('right password')
    db.session.commit()
    return user


def test_five_wrong_passwords_pause_the_sign_in_even_with_the_right_one(client):
    anna = make_anna()
    for number in range(4):
        assert try_sign_in(client).status_code == 302
    fifth = try_sign_in(client, username='ANNA@example.com'.lower())  # the address is the same account
    assert fifth.status_code == 429 and int(fifth.headers['Retry-After']) > 800
    assert b'Too many failed attempts. Try again in 15 minutes.' in fifth.data
    assert try_sign_in(client, password='right password').status_code == 429
    log = ChangeLog.query.filter_by(action='sign-in paused').all()
    assert len(log) == 1 and log[0].entity_id == anna.id and '203.0.113.5' in log[0].details
    # Another person at another address is not affected, and neither is the owner from elsewhere.
    assert try_sign_in(client, password='right password', address='198.51.100.7').headers['Location'] == '/'


def test_the_pause_ends_and_a_success_clears_the_count(client):
    make_anna()
    for _ in range(5):
        try_sign_in(client)
    for row in SignInFailure.query:
        row.created_at -= timedelta(minutes=16)
    db.session.commit()
    assert try_sign_in(client).status_code == 302          # one more mistake does not pause at once
    assert try_sign_in(client, password='right password').headers['Location'] == '/'
    assert SignInFailure.query.count() == 0


def test_unknown_names_are_limited_the_same_way_and_not_stored(client):
    make_anna()
    answers = [try_sign_in(client, username='MySecretPassword') for _ in range(5)]
    assert [answer.status_code for answer in answers] == [302] * 4 + [429]
    assert 'secret' not in ' '.join(row.account for row in SignInFailure.query).lower()
    entry = ChangeLog.query.filter_by(action='sign-in paused').one()
    assert entry.entity_name == 'Unknown account' and 'secret' not in entry.details.lower()


def test_one_address_trying_many_accounts_is_paused(client):
    for number in range(29):
        assert try_sign_in(client, username=f'user{number}').status_code == 302
    assert try_sign_in(client, username='user30').status_code == 429
    assert try_sign_in(client, username='somebody').status_code == 429
    assert try_sign_in(client, username='somebody', address='198.51.100.7').status_code == 302


def test_guessing_from_many_addresses_does_not_lock_out_a_known_address(client):
    anna = make_anna()
    db.session.add(UserSession(user_id=anna.id, token_hash='x' * 64, ip_address='198.51.100.7'))
    db.session.commit()
    for number in range(30):
        try_sign_in(client, address=f'203.0.113.{number + 1}')
    assert try_sign_in(client, password='right password', address='192.0.2.9').status_code == 429
    assert try_sign_in(client, password='right password', address='198.51.100.7').headers['Location'] == '/'


def test_a_new_password_from_an_admin_ends_the_pause(client):
    anna = make_anna()
    for _ in range(5):
        try_sign_in(client)
    login_as(client, create_user('admin', PLATFORM_ADMIN))
    assert client.put(f'/api/users/{anna.id}', json={'username': 'anna', 'email': 'anna@example.com', 'password': 'another one',
                                                     'password_confirmation': 'another one'}).status_code == 200
    client.get('/logout')
    assert try_sign_in(client, password='another one').headers['Location'] == '/'


@pytest.mark.parametrize('peer, forwarded, proxies, expected', [
    ('127.0.0.1', '6.6.6.6, 203.0.113.5', None, '203.0.113.5'),   # only what our own proxy added
    ('203.0.113.9', '6.6.6.6', None, '203.0.113.9'),              # no proxy: anyone can write the header
    ('172.18.0.2', '6.6.6.6, 203.0.113.5', '1', '203.0.113.5'),
    ('172.18.0.2', '6.6.6.6, 203.0.113.5, 10.0.0.1', '2', '203.0.113.5'),
    ('127.0.0.1', '203.0.113.5', '0', '127.0.0.1'),
    ('127.0.0.1', 'nonsense', None, '127.0.0.1'),
    ('::ffff:203.0.113.5', '', None, '203.0.113.5'),
])
def test_the_visitor_address_cannot_be_made_up(client, monkeypatch, peer, forwarded, proxies, expected):
    monkeypatch.delenv('VERMICELLI_TRUSTED_PROXIES', raising=False)
    if proxies is not None:
        monkeypatch.setenv('VERMICELLI_TRUSTED_PROXIES', proxies)
    with app.test_request_context(environ_base={'REMOTE_ADDR': peer}, headers={'X-Forwarded-For': forwarded}):
        assert core.request_ip_address() == expected


# --- Scheduled backups ---

@pytest.fixture
def folder(monkeypatch, tmp_path):
    monkeypatch.setenv('VERMICELLI_BACKUP_DIR', str(tmp_path / 'copies'))
    return tmp_path / 'copies'


def admin_client(client):
    admin = create_user('admin', PLATFORM_ADMIN)
    admin.email = 'admin@example.com'
    db.session.commit()
    login_as(client, admin)
    return admin


def test_turning_backups_on_makes_one_that_can_be_restored(client, folder):
    admin_client(client)
    url = '/api/system/backup-schedule'
    assert client.put(url, json={'schedule': 'daily'}).status_code == 400              # no password yet
    assert client.put(url, json={'schedule': 'daily', 'password': 'short'}).status_code == 400
    assert client.put(url, json={'schedule': 'hourly', 'password': 'long enough'}).status_code == 400
    state = client.put(url, json={'schedule': 'daily', 'keep': 3, 'password': 'long enough'}).get_json()
    assert state['problem'] is None and state['last_ok'] and len(state['files']) == 1
    assert 'long enough' not in json.dumps(state)
    file = folder / state['files'][0]['name']
    assert file.stat().st_mode & 0o077 == 0
    answer = client.get(f"/api/system/backups/{file.name}")
    payload, error = core.decrypt_backup_payload(json.loads(answer.data), 'long enough')
    assert not error and [user['username'] for user in payload['data']['users']] == ['admin']
    assert 'backup_password' not in {row['key'] for row in payload['data']['system_settings']}
    assert client.get('/api/system/backups/..%2Fverdb.db').status_code == 404
    assert client.get('/api/system/backups/verdb.db').status_code == 404


def test_backups_follow_the_schedule_and_old_ones_are_deleted(client, folder):
    admin_client(client)
    client.put('/api/system/backup-schedule', json={'schedule': 'daily', 'keep': 3, 'password': 'long enough'})
    mine = folder / 'my-own.vmbak'
    mine.write_text('kept')
    day = (utc_now() + timedelta(days=1)).replace(hour=3, minute=0)
    made = [core.run_scheduled_backup(day + timedelta(days=number)) for number in range(1, 6)]
    assert all(made) and core.run_scheduled_backup(day + timedelta(days=5, hours=10)) is None
    assert [name for name, _size, _made in core.scheduled_backup_files()] == made[:1:-1]
    assert mine.exists()


@pytest.mark.parametrize('now, schedule, expected', [
    ('2026-12-28T03:00', 'daily', '2026-12-28T02:00'), ('2026-12-28T01:00', 'daily', '2026-12-27T02:00'),
    ('2026-12-28T03:00', 'weekly', '2026-12-27T02:00'), ('2026-12-27T01:00', 'weekly', '2026-12-20T02:00'),
])
def test_backup_slots(now, schedule, expected):
    parse = core.datetime.fromisoformat
    assert core.backup_slot(parse(now), schedule) == parse(expected)


def test_a_failed_backup_is_reported_once_and_tried_again(client, folder, monkeypatch):
    sent = []
    monkeypatch.setattr(mailer, 'send', lambda config, messages: sent.extend(messages))
    admin_client(client)
    client.put('/api/system/mail', json={'enabled': True, 'host': 'smtp.example.com', 'port': '25', 'security': 'none', 'from_address': 'v@example.com'})
    client.put('/api/system/backup-schedule', json={'schedule': 'daily', 'password': 'long enough'})
    for file in folder.iterdir():
        file.unlink()
    folder.rmdir()
    folder.write_text('not a folder')
    later = utc_now() + timedelta(days=2)
    assert core.run_scheduled_backup(later) is None
    assert core.run_scheduled_backup(later + timedelta(minutes=5)) is None
    assert core.run_scheduled_backup(later + timedelta(hours=1)) is None
    assert len(sent) == 1 and sent[0]['To'] == 'admin@example.com' and str(folder) in sent[0].get_body(('plain',)).get_content()
    attention = client.get('/api/overview').get_json()['attention']
    assert attention['items'][0]['type'] == 'backup' and attention['counts']['backup'] == 1
    folder.unlink()
    assert core.run_scheduled_backup(later + timedelta(hours=2))
    assert 'backup' not in client.get('/api/overview').get_json()['attention']['counts']


def test_a_schedule_that_nothing_runs_is_noticed(client, folder):
    admin_client(client)
    client.put('/api/system/backup-schedule', json={'schedule': 'daily', 'password': 'long enough'})
    assert core.backup_problem() is None
    for hours in range(24):     # whatever the time of day, also while the next one is not late yet
        assert 'was not made' in core.backup_problem(utc_now() + timedelta(days=3, hours=hours))


def test_scheduled_jobs_start_with_the_server(monkeypatch):
    import runpy
    started = []
    monkeypatch.setattr(core, 'start_check_scheduler', lambda: started.append(True))
    runpy.run_path(str(core.BASE_DIR / 'gunicorn.conf.py'))['post_worker_init'](None)
    assert started == [True]


def test_backups_are_for_admins(client, folder):
    login_as(client, create_user('anna'))
    assert client.get('/api/system/backup-schedule').status_code == 403
    assert client.post('/api/system/backups').status_code == 403
    assert client.get('/api/system/backups/vermicelli-auto-20260101-000000.vmbak').status_code == 403


# --- Webhooks ---

@pytest.fixture
def receiver(monkeypatch):
    calls, answers = [], []

    def post(url, body, headers=None):
        calls.append((url, body, headers))
        return answers.pop(0) if answers else (200, None)
    monkeypatch.setattr(core, 'post_webhook', post)
    calls_and_answers = type('Receiver', (), {'calls': calls, 'answers': answers})
    return calls_and_answers


def hooked_app(client, events='release,health,attention', **deployment):
    admin = admin_client(client)
    project = Project(name='Shop', webhook_url='https://hooks.example.com/abc', webhook_events=events)
    app_obj = Application(name='Cart', owner_user_id=admin.id)
    app_obj.projects.append(project)
    db.session.add_all([project, app_obj])
    db.session.flush()
    db.session.add(Version(application_id=app_obj.id, number='1.0.0', change_date=utc_now() - timedelta(days=1)))
    if deployment:
        db.session.add(ApplicationDeployment(application_id=app_obj.id, name='cart-prod', deployment_type='production', base_url='http://cart.example.com',
                                             last_checked_at=utc_now(), **deployment))
    db.session.commit()
    return project, app_obj


def test_a_webhook_is_retried_until_it_arrives(client, receiver):
    project, app_obj = hooked_app(client)
    core.notify_release(app_obj, '1.0.0', '1.1.0', 'Notes', 'admin', 'Manual')
    start = utc_now()
    receiver.answers.extend([(503, 'HTTP Error 503'), (None, 'timed out')])
    assert core.deliver_due_webhooks(start) == 1
    delivery = WebhookDelivery.query.one()
    assert (delivery.status, delivery.attempts, delivery.response_status) == ('pending', 1, 503)
    assert core.deliver_due_webhooks(start + timedelta(seconds=30)) == 0
    assert core.deliver_due_webhooks(start + timedelta(minutes=1)) == 1
    assert core.deliver_due_webhooks(start + timedelta(minutes=5)) == 0
    assert core.deliver_due_webhooks(start + timedelta(minutes=6)) == 1
    db.session.expire_all()
    delivery = WebhookDelivery.query.one()
    assert (delivery.status, delivery.attempts, delivery.error) == ('sent', 3, None)
    assert len({call[2]['X-Vermicelli-Delivery'] for call in receiver.calls}) == 1
    assert json.loads(receiver.calls[0][1])['version'] == '1.1.0'


def test_a_webhook_is_given_up_after_six_attempts_or_a_final_answer(client, receiver):
    project, app_obj = hooked_app(client)
    core.notify_release(app_obj, '1.0.0', '1.1.0', '', 'admin', 'Manual')
    receiver.answers.extend([(500, 'HTTP Error 500')] * 9)
    moment = utc_now()
    for _ in range(9):
        core.deliver_due_webhooks(moment)
        moment += timedelta(hours=7)
    delivery = WebhookDelivery.query.one()
    assert (delivery.status, delivery.attempts) == ('failed', 6)
    core.notify_release(app_obj, '1.1.0', '1.2.0', '', 'admin', 'Manual')
    receiver.answers[:] = [(404, 'HTTP Error 404: Not Found')]
    core.deliver_due_webhooks(utc_now())
    settings = client.get(f'/api/projects/{project.id}/release-settings').get_json()
    assert [(row['status'], row['attempts']) for row in settings['webhook_deliveries']] == [('failed', 1), ('failed', 6)]
    answer = client.post(f"/api/projects/{project.id}/webhook-deliveries/{settings['webhook_deliveries'][0]['id']}/retry")
    assert answer.get_json()['webhook_deliveries'][0]['status'] == 'sent'


def test_an_attempt_that_never_reported_back_is_repeated(client, receiver, monkeypatch):
    project, app_obj = hooked_app(client)
    core.notify_release(app_obj, '1.0.0', '1.1.0', '', 'admin', 'Manual')
    now = utc_now()
    with monkeypatch.context() as patch:
        patch.setattr(core, 'attempt_webhook', lambda delivery, moment: None)   # the process died here
        core.deliver_due_webhooks(now)
    assert core.deliver_due_webhooks(now + timedelta(seconds=60)) == 0
    assert core.deliver_due_webhooks(now + timedelta(seconds=121)) == 1 and len(receiver.calls) == 1


def test_webhooks_are_signed_with_a_secret_shown_once(client, receiver):
    project, app_obj = hooked_app(client)
    url = f'/api/projects/{project.id}/release-settings'
    secret = client.put(url, json={'webhook_signing': 'enable'}).get_json()['webhook_secret']
    state = client.get(url).get_json()
    assert state['webhook_signed'] and secret not in json.dumps(state)
    assert secret not in db.session.get(Project, project.id).webhook_secret
    assert client.post(f'/api/projects/{project.id}/webhook-test').status_code == 200
    _url, body, headers = receiver.calls[0]
    expected = hmac.new(secret.encode(), f"{headers['X-Vermicelli-Timestamp']}.".encode() + body, hashlib.sha256).hexdigest()
    assert headers['X-Vermicelli-Signature'] == f'sha256={expected}' and headers['X-Vermicelli-Event'] == 'test'
    # The backup carries it, so receivers keep accepting messages after a restore.
    ok, error = core.import_backup_payload(core.serialize_backup_payload())
    assert ok, error
    assert core.webhook_secret(Project.query.one()) == secret
    login_as(client, User.query.one())
    client.put(url, json={'webhook_signing': 'disable'})
    client.post(f'/api/projects/{project.id}/webhook-test')
    assert 'X-Vermicelli-Signature' not in receiver.calls[-1][2]


def test_only_managers_see_and_repeat_deliveries(client, receiver):
    project, app_obj = hooked_app(client)
    core.notify_release(app_obj, '1.0.0', '1.1.0', '', 'admin', 'Manual')
    delivery_id = WebhookDelivery.query.one().id
    client.get('/logout')
    login_as(client, create_user('anna'))
    assert client.post(f'/api/projects/{project.id}/webhook-deliveries/{delivery_id}/retry').status_code == 403
    assert client.get(f'/api/projects/{project.id}/release-settings').status_code == 403


def test_deleting_a_project_deletes_its_deliveries(client, receiver):
    project, app_obj = hooked_app(client)
    core.notify_release(app_obj, '1.0.0', '1.1.0', '', 'admin', 'Manual')
    assert client.delete(f'/delete_project/{project.id}').status_code == 200
    assert WebhookDelivery.query.count() == 0


# --- Alerts from Needs attention ---

def alerts():
    return [json.loads(row.payload) for row in WebhookDelivery.query.filter_by(event='attention').order_by(WebhookDelivery.id)]


def test_a_new_problem_is_sent_once(client, receiver, monkeypatch):
    sent = []
    monkeypatch.setattr(mailer, 'send', lambda config, messages: sent.extend(messages))
    project, app_obj = hooked_app(client, version_response='{"version": "1.0.0"}', health_status='healthy')
    app_obj.owner.language = 'ru'
    db.session.commit()
    client.put('/api/system/mail', json={'enabled': True, 'host': 'smtp.example.com', 'port': '25', 'security': 'none', 'from_address': 'v@example.com'})
    now = utc_now()
    assert core.run_attention_alerts(now) == 0
    app_obj.deployments[0].version_response = '{"version": "1.7.0"}'
    db.session.commit()
    assert core.run_attention_alerts(now + timedelta(minutes=1)) == 0       # may be a deploy in progress
    assert core.run_attention_alerts(now + timedelta(minutes=7)) == 1
    assert core.run_attention_alerts(now + timedelta(minutes=8)) == 0
    message, = alerts()
    assert message['items'][0]['type'] == 'unreleased' and message['project'] == 'Shop' and '1.7.0' in message['text']
    assert len(sent) == 1 and sent[0]['To'] == 'admin@example.com'
    text = sent[0].get_body(('plain',)).get_content()
    assert 'cart-prod' in text and '1.7.0' in text and 'which was never released' not in text
    # A failed check hides the version for a moment: that is not a new problem.
    app_obj.deployments[0].version_response = ''
    db.session.commit()
    core.run_attention_alerts(now + timedelta(minutes=10))
    app_obj.deployments[0].version_response = '{"version": "1.7.0"}'
    db.session.commit()
    assert core.run_attention_alerts(now + timedelta(minutes=30)) == 0


def test_problems_from_before_the_feature_are_not_sent(client, receiver):
    hooked_app(client, version_response='{"version": "1.7.0"}', health_status='healthy')
    now = utc_now()
    assert core.run_attention_alerts(now) == 0
    assert core.run_attention_alerts(now + timedelta(hours=1)) == 0 and alerts() == []


def test_hidden_items_are_not_sent_and_are_news_when_they_return(client, receiver):
    project, app_obj = hooked_app(client, version_response='{"version": "1.0.0"}', health_status='healthy')
    now = utc_now()
    core.run_attention_alerts(now)
    deployment = app_obj.deployments[0]
    deployment.version_response = '{"version": "1.7.0"}'
    ack = core.AttentionAcknowledgement(application_id=app_obj.id, deployment_id=deployment.id, kind='unreleased', version='1.7.0',
                                        action='redeploy', until=now + timedelta(minutes=60))
    db.session.add(ack)
    db.session.commit()
    assert core.run_attention_alerts(now + timedelta(minutes=10)) == 0 and AttentionAlert.query.count() == 0
    assert core.run_attention_alerts(now + timedelta(minutes=61)) == 0
    assert core.run_attention_alerts(now + timedelta(minutes=67)) == 1


def test_a_release_that_reaches_no_deployment_is_sent(client, receiver):
    project, app_obj = hooked_app(client, version_response='{"version": "1.0.0"}', health_status='healthy')
    now = utc_now()
    core.run_attention_alerts(now)
    db.session.add(core.DeploymentCheck(deployment_id=app_obj.deployments[0].id, checked_at=now - timedelta(days=1), health_status='healthy', version='1.0.0'))
    db.session.add(Version(application_id=app_obj.id, number='1.1.0', change_date=now))
    db.session.commit()
    assert core.run_attention_alerts(now + timedelta(minutes=59)) == 0
    core.run_attention_alerts(now + timedelta(minutes=61))
    assert core.run_attention_alerts(now + timedelta(minutes=67)) == 1
    assert alerts()[0]['items'][0]['type'] == 'unverified'


def test_projects_that_did_not_ask_for_it_get_no_alert(client, receiver):
    project, app_obj = hooked_app(client, events='release,health', version_response='{"version": "1.0.0"}', health_status='healthy')
    now = utc_now()
    core.run_attention_alerts(now)
    app_obj.deployments[0].version_response = '{"version": "1.7.0"}'
    db.session.commit()
    core.run_attention_alerts(now + timedelta(minutes=1))
    assert core.run_attention_alerts(now + timedelta(minutes=7)) == 1 and alerts() == []


def test_migration_matches_the_models(client):
    import importlib.util
    from alembic.migration import MigrationContext
    from alembic.operations import Operations
    from sqlalchemy import create_engine, inspect
    path = core.BASE_DIR / 'migrations' / 'versions' / '0021_sign_in_limit_webhook_outbox_alerts.py'
    spec = importlib.util.spec_from_file_location('m0021', path)
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    engine = create_engine('sqlite://')
    names = ('sign_in_failures', 'webhook_deliveries', 'attention_alerts')
    with engine.begin() as connection:
        connection.exec_driver_sql('CREATE TABLE project (id INTEGER PRIMARY KEY)')
        connection.exec_driver_sql('CREATE TABLE application (id INTEGER PRIMARY KEY)')
        with Operations.context(MigrationContext.configure(connection)):
            migration.upgrade()
            migration.upgrade()     # safe to repeat
            found = inspect(connection)
            for name in names:
                table = db.metadata.tables[name]
                assert {c['name']: c['nullable'] for c in found.get_columns(name)} == {c.name: c.nullable for c in table.columns}
                assert {i['name'] for i in found.get_indexes(name)} == {i.name for i in table.indexes}
            migration.downgrade()
            assert not set(names) & set(inspect(connection).get_table_names())


def test_a_restore_ends_every_session(client):
    """Accounts come from the backup: an old browser must not end up in the account that got its id."""
    admin = create_user('root', PLATFORM_ADMIN)
    login_as(client, admin)
    assert client.get('/api/me/access-keys').status_code == 200
    assert core.UserSession.query.count() == 1
    core.clear_application_data()
    db.session.commit()
    assert core.UserSession.query.count() == 0


def test_versioned_static_files_are_kept_by_the_browser(client):
    with app.test_request_context():
        address = core.url_for('static', filename='css/shell.css')
    assert 'immutable' in client.get(address).headers['Cache-Control']
    for other in ('/static/css/shell.css', '/static/css/shell.css?v=1'):
        assert 'immutable' not in client.get(other).headers.get('Cache-Control', '')
    assert 'immutable' not in client.get('/static/css/missing.css?v=1').headers.get('Cache-Control', '')


def test_histories_read_together_equal_those_read_alone(client):
    now = utc_now()
    ids = []
    for name in ('one', 'two', 'bare'):
        app_obj = Application(name=name)
        db.session.add(app_obj)
        db.session.flush()
        ids.append(app_obj.id)
        db.session.add(Version(application_id=app_obj.id, number='1.0.0', version_type='semver', change_date=now))
        if name == 'bare':
            continue
        place = ApplicationDeployment(application_id=app_obj.id, name=name, deployment_type='production', base_url='https://example.com')
        db.session.add(place)
        db.session.flush()
        db.session.add(core.DeploymentCheck(deployment_id=place.id, checked_at=now, version='1.0.0' if name == 'one' else '0.9.0', health_status='healthy'))
    db.session.commit()
    together = core.release_histories(ids)
    found = []
    for app_id in ids:
        versions = Version.query.filter_by(application_id=app_id).all()
        alone = core.release_verifications(app_id, versions, now=now)
        assert core.release_verifications(app_id, versions, now=now, history=together[app_id]) == alone
        found.append(alone[versions[0].id]['status'])
    assert found == ['verified', 'pending', 'unmonitored']
