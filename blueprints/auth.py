"""Auth routes."""
import logging
from flask import Blueprint, flash, jsonify, make_response, redirect, render_template, request, session, url_for
from sqlalchemy import func

from core import (
    AVATAR_COLORS,
    DEFAULT_LANGUAGE,
    DEFAULT_TIMEZONE,
    LANGUAGE_COOKIE,
    LANGUAGES,
    PLATFORM_ADMIN,
    PLATFORM_USER,
    USERNAME_RULE,
    is_valid_username,
    SIGNUP_MIN_PASSWORD,
    log_change,
    self_signup_enabled,
    SETTING_DEFAULT_LANGUAGE,
    SETTING_GIT_PROVIDERS,
    normalize_git_providers,
    git_providers_setting_value,
    set_system_setting,
    User,
    admin_count,
    complete_initial_setup_config,
    database_has_any_data,
    end_user_session,
    db,
    get_current_user,
    json_error,
    mail_config_from_request,
    normalize_base_url,
    password_reset_available,
    password_reset_user,
    request_password_reset,
    save_mail_config,
    SETTING_BASE_URL,
    truthy_request_value,
    UserSession,
    setup_database_config_from_request,
    start_user_session,
    test_setup_database_connection,
    utc_now,
)

bp = Blueprint('auth', __name__)


def mail_fields(form):
    """The mail_* fields of the setup form, without the prefix."""
    return {key[len('mail_'):]: value for key, value in form.items() if key.startswith('mail_')}


@bp.route('/register', methods=['GET', 'POST'])
def register():
    """Public bootstrap registration for the first admin only."""
    registration_open = admin_count() == 0
    if request.method == 'GET':
        return render_template('register.html', registration_open=registration_open)

    if not registration_open:
        return json_error('Public admin registration is closed.', 403)

    def setup_form_error(message):
        if request.headers.get('X-Setup-Wizard') == 'true':
            return json_error(message, 400)
        flash(message)
        return render_template('register.html', registration_open=True), 400

    username = request.form.get('username', '').strip()
    full_name = request.form.get('full_name', '').strip()
    email = request.form.get('email', '').strip()
    password = request.form.get('password', '')
    password_confirmation = request.form.get('password_confirmation', '')
    database_config, database_error = setup_database_config_from_request(request.form)

    if not username or not password:
        return setup_form_error('Username and password are required.')
    if not is_valid_username(username):
        return setup_form_error(USERNAME_RULE)
    if password != password_confirmation:
        return setup_form_error('Password confirmation does not match.')
    if database_error:
        return setup_form_error(database_error)
    mail = base_url = None
    if truthy_request_value(request.form.get('mail_enabled')):
        mail, mail_error = mail_config_from_request(mail_fields(request.form))
        if mail_error:
            return setup_form_error(mail_error)
        base_url = normalize_base_url(request.form.get('base_url'))
        if not base_url:
            return setup_form_error('Enter a full http:// or https:// address, for example https://vermicelli.example.com.')
    if database_config.get('DB_ENGINE') == 'postgres':
        ok, error = test_setup_database_connection(database_config)
        if not ok:
            return setup_form_error(f'Could not connect to PostgreSQL: {error}')

    try:
        complete_initial_setup_config(database_config)
    except Exception as error:
        logging.exception("Initial setup failed")
        return setup_form_error(f'Initial setup failed: {error}')

    if database_has_any_data():
        return setup_form_error('The selected database already contains data. Restore or setup can only run on an empty database.')
    if User.query.filter(func.lower(User.username) == username.lower()).first():
        return setup_form_error('Username already exists.')

    first_user = User(
        username=username,
        full_name=full_name,
        email=email,
        timezone=DEFAULT_TIMEZONE,
        platform_role=PLATFORM_ADMIN
    )
    first_user.set_password(password)
    language = request.form.get('language', '')
    if language in LANGUAGES:
        first_user.language = language
        set_system_setting(SETTING_DEFAULT_LANGUAGE, language)
    if request.form.get('git_providers_sent'):
        set_system_setting(SETTING_GIT_PROVIDERS, git_providers_setting_value(normalize_git_providers(request.form.getlist('git_providers')) or []))
    if mail:
        save_mail_config(mail)  # after complete_initial_setup_config: the password is encrypted with the final SECRET_KEY
        set_system_setting(SETTING_BASE_URL, base_url)
    db.session.add(first_user)
    db.session.commit()

    session.clear()
    session['user_id'] = first_user.id
    session['username'] = first_user.username
    session['platform_role'] = first_user.platform_role
    start_user_session(first_user)
    db.session.commit()
    flash('You are all set up.')
    if request.headers.get('X-Setup-Wizard') == 'true':
        return jsonify({'message': 'You are all set up.', 'redirect_url': url_for('pages.index')})
    return redirect(url_for('pages.index'))


