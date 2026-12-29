"""Auth routes."""
import logging
import secrets
from datetime import timedelta

from flask import Blueprint, flash, jsonify, make_response, redirect, render_template, request, session, url_for
from sqlalchemy import func, or_
from werkzeug.security import check_password_hash, generate_password_hash

import mailer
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
    clear_sign_in_failures,
    complete_initial_setup_config,
    database_has_any_data,
    end_user_session,
    db,
    get_current_user,
    json_error,
    mail_config_from_request,
    normalize_base_url,
    password_reset_available,
    mail_link_user,
    apply_profile_fields,
    EMAIL_CONFIRMATION_HOURS,
    email_confirmation_allowed,
    accounts_with_email,
    remind_of_account,
    send_email_confirmation,
    sign_in_account_key,
    sign_in_network,
    sign_in_pause,
    user_for_login,
    user_state,
    ChangeLog,
    record_sign_in_failure,
    request_password_reset,
    save_mail_config,
    SETTING_BASE_URL,
    truthy_request_value,
    AccessToken,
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
        username = request.form['username'].strip()
        password = request.form['password']

        user = user_for_login(username)
        account = sign_in_account_key(username, user)
        seconds, _failures = sign_in_pause(account, user)
        if seconds:
            return sign_in_paused(seconds)
        password_ok = user.check_password(password) if user else check_no_password(password)
        if password_ok and user.is_active and not user.email_pending_at:
            session.clear()
            clear_sign_in_failures(user, sign_in_network())
            user.last_login_at = utc_now()
            session['user_id'] = user.id
            session['username'] = user.username
            session['platform_role'] = user.platform_role
            start_user_session(user)
            db.session.commit()
            flash('Logged in successfully.')
            return redirect(url_for('pages.index'))
        if password_ok and not user.is_active:
            flash('This account is disabled.', 'error')
            return redirect(url_for('auth.login'))
        seconds = record_sign_in_failure(account, user)
        if seconds:
            return sign_in_paused(seconds)
        flash('Invalid username or password', 'error')
        return redirect(url_for('auth.login'))
    return login_page()


def login_page(error=None):
    first_run = admin_count() == 0
    return render_template('login.html', error=error, session_ended=request.args.get('ended') == '1', registration_open=first_run, signup_open=not first_run and self_signup_enabled(),
                           reset_open=not first_run and password_reset_available())


