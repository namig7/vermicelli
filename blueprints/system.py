"""System routes."""
import csv
import io
import json
import logging
import math
from datetime import datetime
from flask import Blueprint, Response, jsonify, render_template, request, send_file, session
from sqlalchemy import func, or_

import mailer
from core import (
    SETTING_BASE_URL,
    get_system_setting,
    CHECK_INTERVAL_CHOICES,
    SETTING_CHECK_INTERVAL,
    SETTING_ROLLOUT_WINDOW,
    ROLLOUT_WINDOW_CHOICES,
    rollout_window_minutes,
    SETTING_CHECKS_LAST_RUN,
    deployment_check_interval,
    run_scheduled_checks,
    project_status_sets,
    project_status_usage,
    save_project_status_sets,
    normalize_base_url,
    normalize_git_providers,
    git_providers_setting_value,
    enabled_git_providers,
    default_language,
    self_signup_enabled,
    SETTING_ASSISTANTS,
    assistant_access_enabled,
    SETTING_SELF_SIGNUP,
    GIT_PROVIDERS,
    SETTING_GIT_PROVIDERS,
    SETTING_DEFAULT_LANGUAGE,
    LANGUAGES,
    DEFAULT_LANGUAGE,
    public_base_url,
    shared_email_count,
    set_system_setting,
    BACKUP_FILE_PATTERN,
    BACKUP_KEEP_CHOICES,
    BACKUP_MIN_PASSWORD,
    BACKUP_SCHEDULES,
    BACKUP_VERSION,
    SETTING_BACKUP_KEEP,
    SETTING_BACKUP_LAST_ERROR,
    SETTING_BACKUP_LAST_OK,
    SETTING_BACKUP_PASSWORD,
    SETTING_BACKUP_SCHEDULE,
    SETTING_BACKUP_SINCE,
    backup_folder,
    backup_keep,
    backup_problem,
    backup_schedule,
    protect_secret,
    run_scheduled_backup,
    scheduled_backup_files,
    scheduled_backup_password,
    ChangeLog,
    DB_NAME,
    ENCRYPTED_BACKUP_FORMAT,
    PLATFORM_ADMIN,
    User,
    admin_count,
    backup_request_value,
    backup_validation_summary,
    complete_initial_setup_config,
    database_has_any_data,
    db,
    decrypt_backup_payload,
    encrypt_backup_payload,
    encrypted_backup_payload_from_request,
    format_datetime_for_user,
    get_current_user,
    has_platform_role,
    import_backup_payload,
    json_error,
    mail_config,
    mail_config_from_request,
    mail_enabled,
    mail_attention_enabled,
    mail_outages_enabled,
    mail_test_message,
    password_reset_available,
    save_mail_config,
    SETTING_MAIL_ATTENTION,
    SETTING_MAIL_ENABLED,
    SETTING_MAIL_LAST_ERROR,
    SETTING_MAIL_LAST_SENT,
    SETTING_MAIL_OUTAGES,
    SETTING_MAIL_PASSWORD,
    ui_language_for,
    log_change,
    login_required,
    serialize_backup_payload,
    serialize_change_log,
    setup_database_config_from_request,
    setup_is_available,
    test_setup_database_connection,
    utc_now,
    validate_backup_payload,
)

bp = Blueprint('system', __name__)


@bp.route('/content/system-settings')
@login_required
def system_settings_content():
    current = get_current_user()
    if not has_platform_role(current, PLATFORM_ADMIN):
        return json_error('You do not have permission to access system settings.', 403)
    return render_template('system_settings.html')