@bp.route('/login', methods=['GET', 'POST'])
def login():
    """Handles user login with session-based authentication."""
    if 'user_id' in session and get_current_user():
        return redirect(url_for('pages.index'))

    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']

        user = User.query.filter_by(username=username).first()
        if user and user.check_password(password) and user.is_active:
            session.clear()
            user.last_login_at = utc_now()
            session['user_id'] = user.id
            session['username'] = user.username
            session['platform_role'] = user.platform_role
            start_user_session(user)
            db.session.commit()
            flash('Logged in successfully.')
            return redirect(url_for('pages.index'))
        elif user and user.check_password(password) and not user.is_active:
            flash('This account is disabled.', 'error')
            return redirect(url_for('auth.login'))
        else:
            flash('Invalid username or password', 'error')
            return redirect(url_for('auth.login'))
    first_run = admin_count() == 0
    return render_template('login.html', registration_open=first_run, signup_open=not first_run and self_signup_enabled(),
                           reset_open=not first_run and password_reset_available())


@bp.route('/forgot-password', methods=['GET', 'POST'])
def forgot_password():
    """Ask for a reset link. The answer is the same whether or not the account exists."""
    available = password_reset_available()
    if request.method == 'POST' and available:
        request_password_reset(request.form.get('login'))
        return render_template('password_reset.html', step='sent')
    return render_template('password_reset.html', step='ask' if available else 'off'), 200 if available else 403


@bp.route('/reset-password/<token>', methods=['GET', 'POST'])
def reset_password(token):
    """Set a new password from the link in the message. It works once: the token depends on the old password."""
    def page(step, status=200, error=None):
        response = make_response(render_template('password_reset.html', step=step, error=error), status)
        response.headers['Referrer-Policy'] = 'no-referrer'  # the address holds the token
        response.headers['Cache-Control'] = 'no-store'
        return response

    user = password_reset_user(token)
    if not user:
        return page('expired', 400)
    if request.method == 'GET':
        return page('set')
    password = request.form.get('password', '')
    if len(password) < SIGNUP_MIN_PASSWORD:
        return page('set', 400, f'Use at least {SIGNUP_MIN_PASSWORD} characters for the password.')
    if password != request.form.get('password_confirmation', ''):
        return page('set', 400, 'Password confirmation does not match.')
    user.set_password(password)
    UserSession.query.filter_by(user_id=user.id).delete(synchronize_session=False)
    log_change('updated', 'user', user.id, user.username, 'Set a new password with a link from email.', user)
    db.session.commit()
    session.clear()
    flash('Your new password is set. Sign in with it.', 'success')
    return redirect(url_for('auth.login'))


@bp.route('/signup', methods=['GET', 'POST'])
def signup():
    """People create their own account. It starts as a plain user with no access until someone shares a project."""
    if admin_count() == 0:
        return redirect(url_for('auth.register'))
    if 'user_id' in session and get_current_user():
        return redirect(url_for('pages.index'))
    if not self_signup_enabled():
        return render_template('signup.html', closed=True), 403
    if request.method == 'GET':
        return render_template('signup.html', closed=False, form={})

    form = {key: request.form.get(key, '').strip() for key in ('username', 'full_name', 'email', 'avatar_color')}
    password = request.form.get('password', '')

    def fail(message):
        return render_template('signup.html', closed=False, form=form, error=message), 400

    if not form['username'] or not password:
        return fail('Username and password are required.')
    if not is_valid_username(form['username']):
        return fail(USERNAME_RULE)
    if len(password) < SIGNUP_MIN_PASSWORD:
        return fail(f'Use at least {SIGNUP_MIN_PASSWORD} characters for the password.')
    if password != request.form.get('password_confirmation', ''):
        return fail('Password confirmation does not match.')
    if User.query.filter(func.lower(User.username) == form['username'].lower()).first():
        return fail('That username is taken. Try another.')

    user = User(username=form['username'], full_name=form['full_name'], email=form['email'],
                timezone=DEFAULT_TIMEZONE, platform_role=PLATFORM_USER)
    language = request.cookies.get(LANGUAGE_COOKIE)
    if language in LANGUAGES:
        user.language = language
    if form['avatar_color'] in AVATAR_COLORS:
        user.avatar_color = form['avatar_color']
    user.set_password(password)
    db.session.add(user)
    db.session.flush()
    log_change('created', 'user', user.id, user.username, 'Signed up from the sign-in page.', user)
    session.clear()
    user.last_login_at = utc_now()
    session['user_id'] = user.id
    session['username'] = user.username
    session['platform_role'] = user.platform_role
    start_user_session(user)
    db.session.commit()
    flash('Your account is ready. Ask an admin or a project owner to share a project with you.')
    return redirect(url_for('pages.index'))


@bp.route('/logout')
def logout():
    """Logs out the user by clearing the session."""
    end_user_session()
    session.clear()
    flash('You have been logged out.')
    return redirect(url_for('auth.login'))


@bp.route('/language/<code>')
def set_language(code):
    """Switch the interface language: saved on the account when signed in, else in a cookie."""
    if code not in LANGUAGES:
        code = DEFAULT_LANGUAGE
    target = request.args.get('next') or ''
    if not target.startswith('/') or target.startswith('//') or '\\' in target:
        target = url_for('auth.login')
    user = get_current_user() if session.get('user_id') else None
    if user:
        user.language = code
        db.session.commit()
    response = redirect(target)
    response.set_cookie(LANGUAGE_COOKIE, code, max_age=60 * 60 * 24 * 365, samesite='Lax')
    return response
