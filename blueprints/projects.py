"""Projects routes."""
import json
import logging
import math
import re
import secrets
from datetime import datetime, timedelta
from flask import Blueprint, jsonify, make_response, render_template, request
from sqlalchemy import func
from sqlalchemy.orm import selectinload

from core import (
    application_environment_states,
    application_nest_state,
    ACCESS_READ_WRITE,
    ACCESS_VIEW_ONLY,
    Application,
    PLATFORM_ADMIN,
    PLATFORM_USER,
    PROJECT_ADMIN,
    Project,
    ProjectMembership,
    UserProjectPin,
    Version,
    WEBHOOK_EVENTS,
    project_pins_for,
    access_code,
    application_deployment_states,
    deployment_uptime,
    public_url,
    DRIFT_STATE_RANK,
    relative_time_label,
    utc_now,
    project_status_sets,
    project_status_names,
    project_status_color,
    status_set_key,
    access_label,
    accessible_project_ids,
    application_access_level_for_user,
    can_create_project_resource,
    can_manage_project_resource,
    can_view_application,
    can_write_application,
    db,
    format_date_for_user,
    format_datetime_for_user,
    get_current_user,
    has_platform_role,
    has_project_access,
    is_project_admin,
    is_valid_url,
    json_error,
    log_change,
    login_required,
    WEBHOOK_CLAIM_SECONDS,
    WEBHOOK_LOG_SHOWN,
    WebhookDelivery,
    attempt_webhook,
    protect_secret,
    serialize_webhook_delivery,
    project_access_level_for_user,
    project_role_display_code,
    project_role_display_label,
    project_webhook_events,
    release_commits,
    release_index,
    serialize_project_access_summary,
    serialize_project_application_option,
    touch_project,
)

bp = Blueprint('projects', __name__)


@bp.route('/api/projects/<int:project_id>/release-settings', methods=['GET', 'PUT'])
@login_required
def project_release_settings(project_id):
    project = db.get_or_404(Project, project_id)
    current = get_current_user()
    can_manage = can_manage_project_resource(current, project_id)
    if request.method == 'GET':
        visible_project_ids = accessible_project_ids(current)
        if not can_manage and visible_project_ids is not None and project_id not in visible_project_ids:
            return json_error('You do not have access to this project.', 403)
        return jsonify(release_settings_payload(project, can_manage))
    if not can_manage:
        return json_error('Only project admins can change release settings.', 403)
    payload = request.get_json(silent=True) or {}
    if 'webhook_url' in payload or 'webhook_events' in payload:
        url = str(payload.get('webhook_url') or '').strip()
        if url and (not re.match(r'^https?://', url, re.IGNORECASE) or len(url) > 512 or not is_valid_url(url)):
            return json_error('Webhook URL must be a valid http(s) URL.', 400)
        events = [event for event in (payload.get('webhook_events') or []) if event in WEBHOOK_EVENTS]
        project.webhook_url = url or None
        project.webhook_events = ','.join(events) or None
        log_change('updated', 'project', project.id, project.name, 'Updated release notifications.', current)
    signing, new_secret = payload.get('webhook_signing'), None
    if signing == 'enable':
        new_secret = secrets.token_urlsafe(32)
        log_change('updated', 'project', project.id, project.name,
                   'Replaced the webhook signing secret.' if project.webhook_secret else 'Turned on webhook signing.', current)
        project.webhook_secret = protect_secret(new_secret, 'webhook-secret')
    elif signing == 'disable':
        project.webhook_secret = None
        log_change('updated', 'project', project.id, project.name, 'Turned off webhook signing.', current)
    status_page = payload.get('status_page')
    if status_page in ('enable', 'regenerate'):
        if status_page == 'regenerate' or not project.status_token:
            project.status_token = secrets.token_urlsafe(24)
        log_change('updated', 'project', project.id, project.name,
                   'Created a new public status page link.' if status_page == 'regenerate' else 'Turned on the public status page.', current)
    elif status_page == 'disable':
        project.status_token = None
        log_change('updated', 'project', project.id, project.name, 'Turned off the public status page.', current)
    db.session.commit()
    answer = release_settings_payload(project, True)
    if new_secret:
        answer['webhook_secret'] = new_secret  # shown once
    return jsonify(answer)


