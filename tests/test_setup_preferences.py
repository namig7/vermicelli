"""Git providers and the default language: initial setup, System settings and where they apply."""
import test_url  # first: it points the app at the test database
from test_url import create_user, login_as

from main import (
    PLATFORM_ADMIN,
    PLATFORM_USER,
    SETTING_DEFAULT_LANGUAGE,
    SETTING_GIT_PROVIDERS,
    User,
    db,
    get_system_setting,
    set_system_setting,
)

client = test_url.client


def test_setup_saves_language_and_git_providers(client):
    response = client.post('/register', data={
        'username': 'root', 'password': 'password', 'password_confirmation': 'password',
        'language': 'ru', 'git_providers_sent': '1', 'git_providers': ['gitlab', 'nope'],
    })
    assert response.status_code == 302
    assert User.query.filter_by(username='root').one().language == 'ru'
    assert get_system_setting(SETTING_DEFAULT_LANGUAGE) == 'ru'
    assert get_system_setting(SETTING_GIT_PROVIDERS) == 'gitlab'


def test_setup_page_asks_language_first_and_lists_providers(client):
    body = client.get('/register').data.decode()
    assert 'id="languageStep"' in body
    assert 'name="git_providers" value="bitbucket"' in body
    # Providers have their own step, apart from the admin account.
    body = client.get('/register').data.decode()
    assert 'id="gitProvidersStep"' in body and 'id="setupLanguage"' in body


def test_login_has_no_language_switch_and_uses_instance_default(client):
    set_system_setting(SETTING_DEFAULT_LANGUAGE, 'es')
    db.session.commit()
    body = client.get('/login', headers={'Accept-Language': 'en'}).data.decode()
    assert 'vm-lang-switch' not in body
    assert '<html lang="es"' in body


def test_system_settings_git_providers_and_language(client):
    admin = create_user('admin', PLATFORM_ADMIN)
    login_as(client, admin)
    payload = client.get('/api/system/settings').get_json()
    assert payload['git_providers'] == ['github', 'gitlab', 'bitbucket']
    assert payload['default_language'] == 'en'

    response = client.put('/api/system/settings', json={'git_providers': ['bitbucket', 'github'], 'default_language': 'ru'})
    assert response.status_code == 200
    payload = response.get_json()
    assert payload['git_providers'] == ['github', 'bitbucket']
    assert payload['default_language'] == 'ru'

    assert client.put('/api/system/settings', json={'default_language': 'xx'}).status_code == 400
    assert client.put('/api/system/settings', json={'git_providers': 5}).status_code == 400
    # No providers is allowed: only the generic snippets remain.
    assert client.put('/api/system/settings', json={'git_providers': []}).get_json()['git_providers'] == []


def test_only_admins_change_git_providers(client):
    user = create_user('dev', PLATFORM_USER)
    login_as(client, user)
    assert client.put('/api/system/settings', json={'git_providers': ['github']}).status_code == 403


def test_disabled_providers_leave_the_guide_and_page_data(client):
    admin = create_user('admin', PLATFORM_ADMIN)
    login_as(client, admin)
    set_system_setting(SETTING_GIT_PROVIDERS, 'github')
    db.session.commit()
    guide = client.get('/content/guide').data.decode()
    assert 'GitHub Actions' in guide
    assert '.gitlab-ci.yml' not in guide
    assert 'bitbucket-pipelines.yml' not in guide
    page = client.get('/').data.decode()
    assert 'data-git-providers="github"' in page


def test_people_can_sign_up_until_an_admin_turns_it_off(client):
    admin = create_user('admin', PLATFORM_ADMIN)
    assert 'Create an account' in client.get('/login').data.decode()
    response = client.post('/signup', data={'username': 'newbie', 'full_name': 'New Bie', 'email': 'n@example.com',
                                            'password': 'longenough', 'password_confirmation': 'longenough'})
    assert response.status_code == 302
    user = User.query.filter_by(username='newbie').one()
    assert user.platform_role == PLATFORM_USER and user.check_password('longenough')

    client.get('/logout')
    assert client.post('/signup', data={'username': 'Newbie', 'password': 'longenough', 'password_confirmation': 'longenough'}).status_code == 400
    assert client.post('/signup', data={'username': 'short', 'password': 'abc', 'password_confirmation': 'abc'}).status_code == 400

    login_as(client, admin)
    assert client.put('/api/system/settings', json={'self_signup': False}).get_json()['self_signup'] is False
    client.get('/logout')
    assert 'Create an account' not in client.get('/login').data.decode()
    assert client.post('/signup', data={'username': 'late', 'password': 'longenough', 'password_confirmation': 'longenough'}).status_code == 403
    assert User.query.filter_by(username='late').first() is None


