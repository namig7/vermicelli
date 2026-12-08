"""Pages routes."""
import time

from flask import Blueprint, jsonify, render_template, request, session

from core import (
    FEED_LIMIT,
    create_feedback_issue,
    feedback_token,
    FEED_LIMIT_ALL,
    PLATFORM_ADMIN,
    Application,
    OverviewProjectNotFound,
    UserFavorite,
    can_view_application,
    db,
    json_error,
    build_overview_data,
    OVERVIEW_MODULES,
    user_overview_hidden,
    overview_heatmap_range,
    overview_release_heatmap,
    overview_scope,
    utc_now,
    update_feed,
    can_manage_access_page,
    can_manage_users_page,
    error_page_response,
    get_current_user,
    has_any_project_read_write_membership,
    has_platform_role,
    login_required,
    user_start_page,
)

bp = Blueprint('pages', __name__)


@bp.route('/overview')
@login_required
def overview_page():
    user = get_current_user()
    return render_template('index.html', initial_page='overview', current_user=user, can_manage_access=can_manage_access_page(user), can_manage_users=can_manage_users_page(user))


@bp.route('/content/overview')
@login_required
def overview_content():
    user = get_current_user()
    return render_template('overview.html', current_user=user, can_create_application=has_any_project_read_write_membership(user),
                           overview_modules=OVERVIEW_MODULES, overview_hidden=user_overview_hidden(user))


@bp.route('/api/overview', methods=['GET'])
@login_required
def overview_data():
    project_id = request.args.get('project_id', type=int)
    try:
        start, end = overview_heatmap_range(request.args.get('days'), request.args.get('from'), request.args.get('to'))
    except ValueError as error:
        return json_error(str(error), 400)
    try:
        return jsonify(build_overview_data(get_current_user(), project_id, start, end))
    except OverviewProjectNotFound:
        return json_error('Project not found.', 404)


@bp.route('/api/overview/heatmap', methods=['GET'])
@login_required
def overview_heatmap_data():
    """Only the release heatmap, for switching its period without reloading the overview."""
    project_id = request.args.get('project_id', type=int)
    try:
        start, end = overview_heatmap_range(request.args.get('days'), request.args.get('from'), request.args.get('to'))
    except ValueError as error:
        return json_error(str(error), 400)
    try:
        applications, _projects, _selected, versions_by_app = overview_scope(get_current_user(), project_id)
    except OverviewProjectNotFound:
        return json_error('Project not found.', 404)
    return jsonify(overview_release_heatmap(applications, versions_by_app, utc_now(), start, end))


@bp.route('/api/me/favorites/<int:application_id>', methods=['PUT', 'DELETE'])
@login_required
def toggle_favorite(application_id):
    user = get_current_user()
    app_obj = db.session.get(Application, application_id)
    if not app_obj or not can_view_application(user, app_obj):
        return json_error('Application not found.', 404)
    favorite = db.session.get(UserFavorite, (user.id, application_id))
    if request.method == 'PUT' and not favorite:
        db.session.add(UserFavorite(user_id=user.id, application_id=application_id))
    elif request.method == 'DELETE' and favorite:
        db.session.delete(favorite)
    db.session.commit()
    return jsonify({'application_id': application_id, 'favorite': request.method == 'PUT'})


@bp.route('/api/me/feed', methods=['GET'])
@login_required
def my_update_feed():
    everything = request.args.get('scope') == 'all'
    return jsonify(update_feed(get_current_user(), everything=everything, limit=FEED_LIMIT_ALL if everything else FEED_LIMIT))


@bp.route('/api/me/feed/seen', methods=['POST'])
@login_required
def mark_feed_seen():
    user = get_current_user()
    user.feed_seen_at = utc_now()
    db.session.commit()
    return jsonify({'seen_at': user.feed_seen_at.isoformat() + 'Z'})


### HTML page routes (render templates)
@bp.route('/')
@login_required
def index():
    user = get_current_user()
    return render_template('index.html', initial_page=user_start_page(user), current_user=user, can_manage_access=can_manage_access_page(user), can_manage_users=can_manage_users_page(user))


@bp.route('/applications')
@login_required
def applications_page():
    user = get_current_user()
    return render_template('index.html', initial_page='applications', current_user=user, can_manage_access=can_manage_access_page(user), can_manage_users=can_manage_users_page(user))


@bp.route('/projects')
@login_required
def projects_page():
    user = get_current_user()
    return render_template('index.html', initial_page='projects', current_user=user, can_manage_access=can_manage_access_page(user), can_manage_users=can_manage_users_page(user))


@bp.route('/users')
@login_required
def users_page():
    user = get_current_user()
    if not can_manage_users_page(user):
        return error_page_response(403, 'You do not have permission to access user management.')
    return render_template('index.html', initial_page='users', current_user=user, can_manage_access=True, can_manage_users=True)


@bp.route('/settings')
@login_required
def settings_page():
    user = get_current_user()
    return render_template('index.html', initial_page='settings', current_user=user, can_manage_access=can_manage_access_page(user), can_manage_users=can_manage_users_page(user))


@bp.route('/system-settings')
@login_required
def system_settings_page():
    user = get_current_user()
    if not has_platform_role(user, PLATFORM_ADMIN):
        return error_page_response(403, 'You do not have permission to access system settings.')
    return render_template('index.html', initial_page='system-settings', current_user=user, can_manage_access=can_manage_access_page(user), can_manage_users=can_manage_users_page(user))


### Additional routes
@bp.route('/about')
@login_required
def about_page():
    user = get_current_user()
    return render_template('index.html', initial_page='about', current_user=user, can_manage_access=can_manage_access_page(user), can_manage_users=can_manage_users_page(user))


@bp.route('/content/about')
@login_required
def about_content():
    return render_template('about.html')


@bp.route('/guide')
@login_required
def guide_page():
    user = get_current_user()
    return render_template('index.html', initial_page='guide', current_user=user, can_manage_access=can_manage_access_page(user), can_manage_users=can_manage_users_page(user))


@bp.route('/content/guide')
@login_required
def guide_content():
    return render_template('guide.html')


FEEDBACK_INTERVAL_SECONDS = 60


@bp.route('/api/feedback', methods=['GET'])
@login_required
def feedback_config():
    """Whether this server can file feedback on GitHub itself (a token is configured)."""
    return jsonify({'direct': bool(feedback_token())})


@bp.route('/api/feedback', methods=['POST'])
@login_required
def send_feedback():
    """File the feedback form as a GitHub issue with the server's token. One per minute per session."""
    payload = request.get_json(silent=True) or {}
    last = session.get('feedback_sent_at') or 0
    if time.time() - last < FEEDBACK_INTERVAL_SECONDS:
        return json_error('You just sent feedback. Wait a minute before sending more.', 429)
    try:
        url = create_feedback_issue(payload.get('kind'), payload.get('summary'), payload.get('details'))
    except ValueError as error:
        return json_error(str(error), 400)
    except RuntimeError as error:
        return json_error(str(error), 502)
    session['feedback_sent_at'] = time.time()
    return jsonify({'url': url})