def sign_in_paused(seconds):
    """The answer is the same for a right and a wrong password, and for accounts that do not exist."""
    minutes = max(1, -(-seconds // 60))
    text = 'Too many failed attempts. Try again in 1 minute.' if minutes == 1 else f'Too many failed attempts. Try again in {minutes} minutes.'
    response = make_response(login_page(text), 429)
    response.headers['Retry-After'] = str(seconds)
    return response


NO_PASSWORD_HASH = generate_password_hash(secrets.token_urlsafe(16))


def check_no_password(password):
    """Takes as long as a real check, so the answer time does not tell whether the account exists."""
    check_password_hash(NO_PASSWORD_HASH, password)
    return False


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
    """Set a new password from the link in the message."""
    return password_link_page(token, 'password-reset')


@bp.route('/invitation/<token>', methods=['GET', 'POST'])
def accept_invitation(token):
    """An invited user chooses the first password."""
    return password_link_page(token, 'invitation')


@bp.route('/confirm-email/<token>', methods=['GET', 'POST'])
def confirm_email(token):
    """A person who signed up follows the link, which confirms the address, and chooses the first password."""
    return password_link_page(token, 'confirm-email')


def password_link_page(token, purpose):
    """Choose a password with a link from email. It works once: the token depends on the old password."""
    invited = purpose == 'invitation'
    user = mail_link_user(token, purpose)
    if invited and user and not user.invited_at:
        user = None
    form = {'full_name': user.full_name or '', 'job_title': user.job_title or ''} if user else {}
    if request.method == 'POST' and invited:
        form = {key: request.form.get(key, '').strip() for key in ('full_name', 'job_title')}

    def page(step, status=200, error=None):
        response = make_response(render_template('password_reset.html', step=step, error=error, purpose=purpose, form=form,
                                                 account=user.username if user else ''), status)
        response.headers['Referrer-Policy'] = 'no-referrer'  # the address holds the token
        response.headers['Cache-Control'] = 'no-store'
        return response

    if not user:
        return page('expired', 400)
    if request.method == 'GET':
        return page('set')
    password = request.form.get('password', '')
    if len(password) < SIGNUP_MIN_PASSWORD:
        return page('set', 400, f'Use at least {SIGNUP_MIN_PASSWORD} characters for the password.')
    if password != request.form.get('password_confirmation', ''):
        return page('set', 400, 'Password confirmation does not match.')
    if invited:
        profile_error = apply_profile_fields(user, {'job_title': form['job_title']})
        if profile_error:
            return page('set', 400, profile_error)
        user.full_name = form['full_name'][:200]
    user.set_password(password)
    user.email_pending_at = None  # the link came to this address
    clear_sign_in_failures(user)
    UserSession.query.filter_by(user_id=user.id).delete(synchronize_session=False)
    AccessToken.query.filter_by(user_id=user.id).delete(synchronize_session=False)
    log_change('updated', 'user', user.id, user.username,
               {'invitation': 'Accepted the invitation.',
                'confirm-email': 'Confirmed the email address and chose a password.'
                }.get(purpose, 'Set a new password with a link from email.'), user)
    db.session.commit()
    session.clear()
    flash('Your new password is set. Sign in with it.' if purpose == 'password-reset' else 'Your account is ready. Sign in with your new password.', 'success')
    return redirect(url_for('auth.login'))


SIGNUP_TAKEN = 'That username is taken. Try another.'
SIGNUP_TAKEN_CHECK_MAIL = 'That username is taken. If it is yours, check your email or sign in. Otherwise try another.'
SIGNUP_NOT_SENT = 'The message could not be sent. Check the address and try again, or ask an admin.'


@bp.route('/confirm-email', methods=['GET', 'POST'])
def confirm_email_wait():
    """After sign-up: wait for the message, correct the address or send it again."""
    form = session.get('signup')
    if not form or not self_signup_enabled() or not password_reset_available():
        session.pop('signup', None)
        return redirect(url_for('auth.login'))
    if request.method == 'GET':
        return render_template('confirm_email.html', email=form['email'], sent=False)
    corrected = dict(form, email=request.form.get('email', '').strip())
    error = start_signup(corrected, previous_email=form['email'])
    if error in ('', SIGNUP_NOT_SENT):
        session['signup'] = corrected
    return render_template('confirm_email.html', email=corrected['email'], sent=not error, error=error), 400 if error else 200


def start_signup(form, previous_email=None):
    """Sign up with email on: create an account that waits for the link, or, when the address already has one,
    write to its owner instead. The page is the same in both cases, so a visitor cannot learn who has an account.
    previous_email is given when the same visitor corrects the address or asks for the message again.
    Returns the error for the visitor, '' when the message was sent."""
    username, email = form['username'], form['email']
    now = utc_now()
    own = None
    if previous_email:
        own = User.query.filter(func.lower(User.username) == username.lower(), User.email_pending_at.isnot(None),
                                func.lower(User.email) == previous_email.lower()).first()
    if not mailer.is_address(email):
        return 'Enter a valid email address.'
    if not email_confirmation_allowed(email, own):
        return 'Too many messages were sent. Try again in an hour.'

    # An unfinished sign-up holds the name and the address only while its link works.
    link_expired = now - timedelta(hours=EMAIL_CONFIRMATION_HOURS)
    for old in User.query.filter(or_(func.lower(User.username) == username.lower(), func.lower(User.email) == email.lower()),
                                 User.email_pending_at < link_expired).all():
        if old is not own:
            log_change('deleted', 'user', old.id, old.username, 'Removed an unfinished sign-up: its link expired.')
            db.session.delete(old)
    db.session.flush()

    taken = User.query.filter(func.lower(User.username) == username.lower()).first()
    accounts = accounts_with_email(email, exclude_id=own.id if own else None)
    accounts.sort(key=lambda account: ('active', 'invited', 'unconfirmed', 'disabled').index(user_state(account)))
    holder = accounts[0] if accounts else None

    def log_request(entity_id):
        log_change('confirmation requested', 'user', entity_id, username, f'Email confirmation link sent to {email.lower()}.')

    # The name asked for with an address that has an account counts as taken for as long as an unfinished
    # sign-up would hold it: otherwise trying it again would tell the two cases apart.
    held = not previous_email and ChangeLog.query.filter(
        ChangeLog.action == 'confirmation requested', ChangeLog.entity_id.is_(None),
        func.lower(ChangeLog.entity_name) == username.lower(), ChangeLog.created_at > link_expired).first()
    if held or (taken and taken is not own):
        if holder and (held or holder is taken):  # their own account: help them, without saying so here
            log_request(None)
            remind_of_account(holder, wait=False)
        db.session.commit()
        return SIGNUP_TAKEN_CHECK_MAIL

    if holder:
        log_request(None)
        return SIGNUP_NOT_SENT if remind_of_account(holder) else ''

    user = own or new_signup_user(form, secrets.token_urlsafe(32))  # the password is chosen with the link
    user.email = email
    user.email_pending_at = now
    db.session.flush()
    log_request(user.id)
    db.session.commit()
    return SIGNUP_NOT_SENT if send_email_confirmation(user) else ''


def new_signup_user(form, password):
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
    return user


@bp.route('/signup', methods=['GET', 'POST'])
def signup():
    """People create their own account. It starts as a plain user with no access until someone shares a project."""
    if admin_count() == 0:
        return redirect(url_for('auth.register'))
    if 'user_id' in session and get_current_user():
        return redirect(url_for('pages.index'))
    if not self_signup_enabled():
        return render_template('signup.html', closed=True), 403
    confirm = password_reset_available()
    if request.method == 'GET':
        return render_template('signup.html', closed=False, form={}, confirm_email=confirm)

    form = {key: request.form.get(key, '').strip() for key in ('username', 'full_name', 'email', 'avatar_color')}

    def fail(message):
        return render_template('signup.html', closed=False, form=form, error=message, confirm_email=confirm), 400

    if not is_valid_username(form['username']):
        return fail(USERNAME_RULE)
    if confirm:
        error = start_signup(form)
        if error and error != SIGNUP_NOT_SENT:
            return fail(error)
        session.clear()
        session['signup'] = form
        if error:  # the next page lets them correct the address
            return render_template('confirm_email.html', email=form['email'], sent=False, error=error), 400
        return redirect(url_for('auth.confirm_email_wait'))

    password = request.form.get('password', '')
    if len(password) < SIGNUP_MIN_PASSWORD:
        return fail(f'Use at least {SIGNUP_MIN_PASSWORD} characters for the password.')
    if password != request.form.get('password_confirmation', ''):
        return fail('Password confirmation does not match.')
    if User.query.filter(func.lower(User.username) == form['username'].lower()).first():
        return fail(SIGNUP_TAKEN)
    if accounts_with_email(form['email']):
        return fail('Another account already uses this email address.')
    user = new_signup_user(form, password)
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
