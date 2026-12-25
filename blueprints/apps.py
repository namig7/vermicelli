"""Apps routes."""
import logging
import re
from datetime import datetime, timedelta
from flask import Blueprint, jsonify, make_response, render_template, request
from sqlalchemy import and_, func, or_
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import selectinload

from core import (
    AttentionAcknowledgement,
    ACK_KINDS,
    ACK_ACTIONS,
    ACK_ACTION_TEXT,
    ACK_SNOOZE_CHOICES,
    latest_active_version,
    rollout_window_minutes,
    utc_now,
    live_deployments_payload,
    release_index,
    deployment_release_relation,
    VERIFIED_HEALTH,
    mark_release_verified,
    normalize_release_number,
    release_verifications,
    request_awaited_release_check,
    release_status_message,
    DEPLOYMENT_TYPE_ALIASES,
    CHECK_INTERVAL_CHOICES,
    deployment_check_interval,
    normalize_check_interval,
    public_url,
    ACCESS_READ_WRITE,
    Application,
    ApplicationDeployment,
    ChangeLog,
    DEFAULT_RELEASE_NOTES,
    DEPLOYMENT_TYPES,
    PLATFORM_ADMIN,
    Project,
    VERSION_BUILD_PATTERN_DEFAULT,
    VERSION_PRERELEASE_PATTERN_DEFAULT,
    Version,
    VersionIncrement,
    access_code,
    access_label,
    accessible_project_ids,
    application_access_level_for_user,
    application_labels,
    application_version_context,
    can_create_application_for_projects,
    can_manage_access_page,
    can_manage_users_page,
    can_manage_version_increment,
    can_view_application,
    can_write_application,
    changed_version_segment,
    check_application_deployment,
    db,
    default_build_number_for_application,
    commit_url,
    deployed_versions_by_number,
    deployment_type_label,
    error_page_response,
    format_date_for_user,
    format_datetime_for_user,
    format_version_number,
    generate_api_key,
    get_current_user,
    has_any_project_read_write_membership,
    has_platform_role,
    has_project_access,
    is_valid_url,
    json_error,
    latest_version_for_app,
    log_change,
    login_required,
    next_version_for_increment,
    normalize_build_pattern,
    normalize_deployment_type,
    application_changes,
    application_summary,
    application_rollout,
    update_feed,
    APP_EVENT_DAYS,
    APP_EVENT_LIMIT,
    application_ownership,
    set_application_ownership,
    new_application_owner_candidates,
    application_timeline,
    normalize_commit_sha,
    application_project_name,
    application_health_summary,
    application_list_deployments,
    normalize_deployment_url,
    normalize_initial_version_for_options,
    normalize_prerelease_pattern,
    normalize_version_part,
    normalize_versioning_type,
    notify_release,
    parse_version_number,
    project_applications,
    relative_time_label,
    release_notes_from_payload,
    render_badge_svg,
    reported_deployment_commit,
    reported_deployment_version,
    request_boolean,
    safe_version_tuple,
    serialize_application_access_summary,
    serialize_application_deployment,
    serialize_repository_branch,
    serialize_version,
    serialize_version_increment,
    store_increment_api_key,
    sync_application_repository_branches,
    touch_projects,
    validate_prerelease_identifier,
    version_build_number,
    version_increment_from_request_key,
    version_increment_type_from_options,
    versioning_type_from_options,
    versioning_uses_build,
    versioning_uses_prerelease,
)

bp = Blueprint('apps', __name__)


@bp.route('/api/app/<int:application_id>/versions/manual', methods=['POST'])
@login_required
def set_version_manually(application_id):
    """Platform admins only: record a version by hand to fix a mistake. Releases normally come from
    pipelines (increment keys); the admin confirms with their password because this can break them."""
    app_obj = db.get_or_404(Application, application_id)
    current = get_current_user()
    if not has_platform_role(current, PLATFORM_ADMIN):
        return json_error('Only platform admins can set a version by hand.', 403)
    payload = request.get_json(silent=True) or {}
    if not current.check_password(str(payload.get('password') or '')):
        return json_error('The password is not correct.', 403)
    number = str(payload.get('version') or '').strip()
    if not number or len(number) > 50 or safe_version_tuple(number) is None:
        return json_error('Enter a version such as 1.4.2.', 400)
    latest = latest_version_for_app(application_id)
    if latest and latest.number == number:
        return json_error(f'{number} is already the latest version.', 409)
    notes = str(payload.get('notes') or '').strip()[:10000] or DEFAULT_RELEASE_NOTES
    version = Version(
        application_id=application_id,
        number=number,
        version_type=normalize_versioning_type(latest.version_type) if latest else 'semver',
        notes=notes,
        actor_username=current.username,
        source='Manual',
    )
    db.session.add(version)
    previous = latest.number if latest else None
    log_change('created', 'version', None, number,
               f'Set version of application "{app_obj.name}" by hand ({previous or "none"} → {number}).', current)
    db.session.commit()
    notify_release(app_obj, previous or '—', number, notes, current.username, 'Manual')
    return jsonify({
        'id': version.id, 'from': previous, 'version': number,
        'segment': changed_version_segment(previous, number) if previous else 'initial',
    }), 201


@bp.route('/api/app/<int:application_id>/timeline', methods=['GET'])
@login_required
def application_release_timeline(application_id):
    app_obj = db.get_or_404(Application, application_id)
    current = get_current_user()
    if not can_view_application(current, app_obj):
        return json_error('You do not have access to this application.', 403)
    versions = Version.query.filter_by(application_id=application_id).order_by(Version.change_date.desc(), Version.id.desc()).all()
    deployed = deployed_versions_by_number(app_obj)
    entries = []
    for index, version in enumerate(versions):
        previous = versions[index + 1].number if index + 1 < len(versions) else None
        entries.append({
            'id': version.id,
            'number': version.number,
            'previous': previous,
            'segment': changed_version_segment(previous, version.number) if previous else 'initial',
            'date': version.change_date.isoformat() + 'Z' if version.change_date else None,
            'date_display': format_datetime_for_user(version.change_date, current) if version.change_date else 'N/A',
            'date_short': format_date_for_user(version.change_date, current) if version.change_date else '',
            'notes': '' if (version.notes or '') == DEFAULT_RELEASE_NOTES else (version.notes or ''),
            'actor': version.actor_username or '',
            'source': version.source or '',
            'commit': version.commit_sha or '',
            'commit_short': (version.commit_sha or '')[:8],
            'commit_url': commit_url(app_obj, version.commit_sha),
            'deployed_in': deployed.get(version.number, []),
        })
    return jsonify({'application': {'id': app_obj.id, 'name': app_obj.name}, 'entries': entries})


@bp.route('/api/app/<int:application_id>/activity', methods=['GET'])
@login_required
def application_activity(application_id):
    app_obj = db.get_or_404(Application, application_id)
    current = get_current_user()
    if not can_view_application(current, app_obj):
        return json_error('You do not have access to this application.', 403)
    limit = min(max(request.args.get('limit', 100, type=int), 1), 500)
    quoted = f'application "{app_obj.name}"'
    logs = ChangeLog.query.filter(or_(
        and_(ChangeLog.entity_type == 'application', ChangeLog.entity_id == app_obj.id),
        and_(ChangeLog.entity_type.in_(('application access', 'versioning')), ChangeLog.entity_name == app_obj.name),
        ChangeLog.details.like(f'%{quoted}%'),
    )).order_by(ChangeLog.created_at.desc(), ChangeLog.id.desc()).limit(limit).all()
    return jsonify([
        {
            'id': log.id,
            'action': log.action,
            'entity_type': log.entity_type,
            'entity_name': log.entity_name or '',
            'details': log.details or '',
            'actor': log.actor_username or 'System',
            'at': log.created_at.isoformat() + 'Z' if log.created_at else None,
            'when': relative_time_label(log.created_at),
            'when_display': format_datetime_for_user(log.created_at, current) if log.created_at else '',
        }
        for log in logs
    ])


