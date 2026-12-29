"""Users routes."""
import secrets
from datetime import datetime

from flask import Blueprint, jsonify, render_template, request, session
from sqlalchemy import func
from sqlalchemy.orm import contains_eager, joinedload

import mailer
from core import (
    apply_profile_fields,
    AVATAR_COLORS,
    AVATAR_LETTERS,
    USERNAME_RULE,
    is_valid_username,
    ACCESS_NO_ACCESS,
    ACCESS_READ_WRITE,
    ACCESS_VIEW_ONLY,
    APPLICATION_ACCESS_LEVELS,
    Application,
    ApplicationMembership,
    ChangeLog,
    DEFAULT_DATETIME_FORMAT,
    DEFAULT_TIMEZONE,
    PLATFORM_ADMIN,
    PLATFORM_ROLES,
    PLATFORM_ROLE_LABELS,
    PLATFORM_USER,
    PROJECT_ACCESS_LEVELS,
    PROJECT_ADMIN,
    PROJECT_ROLES,
    PROJECT_USER,
    Project,
    ProjectMembership,
    LANGUAGES,
    START_PAGES,
    TABLE_DENSITIES,
    User,
    UserSession,
    Version,
    access_label,
    can_create_user,
    can_view_application,
    current_user_session,
    describe_user_agent,
    format_datetime_for_user,
    can_manage_application_membership,
    can_manage_project_membership,
    can_manage_user,
    clear_sign_in_failures,
    can_manage_users_page,
    create_application_membership,
    db,
    ensure_not_last_admin_change,
    ensure_project_applications_read_write_access,
    get_current_user,
    get_datetime_format_options,
    get_timezone_options,
    has_any_project_admin_membership,
    has_platform_role,
    invite_user,
    is_last_admin,
    is_valid_datetime_format,
    is_valid_timezone,
    json_error,
    log_change,
    login_required,
    normalize_datetime_format,
    password_reset_available,
    accounts_with_email,
    send_email_confirmation,
    utc_now,
    project_applications,
    project_membership_application_access,
    project_role_label,
    relative_time_label,
    serialize_application_membership,
    serialize_membership,
    serialize_user,
    serialize_user_details,
    touch_project,
    touch_projects,
    user_start_page,
    user_table_density,
    normalize_overview_hidden,
    OVERVIEW_MODULES,
)

bp = Blueprint('users', __name__)


@bp.route('/content/settings')
@login_required
def settings_content():
    return render_template(
        'settings.html',
        timezone_options=get_timezone_options(),
        datetime_format_options=get_datetime_format_options(),
        language_options=LANGUAGES,
        start_page_options=START_PAGES,
        table_density_options=TABLE_DENSITIES,
        overview_module_options=OVERVIEW_MODULES,
    )


@bp.route('/api/me', methods=['GET'])
@login_required
def get_me():
    user = get_current_user()
    if not user:
        return json_error('Settings are available only for database users.', 403)
    return jsonify(serialize_user_details(user, user))


@bp.route('/api/me', methods=['PUT'])
@login_required
def update_me():
    user = get_current_user()
    if not user:
        return json_error('Settings are available only for database users.', 403)

    data = request.get_json() or {}
    email = data.get('email', user.email or '').strip()
    full_name = data.get('full_name', user.full_name or '').strip()
    timezone_name = data.get('timezone', user.timezone or DEFAULT_TIMEZONE).strip()
    datetime_format = data.get(
        'datetime_format',
        getattr(user, 'datetime_format', DEFAULT_DATETIME_FORMAT) or DEFAULT_DATETIME_FORMAT
    ).strip()

    if not is_valid_timezone(timezone_name):
        return json_error('Invalid time zone.', 400)
    if not is_valid_datetime_format(datetime_format):
        return json_error('Invalid date and time format.', 400)

    if email.lower() != (user.email or '').lower() and accounts_with_email(email, exclude_id=user.id):
        return json_error('Another account already uses this email address.', 400)

    language = data.get('language', user.language or '')
    start_page = data.get('start_page', user_start_page(user))
    table_density = data.get('table_density', user_table_density(user))
    if language not in ('', None) and language not in LANGUAGES:
        return json_error('Unsupported language.', 400)
    if start_page not in START_PAGES:
        return json_error('Invalid start page.', 400)
    if table_density not in TABLE_DENSITIES:
        return json_error('Invalid table density.', 400)
    avatar_color = data.get('avatar_color', user.avatar_color)
    if avatar_color not in (None, '') and avatar_color not in AVATAR_COLORS:
        return json_error('Unknown avatar colour.', 400)
    avatar_letter = str(data.get('avatar_letter', user.avatar_letter) or '').strip().upper()
    if avatar_letter and (len(avatar_letter) != 1 or avatar_letter not in AVATAR_LETTERS):
        return json_error('The avatar letter must be one letter from A to Z.', 400)
    overview_hidden = None
    if 'overview_hidden' in data:
        try:
            overview_hidden = normalize_overview_hidden(data.get('overview_hidden'))
        except ValueError as error:
            return json_error(str(error), 400)

    profile_error = apply_profile_fields(user, data)
    if profile_error:
        return json_error(profile_error, 400)
    user.email = email
    user.full_name = full_name
    user.timezone = timezone_name
    user.datetime_format = normalize_datetime_format(datetime_format)
    user.language = language or None
    user.start_page = start_page
    user.table_density = table_density
    if avatar_color:
        user.avatar_color = avatar_color
    user.avatar_letter = avatar_letter or None
    if overview_hidden is not None:
        user.overview_hidden = ','.join(overview_hidden) or None
    log_change('updated', 'user', user.id, user.username, 'Updated account settings.', user)
    db.session.commit()
    return jsonify(serialize_user_details(user, user))