@bp.route('/api/system/logs')
@login_required
def system_logs():
    current = get_current_user()
    if not has_platform_role(current, PLATFORM_ADMIN):
        return json_error('Only admins can view system logs.', 403)
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 10, type=int)
    search_query = request.args.get('search', '', type=str).strip()
    page = max(page, 1)
    per_page = min(max(per_page, 1), 100)
    query = ChangeLog.query.order_by(ChangeLog.created_at.desc(), ChangeLog.id.desc())
    if search_query:
        search_like = f'%{search_query.lower()}%'
        query = query.filter(or_(
            func.lower(ChangeLog.action).like(search_like),
            func.lower(ChangeLog.entity_type).like(search_like),
            func.lower(ChangeLog.entity_name).like(search_like),
            func.lower(ChangeLog.details).like(search_like),
            func.lower(ChangeLog.actor_username).like(search_like),
        ))
    total_items = query.count()
    total_pages = max(1, math.ceil(total_items / per_page)) if total_items else 1
    page = min(page, total_pages)
    entries = query.offset((page - 1) * per_page).limit(per_page).all()
    return jsonify({
        'logs': [serialize_change_log(entry, current) for entry in entries],
        'page': page,
        'per_page': per_page,
        'total_items': total_items,
        'total_pages': total_pages,
        'has_prev': page > 1,
        'has_next': page < total_pages,
    })


@bp.route('/api/system/logs/download')
@login_required
def download_system_logs():
    current = get_current_user()
    if not has_platform_role(current, PLATFORM_ADMIN):
        return json_error('Only admins can download system logs.', 403)
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(['date', 'actor', 'action', 'entity_type', 'entity_id', 'entity_name', 'details'])
    entries = ChangeLog.query.order_by(ChangeLog.created_at.desc(), ChangeLog.id.desc()).all()
    for entry in entries:
        writer.writerow([
            format_datetime_for_user(entry.created_at, current) if entry.created_at else '',
            entry.actor_username or 'system',
            entry.action,
            entry.entity_type,
            entry.entity_id or '',
            entry.entity_name or '',
            entry.details or '',
        ])
    filename = f"vermicelli-change-logs-{utc_now().strftime('%Y%m%d-%H%M%S')}.csv"
    return Response(
        output.getvalue(),
        mimetype='text/csv',
        headers={'Content-Disposition': f'attachment; filename="{filename}"'}
    )


@bp.route('/api/system/verify-admin-password', methods=['POST'])
@login_required
def verify_system_admin_password():
    current = get_current_user()
    if not has_platform_role(current, PLATFORM_ADMIN):
        return json_error('Only admins can verify system access.', 403)
    admin_password = backup_request_value('admin_password')
    if not admin_password or not current.check_password(admin_password):
        return json_error('Current admin password is incorrect.', 400)
    return jsonify({'message': 'Admin password verified.'})


@bp.route('/api/system/backup', methods=['POST'])
@login_required
def export_system_backup():
    current = get_current_user()
    if not has_platform_role(current, PLATFORM_ADMIN):
        return json_error('Only admins can export system backups.', 403)

    backup_password = backup_request_value('backup_password')
    encrypted_payload, error = encrypt_backup_payload(serialize_backup_payload(), backup_password)
    if error:
        return json_error(error, 400)

    log_change('exported', 'backup', None, 'System backup', 'Exported encrypted system backup.', current)
    db.session.commit()
    filename = f"vermicelli-backup-{utc_now().strftime('%Y%m%d-%H%M%S')}.vmbak"
    return Response(
        json.dumps(encrypted_payload, indent=2, sort_keys=True),
        mimetype='application/json',
        headers={
            'Content-Disposition': f'attachment; filename="{filename}"'
        }
    )


@bp.route('/api/system/backup/import', methods=['POST'])
@login_required
def import_system_backup():
    current = get_current_user()
    if not has_platform_role(current, PLATFORM_ADMIN):
        return json_error('Only admins can import system backups.', 403)

    admin_password = backup_request_value('admin_password')
    if not admin_password or not current.check_password(admin_password):
        return json_error('Current admin password is incorrect.', 400)

    backup_password = backup_request_value('backup_password')
    encrypted_payload, error = encrypted_backup_payload_from_request()
    if error:
        return json_error(error, 400)

    payload, error = decrypt_backup_payload(encrypted_payload, backup_password)
    if error:
        return json_error(error, 400)

    actor_username = current.username
    ok, error = import_backup_payload(payload)
    if not ok:
        return json_error(error, 400)

    restored_actor = User.query.filter_by(username=actor_username).first()
    db.session.add(ChangeLog(
        action='restored',
        entity_type='backup',
        entity_name='System backup',
        details='Restored encrypted system backup.',
        actor_user_id=restored_actor.id if restored_actor else None,
        actor_username=actor_username,
    ))
    db.session.commit()
    session.clear()
    return jsonify({'message': 'Backup imported successfully. Please sign in again.'})


