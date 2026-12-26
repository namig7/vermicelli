"""Email: the mail server in setup and System settings, password reset and outage messages."""
import json
import re
import smtplib
import ssl

import pytest

import test_url  # first: it points the app at the test database
from test_url import create_user, login_as

import core
import mailer
from main import (
    PLATFORM_ADMIN,
    SETTING_BASE_URL,
    Application,
    ApplicationDeployment,
    ChangeLog,
    SystemSetting,
    User,
    UserSession,
    app,
    db,
    get_system_setting,
    mail_config,
    password_reset_token,
    serialize_backup_payload,
    set_system_setting,
)

client = test_url.client
SERVER = {'enabled': True, 'host': 'smtp.example.com', 'port': '587', 'security': 'starttls', 'username': 'mailer',
          'password': 's3cret pass', 'from_address': 'vermicelli@example.com', 'from_name': 'Vermicelli'}


@pytest.fixture
def outbox(monkeypatch):
    sent = []
    monkeypatch.setattr(mailer, 'send', lambda config, messages: sent.extend((config, message) for message in messages))
    return sent


def admin_with_mail(client, **changes):
    admin = create_user('admin', PLATFORM_ADMIN)
    admin.email = 'admin@example.com'
    set_system_setting(SETTING_BASE_URL, 'https://vermicelli.example.com')
    db.session.commit()
    login_as(client, admin)
    response = client.put('/api/system/mail', json=dict(SERVER, **changes))
    assert response.status_code == 200, response.get_json()
    return admin


def text_of(message):
    return message.get_body(('plain',)).get_content()


def setup_form(**fields):
    return dict({'username': 'root', 'password': 'password', 'password_confirmation': 'password'}, **fields)


def test_setup_can_skip_email(client):
    body = client.get('/register').data.decode()
    assert 'id="mailStep"' in body and 'id="mailSkip"' in body
    assert client.post('/register', data=setup_form()).status_code == 302
    state = client.get('/api/system/mail').get_json()
    assert state['enabled'] is False and state['password_reset'] is False
    client.get('/logout')
    assert 'Forgot your password?' not in client.get('/login').data.decode()
    assert client.get('/forgot-password').status_code == 403


def test_setup_saves_the_mail_server(client):
    fields = {f'mail_{key}': value for key, value in SERVER.items() if key != 'enabled'}
    fields.update(mail_enabled='1', base_url='https://vermicelli.example.com/')
    # A mistake stops the setup before anything is created.
    assert client.post('/register', data=setup_form(**dict(fields, mail_host='smtp example'))).status_code == 400
    assert client.post('/register', data=setup_form(**dict(fields, base_url=''))).status_code == 400
    assert User.query.count() == 0

    assert client.post('/register', data=setup_form(**fields)).status_code == 302
    assert mail_config()['password'] == 's3cret pass'
    assert get_system_setting(SETTING_BASE_URL) == 'https://vermicelli.example.com'
    client.get('/logout')
    assert 'Forgot your password?' in client.get('/login').data.decode()


def test_setup_test_message_only_before_setup(client, outbox):
    payload = dict(SERVER, to='me@example.com')
    assert client.post('/api/setup/test-mail', json=payload).status_code == 200
    assert outbox[0][1]['To'] == 'me@example.com'
    assert client.post('/api/setup/test-mail', json=dict(payload, to='nope')).status_code == 400
    create_user('admin', PLATFORM_ADMIN)
    assert client.post('/api/setup/test-mail', json=payload).status_code == 403


def test_password_is_encrypted_and_never_shown(client):
    admin_with_mail(client)
    stored = db.session.get(SystemSetting, 'mail_password').value
    assert 's3cret' not in stored
    page = client.get('/api/system/mail').data.decode()
    assert 's3cret' not in page and stored not in page
    assert json.loads(page)['has_password'] is True
    assert 's3cret' not in ' '.join(entry.details for entry in ChangeLog.query.all())
    assert stored not in json.dumps(serialize_backup_payload())


def test_saved_password_stays_with_its_server(client, outbox):
    admin_with_mail(client)
    kept = dict(SERVER, password='', from_name='Releases')
    assert client.put('/api/system/mail', json=kept).status_code == 200
    assert mail_config()['password'] == 's3cret pass'
    # Another server or user must not receive it.
    for change in ({'host': 'evil.example.com'}, {'port': '2525'}, {'username': 'other'}, {'security': 'none'}):
        changed = dict(kept, to='me@example.com', **change)
        assert client.put('/api/system/mail', json=changed).status_code == 400
        assert client.post('/api/system/mail/test', json=changed).status_code == 400
    assert not outbox and mail_config()['host'] == 'smtp.example.com'