@bp.route('/api/me/password', methods=['POST'])
@login_required
def update_my_password():
    user = get_current_user()
    if not user:
        return json_error('Settings are available only for database users.', 403)

    data = request.get_json() or {}
    current_password = data.get('current_password', '')
    new_password = data.get('new_password', '')
    password_confirmation = data.get('password_confirmation', '')

    if not current_password or not new_password:
        return json_error('Current password and new password are required.', 400)
    if not user.check_password(current_password):
        return json_error('Current password is incorrect.', 400)
    if new_password != password_confirmation:
        return json_error('Password confirmation does not match.', 400)

    user.set_password(new_password)
    log_change('updated', 'user', user.id, user.username, 'Changed account password.', user)
    db.session.commit()
    return jsonify({'message': 'Password updated successfully'})


def serialize_user_session(row, user, current_row):
    return {
        'id': row.id,
        'device': describe_user_agent(row.user_agent),
        'user_agent': row.user_agent or '',
        'ip_address': row.ip_address or '',
        'created_at': row.created_at.isoformat() + 'Z' if row.created_at else None,
        'created_display': format_datetime_for_user(row.created_at, user) if row.created_at else '',
        'last_seen_at': row.last_seen_at.isoformat() + 'Z' if row.last_seen_at else None,
        'last_seen_display': relative_time_label(row.last_seen_at) if row.last_seen_at else '',
        'current': bool(current_row and current_row.id == row.id),
    }


@bp.route('/api/me/sessions', methods=['GET'])
@login_required
def list_my_sessions():
    user = get_current_user()
    current_row = current_user_session()
    rows = UserSession.query.filter_by(user_id=user.id).order_by(UserSession.last_seen_at.desc()).all()
    rows.sort(key=lambda row: not (current_row and row.id == current_row.id))
    return jsonify({'sessions': [serialize_user_session(row, user, current_row) for row in rows]})


@bp.route('/api/me/sessions/<int:session_id>', methods=['DELETE'])
@login_required
def end_my_session(session_id):
    user = get_current_user()
    row = UserSession.query.filter_by(id=session_id, user_id=user.id).first()
    if not row:
        return json_error('Session not found.', 404)
    current_row = current_user_session()
    is_current = bool(current_row and current_row.id == row.id)
    db.session.delete(row)
    log_change('deleted', 'session', None, user.username, f'Signed out a session ({describe_user_agent(row.user_agent)}).', user)
    db.session.commit()
    if is_current:
        session.clear()
    return jsonify({'message': 'Session signed out.', 'signed_out_current': is_current})


@bp.route('/api/me/sessions/sign-out-all', methods=['POST'])
@login_required
def end_all_my_sessions():
    """Sign out every session of the current user. keep_current=true leaves this browser signed in."""
    user = get_current_user()
    data = request.get_json(silent=True) or {}
    keep_current = bool(data.get('keep_current'))
    current_row = current_user_session()
    query = UserSession.query.filter_by(user_id=user.id)
    if keep_current and current_row:
        query = query.filter(UserSession.id != current_row.id)
    count = query.count()
    query.delete(synchronize_session=False)
    log_change('deleted', 'session', None, user.username, f'Signed out {count} session(s) everywhere.', user)
    db.session.commit()
    if not keep_current:
        session.clear()
    return jsonify({'message': f'Signed out {count} session(s).', 'count': count, 'signed_out_current': not keep_current})