@bp.route('/api/app/<int:application_id>/events', methods=['GET'])
@login_required
def application_events(application_id):
    """Releases, deployments picking up versions and health changes of one application (Activity tab)."""
    app_obj = db.get_or_404(Application, application_id)
    current = get_current_user()
    if not can_view_application(current, app_obj):
        return json_error('You do not have access to this application.', 403)
    days = min(max(request.args.get('days', APP_EVENT_DAYS, type=int), 1), 180)
    return jsonify(update_feed(current, days=days, limit=APP_EVENT_LIMIT, application=app_obj))


@bp.route('/badge/<int:application_id>.svg')
def application_version_badge(application_id):
    environment = normalize_deployment_type((request.args.get('env') or '').strip().lower()) if request.args.get('env') else None
    label = (request.args.get('label') or '').strip()[:24]
    app_obj = db.session.get(Application, application_id)
    value, state = 'unknown', 'unknown'
    if app_obj and app_obj.badge_public:
        latest = latest_active_version(app_obj.id)
        if environment:
            label = label or deployment_type_label(environment).lower()
            matches = [d for d in app_obj.deployments if normalize_deployment_type(d.deployment_type) == environment]
            if matches:
                deployment = matches[0]
                reported = reported_deployment_version(deployment.version_response)
                if deployment.health_status == 'unhealthy':
                    value, state = (reported or 'down'), 'down'
                elif reported:
                    value = reported
                    latest_tuple = safe_version_tuple(latest.number) if latest else None
                    reported_tuple = safe_version_tuple(reported)
                    behind = latest and reported != latest.number and latest_tuple and reported_tuple and reported_tuple < latest_tuple
                    state = 'behind' if behind else 'current'
        elif latest:
            value, state = latest.number, 'latest'
    label = label or 'version'
    response = make_response(render_badge_svg(label, value, state))
    response.headers['Content-Type'] = 'image/svg+xml; charset=utf-8'
    response.headers['Cache-Control'] = 'public, max-age=300'
    return response


@bp.route('/api/app/<int:application_id>/badge', methods=['PUT'])
@login_required
def update_application_badge(application_id):
    app_obj = db.get_or_404(Application, application_id)
    current = get_current_user()
    if not can_write_application(current, app_obj):
        return json_error('You do not have permission to change this application.', 403)
    payload = request.get_json(silent=True) or {}
    app_obj.badge_public = request_boolean(payload.get('public'), False)
    log_change('updated', 'application', app_obj.id, app_obj.name, 'Enabled public version badge.' if app_obj.badge_public else 'Disabled public version badge.', current)
    db.session.commit()
    return jsonify({'public': bool(app_obj.badge_public)})


@bp.route('/content/applications')
@login_required
def applications_content():
    current = get_current_user()
    is_admin = has_platform_role(current, PLATFORM_ADMIN)
    move_projects = [{'id': project.id, 'name': project.name} for project in Project.query.order_by(Project.name).all()] if is_admin else []
    return render_template('applications.html', can_create_application=has_any_project_read_write_membership(current),
                           bulk_projects=move_projects, can_move_projects=is_admin)


BULK_ACTIONS = ('add_label', 'remove_label', 'move_project', 'delete')


@bp.route('/api/applications/bulk', methods=['POST'])
@login_required
def bulk_update_applications():
    """Add or remove a label, or move several applications to a project (platform admins), in one go.
    Applications the user cannot change are skipped and counted."""
    current = get_current_user()
    payload = request.get_json(silent=True) or {}
    action = payload.get('action')
    if action not in BULK_ACTIONS:
        return json_error('Unknown bulk action.', 400)
    try:
        ids = sorted({int(item) for item in payload.get('ids') or []})
    except (TypeError, ValueError):
        return json_error('Application ids must be numbers.', 400)
    if not ids:
        return json_error('Select at least one application.', 400)
    if len(ids) > 500:
        return json_error('Select at most 500 applications at a time.', 400)
    label = str(payload.get('label') or '').strip().replace(',', ' ').replace(';', ' ')
    label = re.sub(r'\s+', ' ', label)[:64]
    target = None
    if action in ('add_label', 'remove_label') and not label:
        return json_error('Enter a label.', 400)
    if action == 'move_project':
        if not has_platform_role(current, PLATFORM_ADMIN):
            return json_error('Only platform admins can move applications between projects.', 403)
        project_id = payload.get('project_id')
        if project_id:
            target = db.session.get(Project, int(project_id))
            if target is None:
                return json_error('Project not found.', 404)
    updated, skipped, touched = [], 0, {}
    for app_obj in Application.query.filter(Application.id.in_(ids)).all():
        if not can_write_application(current, app_obj):
            skipped += 1
            continue
        if action == 'delete':
            for project in app_obj.projects:
                touched[project.id] = project
            log_change('deleted', 'application', app_obj.id, app_obj.name, 'Deleted application (bulk action).', current)
            db.session.delete(app_obj)
        elif action == 'move_project':
            for project in list(app_obj.projects) + ([target] if target else []):
                touched[project.id] = project
            app_obj.projects = [target] if target else []
        else:
            labels = application_labels(app_obj.label)
            lowered = [item.lower() for item in labels]
            if action == 'add_label' and label.lower() not in lowered:
                labels.append(label)
            elif action == 'remove_label':
                labels = [item for item in labels if item.lower() != label.lower()]
            joined = ', '.join(labels)
            if len(joined) > 128:
                skipped += 1
                continue
            app_obj.label = joined or None
        updated.append(app_obj)
    missing = len(ids) - len(updated) - skipped
    if touched:
        touch_projects(touched.values())
    summary = {
        'add_label': f'Added label "{label}"',
        'remove_label': f'Removed label "{label}"',
        'move_project': f'Moved to project "{target.name}"' if target else 'Removed from their project',
        'delete': 'Deleted',
    }[action]
    for app_obj in updated if action != 'delete' else []:
        log_change('updated', 'application', app_obj.id, app_obj.name, f'{summary} (bulk action).', current)
    db.session.commit()
    return jsonify({'updated': len(updated), 'skipped': skipped + missing, 'message': summary})


APP_WARMUP_MINUTES = 10


def application_warmup(app_obj, now=None):
    """Its first 10 minutes: the details page says that versions, uptime and charts are still coming in."""
    if not app_obj.created_at:
        return None
    total = APP_WARMUP_MINUTES * 60
    left = total - ((now or utc_now()) - app_obj.created_at).total_seconds()
    if left <= 0:
        return None
    watched = [d for d in app_obj.deployments if (d.base_url or '').strip()]
    return {
        'seconds_left': int(left),
        'total_seconds': total,
        'deployments': len(watched),
        'check_interval': deployment_check_interval(),
    }


@bp.route('/content/application_details/<int:app_id>')
@login_required
def application_details_content(app_id):
    app_obj = db.get_or_404(Application, app_id)
    current = get_current_user()
    if not can_view_application(current, app_obj):
        return json_error('You do not have access to this application.', 403)
    version_context = application_version_context(app_id, current)
    project_name = app_obj.projects[0].name if app_obj.projects else None
    project_id = app_obj.projects[0].id if app_obj.projects else None
    app_access_level = application_access_level_for_user(current, app_obj)
    can_edit = can_write_application(current, app_obj)

    return render_template(
        'application_details.html',
        app=app_obj,
        **version_context,
        app_labels=application_labels(app_obj.label),
        repository_branches=[
            serialize_repository_branch(branch, current)
            for branch in sorted(app_obj.repository_branches, key=lambda item: (not item.is_default, item.branch_name.lower()))
        ],
        deployments=[
            serialize_application_deployment(deployment, current)
            for deployment in sorted(app_obj.deployments, key=lambda item: (item.deployment_type, item.name.lower()))
        ],
        check_interval_default=deployment_check_interval(),
        check_interval_choices=CHECK_INTERVAL_CHOICES,
        deployment_types=[
            {'value': deployment_type, 'label': deployment_type_label(deployment_type)}
            for deployment_type in DEPLOYMENT_TYPES
        ],
        project_name=project_name,
        project_id=project_id,
        created_at_display=format_datetime_for_user(app_obj.created_at, current) if app_obj.created_at else 'N/A',
        updated_at_display=format_datetime_for_user(app_obj.updated_at, current) if app_obj.updated_at else 'N/A',
        can_edit_application=can_edit,
        can_change_project=has_platform_role(current, PLATFORM_ADMIN),
        access_summary=serialize_application_access_summary(app_obj, current),
        access_level_label=access_label(app_access_level),
        version_increments=[
            serialize_version_increment(increment, current, version_context['latest_version'])
            for increment in sorted(app_obj.version_increments, key=lambda item: (item.created_at or datetime.min, item.id))
        ] if can_edit else [],
        script_username=current.username if current else 'USERNAME',
        warmup=application_warmup(app_obj),
    )