def backup_schedule_payload(current):
    done = get_system_setting(SETTING_BACKUP_LAST_OK)
    password = scheduled_backup_password()
    return {
        'schedule': backup_schedule(),
        'keep': backup_keep(),
        'keep_choices': list(BACKUP_KEEP_CHOICES),
        'has_password': bool(password),
        'folder': str(backup_folder()),
        'last_ok': format_datetime_for_user(datetime.fromisoformat(done), current) if done else None,
        'problem': backup_problem(),
        'files': [{'name': name, 'size': size, 'made': format_datetime_for_user(made, current)} for name, size, made in scheduled_backup_files()],
    }


@bp.route('/api/system/backup-schedule', methods=['GET', 'PUT'])
@login_required
def system_backup_schedule():
    """When Vermicelli makes a backup by itself, and the backups it has made. Admins only."""
    current = get_current_user()
    if not has_platform_role(current, PLATFORM_ADMIN):
        return json_error('Only admins can change backups.', 403)
    if request.method == 'PUT':
        payload = request.get_json(silent=True) or {}
        schedule, keep, password = payload.get('schedule'), payload.get('keep', backup_keep()), str(payload.get('password') or '')
        if schedule not in BACKUP_SCHEDULES:
            return json_error('Pick one of the backup schedules.', 400)
        if isinstance(keep, bool) or keep not in BACKUP_KEEP_CHOICES:
            return json_error('Pick how many backups to keep.', 400)
        if password and len(password) < BACKUP_MIN_PASSWORD:
            return json_error(f'Use at least {BACKUP_MIN_PASSWORD} characters for the password.', 400)
        if schedule != 'off' and not password and not scheduled_backup_password():
            return json_error('Enter a password for the backups.', 400)
        if password:
            set_system_setting(SETTING_BACKUP_PASSWORD, protect_secret(password, 'backup-password'))
        first_run = schedule != 'off' and (password or backup_schedule() == 'off')
        if first_run:
            set_system_setting(SETTING_BACKUP_SINCE, utc_now().isoformat())
            set_system_setting(SETTING_BACKUP_LAST_ERROR, '')
        set_system_setting(SETTING_BACKUP_SCHEDULE, schedule)
        set_system_setting(SETTING_BACKUP_KEEP, str(keep))
        log_change('updated', 'system_settings', None, 'Backups',
                   'Scheduled backups turned off.' if schedule == 'off' else f'Scheduled backups: {schedule}, the last {keep} are kept.', current)
        db.session.commit()
        if first_run:  # now instead of tonight, so a folder that cannot be written shows up at once
            run_scheduled_backup(force=True)
    return jsonify(backup_schedule_payload(current))


@bp.route('/api/system/backups', methods=['POST'])
@login_required
def make_system_backup():
    """Make one of the scheduled backups now."""
    current = get_current_user()
    if not has_platform_role(current, PLATFORM_ADMIN):
        return json_error('Only admins can change backups.', 403)
    name = run_scheduled_backup(force=True)
    if not name:
        failed = json.loads(get_system_setting(SETTING_BACKUP_LAST_ERROR) or 'null')
        return json_error(failed['text'] if failed else 'Another backup is being made. Try again in a minute.', 409)
    log_change('created', 'backup', None, name, 'Made a backup on the server.', current)
    db.session.commit()
    return jsonify(backup_schedule_payload(current))


@bp.route('/api/system/backups/<name>')
@login_required
def download_scheduled_backup(name):
    current = get_current_user()
    if not has_platform_role(current, PLATFORM_ADMIN):
        return json_error('Only admins can export system backups.', 403)
    path = backup_folder() / name
    if not BACKUP_FILE_PATTERN.match(name) or not path.is_file():
        return json_error('This backup is no longer on the server.', 404)
    log_change('exported', 'backup', None, name, 'Downloaded a scheduled backup.', current)
    db.session.commit()
    return send_file(path, mimetype='application/json', as_attachment=True, download_name=name, max_age=0)