@bp.route('/api/me/activity', methods=['GET'])
@login_required
def my_activity():
    """The current user's releases (Version rows) and other changes (change log), newest first."""
    user = get_current_user()
    kind = request.args.get('kind', 'all')
    try:
        limit = max(1, min(int(request.args.get('limit', 60)), 200))
    except ValueError:
        limit = 60
    items = []
    if kind in ('all', 'releases'):
        versions = (
            Version.query.options(joinedload(Version.application)).filter(func.lower(Version.actor_username) == user.username.lower())
            .order_by(Version.change_date.desc(), Version.id.desc()).limit(limit).all()
        )
        for version in versions:
            app_obj = version.application
            if not app_obj or not can_view_application(user, app_obj):
                continue
            items.append({
                'kind': 'release',
                'action': 'released',
                'application_id': app_obj.id,
                'title': f'{app_obj.name} {version.number}',
                'details': version.notes or '',
                'source': version.source or '',
                'at': version.change_date,
            })
    if kind in ('all', 'changes'):
        logs = (
            ChangeLog.query.filter(ChangeLog.actor_user_id == user.id, ChangeLog.entity_type != 'version')
            .order_by(ChangeLog.created_at.desc(), ChangeLog.id.desc()).limit(limit).all()
        )
        for entry in logs:
            items.append({
                'kind': 'change',
                'action': entry.action,
                'entity_type': entry.entity_type,
                'title': entry.entity_name or entry.entity_type,
                'details': entry.details or '',
                'at': entry.created_at,
            })
    items.sort(key=lambda item: item['at'] or datetime.min, reverse=True)
    items = items[:limit]
    for item in items:
        at = item.pop('at')
        item['at'] = at.isoformat() + 'Z' if at else None
        item['at_display'] = format_datetime_for_user(at, user) if at else ''
        item['when'] = relative_time_label(at) if at else ''
    return jsonify({'items': items})


@bp.route('/content/users')
@login_required
def users_content():
    if not can_manage_users_page(get_current_user()):
        return json_error('You do not have permission to access user management.', 403)
    return render_template(
        'users.html',
        platform_roles=PLATFORM_ROLES,
        platform_role_labels=PLATFORM_ROLE_LABELS,
        project_roles=PROJECT_ROLES,
        project_access_levels=PROJECT_ACCESS_LEVELS,
        invitations_available=password_reset_available(),
    )


@bp.route('/api/users', methods=['GET'])
@login_required
def list_users():
    current = get_current_user()
    if has_platform_role(current, PLATFORM_ADMIN):
        query = User.query
    elif has_any_project_admin_membership(current):
        query = User.query.filter_by(platform_role=PLATFORM_USER)
    else:
        return json_error('You do not have permission to list users.', 403)
    return jsonify([serialize_user(user, current) for user in query.order_by(User.username).all()])


@bp.route('/api/users', methods=['POST'])
@login_required
def create_user():
    current = get_current_user()
    data = request.get_json() or {}
    username = data.get('username', '').strip()
    full_name = data.get('full_name', '').strip()
    email = data.get('email', '').strip()
    password = data.get('password', '')
    password_confirmation = data.get('password_confirmation', '')
    platform_role = data.get('platform_role', PLATFORM_USER).strip() or PLATFORM_USER
    can_create_projects = bool(data.get('can_create_projects', False))
    invite = bool(data.get('invite'))
    if invite:  # nobody knows this one: the user chooses a password with the link
        password = password_confirmation = secrets.token_urlsafe(32)

    if not can_create_user(current, platform_role):
        return json_error('You do not have permission to create this user role.', 403)
    if not username or not password:
        return json_error('Username and password are required.', 400)
    if not is_valid_username(username):
        return json_error(USERNAME_RULE, 400)
    if password != password_confirmation:
        return json_error('Password confirmation does not match.', 400)
    if User.query.filter(func.lower(User.username) == username.lower()).first():
        return json_error('Username already exists.', 400)
    same_address = accounts_with_email(email)
    if same_address:
        return json_error(f'{same_address[0].username} already uses this email address.', 400)
    if invite and not password_reset_available():
        return json_error('Invitations need email and the Vermicelli URL. An admin sets them in System settings.', 400)
    if invite and not mailer.is_address(email):
        return json_error('Enter the email address the invitation goes to.', 400)

    new_user = User(
        username=username,
        full_name=full_name,
        email=email,
        platform_role=platform_role,
        can_create_projects=can_create_projects if platform_role == PLATFORM_USER else False,
    )
    profile_error = apply_profile_fields(new_user, data)
    if profile_error:
        return json_error(profile_error, 400)
    new_user.timezone = DEFAULT_TIMEZONE
    new_user.set_password(password)
    db.session.add(new_user)
    db.session.flush()
    if invite:
        new_user.invited_at = utc_now()
    log_change('created', 'user', new_user.id, new_user.username,
               'Created user account and sent an invitation.' if invite else 'Created user account.', current)
    db.session.commit()
    error = invite_user(new_user, current) if invite else ''
    return jsonify(dict(serialize_user(new_user, current), invitation_error=error)), 201