@bp.route('/application/<int:app_id>/details')
@login_required
def application_details_page(app_id):
    app_obj = db.get_or_404(Application, app_id)
    current = get_current_user()
    if not can_view_application(current, app_obj):
        return error_page_response(403, 'You do not have access to this application.')
    project_name = app_obj.projects[0].name if app_obj.projects else None
    project_id = app_obj.projects[0].id if app_obj.projects else None
    version_context = application_version_context(app_obj.id, current)
    app_access_level = application_access_level_for_user(current, app_obj)
    can_edit = can_write_application(current, app_obj)
    return render_template(
        'application_details.html',
        app=app_obj,
        project_name=project_name,
        project_id=project_id,
        **version_context,
        app_labels=application_labels(app_obj.label),
        repository_branches=[
            serialize_repository_branch(branch, current)
            for branch in sorted(app_obj.repository_branches, key=lambda item: (not item.is_default, item.branch_name.lower()))
        ],
        deployments=[
            serialize_application_deployment(deployment, current)
            for deployment in sorted(app_obj.deployments, key=lambda item: (item.deployment_type, item.name.lower()))
        ],
        check_interval_default=deployment_check_interval(),
        check_interval_choices=CHECK_INTERVAL_CHOICES,
        deployment_types=[
            {'value': deployment_type, 'label': deployment_type_label(deployment_type)}
            for deployment_type in DEPLOYMENT_TYPES
        ],
        created_at_display=format_datetime_for_user(app_obj.created_at, current) if app_obj.created_at else 'N/A',
        updated_at_display=format_datetime_for_user(app_obj.updated_at, current) if app_obj.updated_at else 'N/A',
        can_edit_application=can_edit,
        can_change_project=has_platform_role(current, PLATFORM_ADMIN),
        access_summary=serialize_application_access_summary(app_obj, current),
        access_level_label=access_label(app_access_level),
        version_increments=[
            serialize_version_increment(increment, current, version_context['latest_version'])
            for increment in sorted(app_obj.version_increments, key=lambda item: (item.created_at or datetime.min, item.id))
        ] if can_edit else [],
        script_username=current.username if current else 'USERNAME',
        warmup=application_warmup(app_obj),
    )


@bp.route('/application/<int:app_id>', methods=['GET'])
@login_required
def show_application_page(app_id):
    user = get_current_user()
    return render_template('index.html', initial_page='application_details', app_id=app_id, current_user=user, can_manage_access=can_manage_access_page(user), can_manage_users=can_manage_users_page(user))


### JSON API routes
@bp.route('/api/application/<int:app_id>', methods=['GET'])
@login_required
def get_application(app_id):
    app_obj = db.get_or_404(Application, app_id)
    current = get_current_user()
    if not can_view_application(current, app_obj):
        return json_error('You do not have access to this application.', 403)
    app_access_level = application_access_level_for_user(current, app_obj)
    project = app_obj.projects[0] if app_obj.projects else None
    app_data = {
        'id': app_obj.id,
        'name': app_obj.name,
        'link': app_obj.link,
        'label': app_obj.label,
        'repository_branches': [
            serialize_repository_branch(branch, current)
            for branch in sorted(app_obj.repository_branches, key=lambda item: (not item.is_default, item.branch_name.lower()))
        ],
        'deployments': [
            serialize_application_deployment(deployment, current)
            for deployment in sorted(app_obj.deployments, key=lambda item: (item.deployment_type, item.name.lower()))
        ],
        'project_id': project.id if project else None,
        'project_name': project.name if project else 'No project',
        'access_level': app_access_level,
        'access_label': access_label(app_access_level),
        'access_code': access_code(app_access_level),
        'can_edit': can_write_application(current, app_obj),
        'can_change_project': has_platform_role(current, PLATFORM_ADMIN),
        'urls': {
            'details': public_url(f'application/{app_obj.id}'),
            'update_version': public_url(f'app/{app_obj.id}/update_version'),
            'badge': public_url(f'badge/{app_obj.id}.svg'),
        },
    }
    return jsonify(app_data)


@bp.route('/api/application/<int:app_id>/deployments', methods=['POST'])
@login_required
def create_application_deployment(app_id):
    app_obj = db.get_or_404(Application, app_id)
    current = get_current_user()
    if not can_write_application(current, app_obj):
        return json_error('You do not have permission to configure deployments.', 403)

    data = request.get_json(silent=True) or {}
    name = str(data.get('name') or '').strip()
    deployment_type = normalize_deployment_type(data.get('deployment_type'))
    base_url = normalize_deployment_url(data.get('base_url'))
    if not name:
        return json_error('Deployment name is required.', 400)
    if not base_url or not is_valid_url(base_url):
        return json_error('Deployment URL must start with http:// or https://.', 400)
    try:
        check_interval = normalize_check_interval(data.get('check_interval'))
    except (TypeError, ValueError):
        return json_error('Pick one of the check intervals.', 400)

    deployment = ApplicationDeployment(
        application_id=app_obj.id,
        name=name,
        deployment_type=deployment_type,
        base_url=base_url,
        check_interval=check_interval,
    )
    db.session.add(deployment)
    log_change('created', 'deployment', None, name, f'Configured deployment for application "{app_obj.name}".', current)
    db.session.commit()
    return jsonify({
        'message': 'Deployment configured.',
        'deployment': serialize_application_deployment(deployment, current),
    }), 201


@bp.route('/api/application_deployments/<int:deployment_id>', methods=['PUT'])
@login_required
def update_application_deployment(deployment_id):
    deployment = db.get_or_404(ApplicationDeployment, deployment_id)
    current = get_current_user()
    if not can_write_application(current, deployment.application):
        return json_error('You do not have permission to update this deployment.', 403)

    data = request.get_json(silent=True) or {}
    name = str(data.get('name') or '').strip()
    base_url = normalize_deployment_url(data.get('base_url'))
    if not name:
        return json_error('Deployment name is required.', 400)
    if not base_url or not is_valid_url(base_url):
        return json_error('Deployment URL must start with http:// or https://.', 400)

    deployment.name = name
    if 'deployment_type' in data:
        deployment.deployment_type = normalize_deployment_type(data.get('deployment_type'))
    deployment.base_url = base_url
    if 'check_interval' in data:
        try:
            deployment.check_interval = normalize_check_interval(data.get('check_interval'))
        except (TypeError, ValueError):
            return json_error('Pick one of the check intervals.', 400)
    log_change('updated', 'deployment', deployment.id, name, f'Updated deployment for application "{deployment.application.name}".', current)
    db.session.commit()
    return jsonify({
        'message': 'Deployment updated.',
        'deployment': serialize_application_deployment(deployment, current),
    })


@bp.route('/api/application_deployments/<int:deployment_id>', methods=['DELETE'])
@login_required
def delete_application_deployment(deployment_id):
    deployment = db.get_or_404(ApplicationDeployment, deployment_id)
    current = get_current_user()
    if not can_write_application(current, deployment.application):
        return json_error('You do not have permission to delete this deployment.', 403)

    deployment_name = deployment.name
    application_name = deployment.application.name
    log_change('deleted', 'deployment', deployment.id, deployment_name, f'Deleted deployment from application "{application_name}".', current)
    db.session.delete(deployment)
    db.session.commit()
    return jsonify({'message': 'Deployment deleted.'})


@bp.route('/api/deployments/live', methods=['GET'])
@login_required
def live_deployments():
    """Health and version of every deployment the user can see; pages poll it to update live."""
    return jsonify(live_deployments_payload(get_current_user(), request.args.get('application_id', type=int), request.args.get('since')))