def test_mail_settings_are_validated(client):
    create_user('member')
    admin_with_mail(client)
    for change in ({'host': ''}, {'host': 'http://x'}, {'port': '0'}, {'port': '70000'}, {'port': 'x'}, {'security': 'magic'},
                   {'from_address': 'nobody'}, {'from_address': 'a@example.com\nBcc: b@example.com'}):
        assert client.put('/api/system/mail', json=dict(SERVER, **change)).status_code == 400, change
    login_as(client, User.query.filter_by(username='member').one())
    assert client.get('/api/system/mail').status_code == 403
    assert client.put('/api/system/mail', json=SERVER).status_code == 403
    assert client.post('/api/system/mail/test', json=dict(SERVER, to='a@example.com')).status_code == 403


def test_changed_secret_key_is_reported(client, monkeypatch):
    admin_with_mail(client)
    stored = db.session.get(SystemSetting, 'mail_password').value
    monkeypatch.setattr(app, 'secret_key', 'another key')
    assert core.unprotect_secret(stored, 'mail-password') is None
    monkeypatch.undo()
    assert core.unprotect_secret(stored, 'mail-password') == 's3cret pass'
    assert core.unprotect_secret(stored, 'other') is None
    set_system_setting('mail_password', stored[:-4] + 'AAA=')
    db.session.commit()
    state = client.get('/api/system/mail').get_json()
    assert state['password_unreadable'] is True and state['has_password'] is False


def ask_for_link(client, outbox, login):
    del outbox[:]
    client.get('/logout')
    page = client.post('/forgot-password', data={'login': login}, headers={'Host': 'evil.example.com'})
    assert page.status_code == 200
    return page.data


def test_password_reset(client, outbox):
    admin = admin_with_mail(client)
    member = create_user('member')
    member.email, member.language = 'Member@example.com', 'ru'
    db.session.commit()

    known = ask_for_link(client, outbox, 'member@EXAMPLE.com')
    message = outbox[0][1]
    assert message['To'] == 'Member@example.com' and len(outbox) == 1
    text = text_of(message)
    assert 'member' in text and 'Someone asked' not in text  # in the reader's language
    # The link leads to the saved address, whatever host the request named.
    path = re.search(r'https://vermicelli\.example\.com(/reset-password/\S+)', text).group(1)
    assert 'evil' not in text
    assert ask_for_link(client, outbox, 'nobody') == known and not outbox

    login_as(client, admin)
    login_as(client, member)
    client.get('/api/system/settings')
    assert UserSession.query.filter_by(user_id=member.id).count() == 1
    page = client.get(path)
    assert page.status_code == 200 and page.headers['Referrer-Policy'] == 'no-referrer'
    assert client.post(path, data={'password': 'short', 'password_confirmation': 'short'}).status_code == 400
    assert client.post(path, data={'password': 'new password', 'password_confirmation': 'other one'}).status_code == 400
    assert client.post(path, data={'password': 'new password', 'password_confirmation': 'new password'}).status_code == 302
    db.session.expire_all()
    assert member.check_password('new password')
    assert UserSession.query.filter_by(user_id=member.id).count() == 0
    assert 'Your new password is set' in client.get('/login').data.decode()
    # Used once.
    assert client.get(path).status_code == 400


def test_reset_links_stop_working(client, outbox, monkeypatch):
    admin_with_mail(client)
    member = create_user('member')
    member.email = 'member@example.com'
    db.session.commit()
    token = password_reset_token(member)
    assert client.get(f'/reset-password/{token}').status_code == 200
    assert client.get(f'/reset-password/{token[:-2]}xx').status_code == 400
    monkeypatch.setattr(core, 'PASSWORD_RESET_SECONDS', -1)
    assert client.get(f'/reset-password/{token}').status_code == 400
    monkeypatch.undo()
    member.email = 'moved@example.com'
    db.session.commit()
    assert client.get(f'/reset-password/{token}').status_code == 400
    token = password_reset_token(member)
    member.is_active = False
    db.session.commit()
    assert client.get(f'/reset-password/{token}').status_code == 400