def release_settings_payload(project, can_manage):
    deliveries = []
    if can_manage:
        deliveries = WebhookDelivery.query.filter_by(project_id=project.id).order_by(WebhookDelivery.id.desc()).limit(WEBHOOK_LOG_SHOWN).all()
    return {
        'can_manage': can_manage,
        'webhook_url': (project.webhook_url or '') if can_manage else '',
        'webhook_events': project_webhook_events(project),
        'webhook_signed': bool(project.webhook_secret),
        'webhook_deliveries': [serialize_webhook_delivery(delivery, get_current_user()) for delivery in deliveries],
        'status_page_url': public_url(f'/status/{project.status_token}') if can_manage and project.status_token else '',
        'status_page_enabled': bool(project.status_token),
    }


@bp.route('/status/<token>')
def public_status_page(token):
    """Read-only status of a project's applications for people without an account. No URLs or notes."""
    project = Project.query.filter_by(status_token=token).first() if token and len(token) <= 64 else None
    if project is None:
        return render_template('error.html', status_code=404, eyebrow='Not found', title='Status page not found',
                               message='This status link is not valid. It may have been turned off or replaced.',
                               primary_url='/', primary_label='Open Vermicelli', current_user=None), 404
    now = utc_now()
    applications = []
    overall = 'operational'
    for app_obj in sorted(project.applications, key=lambda item: (item.name or '').lower()):
        latest = Version.query.filter(Version.application_id == app_obj.id, Version.withdrawn_at.is_(None)).order_by(Version.change_date.desc(), Version.id.desc()).first()
        by_id = {deployment.id: deployment for deployment in app_obj.deployments}
        deployments = []
        for item in application_deployment_states(app_obj, latest.number if latest else None, now):
            uptime = deployment_uptime(by_id[item['id']]) if item['id'] in by_id else None
            deployments.append(dict(item, uptime=uptime))
            if item['state'] == 'down':
                overall = 'outage'
        applications.append({
            'name': app_obj.name,
            'latest': latest.number if latest else None,
            'released': relative_time_label(latest.change_date, now) if latest and latest.change_date else None,
            'deployments': deployments,
        })
    response = make_response(render_template('status.html', project=project, applications=applications, overall=overall,
                                              generated=now.strftime('%Y-%m-%d %H:%M UTC'), current_user=None))
    response.headers['X-Robots-Tag'] = 'noindex, nofollow'
    response.headers['Referrer-Policy'] = 'no-referrer'
    response.headers['Cache-Control'] = 'no-store'
    return response


@bp.route('/api/projects/<int:project_id>/webhook-test', methods=['POST'])
@login_required
def project_webhook_test(project_id):
    project = db.get_or_404(Project, project_id)
    current = get_current_user()
    if not can_manage_project_resource(current, project_id):
        return json_error('Only project admins can test notifications.', 403)
    if not project.webhook_url:
        return json_error('Save a webhook URL first.', 400)
    delivery = WebhookDelivery(project_id=project.id, event='test', status='pending', attempts=1, next_attempt_at=None, payload=json.dumps({
        'text': f'Vermicelli test notification for project "{project.name}"',
        'event': 'test',
        'project': project.name,
    }))
    db.session.add(delivery)
    db.session.flush()
    delivery = attempt_webhook(delivery)
    if delivery is None or delivery.status != 'sent':
        reason = (delivery.error or delivery.response_status) if delivery else 'the project was deleted'
        return json_error(f'The webhook did not accept the test: {reason}', 502)
    return jsonify({'message': f'Webhook answered {delivery.response_status}.'})


@bp.route('/api/projects/<int:project_id>/webhook-deliveries/<int:delivery_id>/retry', methods=['POST'])
@login_required
def retry_webhook_delivery(project_id, delivery_id):
    """Send a delivery again now, whether it was given up, waits for its next attempt or arrived."""
    project = db.get_or_404(Project, project_id)
    if not can_manage_project_resource(get_current_user(), project_id):
        return json_error('Only project admins can send notifications again.', 403)
    delivery = WebhookDelivery.query.filter_by(id=delivery_id, project_id=project_id).first_or_404()
    if not project.webhook_url:
        return json_error('Save a webhook URL first.', 400)
    now = utc_now()
    if delivery.status == 'pending' and delivery.next_attempt_at and delivery.last_attempt_at is None and delivery.attempts:
        return json_error('This message is being sent right now.', 409)
    delivery.status, delivery.attempts = 'pending', 1
    delivery.next_attempt_at = now + timedelta(seconds=WEBHOOK_CLAIM_SECONDS)  # claimed: the scheduled job leaves it alone
    attempt_webhook(delivery, now)
    return jsonify(release_settings_payload(project, True))