def test_sign_up_waits_for_initial_setup(client):
    response = client.get('/signup')
    assert response.status_code == 302 and response.headers['Location'].endswith('/register')


def test_usernames_take_english_letters_and_digits_only(client):
    from main import is_valid_username
    assert is_valid_username('alice2') and is_valid_username('ABC')
    for bad in ('', 'a.b', 'a_b', 'a-b', 'a b', 'алиса', 'ünal', 'x' * 81):
        assert not is_valid_username(bad), bad

    # Initial setup refuses a username with other characters.
    response = client.post('/register', data={'username': 'root.admin', 'password': 'password', 'password_confirmation': 'password'})
    assert User.query.filter_by(username='root.admin').first() is None
    assert response.status_code in (200, 400)

    admin = create_user('admin', PLATFORM_ADMIN)
    # Sign-up.
    assert client.post('/signup', data={'username': 'new_user', 'password': 'longenough', 'password_confirmation': 'longenough'}).status_code == 400
    assert client.post('/signup', data={'username': 'иван', 'password': 'longenough', 'password_confirmation': 'longenough'}).status_code == 400

    # Users API: create and rename.
    login_as(client, admin)
    body = {'full_name': 'X', 'password': 'password', 'password_confirmation': 'password', 'platform_role': PLATFORM_USER}
    assert client.post('/api/users', json=dict(body, username='bad-name')).status_code == 400
    assert client.post('/api/users', json=dict(body, username='good1')).status_code == 201
    good = User.query.filter_by(username='good1').one()
    assert client.put(f'/api/users/{good.id}', json={'username': 'bad name', 'full_name': 'X', 'platform_role': PLATFORM_USER}).status_code == 400
    assert User.query.filter_by(username='good1').one() is not None


def test_avatar_colour_is_picked_at_sign_up_and_changed_in_settings(client):
    from core import AVATAR_COLORS, user_avatar_color
    create_user('admin', PLATFORM_ADMIN)
    page = client.get('/signup').data.decode()
    assert page.count('name="avatar_color"') == len(AVATAR_COLORS)
    client.post('/signup', data={'username': 'painter', 'password': 'longenough', 'password_confirmation': 'longenough',
                                 'avatar_color': 'blueberry'})
    user = User.query.filter_by(username='painter').one()
    assert user.avatar_color == 'blueberry'
    assert 'vm-avatar vm-av-blueberry' in client.get('/').data.decode()

    assert client.put('/api/me', json={'avatar_color': 'beet'}).get_json()['avatar_color'] == 'beet'
    assert client.put('/api/me', json={'avatar_color': 'neon'}).status_code == 400
    assert User.query.filter_by(username='painter').one().avatar_color == 'beet'

    # Accounts without a choice still get a palette colour, and new ones get one at random.
    other = create_user('plain')
    other.avatar_color = None
    assert user_avatar_color(other) in AVATAR_COLORS
    assert create_user('fresh').avatar_color in AVATAR_COLORS


def test_avatar_shows_initials_or_a_chosen_letter(client):
    user = create_user('jdoe', PLATFORM_ADMIN)
    user.full_name = 'John Doe'
    db.session.commit()
    login_as(client, user)
    assert '>JD</button>' in client.get('/').data.decode()

    chosen = client.put('/api/me', json={'avatar_letter': 'q'}).get_json()
    assert (chosen['avatar_letter'], chosen['avatar_text'], chosen['initials']) == ('Q', 'Q', 'JD')
    header = client.get('/').data.decode()
    assert '>Q</button>' in header and 'is-single' in header
    # Other settings keep the letter; unusable letters are refused; an empty one goes back to initials.
    assert client.put('/api/me', json={'full_name': 'Jane Doe'}).get_json()['avatar_text'] == 'Q'
    for bad in ('QQ', '7', 'Ж'):
        assert client.put('/api/me', json={'avatar_letter': bad}).status_code == 400
    assert client.put('/api/me', json={'avatar_letter': ''}).get_json()['avatar_text'] == 'JD'