@bp.route('/api/users/<int:user_id>/invitation', methods=['POST'])
@login_required
def resend_invitation(user_id):
    """Send the invitation again, for example after it expired or the address was corrected."""
    current = get_current_user()
    target = db.get_or_404(User, user_id)
    if not can_manage_user(current, target, target.platform_role):
        return json_error('You do not have permission to update this user.', 403)
    if not target.invited_at or not target.is_active:
        return json_error('This user is not waiting for an invitation.', 400)
    if not password_reset_available():
        return json_error('Invitations need email and the Vermicelli URL. An admin sets them in System settings.', 400)
    if not mailer.is_address(target.email):
        return json_error('Enter the email address the invitation goes to.', 400)
    error = invite_user(target, current)
    if error:
        return json_error(error, 502)
    target.invited_at = utc_now()
    log_change('updated', 'user', target.id, target.username, 'Sent the invitation again.', current)
    db.session.commit()
    return jsonify(serialize_user_details(target, current))


@bp.route('/api/users/<int:user_id>/confirmation', methods=['POST'])
@login_required
def resend_confirmation(user_id):
    """Send the link again to a person who signed up but has not chosen a password yet."""
    current = get_current_user()
    target = db.get_or_404(User, user_id)
    if not can_manage_user(current, target, target.platform_role):
        return json_error('You do not have permission to update this user.', 403)
    if not target.email_pending_at or not target.is_active:
        return json_error('This user is not waiting to confirm an address.', 400)
    if not password_reset_available():
        return json_error('Messages with links need email and the Vermicelli URL. An admin sets them in System settings.', 400)
    if not mailer.is_address(target.email):
        return json_error('Enter a valid email address.', 400)
    error = send_email_confirmation(target)
    if error:
        return json_error(error, 502)
    target.email_pending_at = utc_now()
    log_change('updated', 'user', target.id, target.username, 'Sent the email confirmation again.', current)
    db.session.commit()
    return jsonify(serialize_user_details(target, current))


@bp.route('/api/users/<int:user_id>', methods=['PUT'])
@login_required
def update_user(user_id):
    current = get_current_user()
    target = db.get_or_404(User, user_id)
    data = request.get_json() or {}
    new_platform_role = data.get('platform_role', target.platform_role).strip() or target.platform_role

    if not can_manage_user(current, target, new_platform_role):
        return json_error('You do not have permission to update this user.', 403)
    if current and current.id == target.id and new_platform_role != target.platform_role:
        return json_error('You cannot change your own platform role.', 400)

    ok, message = ensure_not_last_admin_change(target, new_platform_role)
    if not ok:
        return json_error(message, 400)

    username = data.get('username', target.username).strip()
    full_name = data.get('full_name', target.full_name or '').strip()
    email = data.get('email', target.email or '').strip()
    timezone_name = data.get('timezone', target.timezone or DEFAULT_TIMEZONE).strip()
    can_create_projects = bool(data.get('can_create_projects', target.can_create_projects))
    password = data.get('password', '')
    password_confirmation = data.get('password_confirmation', '')

    if not username:
        return json_error('Username is required.', 400)
    # Older accounts may keep a name from before the rule; a new name must follow it.
    if username != target.username and not is_valid_username(username):
        return json_error(USERNAME_RULE, 400)
    if not is_valid_timezone(timezone_name):
        return json_error('Invalid time zone.', 400)
    duplicate = User.query.filter(func.lower(User.username) == username.lower(), User.id != user_id).first()
    if duplicate:
        return json_error('Username already exists.', 400)
    same_address = accounts_with_email(email, exclude_id=user_id) if email.lower() != (target.email or '').lower() else []
    if same_address:
        return json_error(f'{same_address[0].username} already uses this email address.', 400)
    if password or password_confirmation:
        if password != password_confirmation:
            return json_error('Password confirmation does not match.', 400)
        target.set_password(password)
        clear_sign_in_failures(target)
        target.email_pending_at = None  # the admin vouches for the account

    profile_error = apply_profile_fields(target, data)
    if profile_error:
        return json_error(profile_error, 400)
    target.username = username
    target.full_name = full_name
    target.email = email
    target.timezone = timezone_name
    target.platform_role = new_platform_role
    target.can_create_projects = can_create_projects if new_platform_role == PLATFORM_USER else False
    log_change('updated', 'user', target.id, target.username, 'Updated user account.', current)
    db.session.commit()
    return jsonify(serialize_user(target, current))