@bp.route('/content/projects')
@login_required
def projects_content():
    return render_template('projects.html', can_create_project=can_create_project_resource(get_current_user()),
                           project_status_sets=project_status_sets())


@bp.route('/get_projects', methods=['GET'])
@login_required
def get_projects():
    user = get_current_user()
    access = request.args.get('access', '').strip()
    project_ids = accessible_project_ids(user)
    query = Project.query
    if access == ACCESS_READ_WRITE and not has_platform_role(user, PLATFORM_ADMIN):
        project_ids = [
            membership.project_id
            for membership in user.project_memberships
            if membership.access_level == ACCESS_READ_WRITE
        ] if user else []
        if not project_ids:
            return jsonify([])
        query = query.filter(Project.id.in_(project_ids))
    elif project_ids is not None:
        if not project_ids:
            return jsonify([])
        query = query.filter(Project.id.in_(project_ids))
    projects = query.order_by(Project.name).all()
    projects_data = [{'id': p.id, 'name': p.name, 'description': p.description or ''} for p in projects]
    return jsonify(projects_data)


### Project JSON API routes
@bp.route('/get_projects_data', methods=['GET'])
@login_required
def get_projects_data():
    search_query = request.args.get('search', '').strip()
    ids_param = request.args.get('ids', '').strip()
    page = request.args.get('page', 1, type=int)
    sort_by = request.args.get('sort_by', 'start_date').strip().lower()
    sort_dir = request.args.get('sort_dir', 'desc').strip().lower()
    per_page = min(max(request.args.get('per_page', 10, type=int) or 10, 1), 100)

    user = get_current_user()
    project_ids = accessible_project_ids(user)
    requested_ids = [int(value) for value in ids_param.split(',') if value.strip().isdigit()] if ids_param else []
    projects_query = Project.query
    if search_query:
        projects_query = projects_query.filter(Project.name.ilike(f'%{search_query}%'))
    if requested_ids:
        projects_query = projects_query.filter(Project.id.in_(requested_ids))
    if project_ids is not None:
        if not project_ids:
            return jsonify({
                'projects': [],
                'has_prev': False,
                'has_next': False,
                'prev_num': None,
                'next_num': None,
                'page': 1,
                'total_pages': 0,
                'total': 0,
                'per_page': per_page,
            })
        projects_query = projects_query.filter(Project.id.in_(project_ids))

    with_applications = selectinload(Project.applications)
    projects = projects_query.options(
        with_applications.selectinload(Application.projects), with_applications.selectinload(Application.deployments)).all()

    def project_access_sort_value(project):
        return project_role_display_code(user, project.id) or access_code(project_access_level_for_user(user, project.id)) or ''

    sorters = {
        'name': lambda project: (project.name or '').lower(),
        'status': lambda project: (project.status or '').lower(),
        'start_date': lambda project: project.start_date or datetime.min,
        'access': lambda project: project_access_sort_value(project).lower(),
    }
    sort_key = sorters.get(sort_by, sorters['start_date'])
    reverse = sort_dir != 'asc'
    pins = project_pins_for(user, projects)
    # Pinned projects always come first; the chosen sort orders each group.
    projects = sorted(projects, key=sort_key, reverse=reverse)
    projects = sorted(projects, key=lambda project: not pins[project.id]['pinned'])

    total_projects = len(projects)
    total_pages = math.ceil(total_projects / per_page) if total_projects else 0
    page = min(max(page, 1), total_pages or 1)
    start = (page - 1) * per_page
    end = start + per_page
    projects = projects[start:end]

    # Applications of the projects on this page, with their latest version and every deployment.
    page_apps = {app_obj.id: app_obj for project in projects for app_obj in project.applications if can_view_application(user, app_obj)}
    latest_by_app = {}
    if page_apps:
        for version in Version.query.filter(Version.application_id.in_(list(page_apps)), Version.withdrawn_at.is_(None)).order_by(Version.change_date.desc(), Version.id.desc()).all():
            latest_by_app.setdefault(version.application_id, version)
    now = utc_now()
    commits = release_commits(list(page_apps))
    favorite_ids = {favorite.application_id for favorite in user.favorites} if user else set()

    def project_applications_data(project):
        items = []
        for app_obj in sorted(project.applications, key=lambda item: item.name.lower()):
            if app_obj.id not in page_apps:
                continue
            latest = latest_by_app.get(app_obj.id)
            deployments = application_deployment_states(app_obj, latest.number if latest else None, now, commits)
            items.append({
                'id': app_obj.id,
                'name': app_obj.name,
                'favorite': app_obj.id in favorite_ids,
                'latest': latest.number if latest else None,
                'released': relative_time_label(latest.change_date, now) if latest and latest.change_date else None,
                'deployments': deployments,
                'current': sum(1 for item in deployments if item['state'] == 'current'),
                'worst': max((item['state'] for item in deployments), key=lambda state: DRIFT_STATE_RANK[state]) if deployments else None,
            })
        return items

    projects_data = []
    for project in projects:
        project_access_level = project_access_level_for_user(user, project.id)
        projects_data.append({
            'id': project.id,
            'name': project.name,
            'description': project.description or '',
            'start_date': format_date_for_user(project.start_date, user),
            'status': project.status,
            'status_set': status_set_key(project.status_set),
            'status_color': project_status_color(project.status_set, project.status),
            'access_level': project_access_level,
            'access_label': access_label(project_access_level),
            'access_code': access_code(project_access_level),
            'project_role_label': project_role_display_label(user, project.id),
            'project_role_code': project_role_display_code(user, project.id),
            'can_edit': can_manage_project_resource(user, project.id),
            'applications': project_applications_data(project),
            'pin': pins[project.id],
        })

    return jsonify({
        'projects': projects_data,
        'has_prev': page > 1,
        'has_next': page < total_pages,
        'prev_num': page - 1 if page > 1 else None,
        'next_num': page + 1 if page < total_pages else None,
        'page': page,
        'total_pages': total_pages,
        'total': total_projects,
        'per_page': per_page,
    })