@bp.route('/api/application_deployments/<int:deployment_id>/check', methods=['POST'])
@login_required
def check_deployment(deployment_id):
    deployment = db.get_or_404(ApplicationDeployment, deployment_id)
    current = get_current_user()
    if not can_view_application(current, deployment.application):
        return json_error('You do not have permission to check this deployment.', 403)

    ok, error = check_application_deployment(deployment)
    db.session.commit()
    payload = {
        'message': 'Deployment check completed.' if ok else f'Deployment check completed with errors: {error}',
        'deployment': serialize_application_deployment(deployment, current),
    }
    return jsonify(payload), 200


@bp.route('/api/application_deployments/<int:deployment_id>/record_version', methods=['POST'])
@login_required
def record_deployment_release(deployment_id):
    """Resolve a deployment that runs a version newer than every release: record that version as a release."""
    deployment = db.get_or_404(ApplicationDeployment, deployment_id)
    app_obj = deployment.application
    current = get_current_user()
    if not can_write_application(current, app_obj):
        return json_error('You do not have permission to add releases to this application.', 403)
    reported = reported_deployment_version(deployment.version_response)
    index = release_index([app_obj.id])
    latest, known, withdrawn = index.get(app_obj.id, (None, set(), set()))
    if latest is None:
        return json_error('The application has no releases yet.', 400)
    if deployment_release_relation(reported, latest.number, known, withdrawn) != 'ahead':
        return json_error('Only a version newer than the latest release can be recorded from a deployment.', 400)
    number = reported.strip()
    if number[:1] in ('v', 'V'):
        number = number[1:]
    number = number[:20]
    try:
        parse_version_number(number)
    except ValueError as error:
        return json_error(f'{number} is not a version Vermicelli can store: {error}', 400)
    version = Version(application_id=app_obj.id, number=number, version_type=latest.version_type,
                      notes=f'Recorded from deployment {deployment.name}, which already ran this version.',
                      actor_username=current.username, source=f'Deployment · {deployment.name}'[:120],
                      commit_sha=reported_deployment_commit(deployment.version_response))
    db.session.add(version)
    db.session.flush()
    if deployment.health_status in VERIFIED_HEALTH:
        mark_release_verified(deployment, number, deployment.last_checked_at)
    log_change('created', 'version', version.id, number,
               f'Recorded {number} for application "{app_obj.name}" from deployment "{deployment.name}".', current)
    db.session.commit()
    notify_release(app_obj, latest.number, number, version.notes, current.username, f'Deployment · {deployment.name}')
    return jsonify({'message': f'{number} recorded as a release of {app_obj.name}.', 'version': number})


# --- Resolving Needs attention items --------------------------------------------------------
# Hide an item after deciding what to do (rolling back, deploying, keeping a build on purpose,
# giving a slow rollout more time), and withdraw releases that will not ship.

@bp.route('/api/application/<int:app_id>/attention/acknowledge', methods=['POST'])
@login_required
def acknowledge_attention(app_id):
    app_obj = db.get_or_404(Application, app_id)
    current = get_current_user()
    if not can_write_application(current, app_obj):
        return json_error('You do not have permission to change this application.', 403)
    payload = request.get_json(silent=True) or {}
    kind = str(payload.get('kind') or '')
    action = str(payload.get('action') or '')
    if kind not in ACK_KINDS or action not in ACK_ACTIONS[kind]:
        return json_error('Unknown resolution.', 400)
    version = normalize_release_number(str(payload.get('version') or ''))[:64]
    if not version:
        return json_error('The version is missing.', 400)
    deployment_id = None
    if kind != 'unverified':
        try:
            deployment_id = int(payload.get('deployment_id'))
        except (TypeError, ValueError):
            return json_error('The deployment is missing.', 400)
        if not any(d.id == deployment_id for d in app_obj.deployments):
            return json_error('The deployment does not belong to this application.', 400)
    until = None
    if action in ('redeploy', 'deploy'):
        until = utc_now() + timedelta(minutes=rollout_window_minutes())
    elif action == 'snooze':
        try:
            minutes = int(payload.get('minutes'))
        except (TypeError, ValueError):
            return json_error('Choose how long to wait.', 400)
        if minutes not in ACK_SNOOZE_CHOICES:
            return json_error('Choose how long to wait.', 400)
        until = utc_now() + timedelta(minutes=minutes)
    note = str(payload.get('note') or '').strip()[:300] or None
    AttentionAcknowledgement.query.filter_by(application_id=app_id, kind=kind, deployment_id=deployment_id, version=version).delete()
    ack = AttentionAcknowledgement(application_id=app_id, deployment_id=deployment_id, kind=kind, version=version,
                                   action=action, until=until, note=note, created_by=current.username)
    db.session.add(ack)
    deployment = db.session.get(ApplicationDeployment, deployment_id) if deployment_id else None
    where = f' on deployment "{deployment.name}"' if deployment else ''
    log_change('updated', 'application', app_obj.id, app_obj.name,
               f'Needs attention: {ACK_ACTION_TEXT[action].lower()}, {version}{where}' + (f' ({note})' if note else '') + '.', current)
    db.session.commit()
    return jsonify({'message': 'Hidden.', 'id': ack.id})


@bp.route('/api/attention/acknowledgements/<int:ack_id>', methods=['DELETE'])
@login_required
def undo_attention_acknowledgement(ack_id):
    ack = db.get_or_404(AttentionAcknowledgement, ack_id)
    app_obj = db.get_or_404(Application, ack.application_id)
    current = get_current_user()
    if not can_write_application(current, app_obj):
        return json_error('You do not have permission to change this application.', 403)
    db.session.delete(ack)
    log_change('updated', 'application', app_obj.id, app_obj.name, f'Needs attention: shown again, {ack.version}.', current)
    db.session.commit()
    return jsonify({'message': 'Brought back.'})


def _find_version(app_id, number):
    wanted = normalize_release_number(number)
    if not wanted:
        return None
    return next((v for v in Version.query.filter_by(application_id=app_id).all()
                 if normalize_release_number(v.number) == wanted), None)


@bp.route('/api/application/<int:app_id>/versions/withdraw', methods=['POST'])
@login_required
def withdraw_release(app_id):
    """The release will not ship. It stays in the history and its number is never reused; deployments are
    compared with the newest release that is not withdrawn."""
    app_obj = db.get_or_404(Application, app_id)
    current = get_current_user()
    if not can_write_application(current, app_obj):
        return json_error('You do not have permission to change releases of this application.', 403)
    payload = request.get_json(silent=True) or {}
    version = _find_version(app_id, str(payload.get('version') or ''))
    if version is None:
        return json_error('That version is not in the release history.', 404)
    if version.withdrawn_at:
        return json_error(f'{version.number} is already withdrawn.', 409)
    version.withdrawn_at = utc_now()
    version.withdrawn_reason = str(payload.get('reason') or '').strip()[:300] or None
    version.withdrawn_by = current.username
    log_change('updated', 'version', version.id, version.number,
               f'Withdrew {version.number} of "{app_obj.name}"' + (f': {version.withdrawn_reason}' if version.withdrawn_reason else '') + '.', current)
    db.session.commit()
    latest = latest_active_version(app_id)
    return jsonify({'message': f'{version.number} marked as withdrawn.' + (f' Deployments are compared with {latest.number}.' if latest else ''),
                    'latest': latest.number if latest else None})


@bp.route('/api/application/<int:app_id>/versions/restore', methods=['POST'])
@login_required
def restore_release(app_id):
    app_obj = db.get_or_404(Application, app_id)
    current = get_current_user()
    if not can_write_application(current, app_obj):
        return json_error('You do not have permission to change releases of this application.', 403)
    payload = request.get_json(silent=True) or {}
    version = _find_version(app_id, str(payload.get('version') or ''))
    if version is None:
        return json_error('That version is not in the release history.', 404)
    if not version.withdrawn_at:
        return json_error(f'{version.number} is not withdrawn.', 409)
    version.withdrawn_at = None
    version.withdrawn_reason = None
    version.withdrawn_by = None
    log_change('updated', 'version', version.id, version.number, f'Restored withdrawn release {version.number} of "{app_obj.name}".', current)
    db.session.commit()
    return jsonify({'message': f'{version.number} is a normal release again.'})