@bp.route('/api/setup/test-database', methods=['POST'])
def test_initial_setup_database():
    if not setup_is_available(require_empty_data=True):
        return json_error('Initial setup is available only before any data exists.', 403)

    payload = request.get_json(silent=True) if request.is_json else request.form
    database_config, error = setup_database_config_from_request(payload or {})
    if error:
        return json_error(error, 400)

    ok, error = test_setup_database_connection(database_config)
    if not ok:
        return json_error(f'Database connection failed: {error}', 400)
    return jsonify({'message': 'Database connection succeeded.'})


def send_test_mail(config, to, language):
    if not mailer.is_address(to):
        return json_error('Enter an email address for the test message.', 400)
    try:
        mailer.send(config, [mail_test_message(config, to, language)])
    except mailer.MailError as error:
        return json_error(str(error), 400)
    return jsonify({'message': f'The test message was sent to {to}. Check the inbox and the spam folder.'})


@bp.route('/api/setup/test-mail', methods=['POST'])
def test_initial_setup_mail():
    if not setup_is_available(require_empty_data=True):
        return json_error('Initial setup is available only before any data exists.', 403)
    payload = request.get_json(silent=True) or {}
    config, error = mail_config_from_request(payload)
    if error:
        return json_error(error, 400)
    return send_test_mail(config, str(payload.get('to') or '').strip(), ui_language_for())


@bp.route('/api/bootstrap/backup/verify', methods=['POST'])
def verify_bootstrap_backup():
    if not setup_is_available(require_empty_data=True):
        return json_error('Backup validation is available only before any data exists.', 403)

    backup_password = backup_request_value('backup_password')
    encrypted_payload, error = encrypted_backup_payload_from_request()
    if error:
        return json_error(error, 400)

    payload, error = decrypt_backup_payload(encrypted_payload, backup_password)
    if error:
        return json_error(error, 400)

    data, error = validate_backup_payload(payload)
    if error:
        return json_error(error, 400)

    return jsonify({
        'message': 'Backup is valid.',
        'summary': backup_validation_summary(data),
        'format': ENCRYPTED_BACKUP_FORMAT,
        'version': BACKUP_VERSION,
    })


@bp.route('/api/bootstrap/backup/import', methods=['POST'])
def import_bootstrap_backup():
    if admin_count() > 0 or database_has_any_data():
        return json_error('Bootstrap backup import is available only before any data exists.', 403)

    if backup_request_value('restore_confirmation') != 'RESTORE':
        return json_error('Type RESTORE to confirm the restore.', 400)

    backup_password = backup_request_value('backup_password')
    encrypted_payload, error = encrypted_backup_payload_from_request()
    if error:
        return json_error(error, 400)

    payload, error = decrypt_backup_payload(encrypted_payload, backup_password)
    if error:
        return json_error(error, 400)

    data, error = validate_backup_payload(payload)
    if error:
        return json_error(error, 400)

    try:
        complete_initial_setup_config({'DB_ENGINE': 'sqlite', 'DB': DB_NAME or 'verdb'})
    except Exception as error:
        logging.exception("Bootstrap backup restore setup failed")
        return json_error(f'Backup restore setup failed: {error}', 400)

    ok, error = import_backup_payload(payload)
    if not ok:
        return json_error(error, 400)

    session.clear()
    return jsonify({'message': 'Backup imported successfully. Sign in with an account from the backup.'})