def test_users_have_optional_work_details(client):
    admin = create_user('admin', PLATFORM_ADMIN)
    worker = create_user('worker')
    login_as(client, worker)

    data = client.put('/api/me', json={'job_title': ' SRE ', 'organization': 'Example Corp', 'department': 'Platform', 'location': 'Berlin'}).get_json()
    assert (data['job_title'], data['organization'], data['department'], data['location']) == ('SRE', 'Example Corp', 'Platform', 'Berlin')
    # Leaving a field out keeps it; sending it empty clears it.
    assert client.put('/api/me', json={'location': ''}).get_json()['job_title'] == 'SRE'
    assert db.session.get(User, worker.id).location is None
    assert client.put('/api/me', json={'department': 'x' * 121}).status_code == 400

    login_as(client, admin)
    updated = client.put(f'/api/users/{worker.id}', json={'username': 'worker', 'platform_role': 'user', 'organization': 'Other Org'}).get_json()
    assert db.session.get(User, worker.id).organization == 'Other Org'
    assert updated is not None
    created = client.post('/api/users', json={'username': 'newbie', 'password': 'longenough', 'password_confirmation': 'longenough',
                                               'job_title': 'Analyst'})
    assert created.status_code in (200, 201)
    assert User.query.filter_by(username='newbie').one().job_title == 'Analyst'


def test_users_bulk_actions_skip_self_and_last_admin(client):
    admin = create_user('admin', PLATFORM_ADMIN)
    one = create_user('one')
    two = create_user('two')
    login_as(client, admin)
    ids = [admin.id, one.id, two.id]

    result = client.post('/api/users/bulk', json={'action': 'disable', 'ids': ids}).get_json()
    assert (result['updated'], result['skipped']) == (2, 1)
    assert db.session.get(User, admin.id).is_active is True
    assert not db.session.get(User, one.id).is_active

    client.post('/api/users/bulk', json={'action': 'enable', 'ids': [one.id, two.id]})
    assert db.session.get(User, two.id).is_active

    assert client.post('/api/users/bulk', json={'action': 'set_work', 'ids': ids}).status_code == 400

    client.post('/api/users/bulk', json={'action': 'set_role', 'ids': ids, 'platform_role': 'admin'})
    assert db.session.get(User, one.id).platform_role == PLATFORM_ADMIN

    result = client.post('/api/users/bulk', json={'action': 'delete', 'ids': ids}).get_json()
    assert result['updated'] == 2
    assert db.session.get(User, admin.id) is not None and db.session.get(User, one.id) is None

    login_as(client, create_user('plain'))
    assert client.post('/api/users/bulk', json={'action': 'enable', 'ids': ids}).status_code == 403


def test_files_named_in_stylesheets_exist():
    import re
    from pathlib import Path
    css = Path(__file__).resolve().parent.parent / 'static' / 'css'
    checked = 0
    for sheet in css.rglob('*.css'):
        for target in re.findall(r'url\(\s*["\']?([^"\')]+)', sheet.read_text(encoding='utf-8')):
            if target.startswith(('data:', '#', 'http', '%23')):
                continue
            checked += 1
            assert (sheet.parent / target).is_file(), f'{sheet.name}: {target}'
    assert checked


def test_about_and_documentation_show_the_release_animation(client):
    login_as(client, create_user('reader'))
    for page in ('about', 'guide'):
        body = client.get(f'/content/{page}').data.decode()
        assert body.count('<cicd-animation>') == 1 and 'js/cicd-animation.js' in body


def test_website_is_linked_from_the_app(client):
    from core import DOCKER_HUB_URL, WEBSITE_URL
    login_as(client, create_user('visitor', PLATFORM_ADMIN))
    for path in ('/', '/content/about', '/content/guide'):
        page = client.get(path).data.decode()
        assert f'href="{WEBSITE_URL}"' in page and f'href="{DOCKER_HUB_URL}"' in page, path
    client.get('/logout')
    assert f'href="{WEBSITE_URL}"' in client.get('/login').data.decode()


def test_documentation_shows_a_neutral_address_until_one_is_set(client):
    login_as(client, create_user('reader', PLATFORM_ADMIN))
    for path in ('/content/guide', '/content/about'):
        page = client.get(path).data.decode()
        assert 'http://localhost/' not in page and 'https://vermicelli.example.com' in page, path


def test_a_lost_session_does_not_put_the_sign_in_page_inside_the_shell(client):
    create_user('admin', PLATFORM_ADMIN)
    piece = client.get('/content/users', headers={'X-Requested-With': 'XMLHttpRequest'})
    assert piece.status_code == 401 and piece.headers['X-Signed-Out'] == '1'
    assert client.get('/api/users').headers['X-Signed-Out'] == '1'
    # Opened as a page, it still leads to the sign-in page.
    assert client.get('/content/users').headers['Location'].endswith('/login')
    assert 'Your session has ended' in client.get('/login?ended=1').data.decode()
    assert 'Your session has ended' not in client.get('/login').data.decode()