@bp.route('/api/me/project-pins/<int:project_id>', methods=['PUT', 'DELETE'])
@login_required
def toggle_project_pin(project_id):
    user = get_current_user()
    project = db.session.get(Project, project_id)
    visible = accessible_project_ids(user)
    if not project or (visible is not None and project_id not in visible):
        return json_error('Project not found.', 404)
    pin = db.session.get(UserProjectPin, (user.id, project_id))
    if request.method == 'PUT' and not pin:
        db.session.add(UserProjectPin(user_id=user.id, project_id=project_id))
    elif request.method == 'DELETE' and pin:
        db.session.delete(pin)
    db.session.commit()
    return jsonify({'project_id': project_id, 'pin': project_pins_for(user, [project])[project_id]})


@bp.route('/create_project', methods=['POST'])
@login_required
def create_project():
    """Creates a new project with optional associated applications, now with link validation."""
    current = get_current_user()
    if not can_create_project_resource(current):
        return json_error('You do not have permission to create projects.', 403)
    try:
        data = request.get_json()
        name = data.get('name', '').strip()
        description = data.get('description', '').strip()
        source_link = data.get('source_link', '').strip()
        set_key = str(data.get('status_set') or '').strip()
        if set_key and status_set_key(set_key) != set_key:
            return jsonify({'error': 'Pick one of the status sets.'}), 400
        set_key = status_set_key(set_key)
        status = (data.get('status') or project_status_names(set_key)[0]).strip()
        applications_ids = data.get('applications', [])
        if status not in project_status_names(set_key):
            return jsonify({'error': 'Pick one of the statuses of that set.'}), 400

        # Validate required name
        if not name:
            return jsonify({'error': 'Project name is required'}), 400

        # Validate uniqueness of project name
        existing_project = Project.query.filter(func.lower(Project.name) == name.lower()).first()
        if existing_project:
            return jsonify({'error': 'Project name already exists. Please choose another name.'}), 400

        # Validate link (if not empty, must start with http:// or https://)
        if not is_valid_url(source_link):
            return jsonify({'error': 'Invalid link. Must start with http:// or https://'}), 400

        start_date = None
        raw_start = str(data.get('start_date') or '').strip()
        if raw_start:
            try:
                start_date = datetime.strptime(raw_start, '%Y-%m-%d')
            except ValueError:
                return jsonify({'error': 'Start date must look like 2026-01-31.'}), 400

        new_project = Project(name=name, description=description, source_link=source_link, status=status,
                              status_set=set_key)
        if start_date:
            new_project.start_date = start_date
        applications = Application.query.filter(Application.id.in_(applications_ids)).all()
        new_project.applications.extend(applications)

        db.session.add(new_project)
        db.session.flush()
        if current and current.platform_role == PLATFORM_USER:
            db.session.add(ProjectMembership(
                user_id=current.id,
                project_id=new_project.id,
                project_role=PROJECT_ADMIN,
                access_level=ACCESS_READ_WRITE,
            ))
        log_change('created', 'project', new_project.id, new_project.name, 'Created project.', current)
        db.session.commit()

        return jsonify({'message': 'Project created successfully'}), 201
    except Exception as e:
        logging.error(f"Error creating project: {str(e)}")
        return jsonify({'error': 'Server error while creating project'}), 500