@bp.route('/api/application/<int:app_id>/repository/refresh', methods=['POST'])
@login_required
def refresh_application_repository(app_id):
    app_obj = db.get_or_404(Application, app_id)
    current = get_current_user()
    if not can_view_application(current, app_obj):
        return json_error('You do not have permission to refresh repository data.', 403)
    if not app_obj.link:
        return json_error('Repository URL is required before branch data can be refreshed.', 400)

    ok, error = sync_application_repository_branches(app_obj)
    if not ok:
        db.session.rollback()
        cached_branches = [
            serialize_repository_branch(branch, current)
            for branch in sorted(app_obj.repository_branches, key=lambda item: (not item.is_default, item.branch_name.lower()))
        ]
        if 'rate limit' in str(error).lower():
            return jsonify({
                'message': 'Repository refresh skipped because the provider rate limit was reached. Showing cached data.',
                'warning': f'Could not refresh repository data: {error}',
                'repository_branches': cached_branches
            }), 200
        return json_error(f'Could not refresh repository data: {error}', 400)
    try:
        db.session.commit()
    except IntegrityError:      # stored by another tab at the same moment: show what it stored
        db.session.rollback()
    return jsonify({
        'message': 'Repository data refreshed.',
        'repository_branches': [
            serialize_repository_branch(branch, current)
            for branch in sorted(app_obj.repository_branches, key=lambda item: (not item.is_default, item.branch_name.lower()))
        ]
    })


@bp.route('/api/application/<int:app_id>/changes', methods=['GET'])
@login_required
def application_changes_api(app_id):
    """Releases between a deployed version (?from=) and a newer one (?to=, default latest)."""
    app_obj = db.get_or_404(Application, app_id)
    current = get_current_user()
    if not can_view_application(current, app_obj):
        return json_error('You do not have access to this application.', 403)
    try:
        return jsonify(application_changes(app_obj, request.args.get('from', '').strip() or None, request.args.get('to', '').strip() or None, current))
    except ValueError as error:
        return json_error(str(error), 404)


@bp.route('/api/application/<int:app_id>/summary', methods=['GET'])
@login_required
def application_summary_api(app_id):
    """Data for the Overview tab of the application page."""
    app_obj = db.get_or_404(Application, app_id)
    current = get_current_user()
    if not can_view_application(current, app_obj):
        return json_error('You do not have access to this application.', 403)
    return jsonify(application_summary(app_obj, current))


@bp.route('/api/application/<int:app_id>/rollout', methods=['GET'])
@login_required
def application_rollout_api(app_id):
    """Rollout of one version (default: the latest) across the application's deployments."""
    app_obj = db.get_or_404(Application, app_id)
    current = get_current_user()
    if not can_view_application(current, app_obj):
        return json_error('You do not have access to this application.', 403)
    version = (request.args.get('version') or '').strip()
    if not version:
        latest = max((item for item in app_obj.versions if item.change_date), key=lambda item: item.change_date, default=None)
        version = latest.number if latest else ''
    if not version:
        return jsonify({'version': None, 'total': len(app_obj.deployments), 'reached': 0, 'older': 0, 'unknown': 0, 'deployments': []})
    return jsonify(application_rollout(app_obj, version))


@bp.route('/api/application/<int:app_id>/ownership', methods=['PUT'])
@login_required
def update_application_ownership(app_id):
    """Set the owner (a user who can see the application) and the on-call contact."""
    app_obj = db.get_or_404(Application, app_id)
    current = get_current_user()
    if not can_write_application(current, app_obj):
        return json_error('You do not have permission to change this application.', 403)
    payload = request.get_json(silent=True) or {}
    try:
        result = set_application_ownership(app_obj, payload.get('owner_user_id'), payload.get('oncall'))
    except ValueError as error:
        db.session.rollback()
        return json_error(str(error), 400)
    owner = result['owner']['username'] if result['owner'] else 'nobody'
    log_change('updated', 'application', app_obj.id, app_obj.name, f'Owner: {owner}; on call: {result["oncall"] or "not set"}.', current)
    db.session.commit()
    return jsonify(application_ownership(app_obj, current))


@bp.route('/api/application/<int:app_id>/timeline', methods=['GET'])
@login_required
def application_timeline_api(app_id):
    app_obj = db.get_or_404(Application, app_id)
    current = get_current_user()
    if not can_view_application(current, app_obj):
        return json_error('You do not have access to this application.', 403)
    return jsonify(application_timeline(app_obj, request.args.get('days', 90, type=int), user=current))


@bp.route('/get_applications_data', methods=['GET'])
@login_required
def fetch_applications_data():
    search_query = request.args.get('search', '', type=str)
    ids_param = request.args.get('ids', '', type=str).strip()
    user = get_current_user()
    query = Application.query

    requested_ids = []
    if ids_param:
        requested_ids = [int(value) for value in ids_param.split(',') if value.strip().isdigit()]
        if requested_ids:
            query = query.filter(Application.id.in_(requested_ids))

    project_ids = accessible_project_ids(user)
    if project_ids is not None:
        application_ids = [
            membership.application_id
            for membership in user.application_memberships
        ] if user else []
        if not project_ids and not application_ids:
            return jsonify([])
        project_application_ids = db.session.query(project_applications.c.application_id).filter(
            project_applications.c.project_id.in_(project_ids)
        ) if project_ids else []
        query = query.filter(or_(
            Application.id.in_(project_application_ids),
            Application.id.in_(application_ids)
        )).distinct()

    if search_query:
        search_query_lower = search_query.lower()
        query = query.outerjoin(project_applications).outerjoin(Project).filter(
            or_(
                func.lower(Application.name).like(f'%{search_query_lower}%'),
                func.lower(Application.label).like(f'%{search_query_lower}%'),
                func.lower(Project.name).like(f'%{search_query_lower}%')
            )
        )

    applications = [
        app_obj for app_obj in query.options(
            selectinload(Application.projects), selectinload(Application.deployments)).order_by(Application.id).all()
        if can_view_application(user, app_obj)
    ]
    favorite_ids = {favorite.application_id for favorite in (user.favorites if user else [])}
    # The two newest versions of every listed application that were not withdrawn, in one query.
    recent_versions = {}
    if applications:
        for version in Version.query.filter(Version.application_id.in_([app_obj.id for app_obj in applications]), Version.withdrawn_at.is_(None)).order_by(
                Version.change_date.desc(), Version.id.desc()).all():
            history = recent_versions.setdefault(version.application_id, [])
            if len(history) < 2:
                history.append(version)
    apps_data = []
    for app_obj in applications:
        history = recent_versions.get(app_obj.id, [])
        last_version = history[0] if history else None
        app_access_level = application_access_level_for_user(user, app_obj)
        apps_data.append({
            'id': app_obj.id,
            'name': app_obj.name,
            'project_name': application_project_name(app_obj),
            'label': app_obj.label or '',
            'favorite': app_obj.id in favorite_ids,
            'health': application_health_summary(app_obj),
            'version_info': last_version.number if last_version else 'No versions available',
            'previous_version': history[1].number if len(history) > 1 else None,
            'deployments': application_list_deployments(app_obj, last_version.number if last_version else None),
            'change_date': format_date_for_user(last_version.change_date, user) if last_version else 'N/A',
            'change_datetime': format_datetime_for_user(last_version.change_date, user) if last_version else 'N/A',
            'change_sort': last_version.change_date.isoformat() if last_version else '',
            'access_level': app_access_level,
            'access_label': access_label(app_access_level),
            'access_code': access_code(app_access_level),
            'can_edit': can_write_application(user, app_obj)
        })
    return jsonify(apps_data)


