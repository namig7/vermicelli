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


def test_invitation(client, outbox):
    admin_with_mail(client)
    body = {'username': 'newbie', 'full_name': 'New Bie', 'email': 'new@example.com', 'platform_role': 'user', 'invite': True}
    assert 'id="sendInvitation"' in client.get('/content/users').data.decode()
    assert client.post('/api/users', json=dict(body, email='')).status_code == 400
    assert User.query.filter_by(username='newbie').first() is None
    created = client.post('/api/users', json=body)
    assert created.status_code == 201 and created.get_json()['state'] == 'invited' and created.get_json()['invitation_error'] == ''
    text = text_of(outbox[0][1])
    assert outbox[0][1]['To'] == 'new@example.com' and 'newbie' in text and 'Admin' in text
    path = re.search(r'https://vermicelli\.example\.com(/invitation/\S+)', text).group(1)
    user = User.query.filter_by(username='newbie').one()

    # The two kinds of links are not interchangeable: a reset link must not live for 7 days.
    token = path.rsplit('/', 1)[1]
    assert client.get(f'/reset-password/{token}').status_code == 400
    assert client.get(f'/invitation/{password_reset_token(user)}').status_code == 400

    details = client.get(f'/api/users/{user.id}').get_json()
    assert details['can_send_link'] is True
    assert client.post(f'/api/users/{user.id}/invitation').status_code == 200 and len(outbox) == 2

    client.get('/logout')
    assert client.post('/login', data={'username': 'newbie', 'password': ''}).headers['Location'].endswith('/login')
    assert 'newbie' in client.get(path).data.decode()
    assert client.post(path, data={'password': 'short', 'full_name': 'Kept Name'}).data.decode().count('Kept Name') == 1
    assert client.post(path, data={'password': 'my password', 'password_confirmation': 'my password',
                                   'full_name': 'Newer Name', 'job_title': 'Engineer'}).status_code == 302
    db.session.expire_all()
    assert (user.full_name, user.job_title, core.user_state(user)) == ('Newer Name', 'Engineer', 'active')
    assert user.check_password('my password') and user.invited_at is None
    assert client.get(path).status_code == 400
    login_as(client, User.query.filter_by(username='admin').one())
    assert client.post(f'/api/users/{user.id}/invitation').status_code == 400


def test_invitation_that_was_not_sent(client, monkeypatch):
    admin_with_mail(client)

    def refuse(config, messages):
        raise mailer.MailError('The mail server refused the recipient.')

    monkeypatch.setattr(mailer, 'send', refuse)
    body = {'username': 'newbie', 'email': 'new@example.com', 'invite': True}
    created = client.post('/api/users', json=body)
    assert created.status_code == 201 and 'refused the recipient' in created.get_json()['invitation_error']
    user_id = created.get_json()['id']
    assert client.post(f'/api/users/{user_id}/invitation').status_code == 502
    # An admin can set the password instead; then nobody waits for the invitation.
    assert client.put(f'/api/users/{user_id}', json={'password': 'by the admin', 'password_confirmation': 'by the admin'}).get_json()['state'] == 'active'


def test_invitations_need_email_and_an_admin(client, outbox):
    admin = create_user('admin', PLATFORM_ADMIN)
    member = create_user('member')
    login_as(client, admin)
    assert 'id="sendInvitation"' not in client.get('/content/users').data.decode()
    body = {'username': 'newbie', 'email': 'new@example.com', 'invite': True}
    assert client.post('/api/users', json=body).status_code == 400
    login_as(client, member)
    assert client.post('/api/users', json=body).status_code == 403
    assert client.post(f'/api/users/{admin.id}/invitation').status_code == 403
    assert not outbox and User.query.count() == 2


def test_invitation_link_expires_after_seven_days(client, monkeypatch):
    admin_with_mail(client)
    user = create_user('newbie')
    user.invited_at = core.utc_now()
    db.session.commit()
    token = core.invitation_token(user)
    assert client.get(f'/invitation/{token}').status_code == 200
    monkeypatch.setattr(core, 'INVITATION_DAYS', -1)
    assert client.get(f'/invitation/{token}').status_code == 400