@bp.route('/delete_project/<int:project_id>', methods=['DELETE'])
@login_required
def delete_project(project_id):
    project = db.get_or_404(Project, project_id)
    if not can_manage_project_resource(get_current_user(), project_id):
        return json_error('You do not have permission to delete this project.', 403)
    try:
        current = get_current_user()
        project_name = project.name
        log_change('deleted', 'project', project.id, project_name, 'Deleted project.', current)
        db.session.delete(project)
        db.session.commit()
        return jsonify({'message': 'Project deleted successfully!'}), 200
    except Exception as e:
        db.session.rollback()
        logging.error(f"Error deleting project {project_id}: {str(e)}")
        return jsonify({'error': 'Error deleting project'}), 500


@bp.route('/api/projects/bulk', methods=['POST'])
@login_required
def bulk_update_projects():
    """Change the status of, or delete, several projects. Projects the user cannot manage are skipped."""
    current = get_current_user()
    payload = request.get_json(silent=True) or {}
    action = payload.get('action')
    if action not in ('set_status', 'delete'):
        return json_error('Unknown bulk action.', 400)
    try:
        ids = sorted({int(item) for item in payload.get('ids') or []})
    except (TypeError, ValueError):
        return json_error('Project ids must be numbers.', 400)
    if not ids:
        return json_error('Select at least one project.', 400)
    status = str(payload.get('status') or '').strip()
    set_key = status_set_key(payload.get('status_set'))
    if action == 'set_status' and status not in project_status_names(set_key):
        return json_error('Pick one of the project statuses.', 400)
    updated = 0
    projects = Project.query.filter(Project.id.in_(ids)).all()
    for project in projects:
        if not can_manage_project_resource(current, project.id):
            continue
        if action == 'delete':
            log_change('deleted', 'project', project.id, project.name, 'Deleted project (bulk action).', current)
            db.session.delete(project)
        else:
            if project.status != status or status_set_key(project.status_set) != set_key:
                log_change('updated', 'project', project.id, project.name, f'Changed status to "{status}" (bulk action).', current)
            project.status = status
            project.status_set = set_key
            project.updated_at = utc_now()
        updated += 1
    db.session.commit()
    message = 'Deleted' if action == 'delete' else f'Status set to "{status}"'
    return jsonify({'updated': updated, 'skipped': len(ids) - updated, 'message': message})


@bp.route('/project/<int:project_id>', methods=['GET'])
@login_required
def get_project_details(project_id):
    project = db.get_or_404(Project, project_id)
    current = get_current_user()
    if not has_project_access(current, project_id, ACCESS_VIEW_ONLY):
        return json_error('You do not have access to this project.', 403)
    project_access_level = project_access_level_for_user(current, project_id)

    visible = [
        app_obj for app_obj in sorted(project.applications, key=lambda item: item.name.lower())
        if is_project_admin(current, project_id) or has_platform_role(current, PLATFORM_ADMIN) or can_view_application(current, app_obj)
    ]
    # Withdrawn releases do not count: deployments are compared with the newest one that ships.
    releases = release_index([app_obj.id for app_obj in visible])
    latest_numbers = {app_id: entry[0].number for app_id, entry in releases.items()}

    return jsonify({
        'id': project.id,
        'name': project.name,
        'description': project.description,
        'source_link': project.source_link,
        'created_at': format_datetime_for_user(project.created_at, current),
        'updated_at': format_datetime_for_user(project.updated_at or project.created_at, current),
        'status': project.status,
        'status_set': status_set_key(project.status_set),
        'status_color': project_status_color(project.status_set, project.status),
        'access_level': project_access_level,
        'access_label': access_label(project_access_level),
        'access_code': access_code(project_access_level),
        'project_role_label': project_role_display_label(current, project_id),
        'project_role_code': project_role_display_code(current, project_id),
        'can_edit': can_manage_project_resource(current, project_id),
        'access_summary': serialize_project_access_summary(project, current),
        'applications': [
            {
                'id': app.id,
                'name': app.name,
                'access_level': level,
                'access_label': access_label(level),
                'access_code': access_code(level),
                'can_view': level in (ACCESS_VIEW_ONLY, ACCESS_READ_WRITE),
                'current_version': latest_numbers.get(app.id, 'No versions available'),
                'nest_state': application_nest_state(app, latest_numbers.get(app.id)),
                'environments': application_environment_states(app, latest_numbers.get(app.id)),
            }
            for app, level in ((app, application_access_level_for_user(current, app)) for app in visible)
        ]
    })