@bp.route('/api/users/<int:user_id>', methods=['GET'])
@login_required
def get_user_details(user_id):
    current = get_current_user()
    target = db.get_or_404(User, user_id)
    if not can_manage_user(current, target, target.platform_role) and not can_manage_users_page(current):
        return json_error('You do not have permission to view this user.', 403)
    return jsonify(serialize_user_details(target, current))


@bp.route('/api/people/by-name/<username>', methods=['GET'])
@login_required
def find_person_by_name(username):
    """The id behind a username, for admins opening user details from release and activity feeds,
    which only know who acted by name."""
    current = get_current_user()
    if not has_platform_role(current, PLATFORM_ADMIN):
        return json_error('Only admins can open user details.', 403)
    target = User.query.filter(func.lower(User.username) == username.strip().lower()).first()
    if not target:
        return json_error('No such user.', 404)
    return jsonify({'id': target.id, 'username': target.username})


@bp.route('/api/users/<int:user_id>/status', methods=['PUT'])
@login_required
def update_user_status(user_id):
    current = get_current_user()
    target = db.get_or_404(User, user_id)
    data = request.get_json() or {}
    is_active = bool(data.get('is_active', True))

    if not can_manage_user(current, target):
        return json_error('You do not have permission to update this user.', 403)
    if current and current.id == target.id and not is_active:
        return json_error('You cannot disable your own account.', 400)
    if not is_active and is_last_admin(target):
        return json_error('The last remaining admin cannot be disabled.', 400)

    target.is_active = is_active
    log_change('updated', 'user', target.id, target.username, 'Enabled user account.' if is_active else 'Disabled user account.', current)
    db.session.commit()
    if session.get('user_id') == user_id and not is_active:
        session.clear()
    return jsonify(serialize_user(target, current))


USER_BULK_ACTIONS = ('enable', 'disable', 'set_role', 'delete')


@bp.route('/api/users/bulk', methods=['POST'])
@login_required
def bulk_update_users():
    """Enable, disable, change the role of, or delete several users. Your own account
    is skipped for disable, role and delete, and so is the last admin; users you cannot manage are skipped."""
    current = get_current_user()
    if not can_manage_users_page(current):
        return json_error('You do not have permission to manage users.', 403)
    payload = request.get_json(silent=True) or {}
    action = payload.get('action')
    if action not in USER_BULK_ACTIONS:
        return json_error('Unknown bulk action.', 400)
    try:
        ids = sorted({int(item) for item in payload.get('ids') or []})
    except (TypeError, ValueError):
        return json_error('User ids must be numbers.', 400)
    if not ids:
        return json_error('Select at least one user.', 400)
    role = str(payload.get('platform_role') or '').strip()
    if action == 'set_role' and role not in PLATFORM_ROLES:
        return json_error('Pick a role.', 400)

    updated = 0
    for target in User.query.filter(User.id.in_(ids)).order_by(User.id).all():
        own = current and current.id == target.id
        if action in ('disable', 'set_role', 'delete') and own:
            continue
        if not can_manage_user(current, target, role if action == 'set_role' else None):
            continue
        if action == 'enable':
            if target.is_active:
                updated += 1
                continue
            target.is_active = True
            log_change('updated', 'user', target.id, target.username, 'Enabled user account (bulk action).', current)
        elif action == 'disable':
            if is_last_admin(target):
                continue
            if target.is_active:
                target.is_active = False
                log_change('updated', 'user', target.id, target.username, 'Disabled user account (bulk action).', current)
        elif action == 'set_role':
            ok, _message = ensure_not_last_admin_change(target, role)
            if not ok:
                continue
            if target.platform_role != role:
                target.platform_role = role
                if role != PLATFORM_USER:
                    target.can_create_projects = False
                log_change('updated', 'user', target.id, target.username, f'Changed role to {role} (bulk action).', current)
        else:
            ok, _message = ensure_not_last_admin_change(target, delete=True)
            if not ok:
                continue
            log_change('deleted', 'user', target.id, target.username, 'Deleted user account (bulk action).', current)
            db.session.delete(target)
        db.session.flush()
        updated += 1
    db.session.commit()
    messages = {'enable': 'Enabled', 'disable': 'Disabled', 'set_role': 'Role changed', 'delete': 'Deleted'}
    return jsonify({'updated': updated, 'skipped': len(ids) - updated, 'message': messages[action]})