@bp.route('/app/<int:app_id>/versions', methods=['GET'])
@login_required
def get_app_versions(app_id):
    app_obj = db.get_or_404(Application, app_id)
    current = get_current_user()
    if not can_view_application(current, app_obj):
        return json_error('You do not have access to this application.', 403)
    versions = Version.query.filter_by(application_id=app_id).order_by(Version.change_date.desc()).all()
    verifications = release_verifications(app_id, versions)
    versions_data = [serialize_version(version, current, verifications.get(version.id)) for version in versions]
    return jsonify(versions_data)


@bp.route('/api/app/<int:application_id>/increments', methods=['GET'])
@login_required
def get_version_increments(application_id):
    app_obj = db.get_or_404(Application, application_id)
    current = get_current_user()
    if not can_write_application(current, app_obj):
        return json_error('You do not have permission to manage version increments.', 403)
    latest_version = Version.query.filter_by(application_id=application_id).order_by(Version.change_date.desc()).first()
    increments = VersionIncrement.query.filter_by(application_id=application_id).order_by(VersionIncrement.created_at, VersionIncrement.id).all()
    return jsonify([
        serialize_version_increment(increment, current, latest_version)
        for increment in increments
    ])


@bp.route('/api/app/<int:application_id>/increments', methods=['POST'])
@login_required
def create_version_increment(application_id):
    app_obj = db.get_or_404(Application, application_id)
    current = get_current_user()
    if not can_write_application(current, app_obj):
        return json_error('You do not have permission to manage version increments.', 403)

    payload = request.get_json(silent=True) or {}
    name = str(payload.get('name') or '').strip()
    if not name:
        return json_error('Increment name is required.', 400)
    if len(name) > 120:
        return json_error('Increment name must be 120 characters or fewer.', 400)

    version_part = normalize_version_part(payload.get('version_part'))
    if not version_part:
        return json_error('Release part must be major, minor, or patch.', 400)

    versioning_type = version_increment_type_from_options(
        payload.get('enable_prerelease'),
        payload.get('enable_build')
    )
    prerelease_value, prerelease_error = validate_prerelease_identifier(payload.get('prerelease_identifier'))
    if prerelease_error:
        return json_error(prerelease_error, 400)
    if versioning_uses_prerelease(versioning_type) and not prerelease_value:
        return json_error('A pre-release label is required when Pre-release label is on.', 400)
    prerelease_pattern = normalize_prerelease_pattern(payload.get('prerelease_pattern'))

    build_number = None
    raw_build_number = payload.get('build_number')
    build_pattern = normalize_build_pattern(payload.get('build_pattern'))
    if versioning_uses_build(versioning_type):
        if raw_build_number not in (None, ''):
            try:
                build_number = int(raw_build_number)
            except (TypeError, ValueError):
                return json_error('Build number must be a whole number.', 400)
            if build_number < 0:
                return json_error('Build number must be zero or greater.', 400)

    duplicate = VersionIncrement.query.filter(
        VersionIncrement.application_id == application_id,
        VersionIncrement.user_id == current.id,
        func.lower(VersionIncrement.name) == name.lower()
    ).first()
    if duplicate:
        return json_error('You already have an increment with this name for this application.', 400)

    latest_version = Version.query.filter_by(application_id=application_id).order_by(Version.change_date.desc()).first()
    if latest_version is None:
        return json_error('No versions found for this application.', 404)
    if versioning_uses_build(versioning_type) and raw_build_number in (None, ''):
        build_number = default_build_number_for_application(application_id, latest_version.number)

    increment = VersionIncrement(
        application_id=application_id,
        user_id=current.id,
        name=name,
        version_part=version_part,
        version_type=versioning_type,
        prerelease_identifier=prerelease_value or None,
        prerelease_pattern=prerelease_pattern,
        build_number=build_number,
        build_pattern=build_pattern,
    )
    raw_api_key = generate_api_key()
    store_increment_api_key(increment, raw_api_key)
    db.session.add(increment)
    log_change('created', 'version increment', None, name, f'Created release increment for application "{app_obj.name}".', current)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return json_error('An increment with this name already exists for your user.', 400)

    return jsonify({
        'message': 'Version increment created.',
        'increment': serialize_version_increment(increment, current, latest_version),
    }), 201


@bp.route('/api/app/<int:application_id>/increments/<int:increment_id>/regenerate', methods=['POST'])
@login_required
def regenerate_version_increment_key(application_id, increment_id):
    current = get_current_user()
    increment = VersionIncrement.query.filter_by(id=increment_id, application_id=application_id).first_or_404()
    if not can_manage_version_increment(current, increment):
        return json_error('You do not have permission to regenerate this increment.', 403)

    raw_api_key = generate_api_key()
    store_increment_api_key(increment, raw_api_key)
    increment.updated_at = utc_now()
    log_change('updated', 'version increment', increment.id, increment.name, 'Regenerated version increment API key.', current)
    db.session.commit()

    latest_version = Version.query.filter_by(application_id=application_id).order_by(Version.change_date.desc()).first()
    return jsonify({
        'message': 'Version increment API key regenerated.',
        'increment': serialize_version_increment(increment, current, latest_version),
    })


@bp.route('/api/app/<int:application_id>/increments/<int:increment_id>', methods=['PATCH'])
@login_required
def update_version_increment(application_id, increment_id):
    current = get_current_user()
    increment = VersionIncrement.query.filter_by(id=increment_id, application_id=application_id).first_or_404()
    if not can_manage_version_increment(current, increment):
        return json_error('You do not have permission to update this increment.', 403)

    payload = request.get_json(silent=True) or {}
    allowed_fields = {
        'is_enabled',
        'enabled',
        'name',
        'version_part',
        'enable_prerelease',
        'uses_prerelease',
        'prerelease_identifier',
        'prerelease_pattern',
        'enable_build',
        'uses_build',
        'build_number',
        'build_pattern',
    }
    if not any(field in payload for field in allowed_fields):
        return json_error('Increment update details are required.', 400)

    if 'name' in payload:
        name = str(payload.get('name') or '').strip()
        if not name:
            return json_error('Increment name is required.', 400)
        if len(name) > 120:
            return json_error('Increment name must be 120 characters or fewer.', 400)
        duplicate = VersionIncrement.query.filter(
            VersionIncrement.application_id == application_id,
            VersionIncrement.user_id == increment.user_id,
            func.lower(VersionIncrement.name) == name.lower(),
            VersionIncrement.id != increment.id,
        ).first()
        if duplicate:
            return json_error('An increment with this name already exists for this user.', 400)
        increment.name = name

    if 'version_part' in payload:
        version_part = normalize_version_part(payload.get('version_part'))
        if not version_part:
            return json_error('Release part must be major, minor, or patch.', 400)
        increment.version_part = version_part

    current_versioning_type = normalize_versioning_type(increment.version_type)
    prerelease_enabled = versioning_uses_prerelease(current_versioning_type)
    build_enabled = versioning_uses_build(current_versioning_type)
    if 'enable_prerelease' in payload or 'uses_prerelease' in payload:
        prerelease_enabled = request_boolean(payload.get('enable_prerelease', payload.get('uses_prerelease')), prerelease_enabled)
    if 'enable_build' in payload or 'uses_build' in payload:
        build_enabled = request_boolean(payload.get('enable_build', payload.get('uses_build')), build_enabled)

    next_versioning_type = version_increment_type_from_options(prerelease_enabled, build_enabled)
    prerelease_value = increment.prerelease_identifier or ''
    if 'prerelease_identifier' in payload:
        prerelease_value = payload.get('prerelease_identifier')
    prerelease_value, prerelease_error = validate_prerelease_identifier(prerelease_value)
    if prerelease_error:
        return json_error(prerelease_error, 400)
    if versioning_uses_prerelease(next_versioning_type) and not prerelease_value:
        return json_error('A pre-release label is required when Pre-release label is on.', 400)

    build_number = increment.build_number
    if versioning_uses_build(next_versioning_type):
        raw_build_number = payload.get('build_number', build_number)
        if raw_build_number in (None, ''):
            latest_version = Version.query.filter_by(application_id=application_id).order_by(Version.change_date.desc()).first()
            build_number = default_build_number_for_application(application_id, latest_version.number if latest_version else None)
        else:
            try:
                build_number = int(raw_build_number)
            except (TypeError, ValueError):
                return json_error('Build number must be a whole number.', 400)
            if build_number < 0:
                return json_error('Build number must be zero or greater.', 400)
    else:
        build_number = None

    increment.version_type = next_versioning_type
    increment.prerelease_identifier = (prerelease_value or None) if versioning_uses_prerelease(next_versioning_type) else None
    increment.prerelease_pattern = normalize_prerelease_pattern(payload.get('prerelease_pattern', getattr(increment, 'prerelease_pattern', VERSION_PRERELEASE_PATTERN_DEFAULT)))
    increment.build_number = build_number
    increment.build_pattern = normalize_build_pattern(payload.get('build_pattern', getattr(increment, 'build_pattern', VERSION_BUILD_PATTERN_DEFAULT)))
    if 'is_enabled' in payload or 'enabled' in payload:
        increment.is_enabled = request_boolean(payload.get('is_enabled', payload.get('enabled')), True)
    increment.updated_at = utc_now()
    state_label = 'Enabled' if increment.is_enabled else 'Disabled'
    message = f'Version increment {state_label.lower()}.' if set(payload.keys()).issubset({'is_enabled', 'enabled'}) else 'Version increment updated.'
    log_change('updated', 'version increment', increment.id, increment.name, message, current)
    db.session.commit()

    latest_version = Version.query.filter_by(application_id=application_id).order_by(Version.change_date.desc()).first()
    return jsonify({
        'message': message,
        'increment': serialize_version_increment(increment, current, latest_version),
    })