@bp.route('/api/projects/<int:project_id>/available_applications')
@login_required
def available_project_applications(project_id):
    db.get_or_404(Project, project_id)
    current = get_current_user()
    if not can_manage_project_resource(current, project_id):
        return json_error('You do not have permission to link applications to this project.', 403)

    query = Application.query.filter(~Application.projects.any())
    applications = [
        app_obj for app_obj in query.order_by(Application.name).all()
        if can_write_application(current, app_obj)
    ]
    return jsonify([serialize_project_application_option(app_obj, current) for app_obj in applications])


@bp.route('/api/projects/<int:project_id>/applications', methods=['POST'])
@login_required
def link_project_application(project_id):
    project = db.get_or_404(Project, project_id)
    current = get_current_user()
    if not can_manage_project_resource(current, project_id):
        return json_error('You do not have permission to link applications to this project.', 403)

    data = request.get_json(silent=True) or {}
    application_id = data.get('application_id')
    app_obj = db.get_or_404(Application, application_id)
    if not can_write_application(current, app_obj):
        return json_error('You do not have permission to link this application.', 403)
    if app_obj.projects and project not in app_obj.projects:
        return json_error('This application is already linked to another project.', 400)

    if app_obj not in project.applications:
        project.applications.append(app_obj)
        touch_project(project)
        log_change('created', 'project application link', project.id, project.name, f'Linked application "{app_obj.name}".', current)
        db.session.commit()
    return jsonify({'message': 'Application linked successfully.'})


@bp.route('/api/projects/<int:project_id>/applications/<int:application_id>', methods=['DELETE'])
@login_required
def unlink_project_application(project_id, application_id):
    project = db.get_or_404(Project, project_id)
    current = get_current_user()
    if not can_manage_project_resource(current, project_id):
        return json_error('You do not have permission to remove applications from this project.', 403)

    app_obj = db.get_or_404(Application, application_id)
    if app_obj in project.applications:
        project.applications.remove(app_obj)
        touch_project(project)
        log_change('deleted', 'project application link', project.id, project.name, f'Removed application "{app_obj.name}".', current)
        db.session.commit()
    return jsonify({'message': 'Application removed from project.'})


@bp.route('/edit_project/<int:project_id>', methods=['POST'])
@login_required
def edit_project(project_id):
    """Edits a project's basic fields (including link validation) WITHOUT closing modal automatically."""
    project = db.get_or_404(Project, project_id)
    if not can_manage_project_resource(get_current_user(), project_id):
        return json_error('You do not have permission to update this project.', 403)
    data = request.get_json()

    name = data.get('name', '').strip()
    description = data.get('description', '').strip()
    source_link = data.get('source_link', '').strip()
    status = data.get('status', '').strip()
    current_set = status_set_key(project.status_set)
    set_key = status_set_key(data.get('status_set')) if data.get('status_set') else current_set

    if not name:
        return jsonify({'error': 'Project name cannot be empty'}), 400
    if status and (status != project.status or set_key != current_set) and status not in project_status_names(set_key):
        return jsonify({'error': 'Pick one of the project statuses.'}), 400

    # uniqueness check
    existing_project = Project.query.filter(
        func.lower(Project.name) == name.lower(),
        Project.id != project_id
    ).first()
    if existing_project:
        return jsonify({'error': 'Project name must be unique'}), 400

    # Validate link
    if not is_valid_url(source_link):
        return jsonify({'error': 'Invalid link. Must start with http:// or https://'}), 400

    project.name = name
    project.description = description
    project.source_link = source_link
    project.status = status or project.status
    project.status_set = set_key
    touch_project(project)

    try:
        log_change('updated', 'project', project.id, project.name, 'Updated project details.', get_current_user())
        db.session.commit()
        return jsonify({'message': 'Project updated successfully'})
    except Exception as e:
        db.session.rollback()
        logging.error(f"Error updating project {project_id}: {str(e)}")
        return jsonify({'error': 'Database error'}), 500