@bp.route('/api/users/<int:user_id>', methods=['DELETE'])
@login_required
def delete_user(user_id):
    current = get_current_user()
    target = db.get_or_404(User, user_id)

    if not can_manage_user(current, target):
        return json_error('You do not have permission to delete this user.', 403)
    if current and current.id == target.id:
        return json_error('You cannot delete your own account.', 400)
    ok, message = ensure_not_last_admin_change(target, delete=True)
    if not ok:
        return json_error(message, 400)

    username = target.username
    log_change('deleted', 'user', target.id, username, 'Deleted user account.', current)
    db.session.delete(target)
    db.session.commit()
    if session.get('user_id') == user_id:
        session.clear()
    return jsonify({'message': 'User deleted successfully'})


@bp.route('/api/project_memberships', methods=['GET'])
@login_required
def list_project_memberships():
    current = get_current_user()
    project_id = request.args.get('project_id', type=int)
    query = ProjectMembership.query.join(Project).join(User)

    if project_id:
        if not can_manage_project_membership(current, project_id):
            return json_error('You do not have permission to view these memberships.', 403)
        query = query.filter(ProjectMembership.project_id == project_id)
    elif has_platform_role(current, PLATFORM_ADMIN):
        pass
    elif has_any_project_admin_membership(current):
        admin_project_ids = [
            membership.project_id
            for membership in current.project_memberships
            if membership.project_role == PROJECT_ADMIN
        ]
        query = query.filter(ProjectMembership.project_id.in_(admin_project_ids))
    else:
        return json_error('You do not have permission to view memberships.', 403)

    memberships = query.options(contains_eager(ProjectMembership.user), contains_eager(ProjectMembership.project)).order_by(Project.name, User.username).all()
    return jsonify([serialize_membership(membership) for membership in memberships])


@bp.route('/api/project_memberships', methods=['POST'])
@login_required
def create_project_membership():
    current = get_current_user()
    data = request.get_json() or {}
    user_id = data.get('user_id')
    project_id = data.get('project_id')
    project_role = data.get('project_role', PROJECT_USER)
    target_user = db.get_or_404(User, user_id)
    project = db.get_or_404(Project, project_id)
    if target_user.platform_role == PLATFORM_ADMIN:
        return json_error('Admin accounts already have platform-wide access.', 400)
    if project_role not in PROJECT_ROLES:
        return json_error('Invalid project role.', 400)
    if not can_manage_project_membership(current, project_id, target_user):
        return json_error('You do not have permission to create this membership.', 403)
    if ProjectMembership.query.filter_by(user_id=user_id, project_id=project_id).first():
        return json_error('User is already assigned to this project.', 400)

    access_level = ACCESS_READ_WRITE if project_role == PROJECT_ADMIN else ACCESS_VIEW_ONLY

    membership = ProjectMembership(
        user_id=user_id,
        project_id=project_id,
        project_role=project_role,
        access_level=access_level
    )
    db.session.add(membership)
    if project_role == PROJECT_ADMIN:
        ensure_project_applications_read_write_access(user_id, project)
    touch_project(project)
    log_change('created', 'project access', None, project.name, f'Granted {project_role_label(project_role)} access to {target_user.username}.', current)
    db.session.commit()
    return jsonify(serialize_membership(membership)), 201


@bp.route('/api/project_memberships/<int:membership_id>', methods=['PUT'])
@login_required
def update_project_membership(membership_id):
    current = get_current_user()
    membership = db.get_or_404(ProjectMembership, membership_id)
    data = request.get_json() or {}
    project_role = data.get('project_role', membership.project_role)
    if membership.user.platform_role == PLATFORM_ADMIN:
        return json_error('Admin accounts already have platform-wide access.', 400)

    if project_role not in PROJECT_ROLES:
        return json_error('Invalid project role.', 400)
    if not can_manage_project_membership(current, membership.project_id, membership.user):
        return json_error('You do not have permission to update this membership.', 403)

    membership.project_role = project_role
    membership.access_level = ACCESS_READ_WRITE if project_role == PROJECT_ADMIN else ACCESS_VIEW_ONLY
    if project_role == PROJECT_ADMIN:
        ensure_project_applications_read_write_access(membership.user_id, membership.project)
    touch_project(membership.project)
    log_change('updated', 'project access', membership.id, membership.project.name, f'Changed {membership.user.username} to {project_role_label(project_role)}.', current)
    db.session.commit()
    return jsonify(serialize_membership(membership))