@bp.route('/api/system/settings', methods=['GET', 'PUT'])
@login_required
def system_settings_api():
    """Instance settings. GET is open to signed-in users (the UI needs the base URL); PUT is admin-only."""
    current = get_current_user()
    if request.method == 'PUT':
        if not has_platform_role(current, PLATFORM_ADMIN):
            return json_error('Only admins can change system settings.', 403)
        payload = request.get_json(silent=True) or {}
        if 'base_url' in payload:
            base_url = normalize_base_url(payload.get('base_url'))
            if base_url is None:
                return json_error('Enter a full http:// or https:// address, for example https://vermicelli.example.com.', 400)
            set_system_setting(SETTING_BASE_URL, base_url)
            log_change('updated', 'system_settings', None, 'Base URL', f'Base URL set to {base_url}.' if base_url else 'Base URL reset to the request address.', current)
        if 'check_interval' in payload:
            try:
                interval = int(payload.get('check_interval'))
            except (TypeError, ValueError):
                interval = -1
            if interval not in CHECK_INTERVAL_CHOICES:
                return json_error('Pick one of the check intervals.', 400)
            set_system_setting(SETTING_CHECK_INTERVAL, str(interval))
            log_change('updated', 'system_settings', None, 'Deployment checks', f'Scheduled checks every {interval} minutes.' if interval else 'Scheduled checks turned off.', current)
        if 'rollout_window' in payload:
            try:
                window = int(payload.get('rollout_window'))
            except (TypeError, ValueError):
                window = -1
            if window not in ROLLOUT_WINDOW_CHOICES:
                return json_error('Pick one of the rollout alert times.', 400)
            set_system_setting(SETTING_ROLLOUT_WINDOW, str(window))
            log_change('updated', 'system_settings', None, 'Rollout alerts', f'Releases and deployments need attention {window} minutes after a release.', current)
        if 'git_providers' in payload:
            providers = normalize_git_providers(payload.get('git_providers'))
            if providers is None:
                return json_error('Send the git providers as a list.', 400)
            set_system_setting(SETTING_GIT_PROVIDERS, git_providers_setting_value(providers))
            log_change('updated', 'system_settings', None, 'Git providers', 'Git providers: ' + (', '.join(GIT_PROVIDERS[code] for code in providers) or 'none') + '.', current)
        if 'self_signup' in payload:
            enabled = bool(payload.get('self_signup'))
            set_system_setting(SETTING_SELF_SIGNUP, 'on' if enabled else 'off')
            log_change('updated', 'system_settings', None, 'Sign-up', 'People can create their own accounts.' if enabled else 'Sign-up from the sign-in page turned off.', current)
        if 'assistant_access' in payload:
            enabled = bool(payload.get('assistant_access'))
            set_system_setting(SETTING_ASSISTANTS, 'on' if enabled else 'off')
            log_change('updated', 'system_settings', None, 'AI assistants', 'AI assistants can read with a personal key.' if enabled else 'Access for AI assistants turned off.', current)
        if 'default_language' in payload:
            code = payload.get('default_language')
            if code not in LANGUAGES:
                return json_error('Pick one of the available languages.', 400)
            set_system_setting(SETTING_DEFAULT_LANGUAGE, code)
            log_change('updated', 'system_settings', None, 'Default language', f'Default language set to {LANGUAGES[code]}.', current)
        db.session.commit()
    last_run = get_system_setting(SETTING_CHECKS_LAST_RUN)
    return jsonify({
        'base_url': get_system_setting(SETTING_BASE_URL, ''),
        'effective_base_url': public_base_url(),
        'check_interval': deployment_check_interval(),
        'check_interval_choices': list(CHECK_INTERVAL_CHOICES),
        'rollout_window': rollout_window_minutes(),
        'rollout_window_choices': list(ROLLOUT_WINDOW_CHOICES),
        'checks_last_run': format_datetime_for_user(datetime.fromisoformat(last_run), current) if last_run else None,
        'git_providers': enabled_git_providers(),
        'git_provider_choices': [{'code': code, 'label': label} for code, label in GIT_PROVIDERS.items()],
        'default_language': default_language() or DEFAULT_LANGUAGE,
        'self_signup': self_signup_enabled(),
        'assistant_access': assistant_access_enabled(),
        'languages': [{'code': code, 'label': label} for code, label in LANGUAGES.items()],
        'can_edit': has_platform_role(current, PLATFORM_ADMIN),
    })