SIGNUP = {'username': 'visitor', 'full_name': 'Vi Sitor', 'email': 'visitor@example.com'}
PASSWORD = {'password': 'longenough', 'password_confirmation': 'longenough'}


def open_signup(client):
    admin = admin_with_mail(client)
    client.get('/logout')
    return admin


def confirm_path(message):
    return re.search(r'https://vermicelli\.example\.com(/confirm-email/\S+)', text_of(message)).group(1)


def visitor():
    db.session.expire_all()
    return User.query.filter_by(username='visitor').first()


def test_signup_chooses_the_password_after_the_link(client, outbox):
    open_signup(client)
    assert 'name="password"' not in client.get('/signup').data.decode()
    assert client.post('/signup', data=dict(SIGNUP, email='')).status_code == 400
    assert client.post('/signup', data=dict(SIGNUP, email='nope')).status_code == 400
    assert visitor() is None
    # A password sent anyway is ignored.
    assert client.post('/signup', data=dict(SIGNUP, **PASSWORD)).headers['Location'].endswith('/confirm-email')
    assert core.user_state(visitor()) == 'unconfirmed' and not visitor().check_password('longenough')

    # A wrong address can be corrected; the old link stops working.
    assert 'visitor@example.com' in client.get('/confirm-email').data.decode()
    assert client.post('/confirm-email', data={'email': 'right@example.com'}).status_code == 200
    assert outbox[-1][1]['To'] == 'right@example.com'
    assert client.get(confirm_path(outbox[0][1])).status_code == 400

    path = confirm_path(outbox[-1][1])
    assert client.get(path).status_code == 200
    assert core.user_state(visitor()) == 'unconfirmed'  # opening the link is not enough
    assert client.post(path, data={'password': 'short', 'password_confirmation': 'short'}).status_code == 400
    assert client.post(path, data=PASSWORD).headers['Location'].endswith('/login')
    assert core.user_state(visitor()) == 'active' and visitor().full_name == 'Vi Sitor'
    assert client.get(path).status_code == 400
    assert client.get('/api/users').status_code == 401  # not signed in yet
    assert client.get('/confirm-email').headers['Location'].endswith('/login')
    assert client.post('/login', data=dict(PASSWORD, username='visitor')).headers['Location'].endswith('/')


def test_signup_without_email_still_asks_for_a_password(client):
    create_user('admin', PLATFORM_ADMIN)
    assert 'name="password"' in client.get('/signup').data.decode()
    assert client.post('/signup', data=SIGNUP).status_code == 400
    assert client.post('/signup', data=dict(SIGNUP, **PASSWORD)).status_code == 302
    assert core.user_state(visitor()) == 'active'


def test_an_unfinished_signup_frees_the_name_when_its_link_expires(client, outbox):
    open_signup(client)
    client.post('/signup', data=SIGNUP)
    first = visitor().id
    client.get('/logout')
    again = dict(SIGNUP, email='other@example.com')
    assert client.post('/signup', data=again).status_code == 400
    visitor().email_pending_at = core.utc_now() - core.timedelta(hours=25)
    db.session.commit()
    assert client.post('/signup', data=again).status_code == 302
    assert visitor().email == 'other@example.com'
    assert client.get(confirm_path(outbox[0][1])).status_code == 400
    assert User.query.count() == 2 and first


def test_a_missed_link_is_replaced_by_password_reset(client, outbox):
    open_signup(client)
    client.post('/signup', data=SIGNUP)
    client.get('/logout')
    assert client.get('/confirm-email').headers['Location'].endswith('/login')
    client.post('/forgot-password', data={'login': 'visitor'})
    path = re.search(r'https://vermicelli\.example\.com(/reset-password/\S+)', text_of(outbox[-1][1])).group(1)
    assert client.post(path, data=PASSWORD).status_code == 302
    assert core.user_state(visitor()) == 'active'