@bp.route('/api/project_memberships/<int:membership_id>/application_access', methods=['GET'])
@login_required
def project_membership_application_access_preview(membership_id):
    current = get_current_user()
    membership = db.get_or_404(ProjectMembership, membership_id)
    if not can_manage_project_membership(current, membership.project_id, membership.user):
        return json_error('You do not have permission to view this membership.', 403)

    return jsonify({
        'project_id': membership.project_id,
        'project_name': membership.project.name,
        'user_id': membership.user_id,
        'username': membership.user.username,
        'applications': project_membership_application_access(membership),
    })


@bp.route('/api/project_memberships/<int:membership_id>', methods=['DELETE'])
@login_required
def delete_project_membership(membership_id):
    current = get_current_user()
    membership = db.get_or_404(ProjectMembership, membership_id)
    if not can_manage_project_membership(current, membership.project_id, membership.user):
        return json_error('You do not have permission to delete this membership.', 403)

    data = request.get_json(silent=True) or {}
    delete_application_access = bool(data.get('delete_application_access'))
    deleted_application_memberships = []
    if delete_application_access:
        project_application_ids = [app_obj.id for app_obj in membership.project.applications]
        if project_application_ids:
            deleted_application_memberships = ApplicationMembership.query.filter(
                ApplicationMembership.user_id == membership.user_id,
                ApplicationMembership.application_id.in_(project_application_ids)
            ).all()
            for app_membership in deleted_application_memberships:
                if can_manage_application_membership(current, app_membership.application, app_membership.user, membership.project_id):
                    db.session.delete(app_membership)
    elif membership.project_role == PROJECT_ADMIN:
        ensure_project_applications_read_write_access(membership.user_id, membership.project)

    touch_project(membership.project)
    log_change('deleted', 'project access', membership.id, membership.project.name, f'Removed project access for {membership.user.username}.', current)
    db.session.delete(membership)
    db.session.commit()
    return jsonify({
        'message': 'Membership deleted successfully',
        'deleted_application_memberships': len(deleted_application_memberships),
    })


@bp.route('/api/application_memberships', methods=['GET', 'POST'])
@login_required
def list_application_memberships():
    if request.method == 'POST':
        return create_application_membership()

    current = get_current_user()
    project_id = request.args.get('project_id', type=int)
    query = ApplicationMembership.query.join(Application).join(User)

    if project_id:
        if not can_manage_project_membership(current, project_id):
            return json_error('You do not have permission to view these application memberships.', 403)
        query = query.join(project_applications, project_applications.c.application_id == Application.id)
        query = query.filter(project_applications.c.project_id == project_id)
    elif has_platform_role(current, PLATFORM_ADMIN):
        pass
    elif has_any_project_admin_membership(current):
        admin_project_ids = [
            membership.project_id
            for membership in current.project_memberships
            if membership.project_role == PROJECT_ADMIN
        ]
        if not admin_project_ids:
            return jsonify([])
        query = query.join(project_applications, project_applications.c.application_id == Application.id)
        query = query.filter(project_applications.c.project_id.in_(admin_project_ids))
    else:
        return json_error('You do not have permission to view application memberships.', 403)

    memberships = query.order_by(Application.name, User.username).all()
    return jsonify([serialize_application_membership(membership) for membership in memberships])


@bp.route('/api/application_memberships/<int:membership_id>', methods=['PUT'])
@login_required
def update_application_membership(membership_id):
    current = get_current_user()
    membership = db.get_or_404(ApplicationMembership, membership_id)
    data = request.get_json() or {}
    project_id = data.get('project_id')
    access_level = data.get('access_level', membership.access_level)

    if membership.user.platform_role == PLATFORM_ADMIN:
        return json_error('Admin accounts already have platform-wide access.', 400)
    if access_level not in APPLICATION_ACCESS_LEVELS:
        return json_error('Invalid application access level.', 400)
    if project_id:
        project = db.get_or_404(Project, project_id)
        if membership.application not in project.applications:
            return json_error('Application must belong to the selected project.', 400)
    if not can_manage_application_membership(current, membership.application, membership.user, project_id):
        return json_error('You do not have permission to update this application membership.', 403)

    membership.access_level = access_level
    if project_id:
        touch_project(project)
    else:
        touch_projects(membership.application.projects)
    log_change('updated', 'application access', membership.id, membership.application.name, f'Changed {membership.user.username} to {access_label(access_level)}.', current)
    db.session.commit()
    return jsonify(serialize_application_membership(membership))