@bp.route('/api/system/mail', methods=['GET', 'PUT'])
@login_required
def system_mail_api():
    """The mail server and what email is used for. Admins only; the password is never returned."""
    current = get_current_user()
    if not has_platform_role(current, PLATFORM_ADMIN):
        return json_error('Only admins can change email settings.', 403)
    if request.method == 'PUT':
        payload = request.get_json(silent=True) or {}
        if 'outages' in payload:
            enabled = bool(payload.get('outages'))
            set_system_setting(SETTING_MAIL_OUTAGES, 'on' if enabled else 'off')
            log_change('updated', 'system_settings', None, 'Email', 'Outage messages turned on.' if enabled else 'Outage messages turned off.', current)
        if 'attention' in payload:
            enabled = bool(payload.get('attention'))
            set_system_setting(SETTING_MAIL_ATTENTION, 'on' if enabled else 'off')
            log_change('updated', 'system_settings', None, 'Email', 'Release problem messages turned on.' if enabled else 'Release problem messages turned off.', current)
        if payload.get('enabled') is False:
            set_system_setting(SETTING_MAIL_ENABLED, 'off')
            log_change('updated', 'system_settings', None, 'Email', 'Email turned off.', current)
        elif payload.get('enabled'):
            config, error = mail_config_from_request(payload, saved=mail_config())
            if error:
                db.session.rollback()
                return json_error(error, 400)
            save_mail_config(config)
            log_change('updated', 'system_settings', None, 'Email', f"Mail server set to {config['host']}:{config['port']}, messages from {config['from_address']}.", current)
        db.session.commit()

    config = mail_config()
    last_sent = get_system_setting(SETTING_MAIL_LAST_SENT)
    last_error = json.loads(get_system_setting(SETTING_MAIL_LAST_ERROR) or 'null')
    stored_password = bool(get_system_setting(SETTING_MAIL_PASSWORD))
    return jsonify({
        'enabled': mail_enabled(),
        **{key: value for key, value in config.items() if key != 'password'},
        'has_password': bool(config['password']),
        'password_unreadable': stored_password and not config['password'],
        'outages': mail_outages_enabled(),
        'attention': mail_attention_enabled(),
        'password_reset': password_reset_available(),
        'base_url_set': bool(get_system_setting(SETTING_BASE_URL)),
        'shared_addresses': shared_email_count(),
        'users_without_email': User.query.filter(User.is_active.is_(True), func.coalesce(User.email, '') == '').count(),
        'last_sent': format_datetime_for_user(datetime.fromisoformat(last_sent), current) if last_sent else None,
        'last_error': {'at': format_datetime_for_user(datetime.fromisoformat(last_error['at']), current), 'text': last_error['text']} if last_error else None,
        'test_to': current.email or '',
    })


@bp.route('/api/system/mail/test', methods=['POST'])
@login_required
def test_system_mail():
    """Send a test message with the settings in the form, saved or not."""
    current = get_current_user()
    if not has_platform_role(current, PLATFORM_ADMIN):
        return json_error('Only admins can change email settings.', 403)
    payload = request.get_json(silent=True) or {}
    config, error = mail_config_from_request(payload, saved=mail_config())
    if error:
        return json_error(error, 400)
    return send_test_mail(config, str(payload.get('to') or '').strip(), ui_language_for(current))


@bp.route('/api/system/checks/run', methods=['POST'])
@login_required
def run_checks_now():
    current = get_current_user()
    if not has_platform_role(current, PLATFORM_ADMIN):
        return json_error('Only admins can run deployment checks.', 403)
    count = run_scheduled_checks(force=True)
    log_change('updated', 'system_settings', None, 'Deployment checks', f'Checked {count} deployments on demand.', current)
    db.session.commit()
    return jsonify({'checked': count})


@bp.route('/api/system/project-statuses', methods=['GET', 'PUT'])
@login_required
def project_statuses_api():
    """Project status sets and their colours. Everyone signed in can read them; admins change them."""
    current = get_current_user()
    if request.method == 'PUT':
        if not has_platform_role(current, PLATFORM_ADMIN):
            return json_error('Only admins can change project statuses.', 403)
        payload = request.get_json(silent=True) or {}
        try:
            saved = save_project_status_sets(payload.get('sets'))
        except ValueError as error:
            db.session.rollback()
            return json_error(str(error), 400)
        log_change('updated', 'system_settings', None, 'Project statuses',
                   '; '.join(f"{item['name']}: {', '.join(status['name'] for status in item['statuses'])}" for item in saved), current)
        db.session.commit()
    usage = project_status_usage()
    sets = []
    for status_set in project_status_sets():
        statuses = [dict(item, projects=usage.get((status_set['key'], item['name']), 0)) for item in status_set['statuses']]
        sets.append(dict(status_set, statuses=statuses, projects=sum(item['projects'] for item in statuses)))
    return jsonify({'sets': sets, 'can_edit': has_platform_role(current, PLATFORM_ADMIN)})