def test_reset_messages_are_limited_and_need_the_url(client, outbox):
    admin_with_mail(client)
    member = create_user('member')
    member.email = 'member@example.com'
    db.session.commit()
    client.get('/logout')
    for _ in range(8):
        client.post('/forgot-password', data={'login': 'member'})
    assert len(outbox) == core.PASSWORD_RESETS_PER_HOUR
    set_system_setting(SETTING_BASE_URL, '')
    db.session.commit()
    assert client.post('/forgot-password', data={'login': 'admin'}).status_code == 403
    assert 'Forgot your password?' not in client.get('/login').data.decode()
    assert len(outbox) == core.PASSWORD_RESETS_PER_HOUR


def probe(health):
    result = {'status_code': 200, 'response': '', 'error': None, 'ms': 5}
    return {'base': dict(result), 'version': dict(result), 'health': dict(result)}, health


def test_outage_messages(client, outbox):
    admin = admin_with_mail(client)
    app_obj = Application(name='Payments', owner_user_id=admin.id, oncall_contact='oncall@example.com')
    db.session.add(app_obj)
    db.session.flush()
    deployment = ApplicationDeployment(application_id=app_obj.id, name='prod-eu', base_url='http://10.0.0.5', deployment_type='production')
    db.session.add(deployment)
    db.session.commit()

    def check(health):
        del outbox[:]
        core.check_application_deployment(deployment, probe=probe(health))
        db.session.commit()
        return [(message['To'], message['Subject']) for _, message in outbox]

    assert check('healthy') == []
    down = check('unhealthy')
    assert down == [('admin@example.com', 'Payments: prod-eu is down'), ('oncall@example.com', 'Payments: prod-eu is down')]
    assert f'https://vermicelli.example.com/application/{app_obj.id}' in text_of(outbox[0][1])
    assert check('unhealthy') == []  # once per outage
    assert [subject for _, subject in check('healthy')] == ['Payments: prod-eu is healthy again'] * 2

    app_obj.oncall_contact = '#payments-oncall'
    assert [to for to, _ in check('unhealthy')] == ['admin@example.com']
    client.put('/api/system/mail', json={'outages': False})
    assert check('healthy') == []
    client.put('/api/system/mail', json={'outages': True})
    client.put('/api/system/mail', json={'enabled': False})
    assert check('unhealthy') == []


def test_a_failed_message_is_shown_and_never_breaks_the_check(client, monkeypatch):
    admin = admin_with_mail(client)

    def refuse(config, messages):
        raise mailer.MailError('The mail server refused the connection. Check the host and the port.')

    monkeypatch.setattr(mailer, 'send', refuse)
    client.post('/forgot-password', data={'login': admin.username})
    assert 'refused the connection' in client.get('/api/system/mail').get_json()['last_error']['text']


class FakeServer:
    log = []
    login_error = None

    def __init__(self, host, port, timeout=None, context=None):
        self.log.append(('connect', type(self).__name__, host, port))

    def __enter__(self):
        return self

    def __exit__(self, *details):
        return False

    def starttls(self, context):
        assert context.verify_mode == ssl.CERT_REQUIRED and context.check_hostname
        self.log.append('starttls')

    def login(self, username, password):
        if self.login_error:
            raise self.login_error
        self.log.append(('login', username, password))

    def send_message(self, message):
        self.log.append(('send', message['To']))


def test_sending_encrypts_before_signing_in(monkeypatch):
    class FakeTls(FakeServer):
        pass

    monkeypatch.setattr(smtplib, 'SMTP', FakeServer)
    monkeypatch.setattr(smtplib, 'SMTP_SSL', FakeTls)
    config = {'host': 'mx', 'port': 587, 'security': 'starttls', 'username': 'u', 'password': 'p', 'from_address': 'a@example.com', 'from_name': 'Вермишель'}
    message = mailer.build_message(config, 'b@example.com', 'Hi\nthere', ['<b>one</b>'], link=('Open', 'https://x/?a=1&b=2'))
    assert message['Subject'] == 'Hi there' and '<b>one' not in message.get_body(('html',)).get_content()
    FakeServer.log = []
    mailer.send(config, [message])
    assert FakeServer.log == [('connect', 'FakeServer', 'mx', 587), 'starttls', ('login', 'u', 'p'), ('send', 'b@example.com')]
    FakeServer.log.clear()
    mailer.send(dict(config, security='ssl', port=465, username=''), [message])
    assert FakeServer.log == [('connect', 'FakeTls', 'mx', 465), ('send', 'b@example.com')]
    monkeypatch.setattr(FakeServer, 'login_error', smtplib.SMTPAuthenticationError(535, b'5.7.8 bad'))
    with pytest.raises(mailer.MailError, match='refused the username or password. Server reply: 535 5.7.8 bad'):
        mailer.send(config, [message])