@bp.route('/api/app/<int:application_id>/increments/<int:increment_id>', methods=['DELETE'])
@login_required
def delete_version_increment(application_id, increment_id):
    current = get_current_user()
    increment = VersionIncrement.query.filter_by(id=increment_id, application_id=application_id).first_or_404()
    if not can_manage_version_increment(current, increment):
        return json_error('You do not have permission to delete this increment.', 403)

    increment_name = increment.name
    log_change('deleted', 'version increment', increment.id, increment_name, 'Deleted version increment.', current)
    db.session.delete(increment)
    db.session.commit()
    return jsonify({'message': 'Version increment deleted.'})


@bp.route('/edit_application/<int:app_id>', methods=['POST'])
@login_required
def edit_application(app_id):
    data = request.get_json()
    app_obj = db.get_or_404(Application, app_id)
    current = get_current_user()
    if not can_write_application(current, app_obj):
        return json_error('You do not have permission to update this application.', 403)

    previous_projects = list(app_obj.projects)
    app_obj.name = data.get('name').strip()
    app_obj.link = data.get('link', '').strip()
    app_obj.label = data.get('label', '').strip()
    current_project_id = app_obj.projects[0].id if app_obj.projects else None
    if 'project_id' in data:
        project_id = data.get('project_id')
        requested_project_id = int(project_id) if project_id else None
        if not has_platform_role(current, PLATFORM_ADMIN) and requested_project_id != current_project_id:
            return json_error('You do not have permission to change the application project.', 403)
        if project_id and not has_project_access(current, requested_project_id, ACCESS_READ_WRITE):
            return json_error('You do not have write access to the selected project.', 403)

        if has_platform_role(current, PLATFORM_ADMIN) and project_id:
            project = db.session.get(Project, requested_project_id)
            app_obj.projects = [project] if project else []
        elif has_platform_role(current, PLATFORM_ADMIN):
            app_obj.projects = []
    if not app_obj.name:
        return jsonify({'error': 'Application name cannot be empty'}), 400

    try:
        touch_projects({project.id: project for project in previous_projects + list(app_obj.projects)}.values())
        log_change('updated', 'application', app_obj.id, app_obj.name, 'Updated application details.', current)
        db.session.commit()
        return jsonify({'message': 'Application updated successfully'})
    except IntegrityError:
        db.session.rollback()
        return jsonify({'error': 'Application name must be unique'}), 400
    except SQLAlchemyError:
        db.session.rollback()
        return jsonify({'error': 'Database error'}), 500


@bp.route('/create_application', methods=['POST'])
@login_required
def create_application():
    # Not specifically asked for link validation here,
    # but you can add if needed similarly to the project approach.
    try:
        data = request.get_json()
        name = data.get('name', '').strip()
        project_ids = [int(project_id) for project_id in data.get('project_ids', []) if project_id]
        if not can_create_application_for_projects(get_current_user(), project_ids):
            return jsonify({'error': 'You do not have permission to create applications for these projects.'}), 403
        link = data.get('link', '').strip()
        label = data.get('label', '').strip()

        if not name:
            return jsonify({'error': 'Application name cannot be empty.'}), 400

        versioning_type = normalize_versioning_type(data.get('versioning_type'))
        initial_version_number, version_error = normalize_initial_version_for_options(
            versioning_type,
            data.get('initial_version'),
            data.get('prerelease_identifier')
        )
        if version_error:
            return jsonify({'error': version_error}), 400

        existing_app = Application.query.filter(func.lower(Application.name) == name.lower()).first()
        if existing_app:
            return jsonify({'error': 'Application name already exists. Please choose another name.'}), 400

        projects = Project.query.filter(Project.id.in_(project_ids)).all() if project_ids else []
        new_app = Application(name=name, link=link, label=label)
        new_app.projects.extend(projects)

        db.session.add(new_app)
        db.session.flush()
        touch_projects(projects)

        initial_version = Version(
            application_id=new_app.id,
            number=initial_version_number,
            version_type=versioning_type,
            change_date=utc_now()
        )
        db.session.add(initial_version)
        log_change('created', 'application', new_app.id, new_app.name, f'Created application with initial version {initial_version.number}.', get_current_user())
        if data.get('owner_user_id') or (data.get('oncall_contact') or '').strip():
            try:
                set_application_ownership(new_app, data.get('owner_user_id'), data.get('oncall_contact'))
            except ValueError as error:
                db.session.rollback()
                return jsonify({'error': str(error)}), 400
        db.session.commit()

        return jsonify({
            'message': 'Application created successfully',
            'id': new_app.id,
            'name': new_app.name,
            'link': new_app.link,
            'label': new_app.label,
            'created_at': new_app.created_at.isoformat(),
            'last_version_number': initial_version.number,
            'last_version_date': initial_version.change_date.isoformat()
        }), 201
    except IntegrityError as e:
        db.session.rollback()
        logging.error(f"Integrity error on creating application: {str(e)}")
        return jsonify({'error': 'This name already exists. Please use a different name.'}), 400
    except SQLAlchemyError as e:
        db.session.rollback()
        logging.error(f"Database error on creating application: {str(e)}")
        return jsonify({'error': 'Database error. Please try again later.'}), 500
    except Exception as e:
        db.session.rollback()
        logging.error(f"Unexpected error on creating application: {str(e)}")
        return jsonify({'error': 'Server error: ' + str(e)}), 500


@bp.route('/api/projects/<int:project_id>/owner-candidates', methods=['GET'])
@login_required
def project_owner_candidates(project_id):
    """Who can own a new application in this project: the people who will be able to see it."""
    project = db.get_or_404(Project, project_id)
    current = get_current_user()
    if not can_create_application_for_projects(current, [project.id]):
        return json_error('You do not have permission to create applications for this project.', 403)
    return jsonify({
        'me': current.id if current else None,
        'candidates': [
            {'id': person.id, 'username': person.username, 'full_name': person.full_name or ''}
            for person in new_application_owner_candidates(project)
        ],
    })


@bp.route('/delete_application/<int:app_id>', methods=['DELETE'])
@login_required
def delete_application(app_id):
    app_to_delete = db.get_or_404(Application, app_id)
    if not can_write_application(get_current_user(), app_to_delete):
        return json_error('You do not have permission to delete this application.', 403)
    try:
        current = get_current_user()
        application_name = app_to_delete.name
        log_change('deleted', 'application', app_to_delete.id, application_name, 'Deleted application.', current)
        db.session.delete(app_to_delete)
        db.session.commit()
        return jsonify({'message': 'Application deleted successfully'}), 200
    except Exception as e:
        db.session.rollback()
        logging.error(f"Error deleting application {app_id}: {str(e)}")
        return jsonify({'error': 'Error deleting application'}), 500