@bp.route('/api/application_memberships/<int:membership_id>', methods=['DELETE'])
@login_required
def delete_application_membership(membership_id):
    current = get_current_user()
    membership = db.get_or_404(ApplicationMembership, membership_id)
    if not can_manage_application_membership(current, membership.application, membership.user):
        return json_error('You do not have permission to delete this application membership.', 403)

    touched_projects = list(membership.application.projects)
    log_change('deleted', 'application access', membership.id, membership.application.name, f'Removed application access for {membership.user.username}.', current)
    db.session.delete(membership)
    touch_projects(touched_projects)
    db.session.commit()
    return jsonify({'message': 'Application membership deleted successfully'})


@bp.route('/api/application_memberships/bulk', methods=['POST'])
@login_required
def bulk_update_application_memberships():
    current = get_current_user()
    data = request.get_json() or {}
    project_id = data.get('project_id')
    project_role = data.get('project_role', PROJECT_USER)
    user_ids = data.get('user_ids', [])
    applications = data.get('applications', [])

    project = db.get_or_404(Project, project_id)
    if project_role not in PROJECT_ROLES:
        return json_error('Invalid project role.', 400)
    if not isinstance(user_ids, list) or not user_ids:
        return json_error('Select at least one user.', 400)
    if not isinstance(applications, list):
        return json_error('Invalid applications payload.', 400)

    project_application_ids = {app_obj.id for app_obj in project.applications}
    requested_application_ids = {int(item.get('application_id')) for item in applications if item.get('application_id')}
    if not requested_application_ids.issubset(project_application_ids):
        return json_error('Applications must belong to the selected project.', 400)

    access_by_application = {}
    for item in applications:
        application_id = item.get('application_id')
        if not application_id:
            continue
        access_level = item.get('access_level', ACCESS_VIEW_ONLY)
        if access_level not in APPLICATION_ACCESS_LEVELS:
            return json_error('Invalid application access level.', 400)
        access_by_application[int(application_id)] = access_level

    updated = []
    touched_projects = {project.id: project}
    for user_id in user_ids:
        target_user = db.get_or_404(User, user_id)
        if not can_manage_project_membership(current, project_id, target_user):
            return json_error('You do not have permission to assign one or more selected users.', 403)
        if target_user.platform_role == PLATFORM_ADMIN:
            return json_error('Admin accounts already have platform-wide access.', 400)

        target_project_role = project_role
        membership_project_access = ACCESS_VIEW_ONLY
        if target_project_role == PROJECT_ADMIN:
            membership_project_access = ACCESS_READ_WRITE

        project_membership = ProjectMembership.query.filter_by(user_id=user_id, project_id=project_id).first()
        if project_membership:
            project_membership.project_role = target_project_role
            project_membership.access_level = membership_project_access
        else:
            project_membership = ProjectMembership(
                user_id=user_id,
                project_id=project_id,
                project_role=target_project_role,
                access_level=membership_project_access
            )
            db.session.add(project_membership)

        project_application_ids = {app_obj.id for app_obj in project.applications}
        effective_access_by_application = dict(access_by_application)
        if target_project_role == PROJECT_ADMIN:
            effective_access_by_application = {application_id: ACCESS_READ_WRITE for application_id in project_application_ids}
        else:
            for application_id in project_application_ids:
                effective_access_by_application.setdefault(application_id, ACCESS_NO_ACCESS)

        for application_id, access_level in effective_access_by_application.items():
            app_membership = ApplicationMembership.query.filter_by(
                user_id=user_id,
                application_id=application_id
            ).first()
            if app_membership:
                app_membership.access_level = access_level
            else:
                app_membership = ApplicationMembership(
                    user_id=user_id,
                    application_id=application_id,
                    access_level=access_level
                )
                db.session.add(app_membership)
            updated.append(app_membership)

    touch_projects(touched_projects.values())
    log_change('updated', 'access', project.id, project.name, f'Bulk updated access for {len(user_ids)} user(s).', current)
    db.session.commit()
    return jsonify({
        'message': 'Application access updated successfully.',
        'memberships': [serialize_application_membership(membership) for membership in updated]
    })