def test_confirmation_messages_are_limited(client, outbox):
    open_signup(client)
    client.post('/signup', data=SIGNUP)
    codes = [client.post('/confirm-email', data={'email': f'a{n}@example.com'}).status_code for n in range(6)]
    assert codes == [200] * 4 + [400] * 2 and len(outbox) == 5
    client.get('/logout')
    for n in range(6):
        client.post('/signup', data=dict(SIGNUP, username=f'other{n}', email='Target@example.com'))
        client.get('/logout')
    assert sum(message['To'] == 'Target@example.com' for _config, message in outbox) == 5


def test_confirmation_that_was_not_sent(client, monkeypatch):
    open_signup(client)

    def refuse(config, messages):
        raise mailer.MailError('Secret detail about smtp.example.com')

    monkeypatch.setattr(mailer, 'send', refuse)
    page = client.post('/signup', data=SIGNUP)
    assert page.status_code == 400 and 'Secret detail' not in page.data.decode()
    assert client.get('/confirm-email').status_code == 200  # the address can be corrected


def test_admin_and_unconfirmed_users(client, outbox):
    admin = open_signup(client)
    client.post('/signup', data=SIGNUP)
    user_id = visitor().id
    client.get('/logout')
    login_as(client, create_user('member'))
    assert client.post(f'/api/users/{user_id}/confirmation').status_code == 403
    login_as(client, admin)
    details = client.get(f'/api/users/{user_id}').get_json()
    assert details['state'] == 'unconfirmed' and details['can_send_link'] is True
    assert client.post(f'/api/users/{user_id}/confirmation').status_code == 200 and len(outbox) == 2
    # When the message does not arrive, an admin sets the password.
    assert client.put(f'/api/users/{user_id}', json=PASSWORD).get_json()['state'] == 'active'
    assert client.post(f'/api/users/{user_id}/confirmation').status_code == 400


def test_an_invited_admin_does_not_replace_the_last_one(client, outbox):
    admin = admin_with_mail(client)
    body = {'username': 'second', 'email': 'second@example.com', 'platform_role': 'admin', 'invite': True}
    second = db.session.get(User, client.post('/api/users', json=body).get_json()['id'])
    assert core.is_last_admin(admin) and not core.is_last_admin(second)
    second.set_password('a password')
    db.session.commit()
    assert not core.is_last_admin(admin)


def test_waiting_users_survive_a_backup(client, outbox):
    open_signup(client)
    client.post('/signup', data=SIGNUP)
    row = next(row for row in serialize_backup_payload()['data']['users'] if row['username'] == 'visitor')
    assert row['email_pending_at']


def test_signup_with_an_invited_address_sends_the_invitation_again(client, outbox):
    admin_with_mail(client)
    client.post('/api/users', json={'username': 'tester', 'email': 'tester@example.com', 'invite': True})
    client.get('/logout')
    # Another name, same address: no second account, the same page as for a new one.
    assert client.post('/signup', data=dict(SIGNUP, email='Tester@Example.com')).headers['Location'].endswith('/confirm-email')
    assert 'Tester@Example.com' in client.get('/confirm-email').data.decode()
    assert User.query.count() == 2 and len(outbox) == 2
    assert outbox[-1][1]['To'] == 'tester@example.com' and '/invitation/' in text_of(outbox[-1][1])
    client.get('/logout')
    # The invited name with the invited address: "taken", but the message goes out.
    page = client.post('/signup', data=dict(SIGNUP, username='tester', email='tester@example.com'))
    assert page.status_code == 400 and 'username is taken' in page.data.decode() and len(outbox) == 3
    # The invited name with a stranger's address: nothing is sent.
    client.post('/signup', data=dict(SIGNUP, username='tester', email='stranger@example.com'))
    assert len(outbox) == 3 and User.query.count() == 2