@bp.route('/app/<int:application_id>/update_version', methods=['POST'])
def update_version(application_id):
    try:
        payload = request.get_json(silent=True) or {}
        increment, api_user, auth_error = version_increment_from_request_key(application_id)
        if auth_error:
            message, status_code = auth_error
            return jsonify({'error': message}), status_code

        app_obj = db.get_or_404(Application, application_id)
        if not can_write_application(api_user, app_obj):
            return jsonify({'error': 'You do not have permission to update this application.'}), 403

        latest_version = Version.query.filter_by(application_id=application_id).order_by(Version.change_date.desc()).first()
        if latest_version is None:
            return jsonify({'error': 'No versions found for this application'}), 404

        versioning_type = normalize_versioning_type(increment.version_type)
        try:
            new_version_number = next_version_for_increment(
                latest_version.number,
                increment
            )
        except ValueError as error:
            return jsonify({'error': str(error)}), 400

        release_notes = release_notes_from_payload(payload)
        commit_sha = normalize_commit_sha(
            payload.get('commit') or payload.get('commit_sha') or request.args.get('commit') or request.headers.get('X-Commit-Sha')
        )
        new_version = Version(
            application_id=application_id,
            number=new_version_number,
            version_type=versioning_type,
            notes=release_notes,
            actor_username=api_user.username,
            source=f'API · {increment.name}'[:120],
            commit_sha=commit_sha,
        )
        db.session.add(new_version)
        if versioning_uses_build(versioning_type):
            increment.build_number = version_build_number(new_version_number)
        increment.last_used_at = utc_now()
        increment.updated_at = utc_now()
        log_change(
            'created',
            'version',
            None,
            new_version_number,
            f'Created version for application "{app_obj.name}" using increment "{increment.name}".',
            api_user
        )
        db.session.commit()
        notify_release(app_obj, latest_version.number, new_version_number, release_notes, api_user.username, f'API · {increment.name}')

        return jsonify({
            'new_version': new_version_number,
            'commit': commit_sha,
            'release_status_url': public_url(f'app/{app_obj.id}/release_status?version={new_version_number}'),
            'notes': release_notes,
            'increment': increment.name,
            'generated_by': api_user.username,
            'application_url': public_url(f'application/{app_obj.id}'),
        })
    except Exception as e:
        db.session.rollback()
        logging.error(f"Error updating version for application {application_id}: {str(e)}")
        return jsonify({'error': 'Server error while updating version'}), 500


@bp.route('/app/<int:application_id>/release_status', methods=['GET'])
def release_status(application_id):
    """For CI: has a release reached a healthy deployment yet? Same API key as update_version.

    ?version=1.4.0   the release to ask about (default: the latest one)
    ?environment=production   only count deployments of this environment

    While the newest release is not verified, asking also checks the deployments.
    """
    _increment, api_user, auth_error = version_increment_from_request_key(application_id)
    if auth_error:
        message, status_code = auth_error
        return jsonify({'error': message}), status_code
    app_obj = db.get_or_404(Application, application_id)
    if not can_view_application(api_user, app_obj):
        return jsonify({'error': 'You do not have access to this application.'}), 403
    environment = (request.args.get('environment') or '').strip().lower() or None
    environment = DEPLOYMENT_TYPE_ALIASES.get(environment, environment)
    if environment and environment not in DEPLOYMENT_TYPES:
        return jsonify({'error': f'Unknown environment "{environment}". Use one of: {", ".join(DEPLOYMENT_TYPES)}.'}), 400
    versions = Version.query.filter_by(application_id=application_id).order_by(Version.change_date.desc(), Version.id.desc()).all()
    if not versions:
        return jsonify({'error': 'No versions found for this application'}), 404
    wanted = normalize_release_number(request.args.get('version'))
    version = next((v for v in versions if normalize_release_number(v.number) == wanted), None) if wanted else versions[0]
    if version is None:
        return jsonify({'error': f'Version {request.args.get("version")} was never released for this application.'}), 404
    info = release_verifications(application_id, versions, environment=environment)[version.id]
    proven = info['verified'] and (info['commit_verified'] or not version.commit_sha)
    if version.id == versions[0].id and not proven and info['status'] not in ('withdrawn', 'unmonitored'):
        request_awaited_release_check(application_id, version.number, environment)
        info = release_verifications(application_id, versions, environment=environment)[version.id]
    deployments = [{
        'name': d.name,
        'environment': normalize_deployment_type(d.deployment_type),
        'version': reported_deployment_version(d.version_response) or None,
        'commit': reported_deployment_commit(d.version_response),
        'health': d.health_status or 'unknown',
        'checked_at': d.last_checked_at.isoformat() + 'Z' if d.last_checked_at else None,
    } for d in sorted(app_obj.deployments, key=lambda d: d.name.lower())]
    return jsonify(dict(info, version=version.number, latest=version.id == versions[0].id,
                        message=release_status_message(version.number, info),
                        application=app_obj.name, deployments=deployments))


@bp.route('/app/<int:application_id>/versioning', methods=['PUT'])
@login_required
def update_application_versioning(application_id):
    app_obj = db.get_or_404(Application, application_id)
    current = get_current_user()
    if not can_write_application(current, app_obj):
        return json_error('You do not have permission to update this application.', 403)

    payload = request.get_json(silent=True) or {}
    versioning_type = versioning_type_from_options(
        bool(payload.get('enable_prerelease')),
        bool(payload.get('enable_build'))
    )
    prerelease_value, prerelease_error = validate_prerelease_identifier(payload.get('prerelease_identifier'))
    if prerelease_error:
        return json_error(prerelease_error, 400)
    if versioning_uses_prerelease(versioning_type) and not prerelease_value:
        return json_error('A pre-release label is required when Pre-release label is on.', 400)

    latest_version = Version.query.filter_by(application_id=application_id).order_by(Version.change_date.desc()).first()
    if latest_version is None:
        return json_error('No versions found for this application.', 404)

    try:
        major, minor, patch, _build, existing_prerelease = parse_version_number(latest_version.number)
    except ValueError as error:
        return json_error(str(error), 400)

    build_value = _build
    if versioning_uses_build(versioning_type):
        raw_build_number = payload.get('build_number')
        if raw_build_number in (None, ''):
            build_value = default_build_number_for_application(application_id, latest_version.number)
        else:
            try:
                build_value = int(raw_build_number)
            except (TypeError, ValueError):
                return json_error('Build number must be a whole number.', 400)
            if build_value < 0:
                return json_error('Build number must be zero or greater.', 400)

    next_prerelease = prerelease_value or existing_prerelease
    next_build = build_value if versioning_uses_build(versioning_type) else None
    latest_version.version_type = versioning_type
    latest_version.number = format_version_number(
        major,
        minor,
        patch,
        next_build,
        next_prerelease,
        versioning_type
    )
    log_change('updated', 'versioning', latest_version.id, app_obj.name, f'Updated versioning options to {versioning_type}.', current)
    db.session.commit()
    version_context = application_version_context(application_id, current)

    return jsonify({
        'message': 'Versioning options updated successfully.',
        'latest_version': serialize_version(latest_version, current),
        'latest_version_type': version_context['latest_version_type'],
        'latest_version_type_label': version_context['latest_version_type_label'],
        'latest_prerelease_identifier': version_context['latest_prerelease_identifier'],
        'latest_uses_prerelease': version_context['latest_uses_prerelease'],
        'latest_uses_build': version_context['latest_uses_build'],
        'latest_build_number': version_context['latest_build_number'],
    })


@bp.route('/search_applications')
@login_required
def search_applications():
    query = request.args.get('q', '').strip()
    if not query:
        return jsonify([])

    applications_query = Application.query.filter(Application.name.ilike(f'%{query}%'))
    project_ids = accessible_project_ids(get_current_user())
    if project_ids is not None:
        if not project_ids:
            return jsonify([])
        applications_query = applications_query.join(project_applications).filter(project_applications.c.project_id.in_(project_ids)).distinct()
    applications = applications_query.all()
    result = [{'id': app.id, 'name': app.name} for app in applications]
    return jsonify(result)