def test_signup_does_not_tell_who_has_an_account(client, outbox):
    open_signup(client)
    pages = []
    for name, email in (('first', 'admin@example.com'), ('second', 'nobody@example.com')):
        form = dict(SIGNUP, username=name, email=email)
        answers = [client.post('/signup', data=form), client.get('/confirm-email')]
        client.get('/logout')
        answers.append(client.post('/signup', data=dict(form, email='third@example.com')))  # is the name free?
        pages.append([(a.status_code, a.data.decode().replace(name, 'NAME').replace(email, 'EMAIL')) for a in answers])
        client.get('/logout')
    strip = lambda text: re.sub(r'<label class="vm-avatar-swatch.*?</label>', '', text, flags=re.S)
    assert [(code, strip(text)) for code, text in pages[0]] == [(code, strip(text)) for code, text in pages[1]]
    assert 'already has the account admin' in text_of(outbox[0][1]).replace('\n', ' ')


def test_correcting_the_address_after_hitting_someone_elses(client, outbox):
    open_signup(client)
    client.post('/signup', data=dict(SIGNUP, email='admin@example.com'))
    assert visitor() is None
    assert client.post('/confirm-email', data={'email': 'mine@example.com'}).status_code == 200
    assert visitor().email == 'mine@example.com' and outbox[-1][1]['To'] == 'mine@example.com'
    # And back to an address that has an account: the unfinished one keeps its own address.
    assert client.post('/confirm-email', data={'email': 'admin@example.com'}).status_code == 200
    assert visitor().email == 'mine@example.com' and outbox[-1][1]['To'] == 'admin@example.com'


def test_one_account_per_address(client, outbox):
    admin = admin_with_mail(client)
    body = {'username': 'another', 'email': 'ADMIN@example.com', 'password': 'password', 'password_confirmation': 'password'}
    response = client.post('/api/users', json=body)
    assert response.status_code == 400 and response.get_json()['error'] == 'admin already uses this email address.'
    other = client.post('/api/users', json=dict(body, email='other@example.com')).get_json()
    assert client.put(f"/api/users/{other['id']}", json={'email': 'admin@example.com'}).status_code == 400
    assert client.put(f"/api/users/{other['id']}", json={'email': 'Other@example.com'}).status_code == 200
    assert client.put('/api/me', json={'email': 'other@example.com'}).status_code == 400
    # Several accounts without an address are fine.
    for name in ('noone', 'nobody'):
        assert client.post('/api/users', json=dict(body, username=name, email='')).status_code == 201
    # Accounts from before the rule keep working and are pointed out.
    db.session.get(User, other['id']).email = admin.email
    db.session.commit()
    assert client.put(f"/api/users/{other['id']}", json={'full_name': 'Still Editable'}).status_code == 200
    assert client.get(f"/api/users/{other['id']}").get_json()['email_shared_with'] == ['admin']
    assert client.get('/api/system/mail').get_json()['shared_addresses'] == 1


def test_sign_in_with_the_address(client):
    first = create_user('first')
    first.email = 'First@example.com'
    first.set_password('password')
    db.session.commit()

    def signs_in(login, password='password'):
        client.get('/logout')
        return client.post('/login', data={'username': login, 'password': password}).headers['Location'].endswith('/')

    assert signs_in('first') and signs_in('first@EXAMPLE.com ')
    assert not signs_in('first@example.com', 'wrong') and not signs_in('unknown@example.com')
    second = create_user('second')
    second.email = 'first@example.com'
    second.set_password('password')
    db.session.commit()
    assert not signs_in('first@example.com') and signs_in('first') and signs_in('second')


def test_signup_without_email_refuses_a_used_address(client):
    admin = create_user('admin', PLATFORM_ADMIN)
    admin.email = 'admin@example.com'
    db.session.commit()
    assert client.post('/signup', data={**SIGNUP, **PASSWORD, 'email': 'admin@example.com'}).status_code == 400
    assert visitor() is None
