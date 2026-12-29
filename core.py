import os
import ipaddress
import json
import copy
import base64
import hashlib
import hmac
import secrets
from contextlib import contextmanager
from dotenv import dotenv_values, load_dotenv
from datetime import date, datetime, timedelta, timezone
from functools import wraps
import logging
import re  # for URL validation
import threading
import time
from html import escape as html_escape
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError, available_timezones
from flask import Flask, request, jsonify, render_template, redirect, url_for, session, flash, g, has_app_context
from flask_sqlalchemy import SQLAlchemy
from itsdangerous import BadData, URLSafeTimedSerializer
from sqlalchemy import create_engine, event as sqlalchemy_event, func, or_, text
from sqlalchemy.engine import URL
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import selectinload
from flask_session import Session
from werkzeug.exceptions import HTTPException
from werkzeug.security import check_password_hash, generate_password_hash

import mailer
from repositories import RepositoryError, fetch_branches, link_provider

load_dotenv()

# Settings that initial setup writes to .env (write_setup_env). Once setup has run, .env carries
# VERMICELLI_SETUP_AT and its values win over the process environment for these keys: a service
# manager such as systemd reads .env only when the service starts, so its copy of the environment
# can be older than what setup wrote.
SETUP_ENV_KEYS = (
    'SECRET_KEY',
    'SESSION_TYPE',
    'DB_ENGINE',
    'DB',
    'DB_USER',
    'DB_PASSWORD',
    'DB_HOST',
    'DB_PORT',
    'DB_SSLMODE',
    'POSTGRES_DB',
    'POSTGRES_USER',
    'POSTGRES_PASSWORD',
)
SETUP_STAMP_KEY = 'VERMICELLI_SETUP_AT'


def read_setup_env(path):
    """The setup-managed values in .env, or {} when setup has not written that file."""
    try:
        values = dotenv_values(path) if Path(path).exists() else {}
    except OSError:
        return {}
    if not values.get(SETUP_STAMP_KEY):
        return {}
    return {key: value for key, value in values.items()
            if (key in SETUP_ENV_KEYS or key == SETUP_STAMP_KEY) and value is not None}


# VERMICELLI_SETUP_ENV=0 keeps the environment as given (the tests point it at their own database).
if os.environ.get('VERMICELLI_SETUP_ENV', '1').strip() != '0':
    os.environ.update(read_setup_env(Path(__file__).resolve().parent / '.env'))


def utc_now():
    """Current UTC time as a naive datetime (the database stores naive UTC)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


app = Flask(__name__)
BASE_DIR = Path(__file__).resolve().parent
ENV_PATH = BASE_DIR / '.env'

# Session configuration
app.secret_key = os.environ.get("SECRET_KEY") or secrets.token_urlsafe(48)
app.config['SESSION_TYPE'] = os.environ.get("SESSION_TYPE", 'filesystem')
if app.config['SESSION_TYPE'] == 'filesystem':
    # Flask-Session 0.8 deprecates its own filesystem backend; cachelib stores the same files.
    from cachelib.file import FileSystemCache
    app.config['SESSION_TYPE'] = 'cachelib'
    app.config['SESSION_CACHELIB'] = FileSystemCache(cache_dir=str(Path(__file__).resolve().parent / 'flask_session'), threshold=500)
Session(app)


@app.url_defaults
def static_file_version(endpoint, values):
    # ?v=<modified time> makes browsers fetch a script or stylesheet again after it changes.
    if endpoint != 'static' or 'v' in values or not values.get('filename'):
        return
    try:
        values['v'] = int((Path(app.static_folder) / values['filename']).stat().st_mtime)
    except OSError:
        pass


@app.after_request
def keep_versioned_static_files(response):
    """A file asked for with its current ?v= never changes at that address, so the browser need not ask again."""
    if request.endpoint == 'static' and response.status_code in (200, 304) and request.args.get('v'):
        current = {'filename': (request.view_args or {}).get('filename')}
        static_file_version('static', current)
        if str(current.get('v')) == request.args['v']:
            response.headers['Cache-Control'] = 'public, max-age=31536000, immutable'
    return response


# The release shown in the footer, on About and in "What's new" (keep CHANGELOG.md in step).
APP_VERSION = '3.4.0'
# The public website: landing page, install guide and documentation (scripts/build_site.py).
WEBSITE_URL = 'https://namig7.github.io/vermicelli/'
DOCKER_HUB_URL = 'https://hub.docker.com/r/namigg/vermicelli'

# Database configuration
DB_ENGINE = os.environ.get("DB_ENGINE", "sqlite").lower()  # By default, uses SQLite
DB_NAME = os.environ.get("DB", "verdb")
DB_USER = os.environ.get("DB_USER", "postgres")
DB_PASSWORD = os.environ.get("DB_PASSWORD", "postgres")
DB_HOST = os.environ.get("DB_HOST", "localhost")
DB_PORT = os.environ.get("DB_PORT", "5432")
DB_SSLMODE = os.environ.get("DB_SSLMODE", "")


def sqlite_uri(name):
    """URI of the SQLite file for a DB value (the path without .db).

    A plain name such as verdb lives in instance/. A path with a folder, such as data/verdb, is
    relative to the app folder, so in Docker it is in the volume mounted at /app/data.
    """
    name = name or 'verdb'
    path = Path(name)
    if len(path.parts) > 1 and not path.is_absolute() and not (Path(app.instance_path) / f'{name}.db').exists():
        path = BASE_DIR / path
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
        except OSError:
            pass  # require_writable_data_paths() names the folder
        name = path.as_posix()
    return f'sqlite:///{name}.db'


# Construct SQLAlchemy URI
if DB_ENGINE == "sqlite":
    app.config['SQLALCHEMY_DATABASE_URI'] = sqlite_uri(DB_NAME)
else:
    ssl_query = f"?sslmode={DB_SSLMODE}" if DB_SSLMODE else ""
    app.config['SQLALCHEMY_DATABASE_URI'] = f"postgresql://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}{ssl_query}"

app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)

PLATFORM_ADMIN = 'admin'
PLATFORM_SUPER_ADMIN = PLATFORM_ADMIN
PLATFORM_USER = 'user'
PLATFORM_ROLES = (PLATFORM_ADMIN, PLATFORM_USER)
PLATFORM_ROLE_LABELS = {
    PLATFORM_ADMIN: 'Admin',
    PLATFORM_USER: 'User',
}

PROJECT_ADMIN = 'project_admin'
PROJECT_USER = 'project_user'
PROJECT_ROLES = (PROJECT_ADMIN, PROJECT_USER)
PROJECT_ROLE_LABELS = {
    PROJECT_ADMIN: 'Manager',
    PROJECT_USER: 'Operator',
}

ACCESS_NO_ACCESS = 'no_access'
ACCESS_VIEW_ONLY = 'view_only'
ACCESS_READ_WRITE = 'read_write'
PROJECT_ACCESS_LEVELS = (ACCESS_VIEW_ONLY, ACCESS_READ_WRITE)
APPLICATION_ACCESS_LEVELS = (ACCESS_NO_ACCESS, ACCESS_VIEW_ONLY, ACCESS_READ_WRITE)
# Pipeline order. 'other' only means "not known yet" (auto-detect from /version).
DEPLOYMENT_TYPES = (
    'development',
    'testing',
    'staging',
    'production',
    'other',
)
DEPLOYMENT_TYPE_ALIASES = {
    'dev': 'development', 'develop': 'development', 'local': 'development', 'preview': 'development', 'sandbox': 'development',
    'test': 'testing', 'tests': 'testing', 'qa': 'testing', 'uat': 'testing', 'integration': 'testing',
    'stage': 'staging', 'stg': 'staging', 'preprod': 'staging', 'pre-prod': 'staging', 'pre-production': 'staging',
    'prod': 'production', 'prd': 'production', 'live': 'production',
}
DEFAULT_TIMEZONE = 'UTC'
DEFAULT_DATETIME_FORMAT = 'iso_24'
DEFAULT_RELEASE_NOTES = 'No release notes available.'
API_KEY_PREFIX = 'vmc'
ACCESS_TOKEN_PREFIX = 'vmr'                   # personal access keys: read only
ACCESS_TOKEN_DAYS = (30, 90, 365)             # how long a key may work; there is no key without an end
ACCESS_TOKEN_LIMIT = 20                       # per user
ASSISTANT_LOG_DAYS = 30
VERSIONING_SEMVER = 'semver'
VERSIONING_SEMVER_PRERELEASE = 'semver_prerelease'
VERSIONING_SEMVER_BUILD = 'semver_build'
VERSIONING_SEMVER_PRERELEASE_BUILD = 'semver_pre_build'
VERSION_PRERELEASE_PATTERN_HYPHEN = 'hyphen'
VERSION_PRERELEASE_PATTERN_SPACE = 'space'
VERSION_PRERELEASE_PATTERN_PARENTHESES = 'parentheses'
VERSION_PRERELEASE_PATTERN_DEFAULT = VERSION_PRERELEASE_PATTERN_HYPHEN
VERSION_PRERELEASE_PATTERNS = (
    VERSION_PRERELEASE_PATTERN_HYPHEN,
    VERSION_PRERELEASE_PATTERN_SPACE,
    VERSION_PRERELEASE_PATTERN_PARENTHESES,
)
VERSION_BUILD_PATTERN_STANDARD = 'standard'
VERSION_BUILD_PATTERN_DOT_PADDED = 'dot_padded'
VERSION_BUILD_PATTERN_PARENTHESES = 'parentheses'
VERSION_BUILD_PATTERN_DEFAULT = VERSION_BUILD_PATTERN_STANDARD
VERSION_BUILD_PATTERNS = (
    VERSION_BUILD_PATTERN_STANDARD,
    VERSION_BUILD_PATTERN_DOT_PADDED,
    VERSION_BUILD_PATTERN_PARENTHESES,
)
VERSIONING_TYPES = (
    VERSIONING_SEMVER,
    VERSIONING_SEMVER_PRERELEASE,
    VERSIONING_SEMVER_BUILD,
    VERSIONING_SEMVER_PRERELEASE_BUILD,
)
VERSIONING_INITIAL_DEFAULTS = {
    VERSIONING_SEMVER: '0.0.0',
    VERSIONING_SEMVER_PRERELEASE: '0.0.0',
    VERSIONING_SEMVER_BUILD: '0.0.0.0',
    VERSIONING_SEMVER_PRERELEASE_BUILD: '0.0.0.0',
}
DATETIME_FORMAT_OPTIONS = {
    'iso_24': {
        'label': '2026-04-28 14:30',
        'datetime': '%Y-%m-%d %H:%M',
        'date': '%Y-%m-%d',
    },
    'us_12': {
        'label': 'Apr 28, 2026 2:30 PM',
        'datetime': '%b %d, %Y %-I:%M %p',
        'date': '%b %d, %Y',
    },
    'us_numeric_12': {
        'label': '04/28/2026 2:30 PM',
        'datetime': '%m/%d/%Y %-I:%M %p',
        'date': '%m/%d/%Y',
    },
    'eu_24': {
        'label': '28 Apr 2026 14:30',
        'datetime': '%d %b %Y %H:%M',
        'date': '%d %b %Y',
    },
    'eu_numeric_24': {
        'label': '28/04/2026 14:30',
        'datetime': '%d/%m/%Y %H:%M',
        'date': '%d/%m/%Y',
    },
    'weekday_24': {
        'label': 'Tue, Apr 28, 2026 14:30',
        'datetime': '%a, %b %d, %Y %H:%M',
        'date': '%a, %b %d, %Y',
    },
}
PREFERRED_TIMEZONES = (
    'UTC',
    'Asia/Baku',
    'Europe/London',
    'Europe/Berlin',
    'Europe/Paris',
    'America/New_York',
    'America/Chicago',
    'America/Denver',
    'America/Los_Angeles',
    'Asia/Dubai',
    'Asia/Tokyo',
)


_MIGRATED_DATABASE_URI = None
BACKUP_FORMAT = 'vermicelli-backup'
BACKUP_VERSION = 1
ENCRYPTED_BACKUP_FORMAT = 'vermicelli-encrypted-backup'
BACKUP_ENCRYPTION_ALGORITHM = 'pbkdf2-hmac-sha256+hmac-sha256-stream'
BACKUP_KDF_ITERATIONS = 200000
def normalize_datetime_format(format_key):
    return format_key if format_key in DATETIME_FORMAT_OPTIONS else DEFAULT_DATETIME_FORMAT


def get_datetime_format_options():
    return [
        {
            'value': value,
            'label': config['label'],
        }
        for value, config in DATETIME_FORMAT_OPTIONS.items()
    ]


def is_valid_datetime_format(format_key):
    return format_key in DATETIME_FORMAT_OPTIONS


def get_user_datetime_format(user=None):
    user = user or get_current_user()
    return normalize_datetime_format(
        getattr(user, 'datetime_format', DEFAULT_DATETIME_FORMAT)
        if user and getattr(user, 'datetime_format', None)
        else DEFAULT_DATETIME_FORMAT
    )


def is_valid_timezone(timezone_name):
    if not timezone_name:
        return False
    if timezone_name in get_timezone_options():
        return True
    try:
        ZoneInfo(timezone_name)
        return True
    except ZoneInfoNotFoundError:
        return False


def get_timezone_options():
    try:
        options = sorted(set(available_timezones()).union(PREFERRED_TIMEZONES))
    except Exception:
        options = sorted(PREFERRED_TIMEZONES)
    preferred = [timezone_name for timezone_name in PREFERRED_TIMEZONES if timezone_name in options]
    return preferred + [timezone_name for timezone_name in options if timezone_name not in preferred]


def get_user_timezone(user=None):
    user = user or get_current_user()
    timezone_name = user.timezone if user and user.timezone else DEFAULT_TIMEZONE
    try:
        return ZoneInfo(timezone_name)
    except ZoneInfoNotFoundError:
        return ZoneInfo(DEFAULT_TIMEZONE)


def to_user_datetime(value, user=None):
    if not value:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=ZoneInfo(DEFAULT_TIMEZONE))
    return value.astimezone(get_user_timezone(user))


def format_datetime_for_user(value, user=None, fmt=None):
    local_value = to_user_datetime(value, user)
    if not local_value:
        return 'N/A'
    format_key = get_user_datetime_format(user)
    return local_value.strftime(fmt or DATETIME_FORMAT_OPTIONS[format_key]['datetime'])


def format_date_for_user(value, user=None):
    format_key = get_user_datetime_format(user)
    return format_datetime_for_user(value, user, DATETIME_FORMAT_OPTIONS[format_key]['date'])


_MIGRATION_LOCK = threading.Lock()


@contextmanager
def interprocess_lock(name, blocking=True):
    """An exclusive lock shared by every process of this installation (gunicorn workers, the
    scripts), kept as a file in the instance folder. Yields True while held; False when
    blocking=False and another process holds it. Where file locks are unavailable (Windows) or
    the instance folder cannot be written, it yields True without locking."""
    try:
        import fcntl
    except ImportError:
        yield True
        return
    try:
        lock_dir = Path(app.instance_path)
        lock_dir.mkdir(parents=True, exist_ok=True)
        handle = open(lock_dir / f'.{name}.lock', 'a+')
    except OSError:
        logging.getLogger(__name__).warning('Could not open the %s lock in %s; continuing without it.', name, app.instance_path)
        yield True
        return
    with handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | (0 if blocking else fcntl.LOCK_NB))
        except OSError:
            yield False
            return
        try:
            yield True
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)


def unwritable_data_paths():
    """Folders and files Vermicelli must write that the current user cannot: the instance folder
    (SQLite database, locks), the SQLite file's folder and the session folder."""
    paths = [Path(app.instance_path)]
    uri = str(app.config.get('SQLALCHEMY_DATABASE_URI') or '')
    if uri.startswith('sqlite:///') and uri != 'sqlite:///:memory:':
        database = Path(uri[len('sqlite:///'):])
        if not database.is_absolute():
            database = Path(app.instance_path) / database
        paths += [database.parent, database]
    cache = app.config.get('SESSION_CACHELIB')
    if cache is not None and getattr(cache, '_path', None):
        paths.append(Path(cache._path))
    problems = []
    for path in paths:
        target = path if path.exists() else path.parent
        if target.exists() and not os.access(target, os.W_OK) and str(path) not in problems:
            problems.append(str(path))
    return problems


def require_writable_data_paths():
    """Stop with a clear message instead of failing later (sessions that cannot be saved, a
    database that cannot be opened) when the current user may not write Vermicelli's files."""
    problems = unwritable_data_paths()
    if not problems:
        return
    import getpass
    raise SystemExit(
        f"Vermicelli cannot write {', '.join(problems)} as user {getpass.getuser()}.\n"
        "These files belong to the user Vermicelli runs as. If it runs as a systemd service, "
        "restart it with `sudo systemctl restart vermicelli` instead of starting it by hand; "
        "to run it by hand, stop the service and use `sudo -u vermicelli .venv/bin/python main.py`."
    )


def run_migrations():
    """Brings the active database to the latest Alembic revision, once per database URI.

    New databases get every table; databases created before migrations existed are
    upgraded in place (see migrations/versions/0001_baseline_schema.py).
    """
    current_uri = app.config.get('SQLALCHEMY_DATABASE_URI')
    if _MIGRATED_DATABASE_URI == current_uri:
        return True
    # Alembic's context is global: let one thread migrate while the others wait. Gunicorn runs
    # several worker processes, and on a new database the first requests reach all of them at
    # once, so the file lock makes the other processes wait too; they then find the database at
    # the latest revision and have nothing to do.
    with _MIGRATION_LOCK, interprocess_lock('migrations'):
        if _MIGRATED_DATABASE_URI == current_uri:
            return True
        return _run_migrations_locked(current_uri)


def _run_migrations_locked(current_uri):
    global _MIGRATED_DATABASE_URI
    from alembic import command
    from alembic.config import Config

    config = Config()
    config.set_main_option('script_location', str(BASE_DIR / 'migrations'))
    try:
        with db.engine.begin() as connection:
            if connection.dialect.name == 'postgresql':
                # Replicas on other hosts share no lock file: PostgreSQL serialises them instead.
                connection.exec_driver_sql('SELECT pg_advisory_xact_lock(7263541)')
            config.attributes['connection'] = connection
            command.upgrade(config, 'head')
    except Exception:
        db.session.rollback()
        logging.exception('Could not migrate the database.')
        return False
    _MIGRATED_DATABASE_URI = current_uri
    return True


_ENV_FILE_MTIME = None
_APPLIED_SETUP_STAMP = os.environ.get(SETUP_STAMP_KEY, '')
_SETUP_SYNC_LOCK = threading.Lock()


def sync_setup_config():
    """Initial setup runs in whichever worker process got the request; it writes .env and applies
    the new SECRET_KEY and database there. Every other process applies them here, on its next
    request, so no worker keeps the old key or the old database until a restart."""
    global _ENV_FILE_MTIME
    if app.config.get('TESTING') and not app.config.get('ALLOW_SETUP_CONFIG_SYNC'):
        return False
    try:
        mtime = ENV_PATH.stat().st_mtime_ns
    except OSError:
        return False
    if mtime == _ENV_FILE_MTIME:
        return False
    with _SETUP_SYNC_LOCK:
        if mtime == _ENV_FILE_MTIME:
            return False
        _ENV_FILE_MTIME = mtime
        values = read_setup_env(ENV_PATH)
        stamp = values.get(SETUP_STAMP_KEY)
        if not stamp or stamp == _APPLIED_SETUP_STAMP:
            return False
        apply_setup_runtime_config(values)
        return True


@app.before_request
def sync_setup_config_before_request():
    sync_setup_config()


@app.before_request
def migrate_database_before_request():
    run_migrations()


def json_error(message, status_code=403):
    return jsonify({'error': message}), status_code


ERROR_PAGE_MESSAGES = {
    400: {
        'title': 'Bad Request',
        'eyebrow': 'Request issue',
        'message': 'The request could not be processed. Check the details and try again.',
    },
    401: {
        'title': 'Sign In Required',
        'eyebrow': 'Authentication needed',
        'message': 'Please sign in before opening this page.',
    },
    403: {
        'title': 'Access Denied',
        'eyebrow': 'Permission needed',
        'message': 'Your account does not have permission to access this area.',
    },
    404: {
        'title': 'Page Not Found',
        'eyebrow': 'Missing page',
        'message': 'The page you are looking for does not exist or may have moved.',
    },
    405: {
        'title': 'Method Not Allowed',
        'eyebrow': 'Unsupported action',
        'message': 'This page does not support the action used by your browser.',
    },
    500: {
        'title': 'Server Error',
        'eyebrow': 'Something went wrong',
        'message': 'The server hit an unexpected problem. Try again in a moment.',
    },
}


def request_wants_json():
    if request.path.startswith('/api/'):
        return True
    if request.is_json:
        return True
    best = request.accept_mimetypes.best_match(['application/json', 'text/html'])
    return best == 'application/json' and request.accept_mimetypes[best] > request.accept_mimetypes['text/html']


def current_user_for_error_page():
    try:
        return get_current_user()
    except Exception:
        return None


def registration_open_for_error_page():
    try:
        return admin_count() == 0
    except Exception:
        return False


def error_page_response(status_code, description=None, title=None, eyebrow=None):
    defaults = ERROR_PAGE_MESSAGES.get(status_code, {
        'title': 'Request Error',
        'eyebrow': 'Unexpected response',
        'message': 'The request could not be completed.',
    })
    message = description or defaults['message']
    if request_wants_json():
        return json_error(message, status_code)

    current = current_user_for_error_page()
    registration_open = registration_open_for_error_page()
    primary_url = url_for('pages.index') if current else url_for('auth.login')
    primary_label = 'Overview' if current else 'Sign In'
    if not current and registration_open:
        primary_url = url_for('auth.register')
        primary_label = 'Set Up Vermicelli'

    return render_template(
        'error.html',
        status_code=status_code,
        title=title or defaults['title'],
        eyebrow=eyebrow or defaults['eyebrow'],
        message=message,
        primary_url=primary_url,
        primary_label=primary_label,
        secondary_url=url_for('auth.logout') if current else None,
        secondary_label='Sign out' if current else None,
        current_user=current,
    ), status_code


@app.errorhandler(400)
def handle_bad_request(error):
    return error_page_response(400, getattr(error, 'description', None))


@app.errorhandler(401)
def handle_unauthorized(error):
    return error_page_response(401, getattr(error, 'description', None))


@app.errorhandler(403)
def handle_forbidden(error):
    return error_page_response(403, getattr(error, 'description', None))


@app.errorhandler(404)
def handle_not_found(error):
    return error_page_response(404)


@app.errorhandler(405)
def handle_method_not_allowed(error):
    return error_page_response(405)


@app.errorhandler(HTTPException)
def handle_http_exception(error):
    return error_page_response(error.code or 500, error.description, title=error.name)


@app.errorhandler(Exception)
def handle_unexpected_error(error):
    db.session.rollback()
    logging.exception("Unhandled application error")
    return error_page_response(500)


def get_current_user():
    user_id = session.get('user_id')
    if not user_id:
        return None
    return db.session.get(User, user_id)


def has_platform_role(user, *roles):
    return bool(user and user.platform_role in roles)


def admin_count():
    return User.query.filter_by(platform_role=PLATFORM_ADMIN).count()


def is_last_admin(user):
    """No other admin can sign in: disabled ones and those who have not accepted the invitation do not count."""
    if not user or user.platform_role != PLATFORM_ADMIN:
        return False
    return not User.query.filter(User.id != user.id, User.platform_role == PLATFORM_ADMIN, User.is_active.is_(True),
                                 User.invited_at.is_(None), User.email_pending_at.is_(None)).first()


def ensure_not_last_admin_change(user, new_role=None, delete=False):
    if not is_last_admin(user):
        return True, None
    if delete:
        return False, 'The last remaining admin cannot be deleted.'
    if new_role and new_role != PLATFORM_ADMIN:
        return False, 'The last remaining admin cannot be demoted.'
    return True, None


def get_project_membership(user, project_id):
    if not user or not project_id:
        return None
    return ProjectMembership.query.filter_by(user_id=user.id, project_id=project_id).first()


def is_project_admin(user, project_id):
    membership = get_project_membership(user, project_id)
    return bool(membership and membership.project_role == PROJECT_ADMIN)


def has_any_project_admin_membership(user):
    if not user:
        return False
    return ProjectMembership.query.filter_by(user_id=user.id, project_role=PROJECT_ADMIN).first() is not None


def has_project_access(user, project_id, minimum_access=ACCESS_VIEW_ONLY):
    if has_platform_role(user, PLATFORM_SUPER_ADMIN):
        return True
    membership = get_project_membership(user, project_id)
    if not membership:
        return False
    if minimum_access == ACCESS_VIEW_ONLY:
        return True
    return membership.access_level == ACCESS_READ_WRITE


def has_project_read_write_membership(user, project_id):
    membership = get_project_membership(user, project_id)
    return bool(membership and membership.access_level == ACCESS_READ_WRITE)


def project_role_label(project_role):
    return PROJECT_ROLE_LABELS.get(project_role, project_role or 'No Role')


def project_role_code(project_role):
    if project_role == PROJECT_ADMIN:
        return 'Manager'
    if project_role == PROJECT_USER:
        return 'Operator'
    return 'No Access'


def project_role_for_user(user, project_id):
    if has_platform_role(user, PLATFORM_ADMIN):
        return PLATFORM_ADMIN
    membership = get_project_membership(user, project_id)
    return membership.project_role if membership else None


def project_role_display_label(user, project_id):
    role = project_role_for_user(user, project_id)
    if role == PLATFORM_ADMIN:
        return 'Admin'
    return project_role_label(role)


def project_role_display_code(user, project_id):
    role = project_role_for_user(user, project_id)
    if role == PLATFORM_ADMIN:
        return 'Admin'
    return project_role_code(role)


def get_application_membership(user, application_id):
    if not user or not application_id:
        return None
    return ApplicationMembership.query.filter_by(user_id=user.id, application_id=application_id).first()


def has_any_project_read_write_membership(user):
    if has_platform_role(user, PLATFORM_ADMIN):
        return True
    if not user:
        return False
    return any(membership.access_level == ACCESS_READ_WRITE for membership in user.project_memberships)


def project_access_level_for_user(user, project_id):
    if has_platform_role(user, PLATFORM_ADMIN):
        return ACCESS_READ_WRITE
    membership = get_project_membership(user, project_id)
    return membership.access_level if membership else None


def access_label(access_level):
    if access_level == ACCESS_READ_WRITE:
        return 'Can change'
    if access_level == ACCESS_VIEW_ONLY:
        return 'View only'
    if access_level == ACCESS_NO_ACCESS:
        return 'No Access'
    return 'No Access'


def access_code(access_level):
    if access_level == ACCESS_READ_WRITE:
        return 'RW'
    if access_level == ACCESS_VIEW_ONLY:
        return 'RO'
    if access_level == ACCESS_NO_ACCESS:
        return 'No Access'
    return ''


def can_manage_access_page(user):
    return has_platform_role(user, PLATFORM_ADMIN) or has_any_project_admin_membership(user)


def can_manage_users_page(user):
    return has_platform_role(user, PLATFORM_ADMIN)


def can_manage_user(actor, target, new_platform_role=None):
    if not actor or not target:
        return False
    requested_role = new_platform_role or target.platform_role
    if requested_role not in PLATFORM_ROLES:
        return False
    if actor.id == target.id and actor.platform_role != PLATFORM_ADMIN:
        return False
    return actor.platform_role == PLATFORM_ADMIN


def can_create_user(actor, platform_role):
    if platform_role not in PLATFORM_ROLES:
        return False
    return has_platform_role(actor, PLATFORM_ADMIN)


def can_manage_project_membership(actor, project_id, target_user=None):
    if has_platform_role(actor, PLATFORM_ADMIN):
        return True
    if is_project_admin(actor, project_id):
        return not target_user or target_user.platform_role == PLATFORM_USER
    return False


def can_manage_application_membership(actor, app_obj, target_user=None, project_id=None):
    if not actor or not app_obj:
        return False
    if project_id:
        return can_manage_project_membership(actor, project_id, target_user)
    return any(can_manage_project_membership(actor, project.id, target_user) for project in app_obj.projects)


def accessible_project_ids(user):
    if has_platform_role(user, PLATFORM_ADMIN):
        return None
    if not user:
        return []
    return [membership.project_id for membership in user.project_memberships]


def can_view_application(user, app_obj):
    return application_access_level_for_user(user, app_obj) in (ACCESS_VIEW_ONLY, ACCESS_READ_WRITE)


def can_write_application(user, app_obj):
    return application_access_level_for_user(user, app_obj) == ACCESS_READ_WRITE


def application_access_level_for_user(user, app_obj):
    if has_platform_role(user, PLATFORM_ADMIN):
        return ACCESS_READ_WRITE
    if any(is_project_admin(user, project.id) for project in app_obj.projects):
        return ACCESS_READ_WRITE
    application_membership = get_application_membership(user, app_obj.id)
    if application_membership:
        return application_membership.access_level
    if any(get_project_membership(user, project.id) for project in app_obj.projects):
        return ACCESS_NO_ACCESS
    return None


def can_create_application_for_projects(user, project_ids):
    if has_platform_role(user, PLATFORM_ADMIN):
        return True
    if not project_ids:
        return False
    return all(has_project_read_write_membership(user, project_id) for project_id in project_ids)


def can_create_project_resource(user):
    return bool(user and (user.platform_role == PLATFORM_ADMIN or user.can_create_projects))


def can_manage_project_resource(user, project_id):
    return has_platform_role(user, PLATFORM_ADMIN) or is_project_admin(user, project_id)


def wants_fragment():
    """The page shell asks for JSON or for a piece of a page: a redirect would put the sign-in page inside it."""
    return (request.path.startswith('/api/') or request.is_json
            or (request.path.startswith('/content/') and request.headers.get('X-Requested-With') == 'XMLHttpRequest'))


def signed_out_error(message, status=401):
    """The header tells the page to go to the sign-in page (static/js/shell.js)."""
    response = jsonify({'error': message})
    response.headers['X-Signed-Out'] = '1'
    return response, status


def login_required(f):
    """Checks if a user is logged in (via session) to access specific routes."""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        current = get_current_user()
        if 'user_id' in session and current and current.is_active:
            if validate_user_session(current):
                return f(*args, **kwargs)
            session.clear()
            if wants_fragment():
                return signed_out_error('This session was signed out. Please log in again.')
            flash('This session was signed out. Please log in again.')
            return redirect(url_for('auth.login'))
        if 'user_id' in session and current and not current.is_active:
            session.clear()
            if wants_fragment():
                return signed_out_error('This account is disabled.', 403)
            flash('This account is disabled.', 'error')
            return redirect(url_for('auth.login'))
        session.clear()
        if wants_fragment():
            return signed_out_error('Please log in to access this resource.')
        if admin_count() == 0:
            return redirect(url_for('auth.register'))
        if 'username' not in session:
            flash('Please log in to access this page.')
            return redirect(url_for('auth.login'))
    return decorated_function


SESSION_TOUCH_SECONDS = 300


def session_token_hash(token):
    return hashlib.sha256(token.encode('utf-8')).hexdigest()


def normalize_ip_address(value):
    """The address in its usual form, or None. ::ffff:10.0.0.1 is the IPv4 address 10.0.0.1."""
    try:
        address = ipaddress.ip_address(str(value or '').strip())
    except ValueError:
        return None
    return str(getattr(address, 'ipv4_mapped', None) or address)


def trusted_proxy_count():
    """VERMICELLI_TRUSTED_PROXIES: how many reverse proxies stand in front of Vermicelli. None when not set."""
    value = os.environ.get('VERMICELLI_TRUSTED_PROXIES', '').strip()
    return int(value) if value.isdigit() else None


def request_ip_address():
    """The visitor's address. Behind a reverse proxy it is in X-Forwarded-For, which anyone can write: only the
    entries added by our own proxies count, and without the setting only a proxy on this machine is believed."""
    peer = normalize_ip_address(request.remote_addr)
    proxies = trusted_proxy_count()
    if proxies is None:
        proxies = 1 if peer is None or ipaddress.ip_address(peer).is_loopback else 0
    if proxies:
        hops = [hop for hop in request.headers.get('X-Forwarded-For', '').split(',') if hop.strip()]
        if len(hops) >= proxies:
            return normalize_ip_address(hops[-proxies]) or peer
    return peer


# --- Sign-in limit ----------------------------------------------------------------------------
# After several wrong passwords in a row the sign-in waits, whether or not the next password is right.
SIGN_IN_WINDOW_MINUTES = 15
SIGN_IN_LIMIT = 5             # one account from one address
SIGN_IN_ADDRESS_LIMIT = 30    # any accounts from one address
SIGN_IN_ACCOUNT_LIMIT = 30    # one account from any addresses


def sign_in_account_key(login, user=None):
    """Names nobody has are stored as a hash: people type passwords into the wrong field."""
    if user:
        return f'user:{user.id}'
    return hmac.new(_secret_key_for('sign-in'), login.strip().lower().encode('utf-8'), hashlib.sha256).hexdigest()


def sign_in_network():
    """The address the attempts are counted by. An IPv6 visitor has a whole /64 network of addresses."""
    address = request_ip_address() or ''
    if ':' in address:
        return str(ipaddress.ip_network(f'{address}/64', strict=False))
    return address


def _is_shared_address(address):
    """The machine itself: every visitor looks like this when the proxy does not pass addresses on."""
    return not address or address.startswith('127.') or address.startswith('::/')


def sign_in_pause(account, user=None, now=None):
    """(seconds until this visitor may try again, how many failures led to it); (0, 0) when they may try now."""
    now = now or utc_now()
    address = sign_in_network()
    window = timedelta(minutes=SIGN_IN_WINDOW_MINUTES)
    rules = [(SIGN_IN_LIMIT, (SignInFailure.account == account, SignInFailure.address == address))]
    if not _is_shared_address(address):
        rules.append((SIGN_IN_ADDRESS_LIMIT, (SignInFailure.address == address,)))
    # Someone else guessing from many addresses must not lock out the owner where they are already signed in.
    known = user and db.session.query(UserSession.id).filter_by(user_id=user.id, ip_address=request_ip_address()).first()
    if not known:
        rules.append((SIGN_IN_ACCOUNT_LIMIT, (SignInFailure.account == account,)))
    longest = (0, 0)
    for limit, conditions in rules:
        times = [row[0] for row in db.session.query(SignInFailure.created_at).filter(*conditions)
                 .order_by(SignInFailure.created_at.desc(), SignInFailure.id.desc()).limit(limit)]
        if len(times) == limit and times[0] - times[-1] < window:
            longest = max(longest, (int((times[0] + window - now).total_seconds()), limit))
    return longest if longest[0] > 0 else (0, 0)


def record_sign_in_failure(account, user=None):
    """Remember a wrong password. The one that starts a pause is written to the change log."""
    now = utc_now()
    db.session.add(SignInFailure(account=account, address=sign_in_network(), created_at=now))
    SignInFailure.query.filter(SignInFailure.created_at < now - timedelta(days=1)).delete(synchronize_session=False)
    db.session.flush()
    seconds, failures = sign_in_pause(account, user, now)
    if seconds:
        db.session.add(ChangeLog(
            action='sign-in paused', entity_type='user', entity_id=user.id if user else None,
            entity_name=user.username if user else 'Unknown account', actor_username='system',
            details=f'Sign-in paused for {SIGN_IN_WINDOW_MINUTES} minutes after {failures} failed attempts. '
                    f'Last address: {request_ip_address() or "unknown"}.'))
    db.session.commit()
    return seconds


def clear_sign_in_failures(user, address=None):
    """After a successful sign-in from this address, or everywhere after a new password."""
    query = SignInFailure.query.filter_by(account=sign_in_account_key('', user))
    if address is not None:
        query = query.filter_by(address=address)
    query.delete(synchronize_session=False)


def start_user_session(user):
    """Record a new signed-in browser for the user and remember it in the Flask session."""
    token = secrets.token_urlsafe(32)
    now = utc_now()
    db.session.add(UserSession(
        user_id=user.id,
        token_hash=session_token_hash(token),
        created_at=now,
        last_seen_at=now,
        ip_address=request_ip_address(),
        user_agent=(request.headers.get('User-Agent') or '')[:255] or None,
    ))
    session['sid'] = token
    return token


def current_user_session():
    token = session.get('sid')
    if not token:
        return None
    return UserSession.query.filter_by(token_hash=session_token_hash(token)).first()


def validate_user_session(user):
    """True when this browser's session row still exists; signed-out rows end the session."""
    if not session.get('sid'):
        # Sessions created before session tracking existed: adopt them.
        start_user_session(user)
        db.session.commit()
        return True
    row = current_user_session()
    if not row or row.user_id != user.id:
        return False
    now = utc_now()
    if not row.last_seen_at or (now - row.last_seen_at).total_seconds() > SESSION_TOUCH_SECONDS:
        row.last_seen_at = now
        row.ip_address = request_ip_address() or row.ip_address
        db.session.commit()
    return True


def end_user_session():
    row = current_user_session()
    if row:
        db.session.delete(row)
        db.session.commit()


def describe_user_agent(user_agent):
    """Short 'Browser on OS' label from a User-Agent header."""
    ua = user_agent or ''
    if not ua:
        return 'Unknown device'
    browser = 'Browser'
    for marker, label in (('Edg/', 'Edge'), ('OPR/', 'Opera'), ('Firefox/', 'Firefox'), ('Chrome/', 'Chrome'), ('Safari/', 'Safari'), ('curl/', 'curl')):
        if marker in ua:
            browser = label
            break
    system = ''
    for marker, label in (('iPhone', 'iPhone'), ('iPad', 'iPad'), ('Android', 'Android'), ('Windows', 'Windows'), ('Mac OS X', 'macOS'), ('Macintosh', 'macOS'), ('CrOS', 'ChromeOS'), ('Linux', 'Linux')):
        if marker in ua:
            system = label
            break
    return f'{browser} on {system}' if system else browser


def setup_is_available(require_empty_data=False):
    if admin_count() > 0:
        return False
    if require_empty_data and database_has_any_data():
        return False
    return True


def truthy_request_value(value):
    return str(value).strip().lower() in {'1', 'true', 'yes', 'on', 'require', 'enabled'}


def setup_database_config_from_request(payload):
    engine = str(
        payload.get('setup_database_engine')
        or payload.get('db_engine')
        or payload.get('database_engine')
        or 'sqlite'
    ).strip().lower()

    if engine == 'sqlite':
        return {
            'DB_ENGINE': 'sqlite',
            'DB': str(payload.get('sqlite_database') or DB_NAME or 'verdb').strip() or 'verdb',
        }, None

    if engine not in {'postgres', 'postgresql'}:
        return None, 'Choose SQLite or PostgreSQL.'

    port = str(payload.get('postgres_port') or DB_PORT or '5432').strip() or '5432'
    try:
        int(port)
    except ValueError:
        return None, 'PostgreSQL port must be a number.'

    return {
        'DB_ENGINE': 'postgres',
        'DB_HOST': str(payload.get('postgres_host') or DB_HOST or 'localhost').strip() or 'localhost',
        'DB_PORT': port,
        'DB': str(payload.get('postgres_database') or DB_NAME or 'verdb').strip() or 'verdb',
        'DB_USER': str(payload.get('postgres_username') or DB_USER or 'postgres').strip() or 'postgres',
        'DB_PASSWORD': str(payload.get('postgres_password') or DB_PASSWORD or ''),
        'DB_SSLMODE': 'require' if truthy_request_value(payload.get('postgres_ssl')) else 'disable',
    }, None


def database_uri_from_setup_config(config):
    engine = config.get('DB_ENGINE', 'sqlite')
    if engine == 'sqlite':
        return sqlite_uri(config.get('DB'))
    query = {}
    sslmode = config.get('DB_SSLMODE')
    if sslmode:
        query['sslmode'] = sslmode
    return str(URL.create(
        'postgresql',
        username=config.get('DB_USER') or 'postgres',
        password=config.get('DB_PASSWORD') or None,
        host=config.get('DB_HOST') or 'localhost',
        port=int(config.get('DB_PORT') or 5432),
        database=config.get('DB') or 'verdb',
        query=query,
    ))


def test_setup_database_connection(config):
    if config.get('DB_ENGINE') == 'sqlite':
        return True, None
    uri = database_uri_from_setup_config(config)
    engine = create_engine(uri, pool_pre_ping=True)
    try:
        with engine.connect() as connection:
            connection.execute(text('SELECT 1'))
        return True, None
    except Exception as error:
        return False, str(error)
    finally:
        engine.dispose()


def generated_setup_env_values(database_config):
    values = {
        # Keep a key the installation already has (from .env or the environment): API keys are
        # encrypted with it, and every process must use the same one.
        'SECRET_KEY': os.environ.get('SECRET_KEY') or secrets.token_urlsafe(48),
        'SESSION_TYPE': 'filesystem',
    }
    values.update(database_config)
    if values.get('DB_ENGINE') == 'postgres':
        values.setdefault('POSTGRES_DB', values.get('DB', 'verdb'))
        values.setdefault('POSTGRES_USER', values.get('DB_USER', 'postgres'))
        values.setdefault('POSTGRES_PASSWORD', values.get('DB_PASSWORD', 'postgres'))
    return values


def env_value(value):
    value = '' if value is None else str(value)
    if re.fullmatch(r'[A-Za-z0-9_./:@+-]*', value):
        return value
    return json.dumps(value)


def write_setup_env(values):
    if app.config.get('TESTING') or app.config.get('DISABLE_SETUP_ENV_WRITE'):
        return

    existing_lines = ENV_PATH.read_text(encoding='utf-8').splitlines() if ENV_PATH.exists() else []
    remaining_values = dict(values)
    output_lines = []
    key_pattern = re.compile(r'^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=')

    for line in existing_lines:
        match = key_pattern.match(line)
        key = match.group(1) if match else None
        if key in remaining_values:
            output_lines.append(f'{key}={env_value(remaining_values.pop(key))}')
        else:
            output_lines.append(line)

    if remaining_values:
        if output_lines and output_lines[-1].strip():
            output_lines.append('')
        output_lines.append('# Generated by Vermicelli initial setup')
        for key in SETUP_ENV_KEYS:
            if key in remaining_values:
                output_lines.append(f'{key}={env_value(remaining_values.pop(key))}')
        for key, value in remaining_values.items():
            output_lines.append(f'{key}={env_value(value)}')

    ENV_PATH.write_text('\n'.join(output_lines).rstrip() + '\n', encoding='utf-8')


def apply_setup_runtime_config(values):
    global _APPLIED_SETUP_STAMP
    app.secret_key = values.get('SECRET_KEY') or app.secret_key
    if values.get(SETUP_STAMP_KEY):
        _APPLIED_SETUP_STAMP = values[SETUP_STAMP_KEY]
    if not app.config.get('TESTING'):
        for key, value in values.items():
            if (key in SETUP_ENV_KEYS or key == SETUP_STAMP_KEY) and value is not None:
                os.environ[key] = str(value)

    if app.config.get('TESTING') and not app.config.get('ALLOW_SETUP_DATABASE_RECONFIGURE'):
        return

    database_config = {key: value for key, value in values.items() if key.startswith('DB_') or key == 'DB'}
    if not database_config:
        return

    global _MIGRATED_DATABASE_URI
    database_uri = database_uri_from_setup_config(database_config)
    db.session.remove()
    app.config['SQLALCHEMY_DATABASE_URI'] = database_uri
    app.config.setdefault('SQLALCHEMY_BINDS', {})
    app.config.setdefault('SQLALCHEMY_ENGINE_OPTIONS', {})

    engines = db._app_engines.setdefault(app, {})
    for engine in engines.values():
        engine.dispose()
    engines.clear()

    engine_options = db._engine_options.copy()
    engine_options.update(app.config['SQLALCHEMY_ENGINE_OPTIONS'])
    engine_options['url'] = database_uri
    echo = app.config.setdefault('SQLALCHEMY_ECHO', False)
    engine_options.setdefault('echo', echo)
    engine_options.setdefault('echo_pool', echo)
    db._make_metadata(None)
    db._apply_driver_defaults(engine_options, app)
    engines[None] = db._make_engine(None, engine_options, app)
    _MIGRATED_DATABASE_URI = None


def complete_initial_setup_config(database_config):
    values = generated_setup_env_values(database_config)
    values[SETUP_STAMP_KEY] = utc_now().strftime('%Y%m%dT%H%M%S%fZ')
    apply_setup_runtime_config(values)
    write_setup_env(values)
    run_migrations()
    return values


def validate_backup_payload(payload):
    data, error = get_backup_data(payload)
    if error:
        return None, error
    error = validate_backup_data(data)
    if error:
        return None, error
    return data, None


def backup_validation_summary(data):
    return {
        'users': len(data.get('users', [])),
        'projects': len(data.get('projects', [])),
        'applications': len(data.get('applications', [])),
        'versions': len(data.get('versions', [])),
        'version_increments': len(data.get('version_increments', [])),
        'repository_branches': len(data.get('application_repository_branches', [])),
    }


def application_labels(label_value):
    return [
        label.strip()
        for label in re.split(r'[,;]', label_value or '')
        if label.strip()
    ]


def release_notes_from_payload(payload):
    payload = payload or {}
    git_payload = payload.get('git') if isinstance(payload.get('git'), dict) else {}
    for source in (payload, git_payload):
        for key in (
            'release_notes',
            'releasenotes',
            'releaseNotes',
            'git_release_notes',
            'notes',
            'changelog',
            'commit_message',
            'CI_COMMIT_MESSAGE',
            'GITHUB_EVENT_HEAD_COMMIT_MESSAGE',
            'GITEA_COMMIT_MESSAGE',
        ):
            value = source.get(key)
            if value:
                return str(value).strip()
    commit_notes = release_notes_from_commits(git_payload.get('commits') or payload.get('commits'))
    if commit_notes:
        return commit_notes
    return DEFAULT_RELEASE_NOTES


def release_notes_from_commits(commits, limit=30):
    """Drafts release notes from a list of commits (strings or {message, sha, author} objects)."""
    if not isinstance(commits, list):
        return ''
    lines = []
    seen = set()
    for commit in commits:
        if isinstance(commit, dict):
            message = commit.get('message') or commit.get('title') or ''
            sha = str(commit.get('sha') or commit.get('id') or '')[:7]
        else:
            message, sha = commit, ''
        title = str(message or '').strip().splitlines()[0].strip() if str(message or '').strip() else ''
        if not title or title.lower().startswith('merge ') or title in seen:
            continue
        seen.add(title)
        lines.append(f'- {title}' + (f' ({sha})' if sha else ''))
        if len(lines) >= limit:
            lines.append(f'- …and {len(commits) - limit} more commits')
            break
    return '\n'.join(lines)


def normalize_version_part(value):
    version_part = str(value or '').strip().lower()
    return version_part if version_part in ('major', 'minor', 'patch') else None


def generate_api_key():
    return f'{API_KEY_PREFIX}_{secrets.token_urlsafe(32)}'


def api_key_hash(raw_key):
    return hashlib.sha256(str(raw_key or '').encode('utf-8')).hexdigest()


def api_key_crypto_key():
    secret = str(app.secret_key or app.config.get('SECRET_KEY') or '').encode('utf-8')
    return hmac.new(secret, b'vermicelli-api-key-encryption-v1', hashlib.sha256).digest()


def api_key_b64encode(value):
    return base64.urlsafe_b64encode(value).decode('ascii')


def api_key_b64decode(value):
    return base64.urlsafe_b64decode(str(value or '').encode('ascii'))


def protect_api_key(raw_key):
    nonce = os.urandom(16)
    key = api_key_crypto_key()
    ciphertext = hmac_stream_xor(str(raw_key).encode('utf-8'), key, nonce)
    tag = hmac.new(key, nonce + ciphertext, hashlib.sha256).digest()
    return api_key_b64encode(nonce), api_key_b64encode(ciphertext), api_key_b64encode(tag)


def unprotect_api_key(increment):
    if not increment or not increment.api_key_nonce or not increment.api_key_ciphertext or not increment.api_key_tag:
        return None
    try:
        nonce = api_key_b64decode(increment.api_key_nonce)
        ciphertext = api_key_b64decode(increment.api_key_ciphertext)
        supplied_tag = api_key_b64decode(increment.api_key_tag)
    except (TypeError, ValueError):
        return None

    key = api_key_crypto_key()
    expected_tag = hmac.new(key, nonce + ciphertext, hashlib.sha256).digest()
    if not hmac.compare_digest(expected_tag, supplied_tag):
        return None
    try:
        return hmac_stream_xor(ciphertext, key, nonce).decode('utf-8')
    except UnicodeDecodeError:
        return None


def store_increment_api_key(increment, raw_key):
    nonce, ciphertext, tag = protect_api_key(raw_key)
    increment.api_key_hash = api_key_hash(raw_key)
    increment.api_key_prefix = raw_key[:12]
    increment.api_key_last4 = raw_key[-4:]
    increment.api_key_nonce = nonce
    increment.api_key_ciphertext = ciphertext
    increment.api_key_tag = tag


def masked_api_key(increment):
    prefix = increment.api_key_prefix or f'{API_KEY_PREFIX}_'
    last4 = increment.api_key_last4 or '****'
    return f'{prefix}...{last4}'


def normalize_versioning_type(value):
    versioning_type = (value or VERSIONING_SEMVER).strip()
    return versioning_type if versioning_type in VERSIONING_TYPES else VERSIONING_SEMVER


def normalize_prerelease_pattern(value):
    prerelease_pattern = (value or VERSION_PRERELEASE_PATTERN_DEFAULT).strip()
    return prerelease_pattern if prerelease_pattern in VERSION_PRERELEASE_PATTERNS else VERSION_PRERELEASE_PATTERN_DEFAULT


def prerelease_pattern_label(value):
    labels = {
        VERSION_PRERELEASE_PATTERN_HYPHEN: 'Hyphen (-label)',
        VERSION_PRERELEASE_PATTERN_SPACE: 'Space label',
        VERSION_PRERELEASE_PATTERN_PARENTHESES: 'Parentheses (label)',
    }
    return labels[normalize_prerelease_pattern(value)]


def normalize_build_pattern(value):
    build_pattern = (value or VERSION_BUILD_PATTERN_DEFAULT).strip()
    return build_pattern if build_pattern in VERSION_BUILD_PATTERNS else VERSION_BUILD_PATTERN_DEFAULT


def build_pattern_label(value):
    labels = {
        VERSION_BUILD_PATTERN_STANDARD: 'Standard (.0)',
        VERSION_BUILD_PATTERN_DOT_PADDED: 'Build 0',
        VERSION_BUILD_PATTERN_PARENTHESES: 'Parentheses (000)',
    }
    return labels[normalize_build_pattern(value)]


def versioning_uses_prerelease(value):
    return normalize_versioning_type(value) in (
        VERSIONING_SEMVER_PRERELEASE,
        VERSIONING_SEMVER_PRERELEASE_BUILD,
    )


def versioning_uses_build(value):
    return normalize_versioning_type(value) in (
        VERSIONING_SEMVER_BUILD,
        VERSIONING_SEMVER_PRERELEASE_BUILD,
    )


def versioning_type_from_options(enable_prerelease=False, enable_build=False):
    if enable_prerelease and enable_build:
        return VERSIONING_SEMVER_PRERELEASE_BUILD
    if enable_prerelease:
        return VERSIONING_SEMVER_PRERELEASE
    if enable_build:
        return VERSIONING_SEMVER_BUILD
    return VERSIONING_SEMVER


def versioning_type_label(value):
    versioning_type = normalize_versioning_type(value)
    labels = {
        VERSIONING_SEMVER: 'Semantic Versioning (Major.Minor.Patch)',
        VERSIONING_SEMVER_PRERELEASE: 'Semantic Versioning + Pre-release label',
        VERSIONING_SEMVER_BUILD: 'Semantic Versioning + Build Number',
        VERSIONING_SEMVER_PRERELEASE_BUILD: 'Semantic Versioning + Pre-release label + Build Number',
    }
    return labels[versioning_type]


def versioning_type_short_label(value):
    versioning_type = normalize_versioning_type(value)
    labels = {
        VERSIONING_SEMVER: 'SemVer',
        VERSIONING_SEMVER_PRERELEASE: 'SemVer + Pre-release',
        VERSIONING_SEMVER_BUILD: 'SemVer Build',
        VERSIONING_SEMVER_PRERELEASE_BUILD: 'SemVer Pre-release Build',
    }
    return labels[versioning_type]


def prerelease_identifier_from_version(version_number):
    _core, prerelease = split_semver_prerelease(version_number or '')
    return prerelease


def validate_prerelease_identifier(identifier):
    value = (identifier or '').strip()
    if not value:
        return value, None
    if not re.match(r'^[A-Za-z][A-Za-z0-9]*$', value):
        return None, 'Pre-release label must start with a letter and contain only letters and numbers.'
    return value, None


def validate_initial_version(versioning_type, version_number):
    value = (version_number or VERSIONING_INITIAL_DEFAULTS[versioning_type]).strip()
    if versioning_type == VERSIONING_SEMVER:
        pattern = r'^\d+\.\d+\.\d+$'
        message = 'Initial version must use Major.Minor.Patch, for example 0.0.0.'
    elif versioning_type == VERSIONING_SEMVER_PRERELEASE:
        pattern = r'^\d+\.\d+\.\d+(?:-[A-Za-z][A-Za-z0-9]*)?$'
        message = 'Initial version must use Major.Minor.Patch or Major.Minor.Patch-id, for example 0.0.0 or 4.1.2-rc1.'
    elif versioning_type == VERSIONING_SEMVER_BUILD:
        pattern = r'^\d+\.\d+\.\d+\.\d+$'
        message = 'Initial version must use Major.Minor.Patch.Build, for example 0.0.0.0.'
    else:
        pattern = r'^\d+\.\d+\.\d+\.\d+(?:-[A-Za-z][A-Za-z0-9]*)?$'
        message = 'Initial version must use Major.Minor.Patch.Build or Major.Minor.Patch.Build-id, for example 0.0.0.0 or 3.2.1.45-rc1.'
    if not re.match(pattern, value):
        return None, message
    return value, None


def split_semver_prerelease(version_number):
    value = str(version_number or '').strip()
    parenthesized_match = re.match(r'^(.+?)\s+\(([A-Za-z][A-Za-z0-9]*)\)\s*$', value)
    if parenthesized_match:
        return parenthesized_match.group(1), parenthesized_match.group(2)
    hyphen_match = re.match(r'^(.+)-([A-Za-z][A-Za-z0-9]*)\s*$', value)
    if hyphen_match:
        return hyphen_match.group(1), hyphen_match.group(2)
    space_match = re.match(r'^(.+?)\s+([A-Za-z][A-Za-z0-9]*)\s*$', value)
    if space_match:
        return space_match.group(1), space_match.group(2)
    return value, ''


def parse_version_number(version_number):
    core, prerelease = split_semver_prerelease(version_number or '')
    named_build_match = re.match(r'^\s*(\d+)\.(\d+)\.(\d+)\s+Build\s+(\d+)\s*$', core, re.IGNORECASE)
    if named_build_match:
        major, minor, patch, build = [int(part) for part in named_build_match.groups()]
        return major, minor, patch, build, prerelease
    parenthesized_match = re.match(r'^\s*(\d+)\.(\d+)\.(\d+)\s*\((\d+)\)\s*$', core)
    if parenthesized_match:
        major, minor, patch, build = [int(part) for part in parenthesized_match.groups()]
        return major, minor, patch, build, prerelease
    parts = core.split('.')
    if len(parts) not in (3, 4):
        raise ValueError('Latest version is not a supported semantic version.')
    try:
        major, minor, patch = [int(part) for part in parts[:3]]
        build = int(parts[3]) if len(parts) == 4 else None
    except ValueError as exc:
        raise ValueError('Latest version contains a non-numeric version segment.') from exc
    return major, minor, patch, build, prerelease


def format_version_number(major, minor, patch, build, prerelease, versioning_type, build_pattern=VERSION_BUILD_PATTERN_DEFAULT, prerelease_pattern=VERSION_PRERELEASE_PATTERN_DEFAULT):
    if versioning_uses_build(versioning_type):
        build_value = 0 if build is None else int(build)
        normalized_pattern = normalize_build_pattern(build_pattern)
        if normalized_pattern == VERSION_BUILD_PATTERN_DOT_PADDED:
            version_number = f"{major}.{minor}.{patch} Build {build_value}"
        elif normalized_pattern == VERSION_BUILD_PATTERN_PARENTHESES:
            version_number = f"{major}.{minor}.{patch} ({build_value:03d})"
        else:
            version_number = f"{major}.{minor}.{patch}.{build_value}"
    else:
        version_number = f"{major}.{minor}.{patch}"
    if versioning_uses_prerelease(versioning_type) and prerelease:
        normalized_prerelease_pattern = normalize_prerelease_pattern(prerelease_pattern)
        if normalized_prerelease_pattern == VERSION_PRERELEASE_PATTERN_SPACE:
            version_number = f"{version_number} {prerelease}"
        elif normalized_prerelease_pattern == VERSION_PRERELEASE_PATTERN_PARENTHESES:
            version_number = f"{version_number} ({prerelease})"
        else:
            version_number = f"{version_number}-{prerelease}"
    return version_number


def version_build_number(version_number):
    try:
        _, _, _, build, _ = parse_version_number(version_number)
        return build
    except ValueError:
        return None


def default_build_number_for_application(application_id, latest_number=None):
    version_count = Version.query.filter_by(application_id=application_id).count()
    latest_build = version_build_number(latest_number or '')
    if latest_build is not None:
        return max(latest_build, version_count)
    return version_count


def normalize_initial_version_for_options(versioning_type, initial_version, prerelease_identifier=None):
    initial_version_number, version_error = validate_initial_version(versioning_type, initial_version)
    if version_error:
        return None, version_error
    prerelease_value, prerelease_error = validate_prerelease_identifier(prerelease_identifier)
    if prerelease_error:
        return None, prerelease_error
    if versioning_uses_prerelease(versioning_type) and prerelease_value and '-' not in initial_version_number:
        initial_version_number = f"{initial_version_number}-{prerelease_value}"
    if versioning_uses_prerelease(versioning_type) and not prerelease_identifier_from_version(initial_version_number):
        return None, 'A pre-release label is required when Pre-release label is on.'
    return initial_version_number, None


def increment_version_number(latest_number, versioning_type, version_part, prerelease=None, build_pattern=VERSION_BUILD_PATTERN_DEFAULT, prerelease_pattern=VERSION_PRERELEASE_PATTERN_DEFAULT):
    major, minor, patch, build, existing_prerelease = parse_version_number(latest_number)
    if version_part == 'major':
        major += 1
        minor = 0
        patch = 0
    elif version_part == 'minor':
        minor += 1
        patch = 0
    elif version_part == 'patch':
        patch += 1

    if versioning_uses_build(versioning_type):
        build = (build or 0) + 1

    prerelease_value = ''
    if versioning_uses_prerelease(versioning_type):
        prerelease_value = (prerelease or existing_prerelease or '').strip()
        if prerelease_value:
            prerelease_value, prerelease_error = validate_prerelease_identifier(prerelease_value)
            if prerelease_error:
                raise ValueError(prerelease_error)
        if not prerelease_value:
            raise ValueError('Pre-release label is required for this application versioning mode.')
    return format_version_number(major, minor, patch, build, prerelease_value, versioning_type, build_pattern, prerelease_pattern)


def version_number_for_increment_base(latest_number, increment):
    versioning_type = normalize_versioning_type(increment.version_type)
    major, minor, patch, build, existing_prerelease = parse_version_number(latest_number)
    if versioning_uses_build(versioning_type) and increment.build_number is not None:
        build = increment.build_number
    prerelease = increment.prerelease_identifier or existing_prerelease
    return format_version_number(
        major,
        minor,
        patch,
        build,
        prerelease,
        versioning_type,
        getattr(increment, 'build_pattern', VERSION_BUILD_PATTERN_DEFAULT),
        getattr(increment, 'prerelease_pattern', VERSION_PRERELEASE_PATTERN_DEFAULT),
    )


def next_version_for_increment(latest_number, increment):
    base_number = version_number_for_increment_base(latest_number, increment)
    return increment_version_number(
        base_number,
        normalize_versioning_type(increment.version_type),
        increment.version_part,
        prerelease=increment.prerelease_identifier,
        build_pattern=getattr(increment, 'build_pattern', VERSION_BUILD_PATTERN_DEFAULT),
        prerelease_pattern=getattr(increment, 'prerelease_pattern', VERSION_PRERELEASE_PATTERN_DEFAULT),
    )


def version_increment_type_from_options(enable_prerelease=False, enable_build=False):
    return versioning_type_from_options(bool(enable_prerelease), bool(enable_build))


def request_boolean(value, default=False):
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        normalized = value.strip().lower()
        if normalized in ('1', 'true', 'yes', 'on', 'enabled'):
            return True
        if normalized in ('0', 'false', 'no', 'off', 'disabled'):
            return False
    return bool(value)


def can_manage_version_increment(user, increment):
    if not user or not increment:
        return False
    if increment.user_id == user.id:
        return True
    app_obj = increment.application
    return has_platform_role(user, PLATFORM_ADMIN) or any(is_project_admin(user, project.id) for project in app_obj.projects)


def serialize_version_increment(increment, current_user, latest_version=None):
    versioning_type = normalize_versioning_type(increment.version_type)
    raw_api_key = unprotect_api_key(increment) if current_user and increment.user_id == current_user.id else None
    next_release = None
    next_release_error = None
    if latest_version:
        try:
            next_release = next_version_for_increment(latest_version.number, increment)
        except ValueError as error:
            next_release_error = str(error)

    return {
        'id': increment.id,
        'application_id': increment.application_id,
        'name': increment.name,
        'version_part': increment.version_part,
        'version_part_label': increment.version_part.title(),
        'version_type': versioning_type,
        'version_type_label': versioning_type_label(versioning_type),
        'uses_prerelease': versioning_uses_prerelease(versioning_type),
        'uses_build': versioning_uses_build(versioning_type),
        'prerelease_identifier': increment.prerelease_identifier or '',
        'prerelease_pattern': normalize_prerelease_pattern(getattr(increment, 'prerelease_pattern', VERSION_PRERELEASE_PATTERN_DEFAULT)),
        'prerelease_pattern_label': prerelease_pattern_label(getattr(increment, 'prerelease_pattern', VERSION_PRERELEASE_PATTERN_DEFAULT)),
        'build_number': increment.build_number,
        'build_pattern': normalize_build_pattern(getattr(increment, 'build_pattern', VERSION_BUILD_PATTERN_DEFAULT)),
        'build_pattern_label': build_pattern_label(getattr(increment, 'build_pattern', VERSION_BUILD_PATTERN_DEFAULT)),
        'is_enabled': bool(increment.is_enabled),
        'next_release': next_release,
        'next_release_error': next_release_error,
        'api_key': raw_api_key,
        'api_key_mask': masked_api_key(increment),
        'can_copy_key': bool(raw_api_key),
        'can_manage': can_manage_version_increment(current_user, increment),
        'generated_by': increment.user.username if increment.user else 'Unknown user',
        'generated_by_user_id': increment.user_id,
        'last_used_at': format_datetime_for_user(increment.last_used_at, current_user) if increment.last_used_at else 'Never used',
        'created_at': format_datetime_for_user(increment.created_at, current_user) if increment.created_at else 'N/A',
        'updated_at': format_datetime_for_user(increment.updated_at, current_user) if increment.updated_at else 'N/A',
        'warnings': increment_warnings(increment),
    }


def serialize_version(version, current_user, verification=None):
    versioning_type = normalize_versioning_type(version.version_type)
    app_obj = db.session.get(Application, version.application_id) if version.commit_sha else None
    data = {
        'number': version.number,
        'commit_sha': version.commit_sha or '',
        'commit_short': (version.commit_sha or '')[:8],
        'commit_url': commit_url(app_obj, version.commit_sha) if app_obj else None,
        'change_date': format_datetime_for_user(version.change_date, current_user),
        'notes': version.notes or '',
        'version_type': versioning_type,
        'version_type_label': versioning_type_label(versioning_type),
        'version_type_short_label': versioning_type_short_label(versioning_type),
        'prerelease_identifier': prerelease_identifier_from_version(version.number),
        'uses_prerelease': versioning_uses_prerelease(versioning_type),
        'uses_build': versioning_uses_build(versioning_type),
        'build_number': version_build_number(version.number),
        'withdrawn': bool(version.withdrawn_at),
        'withdrawn_reason': version.withdrawn_reason or '',
        'withdrawn_by': version.withdrawn_by or '',
        'withdrawn_at': format_datetime_for_user(version.withdrawn_at, current_user) if version.withdrawn_at else None,
    }
    if verification:
        data['verification'] = dict(verification)
        data['verification']['verified_at_display'] = (
            format_datetime_for_user(version.verified_at, current_user) if version.verified_at else None
        )
        data['verification']['age_label'] = release_age_label(verification['age_hours'])
    return data


def application_version_context(app_id, current_user):
    latest_version = Version.query.filter_by(application_id=app_id).order_by(Version.change_date.desc()).first()
    initial_version = Version.query.filter_by(application_id=app_id).order_by(Version.change_date.asc(), Version.id.asc()).first()
    version_count = Version.query.filter_by(application_id=app_id).count()
    versioning_type = normalize_versioning_type(latest_version.version_type if latest_version else None)
    return {
        'latest_version': latest_version,
        'latest_version_display': format_datetime_for_user(latest_version.change_date, current_user) if latest_version else None,
        'latest_version_notes': latest_version.notes if latest_version and latest_version.notes else '',
        'latest_version_type': versioning_type,
        'latest_version_type_label': versioning_type_label(versioning_type),
        'latest_version_type_short_label': versioning_type_short_label(versioning_type),
        'latest_prerelease_identifier': prerelease_identifier_from_version(latest_version.number if latest_version else ''),
        'latest_uses_prerelease': versioning_uses_prerelease(versioning_type),
        'latest_uses_build': versioning_uses_build(versioning_type),
        'latest_build_number': version_build_number(latest_version.number if latest_version else ''),
        'initial_version_number': initial_version.number if initial_version else VERSIONING_INITIAL_DEFAULTS[versioning_type],
        'version_count': version_count,
        'latest_verification': latest_release_verification(latest_version),
        'latest_commit_url': commit_url(db.session.get(Application, app_id), latest_version.commit_sha) if latest_version else None,
    }


def latest_release_verification(version):
    if version is None:
        return None
    info = release_verifications(version.application_id, [version])[version.id]
    return dict(info, message=release_status_message(version.number, info), age_label=release_age_label(info['age_hours']))


def commit_title(commit_note):
    title = str(commit_note or '').splitlines()[0].strip()
    if len(title) > 30:
        return title[:30].rstrip() + '...'
    return title

def test_database_connection():
    """Verifies if the database connection can be successfully established."""
    with app.app_context():
        try:
            db.session.execute(text('SELECT 1'))
            print("Connection to the database is successfully established")
        except Exception as e:
            print("Error in connection to the database:", str(e))

# Many-to-many association table for Projects and Applications
project_applications = db.Table(
    'project_applications',
    db.Column('project_id', db.Integer, db.ForeignKey('project.id'), primary_key=True),
    db.Column('application_id', db.Integer, db.ForeignKey('application.id'), primary_key=True)
)

# Avatar backgrounds: ingredients from the palette. New accounts get one at random, older ones
# get one picked from their id, and everyone can choose their own in Settings or at sign-up.
# Optional work details shown on a user's profile: (key, label). Each is free text up to 120 characters.
PROFILE_FIELDS = (('job_title', 'Job title'), ('organization', 'Organization'), ('department', 'Department'), ('location', 'Location'))
PROFILE_FIELD_MAX = 120


def apply_profile_fields(user, data):
    """Set the optional work details found in data on user. Returns an error message or None."""
    values = {}
    for key, label in PROFILE_FIELDS:
        if key not in data:
            continue
        value = data.get(key)
        value = '' if value is None else str(value).strip()
        if len(value) > PROFILE_FIELD_MAX:
            return f'{label} must be at most {PROFILE_FIELD_MAX} characters.'
        values[key] = value or None
    for key, value in values.items():
        setattr(user, key, value)
    return None


AVATAR_COLORS = ('egg', 'tomato', 'spinach', 'beet', 'blueberry', 'paprika', 'basil', 'porcini',
                 'olive', 'squid', 'saffron', 'wholewheat')


def random_avatar_color():
    return secrets.choice(AVATAR_COLORS)


def user_avatar_color(user):
    if user is None:
        return AVATAR_COLORS[0]
    color = getattr(user, 'avatar_color', None)
    if color in AVATAR_COLORS:
        return color
    seed = user.id if getattr(user, 'id', None) else sum(ord(ch) for ch in (getattr(user, 'username', '') or ''))
    return AVATAR_COLORS[seed % len(AVATAR_COLORS)]


def user_initials(user):
    name = ((getattr(user, 'full_name', None) or getattr(user, 'username', None) or '?').split())
    return (''.join(part[0] for part in name[:2]) or '?').upper()


# The letters of the avatar font (static/fonts/Aldentica-Regular.ttf).
AVATAR_LETTERS = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ'


def user_avatar_text(user):
    """What the avatar shows: the letter the user picked, otherwise their initials."""
    return getattr(user, 'avatar_letter', None) or user_initials(user)


class User(db.Model):
    """Represents an authenticated user and their platform role."""
    __tablename__ = 'users'

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False, index=True)
    full_name = db.Column(db.String(120))
    timezone = db.Column(db.String(64), nullable=False, default=DEFAULT_TIMEZONE)
    datetime_format = db.Column(db.String(32), nullable=False, default=DEFAULT_DATETIME_FORMAT)
    email = db.Column(db.String(255))
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    can_create_projects = db.Column(db.Boolean, nullable=False, default=False)
    last_login_at = db.Column(db.DateTime)
    invited_at = db.Column(db.DateTime)  # set: invited by email, has not chosen a password yet
    email_pending_at = db.Column(db.DateTime)  # set: signed up, has not followed the link and chosen a password yet
    password_hash = db.Column(db.String(255), nullable=False)
    platform_role = db.Column(db.String(50), nullable=False, default=PLATFORM_USER, index=True)
    language = db.Column(db.String(8))
    start_page = db.Column(db.String(32))
    table_density = db.Column(db.String(16))
    overview_hidden = db.Column(db.String(255))
    feed_seen_at = db.Column(db.DateTime)
    avatar_color = db.Column(db.String(20), default=random_avatar_color)
    avatar_letter = db.Column(db.String(1))
    job_title = db.Column(db.String(120))
    organization = db.Column(db.String(120))
    department = db.Column(db.String(120))
    location = db.Column(db.String(120))
    created_at = db.Column(db.DateTime, default=utc_now)
    updated_at = db.Column(db.DateTime, default=utc_now, onupdate=utc_now)

    project_memberships = db.relationship('ProjectMembership', back_populates='user', cascade='all, delete-orphan')
    application_memberships = db.relationship('ApplicationMembership', back_populates='user', cascade='all, delete-orphan')
    version_increments = db.relationship('VersionIncrement', back_populates='user', cascade='all, delete-orphan')
    login_sessions = db.relationship('UserSession', cascade='all, delete-orphan', lazy='dynamic')
    access_tokens = db.relationship('AccessToken', back_populates='user', cascade='all, delete-orphan', lazy='dynamic')
    assistant_calls = db.relationship('AssistantCall', back_populates='user', cascade='all, delete-orphan', lazy='dynamic')
    favorites = db.relationship('UserFavorite', cascade='all, delete-orphan')

    def set_password(self, password):
        self.password_hash = generate_password_hash(password, method='pbkdf2:sha256')
        self.invited_at = None

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)


class ProjectMembership(db.Model):
    """Links users to projects with project-scoped role and access level."""
    __tablename__ = 'project_memberships'
    __table_args__ = (
        db.UniqueConstraint('user_id', 'project_id', name='uq_project_membership_user_project'),
    )

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), nullable=False)
    project_id = db.Column(db.Integer, db.ForeignKey('project.id', ondelete='CASCADE'), nullable=False)
    project_role = db.Column(db.String(50), nullable=False, default=PROJECT_USER)
    access_level = db.Column(db.String(50), nullable=False, default=ACCESS_VIEW_ONLY)
    created_at = db.Column(db.DateTime, default=utc_now)
    updated_at = db.Column(db.DateTime, default=utc_now, onupdate=utc_now)

    user = db.relationship('User', back_populates='project_memberships')
    project = db.relationship('Project', back_populates='memberships')


class ApplicationMembership(db.Model):
    """Application-specific access override for a user."""
    __tablename__ = 'application_memberships'
    __table_args__ = (
        db.UniqueConstraint('user_id', 'application_id', name='uq_application_membership_user_application'),
    )

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), nullable=False)
    application_id = db.Column(db.Integer, db.ForeignKey('application.id', ondelete='CASCADE'), nullable=False)
    access_level = db.Column(db.String(50), nullable=False, default=ACCESS_VIEW_ONLY)
    created_at = db.Column(db.DateTime, default=utc_now)
    updated_at = db.Column(db.DateTime, default=utc_now, onupdate=utc_now)

    user = db.relationship('User', back_populates='application_memberships')
    application = db.relationship('Application', back_populates='memberships')


class Application(db.Model):
    """Represents an application entity."""
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), unique=True, nullable=False)
    versions = db.relationship('Version', backref='application', lazy=True, cascade="all, delete-orphan")
    created_at = db.Column(db.DateTime, default=db.func.current_timestamp())
    updated_at = db.Column(db.DateTime, default=db.func.current_timestamp(), onupdate=db.func.current_timestamp())
    link = db.Column(db.String(256))
    label = db.Column(db.String(128))
    badge_public = db.Column(db.Boolean, nullable=False, default=False)
    owner_user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='SET NULL'), nullable=True)
    oncall_contact = db.Column(db.String(200))

    owner = db.relationship('User', foreign_keys=[owner_user_id])
    projects = db.relationship('Project', secondary=project_applications, back_populates='applications')
    memberships = db.relationship('ApplicationMembership', back_populates='application', cascade='all, delete-orphan')
    repository_branches = db.relationship('ApplicationRepositoryBranch', back_populates='application', cascade='all, delete-orphan')
    deployments = db.relationship('ApplicationDeployment', back_populates='application', cascade='all, delete-orphan')
    version_increments = db.relationship('VersionIncrement', back_populates='application', cascade='all, delete-orphan')
    favorited_by = db.relationship('UserFavorite', cascade='all, delete-orphan')
    deployment_version_events = db.relationship('DeploymentVersionEvent', cascade='all, delete-orphan')


class ApplicationRepositoryBranch(db.Model):
    """Cached repository branch metadata for an application link."""
    __tablename__ = 'application_repository_branches'
    __table_args__ = (
        db.UniqueConstraint('application_id', 'branch_name', name='uq_application_repository_branch'),
    )

    id = db.Column(db.Integer, primary_key=True)
    application_id = db.Column(db.Integer, db.ForeignKey('application.id', ondelete='CASCADE'), nullable=False)
    provider = db.Column(db.String(50), nullable=False)
    branch_name = db.Column(db.String(255), nullable=False)
    branch_url = db.Column(db.String(512))
    commit_sha = db.Column(db.String(128))
    commit_note = db.Column(db.Text)
    last_commit_at = db.Column(db.DateTime)
    branch_status = db.Column(db.String(50), nullable=False, default='active')
    build_status = db.Column(db.String(50), nullable=False, default='unknown')
    is_default = db.Column(db.Boolean, nullable=False, default=False)
    last_checked_at = db.Column(db.DateTime, nullable=False, default=utc_now)

    application = db.relationship('Application', back_populates='repository_branches')

class ApplicationDeployment(db.Model):
    """Configured deployment endpoint checks for an application."""
    __tablename__ = 'application_deployments'

    id = db.Column(db.Integer, primary_key=True)
    application_id = db.Column(db.Integer, db.ForeignKey('application.id', ondelete='CASCADE'), nullable=False)
    name = db.Column(db.String(120), nullable=False)
    deployment_type = db.Column(db.String(50), nullable=False, default='production')
    base_url = db.Column(db.String(512), nullable=False)
    base_status_code = db.Column(db.Integer)
    base_response = db.Column(db.Text)
    version_status_code = db.Column(db.Integer)
    version_response = db.Column(db.Text)
    health_status_code = db.Column(db.Integer)
    health_response = db.Column(db.Text)
    health_status = db.Column(db.String(50), nullable=False, default='unknown')
    last_checked_at = db.Column(db.DateTime)
    check_interval = db.Column(db.Integer)  # minutes; None = the instance default, 0 = only manual checks
    response_ms = db.Column(db.Integer)  # how long the base URL took to answer at the last check
    last_error = db.Column(db.String(255))  # why the last check failed, in words; None when it passed
    created_at = db.Column(db.DateTime, default=utc_now)
    updated_at = db.Column(db.DateTime, default=utc_now, onupdate=utc_now)

    application = db.relationship('Application', back_populates='deployments')
    version_events = db.relationship('DeploymentVersionEvent', cascade='all, delete-orphan', overlaps='deployment_version_events')
    checks = db.relationship('DeploymentCheck', cascade='all, delete-orphan', passive_deletes=True)

class Version(db.Model):
    """Represents a version of an application."""
    id = db.Column(db.Integer, primary_key=True)
    application_id = db.Column(db.Integer, db.ForeignKey('application.id', ondelete='CASCADE'), nullable=False)
    number = db.Column(db.String(20), nullable=False)  # e.g. "1.2.3"
    version_type = db.Column(db.String(20))
    change_date = db.Column(db.DateTime, default=utc_now)
    notes = db.Column(db.Text)
    actor_username = db.Column(db.String(80))
    source = db.Column(db.String(120))
    commit_sha = db.Column(db.String(64))  # the commit CI released, when it sends one
    verified_at = db.Column(db.DateTime)            # first time a healthy deployment reported this version
    verified_in = db.Column(db.String(160))         # "Production · prod-eu", kept if the deployment is removed
    verified_commit = db.Column(db.Boolean)         # that deployment also reported commit_sha, not only the number
    withdrawn_at = db.Column(db.DateTime)           # the release will not ship: kept in history, number never reused
    withdrawn_reason = db.Column(db.String(300))
    withdrawn_by = db.Column(db.String(80))


class VersionIncrement(db.Model):
    """Named release automation increment with an API key owned by one user."""
    __tablename__ = 'version_increments'
    __table_args__ = (
        db.UniqueConstraint('application_id', 'user_id', 'name', name='uq_version_increment_app_user_name'),
    )

    id = db.Column(db.Integer, primary_key=True)
    application_id = db.Column(db.Integer, db.ForeignKey('application.id', ondelete='CASCADE'), nullable=False, index=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    name = db.Column(db.String(120), nullable=False)
    version_part = db.Column(db.String(20), nullable=False, default='major')
    version_type = db.Column(db.String(20), nullable=False, default=VERSIONING_SEMVER)
    prerelease_identifier = db.Column(db.String(40))
    prerelease_pattern = db.Column(db.String(30), nullable=False, default=VERSION_PRERELEASE_PATTERN_DEFAULT)
    build_number = db.Column(db.Integer)
    build_pattern = db.Column(db.String(30), nullable=False, default=VERSION_BUILD_PATTERN_DEFAULT)
    is_enabled = db.Column(db.Boolean, nullable=False, default=True)
    api_key_hash = db.Column(db.String(64), nullable=False, unique=True, index=True)
    api_key_prefix = db.Column(db.String(16), nullable=False)
    api_key_last4 = db.Column(db.String(8), nullable=False)
    api_key_nonce = db.Column(db.Text)
    api_key_ciphertext = db.Column(db.Text)
    api_key_tag = db.Column(db.Text)
    last_used_at = db.Column(db.DateTime)
    created_at = db.Column(db.DateTime, default=utc_now)
    updated_at = db.Column(db.DateTime, default=utc_now, onupdate=utc_now)

    application = db.relationship('Application', back_populates='version_increments')
    user = db.relationship('User', back_populates='version_increments')

class Project(db.Model):
    """Represents a project entity."""
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), unique=True, nullable=False)
    description = db.Column(db.Text)
    source_link = db.Column(db.String(255))
    status = db.Column(db.String(50), nullable=False, default='Draft')
    status_set = db.Column(db.String(40))  # key of the status set in System settings; empty = Standard
    created_at = db.Column(db.DateTime, default=utc_now)
    updated_at = db.Column(db.DateTime, default=utc_now, onupdate=utc_now)
    start_date = db.Column(db.DateTime, nullable=False, default=utc_now)
    webhook_url = db.Column(db.String(512))
    webhook_events = db.Column(db.String(120))
    webhook_secret = db.Column(db.Text)  # signs the webhooks; encrypted with SECRET_KEY, empty = not signed
    status_token = db.Column(db.String(64), unique=True)  # set: the public status page /status/<token> is on
    applications = db.relationship('Application', secondary=project_applications, back_populates='projects')
    memberships = db.relationship('ProjectMembership', back_populates='project', cascade='all, delete-orphan')
    webhook_deliveries = db.relationship('WebhookDelivery', back_populates='project', cascade='all, delete-orphan')


class WebhookDelivery(db.Model):
    """One webhook message: waiting to be sent (again), sent or given up on."""
    __tablename__ = 'webhook_deliveries'
    __table_args__ = (db.Index('ix_webhook_deliveries_due', 'status', 'next_attempt_at'),)

    id = db.Column(db.Integer, primary_key=True)
    project_id = db.Column(db.Integer, db.ForeignKey('project.id', ondelete='CASCADE'), nullable=False, index=True)
    event = db.Column(db.String(20), nullable=False)
    payload = db.Column(db.Text, nullable=False)
    status = db.Column(db.String(10), nullable=False, default='pending')  # pending, sent or failed
    attempts = db.Column(db.Integer, nullable=False, default=0)
    response_status = db.Column(db.Integer)
    error = db.Column(db.String(300))
    created_at = db.Column(db.DateTime, default=utc_now, nullable=False)
    next_attempt_at = db.Column(db.DateTime, default=utc_now)
    last_attempt_at = db.Column(db.DateTime)

    project = db.relationship('Project', back_populates='webhook_deliveries')


class SignInFailure(db.Model):
    """A wrong password on the sign-in page, kept for a day to slow down guessing."""
    __tablename__ = 'sign_in_failures'

    id = db.Column(db.Integer, primary_key=True)
    account = db.Column(db.String(80), nullable=False, index=True)  # user:<id>, or a hash of a name nobody has
    address = db.Column(db.String(64), nullable=False, index=True)
    created_at = db.Column(db.DateTime, default=utc_now, nullable=False, index=True)


class ChangeLog(db.Model):
    """System-wide audit log for user-visible data changes."""
    __tablename__ = 'change_logs'

    id = db.Column(db.Integer, primary_key=True)
    action = db.Column(db.String(50), nullable=False, index=True)
    entity_type = db.Column(db.String(80), nullable=False, index=True)
    entity_id = db.Column(db.Integer)
    entity_name = db.Column(db.String(255))
    details = db.Column(db.Text)
    actor_user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='SET NULL'))
    actor_username = db.Column(db.String(80))
    created_at = db.Column(db.DateTime, default=utc_now, nullable=False, index=True)

    actor = db.relationship('User')


class SystemSetting(db.Model):
    """Instance-wide settings that admins edit in System settings (key/value)."""
    __tablename__ = 'system_settings'

    key = db.Column(db.String(80), primary_key=True)
    value = db.Column(db.Text)
    updated_at = db.Column(db.DateTime, default=utc_now, onupdate=utc_now, nullable=False)


class UserSession(db.Model):
    """One signed-in browser. The server-side session stores the token; the row stores its hash."""
    __tablename__ = 'user_sessions'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    token_hash = db.Column(db.String(64), nullable=False, unique=True)
    created_at = db.Column(db.DateTime, default=utc_now, nullable=False)
    last_seen_at = db.Column(db.DateTime, default=utc_now, nullable=False)
    ip_address = db.Column(db.String(64))
    user_agent = db.Column(db.String(255))


class AccessToken(db.Model):
    """A personal key an AI assistant sends to /mcp. It reads what its owner can see and changes nothing.
    Only the hash is stored: the key itself is shown once."""
    __tablename__ = 'access_tokens'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    name = db.Column(db.String(80), nullable=False)
    token_hash = db.Column(db.String(64), nullable=False, unique=True)
    last4 = db.Column(db.String(4), nullable=False)
    created_at = db.Column(db.DateTime, default=utc_now, nullable=False)
    expires_at = db.Column(db.DateTime, nullable=False)
    last_used_at = db.Column(db.DateTime)
    last_used_ip = db.Column(db.String(64))
    last_used_by = db.Column(db.String(120))    # the program, from its User-Agent

    user = db.relationship('User', back_populates='access_tokens')


class AssistantCall(db.Model):
    """One question an AI assistant asked through /mcp. The answer is not kept. The name of the key is copied,
    so the entry still says which key it was after the key is deleted."""
    __tablename__ = 'assistant_calls'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    key_name = db.Column(db.String(80), nullable=False)
    key_last4 = db.Column(db.String(4), nullable=False)
    tool = db.Column(db.String(40), nullable=False)
    subject = db.Column(db.String(120))         # the application, project or commit it was about
    ok = db.Column(db.Boolean, nullable=False)
    ip_address = db.Column(db.String(64))
    client = db.Column(db.String(120))
    created_at = db.Column(db.DateTime, default=utc_now, nullable=False, index=True)

    user = db.relationship('User', back_populates='assistant_calls')


class UserFavorite(db.Model):
    """An application the user starred for the overview."""
    __tablename__ = 'user_favorites'

    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), primary_key=True)
    application_id = db.Column(db.Integer, db.ForeignKey('application.id', ondelete='CASCADE'), primary_key=True)
    created_at = db.Column(db.DateTime, default=utc_now, nullable=False)


class UserProjectPin(db.Model):
    """A project the user pinned to the top of the Projects page."""
    __tablename__ = 'user_project_pins'

    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), primary_key=True)
    project_id = db.Column(db.Integer, db.ForeignKey('project.id', ondelete='CASCADE'), primary_key=True)
    created_at = db.Column(db.DateTime, default=utc_now, nullable=False)


def project_pins_for(user, projects):
    """{project_id: {'pinned', 'auto', 'starred'}} for the user.

    A project is pinned when the user pinned it, or automatically when it holds an application
    the user starred (starred: the names of those applications)."""
    if not user:
        return {}
    pinned_ids = {pin.project_id for pin in UserProjectPin.query.filter_by(user_id=user.id).all()}
    favorite_ids = {favorite.application_id for favorite in user.favorites}
    result = {}
    for project in projects:
        starred = sorted(app_obj.name for app_obj in project.applications if app_obj.id in favorite_ids)
        manual = project.id in pinned_ids
        result[project.id] = {'pinned': manual or bool(starred), 'manual': manual, 'auto': bool(starred), 'starred': starred}
    return result


class DeploymentVersionEvent(db.Model):
    """A version a deployment reported for the first time (used for promotion time)."""
    __tablename__ = 'deployment_version_events'

    id = db.Column(db.Integer, primary_key=True)
    deployment_id = db.Column(db.Integer, db.ForeignKey('application_deployments.id', ondelete='CASCADE'), nullable=False)
    application_id = db.Column(db.Integer, db.ForeignKey('application.id', ondelete='CASCADE'), nullable=False, index=True)
    deployment_type = db.Column(db.String(50), nullable=False)
    version = db.Column(db.String(64), nullable=False)
    observed_at = db.Column(db.DateTime, default=utc_now, nullable=False)


class AttentionAcknowledgement(db.Model):
    """Someone looked at a Needs attention item and chose to hide it: until a time, or until the
    version it is about changes. kind: unreleased, behind or unverified."""
    __tablename__ = 'attention_acknowledgements'

    id = db.Column(db.Integer, primary_key=True)
    application_id = db.Column(db.Integer, db.ForeignKey('application.id', ondelete='CASCADE'), nullable=False, index=True)
    deployment_id = db.Column(db.Integer, db.ForeignKey('application_deployments.id', ondelete='CASCADE'))
    kind = db.Column(db.String(20), nullable=False)
    version = db.Column(db.String(64), nullable=False)      # normalized number the item is about
    action = db.Column(db.String(20), nullable=False)       # redeploy, accept, deploy, hold, snooze
    until = db.Column(db.DateTime)                          # None: until the version changes
    note = db.Column(db.String(300))
    created_by = db.Column(db.String(80))
    created_at = db.Column(db.DateTime, default=utc_now, nullable=False)


class AttentionAlert(db.Model):
    """A Needs attention item that was, or is about to be, sent by email and webhooks."""
    __tablename__ = 'attention_alerts'

    id = db.Column(db.Integer, primary_key=True)
    application_id = db.Column(db.Integer, db.ForeignKey('application.id', ondelete='CASCADE'), nullable=False, index=True)
    kind = db.Column(db.String(20), nullable=False)
    deployment_id = db.Column(db.Integer)
    version = db.Column(db.String(64), nullable=False)
    first_seen_at = db.Column(db.DateTime, default=utc_now, nullable=False)
    last_seen_at = db.Column(db.DateTime, default=utc_now, nullable=False)
    notified_at = db.Column(db.DateTime)


class DeploymentCheck(db.Model):
    """One health/version check of a deployment, kept for uptime and history."""
    __tablename__ = 'deployment_checks'
    __table_args__ = (db.Index('ix_deployment_checks_deployment_time', 'deployment_id', 'checked_at'),)

    id = db.Column(db.Integer, primary_key=True)
    deployment_id = db.Column(db.Integer, db.ForeignKey('application_deployments.id', ondelete='CASCADE'), nullable=False)
    checked_at = db.Column(db.DateTime, default=utc_now, nullable=False)
    health_status = db.Column(db.String(50), nullable=False)
    version = db.Column(db.String(64))
    commit_sha = db.Column(db.String(64))  # the commit it reported next to the version, if it does
    response_ms = db.Column(db.Integer)
    error = db.Column(db.String(255))  # why it failed, in words; None when it passed


SETTING_BASE_URL = 'base_url'
# Shown in the documentation until an admin sets the address, instead of the host of the current request.
EXAMPLE_BASE_URL = 'https://vermicelli.example.com'
SETTING_GIT_PROVIDERS = 'git_providers'
SETTING_DEFAULT_LANGUAGE = 'default_language'
SETTING_SELF_SIGNUP = 'self_signup'
SETTING_ASSISTANTS = 'assistant_access'
SIGNUP_MIN_PASSWORD = 8
GIT_PROVIDERS = {'github': 'GitHub', 'gitlab': 'GitLab', 'bitbucket': 'Bitbucket'}


SETTING_PROJECT_STATUSES = 'project_statuses'
DEFAULT_PROJECT_STATUSES = (
    {'name': 'Draft', 'color': '#8a876b'},
    {'name': 'Planned', 'color': '#8b6c52'},
    {'name': 'In Progress', 'color': '#d89528'},
    {'name': 'Completed', 'color': '#4f8a4b'},
)
HEX_COLOR = re.compile(r'^#[0-9a-fA-F]{6}$')


DEFAULT_PROJECT_STATUS_NAMES = {item['name'] for item in DEFAULT_PROJECT_STATUSES}
OLD_DEFAULT_STATUS_COLORS = {'Draft': '#8a959b', 'Planned': '#6c7ae0', 'In Progress': '#2f80c4', 'Completed': '#2f9a5b'}
SETTING_PROJECT_STATUS_SETS = 'project_status_sets'
STANDARD_STATUS_SET = 'standard'
STANDARD_STATUS_SET_NAME = 'Standard'
MAX_STATUS_SETS = 12
STATUS_SET_KEY = re.compile(r'^[a-z0-9_-]{1,40}$')


def _clean_status_list(items):
    cleaned = []
    for item in items or []:
        if isinstance(item, dict) and str(item.get('name', '')).strip():
            color = str(item.get('color', ''))
            cleaned.append({'name': str(item['name']).strip(), 'color': color if HEX_COLOR.match(color) else '#8a876b'})
    return cleaned


def _legacy_status_sets():
    """Installs from before status sets kept one flat list: its default statuses become the Standard
    set, and a list with statuses of its own becomes a "Custom" set as well."""
    old = []
    raw = get_system_setting(SETTING_PROJECT_STATUSES)
    if raw:
        try:
            old = _clean_status_list(json.loads(raw))
        except (ValueError, TypeError):
            old = []
    standard = [dict(item) for item in old if item['name'] in DEFAULT_PROJECT_STATUS_NAMES]
    sets = [{'key': STANDARD_STATUS_SET, 'name': STANDARD_STATUS_SET_NAME, 'statuses': standard}]
    if any(item['name'] not in DEFAULT_PROJECT_STATUS_NAMES for item in old):
        sets.append({'key': 'custom', 'name': 'Custom', 'statuses': [dict(item) for item in old]})
    return sets


def project_status_sets():
    """Cached for the current request; see _load_project_status_sets."""
    cache = getattr(g, '_vm_status_sets', None) if has_app_context() else None
    if cache is None:
        cache = _load_project_status_sets()
        if has_app_context():
            g._vm_status_sets = cache
    return copy.deepcopy(cache)


def _load_project_status_sets():
    """Status sets in display order: [{'key', 'name', 'default', 'statuses': [{'name', 'color', 'default'}]}].
    The Standard set always comes first and always holds the default statuses (recolour and reorder
    only). Admins add sets of their own; each project uses one set."""
    sets = None
    raw = get_system_setting(SETTING_PROJECT_STATUS_SETS)
    if raw:
        try:
            sets = [
                {'key': str(item['key']), 'name': str(item.get('name') or '').strip() or str(item['key']), 'statuses': _clean_status_list(item.get('statuses'))}
                for item in json.loads(raw) if isinstance(item, dict) and STATUS_SET_KEY.match(str(item.get('key', '')))
            ]
        except (ValueError, TypeError, KeyError):
            sets = None
    if not sets:
        sets = _legacy_status_sets()
    standard = next((item for item in sets if item['key'] == STANDARD_STATUS_SET), None)
    if standard is None:
        standard = {'key': STANDARD_STATUS_SET, 'statuses': []}
    sets = [standard] + [item for item in sets if item is not standard]
    standard['name'] = STANDARD_STATUS_SET_NAME
    names = {item['name'] for item in standard['statuses']}
    standard['statuses'] = [item for item in standard['statuses'] if item['name'] in DEFAULT_PROJECT_STATUS_NAMES]
    standard['statuses'] += [dict(item) for item in DEFAULT_PROJECT_STATUSES if item['name'] not in names]
    # Colours from before the ingredient palette move to the new defaults unless an admin changed them.
    new_colors = {item['name']: item['color'] for item in DEFAULT_PROJECT_STATUSES}
    for item in standard['statuses']:
        if OLD_DEFAULT_STATUS_COLORS.get(item['name']) == item['color'].lower():
            item['color'] = new_colors[item['name']]
    for status_set in sets:
        status_set['default'] = status_set['key'] == STANDARD_STATUS_SET
        for item in status_set['statuses']:
            item['default'] = status_set['default']
    return [item for item in sets if item['statuses']]


def status_set_key(key):
    """The key of an existing set; anything else (None, removed sets) is the Standard set."""
    key = str(key or '').strip() or STANDARD_STATUS_SET
    return key if any(item['key'] == key for item in project_status_sets()) else STANDARD_STATUS_SET


def project_statuses(set_key=None):
    """The statuses of one set (the Standard set by default)."""
    key = status_set_key(set_key)
    return next(item['statuses'] for item in project_status_sets() if item['key'] == key)


def project_status_names(set_key=None):
    return [item['name'] for item in project_statuses(set_key)]


def project_status_color(set_key, status):
    for item in project_statuses(set_key):
        if item['name'] == status:
            return item['color']
    for status_set in project_status_sets():
        for item in status_set['statuses']:
            if item['name'] == status:
                return item['color']
    return '#8a876b'


def project_status_usage():
    """{(set key, status): number of projects}."""
    usage = {}
    rows = db.session.query(Project.status_set, Project.status, db.func.count(Project.id)).group_by(Project.status_set, Project.status).all()
    for set_key, status, count in rows:
        key = (set_key or STANDARD_STATUS_SET, status)
        usage[key] = usage.get(key, 0) + count
    return usage


def _validate_statuses(items, set_name, is_standard):
    if not isinstance(items, list) or not items:
        raise ValueError(f'"{set_name}" needs at least one status.')
    if len(items) > 30:
        raise ValueError('Use at most 30 statuses in a set.')
    cleaned, seen, renames = [], set(), {}
    for item in items:
        if not isinstance(item, dict):
            raise ValueError('Each status needs a name and a colour.')
        name = str(item.get('name') or '').strip()
        color = str(item.get('color') or '').strip()
        if not name:
            raise ValueError('Every status needs a name.')
        if len(name) > 50:
            raise ValueError(f'"{name[:20]}…" is longer than 50 characters.')
        if name.lower() in seen:
            raise ValueError(f'"{name}" is listed twice.')
        if not HEX_COLOR.match(color):
            raise ValueError(f'Pick a colour for "{name}".')
        seen.add(name.lower())
        previous = str(item.get('previous') or '').strip()
        if is_standard and name not in DEFAULT_PROJECT_STATUS_NAMES:
            if previous in DEFAULT_PROJECT_STATUS_NAMES:
                raise ValueError(f'"{previous}" is a default status and keeps its name.')
            raise ValueError('Add statuses of your own in a set of your own: the Standard set keeps its statuses.')
        if previous and previous != name:
            renames[previous] = name
        cleaned.append({'name': name, 'color': color.lower()})
    if is_standard:
        missing = [item['name'] for item in DEFAULT_PROJECT_STATUSES if item['name'].lower() not in seen]
        if missing:
            raise ValueError(f'"{missing[0]}" is a default status and cannot be removed.')
    return cleaned, renames


def save_project_status_sets(items):
    """Validate and store the status sets. Items: {'key'?, 'name', 'statuses': [{'name', 'color', 'previous'?}]};
    a set without a key is new. Renaming a status renames it on the projects of that set.
    Raises ValueError with a message for the admin."""
    if not isinstance(items, list) or not items:
        raise ValueError('Keep the Standard set.')
    if len(items) > MAX_STATUS_SETS:
        raise ValueError(f'Use at most {MAX_STATUS_SETS} status sets.')
    current = {item['key']: item for item in project_status_sets()}
    usage = project_status_usage()
    cleaned, set_names, keys, all_renames = [], set(), set(), {}
    for item in items:
        if not isinstance(item, dict):
            raise ValueError('Each status set needs a name and statuses.')
        key = str(item.get('key') or '').strip()
        if key and key not in current:
            raise ValueError('That status set no longer exists. Reload the page.')
        if not key:
            key = 's' + secrets.token_hex(4)
        if key in keys:
            raise ValueError('A status set is listed twice.')
        keys.add(key)
        is_standard = key == STANDARD_STATUS_SET
        name = STANDARD_STATUS_SET_NAME if is_standard else str(item.get('name') or '').strip()
        if not name:
            raise ValueError('Every status set needs a name.')
        if len(name) > 40:
            raise ValueError(f'"{name[:20]}…" is longer than 40 characters.')
        if name.lower() in set_names:
            raise ValueError(f'There are two sets called "{name}".')
        set_names.add(name.lower())
        statuses, renames = _validate_statuses(item.get('statuses'), name, is_standard)
        kept = {status['name'] for status in statuses} | set(renames)
        for old_status in (current[key]['statuses'] if key in current else []):
            count = usage.get((key, old_status['name']), 0)
            if old_status['name'] not in kept and count:
                raise ValueError(f'"{old_status["name"]}" in "{name}" is used by {count} project{"" if count == 1 else "s"}. Move them to another status first.')
        all_renames[key] = renames
        cleaned.append({'key': key, 'name': name, 'statuses': statuses})
    if STANDARD_STATUS_SET not in keys:
        raise ValueError('Keep the Standard set.')
    for key, status_set in current.items():
        if key in keys:
            continue
        count = sum(value for (set_key, _), value in usage.items() if set_key == key)
        if count:
            raise ValueError(f'"{status_set["name"]}" is used by {count} project{"" if count == 1 else "s"}. Move them to another set first.')
    for key, renames in all_renames.items():
        for old, new in renames.items():
            query = Project.query.filter(Project.status == old)
            query = query.filter(or_(Project.status_set.is_(None), Project.status_set == key)) if key == STANDARD_STATUS_SET else query.filter(Project.status_set == key)
            query.update({Project.status: new}, synchronize_session=False)
    set_system_setting(SETTING_PROJECT_STATUS_SETS, json.dumps(cleaned))
    if has_app_context():
        g._vm_status_sets = None
    return project_status_sets()


def get_system_setting(key, default=None):
    try:
        setting = db.session.get(SystemSetting, key)
    except SQLAlchemyError:
        db.session.rollback()
        return default
    return setting.value if setting and setting.value not in (None, '') else default


def set_system_setting(key, value):
    setting = db.session.get(SystemSetting, key)
    if setting is None:
        setting = SystemSetting(key=key)
        db.session.add(setting)
    setting.value = value
    return setting


def enabled_git_providers():
    """Git hosts this instance uses. CI snippets are offered only for these. All of them until an admin chooses."""
    stored = get_system_setting(SETTING_GIT_PROVIDERS)
    if stored is None:
        return list(GIT_PROVIDERS)
    return [code for code in GIT_PROVIDERS if code in stored.split(',')]


def git_providers_setting_value(providers):
    """Stored form of a provider list. 'none' keeps an empty choice apart from 'never chosen'."""
    return ','.join(providers) or 'none'


def normalize_git_providers(values):
    """A list of known provider codes in canonical order, or None when the input is not a list."""
    if isinstance(values, str):
        values = [part for part in values.split(',') if part]
    if not isinstance(values, (list, tuple)):
        return None
    chosen = {str(value).strip().lower() for value in values}
    return [code for code in GIT_PROVIDERS if code in chosen]


USERNAME_PATTERN = re.compile(r'^[A-Za-z0-9]{1,80}$')
USERNAME_RULE = 'Use only English letters and digits in the username, up to 80 characters.'


def is_valid_username(value):
    return bool(USERNAME_PATTERN.match(value or ''))


def self_signup_enabled():
    """Whether people can create their own (plain user) account from the sign-in page. On until an admin turns it off."""
    return get_system_setting(SETTING_SELF_SIGNUP, 'on') != 'off'


def assistant_access_enabled():
    """Whether AI assistants may read through /mcp. Without a key nobody can, so it is on until an admin turns it off."""
    return get_system_setting(SETTING_ASSISTANTS, 'on') == 'on'


def create_access_token(user, name, days, now=None):
    """Add a personal key. Returns (row, key); the key cannot be read again."""
    now = now or utc_now()
    raw_key = f'{ACCESS_TOKEN_PREFIX}_{secrets.token_urlsafe(32)}'
    row = AccessToken(user_id=user.id, name=name, token_hash=api_key_hash(raw_key), last4=raw_key[-4:],
                      created_at=now, expires_at=now + timedelta(days=days))
    db.session.add(row)
    return row, raw_key


def valid_access_token(raw_key, now=None):
    """The row of a valid key with an active owner, or None. Notes when and from where the key was used."""
    if not str(raw_key or '').startswith(f'{ACCESS_TOKEN_PREFIX}_'):
        return None
    now = now or utc_now()
    row = AccessToken.query.filter_by(token_hash=api_key_hash(raw_key)).first()
    if row is None or row.expires_at <= now or row.user is None or not row.user.is_active:
        return None
    if not row.last_used_at or (now - row.last_used_at).total_seconds() > SESSION_TOUCH_SECONDS:
        row.last_used_at = now
        row.last_used_ip = request_ip_address()
        row.last_used_by = (request.headers.get('User-Agent') or '')[:120] or None
        db.session.commit()
    return row


def serialize_access_token(row, user, now=None):
    now = now or utc_now()
    return {
        'id': row.id,
        'name': row.name,
        'mask': f'{ACCESS_TOKEN_PREFIX}_…{row.last4}',
        'created_display': format_datetime_for_user(row.created_at, user),
        'expires_at': row.expires_at.isoformat() + 'Z',
        'expires_display': format_date_for_user(row.expires_at, user),
        'expired': row.expires_at <= now,
        'last_used_display': relative_time_label(row.last_used_at, now) if row.last_used_at else None,
        'last_used_ip': row.last_used_ip or '',
        'last_used_by': row.last_used_by or '',
    }


def default_language():
    code = get_system_setting(SETTING_DEFAULT_LANGUAGE)
    return code if code in LANGUAGES else None


def normalize_base_url(value):
    """Return 'scheme://host[:port][/path]' without a trailing slash, or None if invalid."""
    value = (value or '').strip().rstrip('/')
    if not value:
        return ''
    parsed = urlparse(value)
    if parsed.scheme not in ('http', 'https') or not parsed.netloc or parsed.query or parsed.fragment:
        return None
    return value


def public_base_url():
    """The address people and CI use to reach Vermicelli: the System settings value, else this request's host."""
    configured = get_system_setting(SETTING_BASE_URL)
    if configured:
        return configured
    try:
        return request.url_root.rstrip('/')
    except RuntimeError:  # outside a request
        return ''


def public_url(path=''):
    return f"{public_base_url()}/{path.lstrip('/')}" if path else public_base_url()


# --- Email --------------------------------------------------------------------------------------
# Off until an admin enters a mail server, in initial setup or in System settings → Email.
SETTING_MAIL_ENABLED = 'mail_enabled'
SETTING_MAIL_PASSWORD = 'mail_password'      # encrypted with SECRET_KEY, never sent to the browser
SETTING_MAIL_OUTAGES = 'mail_outages'
SETTING_MAIL_ATTENTION = 'mail_attention'
SETTING_MAIL_LAST_SENT = 'mail_last_sent'
SETTING_MAIL_LAST_ERROR = 'mail_last_error'
MAIL_FIELDS = ('host', 'port', 'security', 'username', 'from_address', 'from_name')  # stored as mail_<field>
DEFAULT_MAIL_FROM_NAME = 'Vermicelli'
PASSWORD_RESET_SECONDS = 3600
INVITATION_DAYS = 7
EMAIL_CONFIRMATION_HOURS = 24
PASSWORD_RESETS_PER_HOUR = 5                 # messages one account can be sent


def _secret_key_for(purpose):
    secret = str(app.secret_key or '').encode('utf-8')
    return hmac.new(secret, f'vermicelli-{purpose}-v1'.encode('utf-8'), hashlib.sha256).digest()


def protect_secret(value, purpose):
    """Encrypt a setting with SECRET_KEY: 'nonce.ciphertext.tag'."""
    key, nonce = _secret_key_for(purpose), os.urandom(16)
    ciphertext = hmac_stream_xor(value.encode('utf-8'), key, nonce)
    tag = hmac.new(key, nonce + ciphertext, hashlib.sha256).digest()
    return '.'.join(api_key_b64encode(part) for part in (nonce, ciphertext, tag))


def unprotect_secret(stored, purpose):
    """The value, or None when it was encrypted with another SECRET_KEY."""
    key = _secret_key_for(purpose)
    try:
        nonce, ciphertext, tag = (api_key_b64decode(part) for part in str(stored or '').split('.'))
        if not hmac.compare_digest(hmac.new(key, nonce + ciphertext, hashlib.sha256).digest(), tag):
            return None
        return hmac_stream_xor(ciphertext, key, nonce).decode('utf-8')
    except (TypeError, ValueError):
        return None


def mail_enabled():
    return get_system_setting(SETTING_MAIL_ENABLED) == 'on'


def mail_outages_enabled():
    return get_system_setting(SETTING_MAIL_OUTAGES, 'on') != 'off'


def mail_attention_enabled():
    return get_system_setting(SETTING_MAIL_ATTENTION, 'on') != 'off'


def mail_config():
    """The saved mail server, with the password decrypted (None when it cannot be read)."""
    config = {field: get_system_setting(f'mail_{field}', '') for field in MAIL_FIELDS}
    config['security'] = config['security'] or mailer.SECURITY_STARTTLS
    config['port'] = int(config['port'] or mailer.SECURITY_PORTS[config['security']])
    stored = get_system_setting(SETTING_MAIL_PASSWORD)
    config['password'] = unprotect_secret(stored, 'mail-password') if stored else ''
    return config


def mail_config_from_request(payload, saved=None):
    """(config, error) from a form. An empty password keeps the saved one, but only for the same server
    and username: the saved password must not travel to a server someone has just typed in."""
    def text(name):
        return str(payload.get(name) or '').strip()

    config = {
        'host': text('host').lower(), 'security': text('security') or mailer.SECURITY_STARTTLS, 'username': text('username'),
        'password': str(payload.get('password') or ''), 'from_address': text('from_address'),
        'from_name': ' '.join(text('from_name').split())[:120] or DEFAULT_MAIL_FROM_NAME,
    }
    if not mailer.is_host(config['host']):
        return None, 'Enter the mail server host, for example smtp.example.com.'
    if config['security'] not in mailer.SECURITY_PORTS:
        return None, 'Pick one of the encryption options.'
    port = text('port') or str(mailer.SECURITY_PORTS[config['security']])
    if not re.fullmatch(r'[0-9]{1,5}', port) or not 1 <= int(port) <= 65535:
        return None, 'The mail server port must be a number from 1 to 65535.'
    config['port'] = int(port)
    if not mailer.is_address(config['from_address']):
        return None, 'Enter the address messages are sent from, for example vermicelli@example.com.'
    if not config['username']:
        config['password'] = ''
    elif not config['password']:
        same = saved and all(saved[field] == config[field] for field in ('host', 'port', 'username', 'security'))
        if not (same and saved['password']):
            return None, 'Enter the mail server password.'
        config['password'] = saved['password']
    return config, None


def save_mail_config(config):
    for field in MAIL_FIELDS:
        set_system_setting(f'mail_{field}', str(config[field]))
    set_system_setting(SETTING_MAIL_PASSWORD, protect_secret(config['password'], 'mail-password') if config['password'] else '')
    set_system_setting(SETTING_MAIL_ENABLED, 'on')
    set_system_setting(SETTING_MAIL_LAST_ERROR, '')


def mail_text(language, text, **values):
    """A sentence of a message in the reader's language (static/i18n), with {name} values filled in."""
    translated = ui_translations(language).get(text, text)
    return re.sub(r'\{(\w+)\}', lambda match: str(values.get(match.group(1), match.group(0))), translated)


def _deliver_mail(config, messages):
    """Send now and remember the result for System settings → Email. Returns the error, '' when sent."""
    try:
        mailer.send(config, messages)
        error = ''
    except mailer.MailError as failure:
        error = str(failure)
        logging.getLogger(__name__).warning('Email was not sent: %s', error)
    except Exception:
        error = 'The message could not be sent. See the server log.'
        logging.getLogger(__name__).exception('Email was not sent')
    try:
        now = utc_now().isoformat()
        set_system_setting(SETTING_MAIL_LAST_ERROR, json.dumps({'at': now, 'text': error}) if error else '')
        if not error:
            set_system_setting(SETTING_MAIL_LAST_SENT, now)
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
    return error


def send_mail(build):
    """Send in the background when email is on. build(config) returns the messages."""
    if not mail_enabled():
        return False
    config = mail_config()
    messages = build(config)
    if not messages:
        return False
    if app.config.get('TESTING'):
        _deliver_mail(config, messages)
        return True

    def run():
        with app.app_context():
            _deliver_mail(config, messages)

    threading.Thread(target=run, name='vermicelli-mail', daemon=True).start()
    return True


def mail_test_message(config, to, language):
    return mailer.build_message(
        config, to, mail_text(language, 'Test message from Vermicelli'),
        [mail_text(language, 'The mail server works: Vermicelli can send messages.')])


def password_reset_available():
    """Reset links need email and the saved Vermicelli URL. The address of the request is not used: whoever
    sends the request can choose it, and could make the link lead to another site."""
    return mail_enabled() and bool(get_system_setting(SETTING_BASE_URL))


def _mail_link_signer(purpose):
    return URLSafeTimedSerializer(app.secret_key, salt=f'vermicelli-{purpose}')


def _password_reset_state(user):
    """Changes with the password or the address, so a link works once and only for the address it went to."""
    value = f'{user.id}|{user.password_hash}|{user.email or ""}'
    return hmac.new(_secret_key_for('password-reset'), value.encode('utf-8'), hashlib.sha256).hexdigest()[:32]


def password_reset_token(user):
    return _mail_link_signer('password-reset').dumps([user.id, _password_reset_state(user)])


def invitation_token(user):
    return _mail_link_signer('invitation').dumps([user.id, _password_reset_state(user)])


def email_confirmation_token(user):
    return _mail_link_signer('confirm-email').dumps([user.id, _password_reset_state(user)])


def mail_link_user(token, purpose):
    """The account a 'password-reset', 'invitation' or 'confirm-email' link belongs to, or None when it expired,
    was used or is not ours. All stop working when the password or the address changes."""
    max_age = {'invitation': INVITATION_DAYS * 86400,
               'confirm-email': EMAIL_CONFIRMATION_HOURS * 3600}.get(purpose, PASSWORD_RESET_SECONDS)
    try:
        user_id, state = _mail_link_signer(purpose).loads(token, max_age=max_age)
        user = db.session.get(User, int(user_id))
    except (BadData, TypeError, ValueError):
        return None
    if not user or not user.is_active or not hmac.compare_digest(str(state), _password_reset_state(user)):
        return None
    if purpose == 'confirm-email' and not user.email_pending_at:
        return None
    return user


def request_password_reset(login):
    """Send reset links to the active accounts with this username or address. The caller must not tell
    the visitor whether there were any."""
    login = (login or '').strip().lower()
    if not login or not password_reset_available():
        return
    users = User.query.filter(or_(func.lower(User.username) == login, func.lower(User.email) == login),
                              User.is_active.is_(True)).order_by(User.id).limit(5).all()
    hour_ago = utc_now() - timedelta(hours=1)
    recipients = []
    for user in users:
        recent = ChangeLog.query.filter(ChangeLog.entity_type == 'user', ChangeLog.entity_id == user.id,
                                        ChangeLog.action == 'reset requested', ChangeLog.created_at > hour_ago).count()
        if mailer.is_address(user.email) and recent < PASSWORD_RESETS_PER_HOUR:
            log_change('reset requested', 'user', user.id, user.username, 'Password reset link sent by email.')
            recipients.append(user)
    db.session.commit()

    def build(config):
        messages = []
        for user in recipients:
            language = user.language or default_language() or DEFAULT_LANGUAGE
            messages.append(mailer.build_message(
                config, user.email, mail_text(language, 'Set a new password for Vermicelli'),
                [mail_text(language, 'Someone asked to reset the password of the account {account}.', account=user.username),
                 mail_text(language, 'The link works once and for one hour. If it was not you, ignore this message: the password stays the same.')],
                link=(mail_text(language, 'Set a new password'), public_url(f'reset-password/{password_reset_token(user)}'))))
        return messages

    if recipients:
        send_mail(build)


def invitation_message(config, user, inviter=None):
    language = user.language or default_language() or DEFAULT_LANGUAGE
    if inviter:
        intro = mail_text(language, '{inviter} created an account for you in Vermicelli. Your username is {account}.',
                          inviter=inviter.full_name or inviter.username, account=user.username)
    else:
        intro = mail_text(language, 'An account was created for you in Vermicelli. Your username is {account}.', account=user.username)
    return mailer.build_message(
        config, user.email, mail_text(language, 'You are invited to Vermicelli'),
        [intro, mail_text(language, 'Choose a password to sign in. The link works once and for 7 days.')],
        link=(mail_text(language, 'Accept the invitation'), public_url(f'invitation/{invitation_token(user)}')))


def confirmation_message(config, user):
    language = user.language or default_language() or DEFAULT_LANGUAGE
    return mailer.build_message(
        config, user.email, mail_text(language, 'Confirm your email for Vermicelli'),
        [mail_text(language, 'The account {account} was created with this address. Confirm it and choose a password to sign in.', account=user.username),
         mail_text(language, 'The link works once and for 24 hours. If it was not you, ignore this message.')],
        link=(mail_text(language, 'Choose a password'), public_url(f'confirm-email/{email_confirmation_token(user)}')))


def account_exists_message(config, user):
    language = user.language or default_language() or DEFAULT_LANGUAGE
    return mailer.build_message(
        config, user.email, mail_text(language, 'You already have a Vermicelli account'),
        [mail_text(language, 'Someone tried to sign up with this address. It already has the account {account}: sign in with it.', account=user.username),
         mail_text(language, 'If you forgot the password, set a new one from the sign-in page. If it was not you, ignore this message.')],
        link=(mail_text(language, 'Sign in'), public_url('login')))


def invite_user(user, inviter):
    """Send the link with which a new user chooses a password. Waits for the mail server, so the admin learns
    at once when the message was not accepted. Returns the error, '' when it was sent."""
    config = mail_config()
    return _deliver_mail(config, [invitation_message(config, user, inviter)])


def send_email_confirmation(user):
    """Send the link with which a person who signed up confirms the address and chooses a password. Waits for
    the mail server. Returns the error, '' when it was sent. The caller limits how often."""
    config = mail_config()
    return _deliver_mail(config, [confirmation_message(config, user)])


def remind_of_account(user, wait=True):
    """Someone signed up with the address of this account: send what helps its owner get in. Returns the error,
    '' when it was sent. Without wait it is sent in the background."""
    build = account_exists_message
    if user_state(user) == 'invited':
        build, user.invited_at = invitation_message, utc_now()
    elif user_state(user) == 'unconfirmed':
        build, user.email_pending_at = confirmation_message, utc_now()
    db.session.commit()
    if not wait:
        send_mail(lambda config: [build(config, user)])
        return ''
    config = mail_config()
    return _deliver_mail(config, [build(config, user)])


def accounts_with_email(email, exclude_id=None):
    """An address belongs to one account. Accounts from before this rule may share one: those keep working,
    but sign in by username only."""
    email = (email or '').strip().lower()
    if not email:
        return []
    query = User.query.filter(func.lower(User.email) == email)
    if exclude_id is not None:
        query = query.filter(User.id != exclude_id)
    return query.order_by(User.id).all()


def shared_email_count():
    address = func.lower(User.email)
    return db.session.query(address).filter(func.coalesce(User.email, '') != '').group_by(address).having(func.count() > 1).count()


def user_for_login(login):
    """By username, or by the email address when exactly one account has it."""
    user = User.query.filter_by(username=login).first()
    if user or '@' not in login:
        return user
    accounts = accounts_with_email(login)
    return accounts[0] if len(accounts) == 1 else None


def email_confirmation_allowed(email, user=None):
    """Sign-up is open to anyone, so an address, and an account that keeps changing it, gets only a few of
    these messages per hour."""
    same = ChangeLog.details == f'Email confirmation link sent to {email.lower()}.'
    if user:
        same = or_(same, ChangeLog.entity_id == user.id)
    return ChangeLog.query.filter(ChangeLog.action == 'confirmation requested', ChangeLog.entity_type == 'user', same,
                                  ChangeLog.created_at > utc_now() - timedelta(hours=1)).count() < PASSWORD_RESETS_PER_HOUR


def application_mail_recipients(app_obj):
    """[(address, language)]: the application's owner, and the on-call contact when it is an address."""
    fallback = default_language() or DEFAULT_LANGUAGE
    recipients = {}
    owner = db.session.get(User, app_obj.owner_user_id) if app_obj.owner_user_id else None
    if owner and user_state(owner) == 'active' and mailer.is_address(owner.email):
        recipients[owner.email.lower()] = (owner.email, owner.language or fallback)
    contact = (app_obj.oncall_contact or '').strip()
    if mailer.is_address(contact):
        recipients.setdefault(contact.lower(), (contact, fallback))
    return list(recipients.values())


def mail_attention_items(app_obj, items):
    """Tell the owner and the on-call contact about new Needs attention items of the application."""
    if not mail_enabled() or not mail_attention_enabled():
        return False
    recipients = application_mail_recipients(app_obj)

    def sentence(item, language):
        values = {key: item.get(key) for key in ('version', 'latest', 'deployment', 'from', 'to')}
        values.update(commit=item.get('commit_short'), released=item.get('released_commit_short'),
                      environment=mail_text(language, item.get('environment') or ''))
        if item['type'] == 'unverified':
            text = ('{version} was deployed, but no deployment that runs it passes its health check.' if item['status'] == 'failing'
                    else '{version} was released, but no deployment reports it yet. Check whether the deploy job ran.')
        elif item['type'] == 'commit':
            text = '{deployment} ({environment}) runs {version} built from commit {commit}, but it was released from {released}.'
        elif item['type'] == 'behind':
            text = '{deployment} ({environment}) still runs {from}, but {to} is already released.'
        elif item.get('withdrawn'):
            text = '{deployment} ({environment}) runs {version}, which was withdrawn.'
        else:
            text = '{deployment} ({environment}) runs {version}, which was never released. The latest release is {latest}.'
        return mail_text(language, text, **values)

    def build(config):
        messages = []
        for address, language in recipients:
            url = public_url(f'application/{app_obj.id}') if get_system_setting(SETTING_BASE_URL) else ''
            messages.append(mailer.build_message(
                config, address, mail_text(language, '{app} needs attention', app=app_obj.name),
                [sentence(item, language) for item in items],
                link=(mail_text(language, 'Open in Vermicelli'), url) if url else None,
                footer=mail_text(language, 'You get this message as the owner or the on-call contact of {app}.', app=app_obj.name)))
        return messages

    return send_mail(build)


def mail_backup_failure(error):
    """Tell every admin that the scheduled backup was not made."""
    if not mail_enabled():
        return False
    fallback = default_language() or DEFAULT_LANGUAGE
    admins = {user.email.lower(): (user.email, user.language or fallback)
              for user in User.query.filter_by(platform_role=PLATFORM_ADMIN).order_by(User.id)
              if user_state(user) == 'active' and mailer.is_address(user.email)}

    def build(config):
        return [mailer.build_message(
            config, address, mail_text(language, 'Vermicelli could not make a backup'),
            [mail_text(language, 'The scheduled backup failed. Vermicelli tries again every hour.'), mail_text(language, error)],
            link=(mail_text(language, 'Open in Vermicelli'), public_url()) if get_system_setting(SETTING_BASE_URL) else None,
            footer=mail_text(language, 'You get this message as an admin of Vermicelli.')) for address, language in admins.values()]

    return send_mail(build)


def mail_deployment_health(deployment, recovered):
    """Tell the application's owner, and the on-call contact when it is an address, that a deployment went
    down or came back."""
    if not mail_enabled() or not mail_outages_enabled():
        return False
    app_obj = deployment.application
    recipients = application_mail_recipients(app_obj)

    def build(config):
        messages = []
        for address, language in recipients:
            values = {'app': app_obj.name, 'deployment': deployment.name,
                      'environment': mail_text(language, deployment_type_label(deployment.deployment_type))}
            if recovered:
                subject = mail_text(language, '{app}: {deployment} is healthy again', **values)
                lines = [mail_text(language, 'The deployment {deployment} ({environment}) of {app} passes its health check again.', **values)]
            else:
                subject = mail_text(language, '{app}: {deployment} is down', **values)
                lines = [mail_text(language, 'The deployment {deployment} ({environment}) of {app} failed its health check.', **values)]
                if deployment.last_error:
                    lines.append(deployment.last_error)
            lines.append(deployment.base_url)
            url = public_url(f'application/{app_obj.id}') if get_system_setting(SETTING_BASE_URL) else ''
            messages.append(mailer.build_message(
                config, address, subject, lines, link=(mail_text(language, 'Open in Vermicelli'), url) if url else None,
                footer=mail_text(language, 'You get this message as the owner or the on-call contact of {app}.', **values)))
        return messages

    return send_mail(build)


LANGUAGES = {'en': 'English', 'es': 'Español', 'ru': 'Русский'}
DEFAULT_LANGUAGE = 'en'
LANGUAGE_COOKIE = 'vm_lang'
START_PAGES = {'overview': 'Overview', 'applications': 'Applications', 'projects': 'Projects'}
DEFAULT_START_PAGE = 'overview'
TABLE_DENSITIES = {'normal': 'Normal', 'compact': 'Compact'}
DEFAULT_TABLE_DENSITY = 'normal'
# Overview cards a user can switch off, in page order.
OVERVIEW_MODULES = {
    'stats': 'Summary numbers',
    'my_apps': 'My applications',
    'feed': 'Activity',
    'attention': 'Needs attention',
    'drift': 'Pipeline',
    'lead_time': 'Time to production',
    'heatmap': 'Release activity',
}


def ui_language_for(user=None):
    """The user's saved language, else the language cookie, else the browser's Accept-Language."""
    if user is not None and user.language in LANGUAGES:
        return user.language
    try:
        cookie = request.cookies.get(LANGUAGE_COOKIE)
        if cookie in LANGUAGES:
            return cookie
        instance_default = default_language()
        if instance_default:
            return instance_default
        return request.accept_languages.best_match(list(LANGUAGES), default=DEFAULT_LANGUAGE)
    except RuntimeError:
        return DEFAULT_LANGUAGE


_TRANSLATION_CACHE = {}


def ui_translations(language):
    """English → language dictionary from static/i18n/<language>.json (reloaded when the file changes)."""
    if language not in LANGUAGES or language == DEFAULT_LANGUAGE:
        return {}
    path = BASE_DIR / 'static' / 'i18n' / f'{language}.json'
    try:
        mtime = path.stat().st_mtime
    except OSError:
        return {}
    cached = _TRANSLATION_CACHE.get(language)
    if cached and cached[0] == mtime:
        return cached[1]
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        logging.exception('Could not read translations for %s', language)
        return {}
    data = {key: value for key, value in data.items() if isinstance(value, str) and value and not key.startswith('_')}
    _TRANSLATION_CACHE[language] = (mtime, data)
    return data


def user_start_page(user):
    page = getattr(user, 'start_page', None)
    return page if page in START_PAGES else DEFAULT_START_PAGE


def user_overview_hidden(user):
    stored = getattr(user, 'overview_hidden', None) or ''
    return [key for key in OVERVIEW_MODULES if key in stored.split(',')]


def normalize_overview_hidden(value):
    """A list of module keys from the API; unknown keys raise ValueError."""
    if not isinstance(value, list) or any(not isinstance(item, str) for item in value):
        raise ValueError('overview_hidden must be a list of module names.')
    unknown = [item for item in value if item not in OVERVIEW_MODULES]
    if unknown:
        raise ValueError(f'Unknown overview module: {unknown[0]}.')
    return [key for key in OVERVIEW_MODULES if key in value]


def user_table_density(user):
    density = getattr(user, 'table_density', None)
    return density if density in TABLE_DENSITIES else DEFAULT_TABLE_DENSITY


@app.context_processor
def inject_public_base_url():
    user = None
    try:
        if session.get('user_id'):
            user = get_current_user()
    except (RuntimeError, SQLAlchemyError):
        db.session.rollback()
    return {
        'vermicelli_url': public_base_url(),
        'docs_url': get_system_setting(SETTING_BASE_URL) or EXAMPLE_BASE_URL,
        'app_version': APP_VERSION,
        'website_url': WEBSITE_URL,
        'docker_hub_url': DOCKER_HUB_URL,
        'ui_language': ui_language_for(user),
        'ui_languages': LANGUAGES,
        'avatar_colors': AVATAR_COLORS,
        'avatar_color': user_avatar_color(user),
        'avatar_letters': AVATAR_LETTERS,
        'avatar_text': user_avatar_text(user),
        'ui_translations': ui_translations,
        'table_density': user_table_density(user),
        'git_providers': enabled_git_providers(),
        'git_provider_labels': GIT_PROVIDERS,
    }


def log_change(action, entity_type, entity_id=None, entity_name='', details='', actor=None):
    actor = actor if actor is not None else get_current_user()
    db.session.add(ChangeLog(
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        entity_name=str(entity_name or '')[:255],
        details=str(details or ''),
        actor_user_id=actor.id if actor else None,
        actor_username=actor.username if actor else 'system',
    ))


def serialize_change_log(entry, display_user=None):
    return {
        'id': entry.id,
        'action': entry.action,
        'entity_type': entry.entity_type,
        'entity_id': entry.entity_id,
        'entity_name': entry.entity_name or '',
        'details': entry.details or '',
        'actor_username': entry.actor_username or 'system',
        'created_at': entry.created_at.isoformat() if entry.created_at else None,
        'created_at_display': format_datetime_for_user(entry.created_at, display_user) if entry.created_at else 'N/A',
    }


def touch_project(project):
    if project is not None:
        project.updated_at = utc_now()


def touch_projects(projects):
    for project in projects or []:
        touch_project(project)

### Helper: basic URL validation
def is_valid_url(url: str) -> bool:
    """
    Allows empty or None as 'valid' if optional,
    otherwise checks if it starts with http:// or https://
    """
    if not url:
        return True  # if we want to allow empty
    pattern = r'^https?://'
    return bool(re.match(pattern, url.strip()))


FEEDBACK_REPOSITORY = 'namig7/vermicelli'
FEEDBACK_KINDS = {'bug': 'Bug', 'idea': 'Idea', 'question': 'Question'}


def feedback_token():
    """A GitHub token that lets this installation file feedback as an issue directly. Optional: set
    VERMICELLI_FEEDBACK_TOKEN (a classic token with the public_repo scope; issues are filed under its
    owner's account). Without it the feedback form opens a prefilled issue on GitHub."""
    return (os.environ.get('VERMICELLI_FEEDBACK_TOKEN') or '').strip()


def create_feedback_issue(kind, summary, details):
    """File one GitHub issue and return its URL. Raises ValueError for bad input, RuntimeError when
    GitHub refuses or cannot be reached."""
    kind = kind if kind in FEEDBACK_KINDS else 'bug'
    summary = (summary or '').strip()
    if not summary:
        raise ValueError('Write a short summary.')
    if len(summary) > 120 or len(details or '') > 8000:
        raise ValueError('The feedback is too long.')
    token = feedback_token()
    if not token:
        raise RuntimeError('Direct feedback is not set up on this server.')
    payload = json.dumps({
        'title': f'{FEEDBACK_KINDS[kind]}: {summary}',
        'body': ((details or '').strip() + '\n\n---\nSent from the feedback form in Vermicelli.').strip(),
    }).encode('utf-8')
    request_obj = Request(
        f'https://api.github.com/repos/{FEEDBACK_REPOSITORY}/issues',
        data=payload,
        method='POST',
        headers={
            'Accept': 'application/vnd.github+json',
            'Authorization': f'Bearer {token}',
            'Content-Type': 'application/json',
            'User-Agent': 'Vermicelli feedback',
            'X-GitHub-Api-Version': '2022-11-28',
        },
    )
    try:
        with urlopen(request_obj, timeout=10) as response:
            return json.loads(response.read().decode('utf-8')).get('html_url') or ''
    except (HTTPError, URLError, TimeoutError, ValueError) as error:
        raise RuntimeError('GitHub did not accept the feedback. Try again later or use the link instead.') from error


def repository_build_status_label(build_status):
    labels = {
        'success': 'Passing',
        'failure': 'Failing',
        'error': 'Error',
        'pending': 'Pending',
        'cancelled': 'Cancelled',
        'none': 'No build',
        'unknown': 'Unknown',
    }
    return labels.get(build_status or 'unknown', str(build_status).replace('_', ' ').title())


def sync_application_repository_branches(app_obj):
    """Read the linked repository and store its branches. Returns (ok, error text)."""
    if not app_obj.link:
        app_obj.repository_branches.clear()
        return True, None

    stored = {branch.branch_name: branch for branch in app_obj.repository_branches}
    known = {
        name: {key: getattr(branch, key) for key in ('commit_sha', 'commit_note', 'last_commit_at', 'build_status')}
        for name, branch in stored.items()
    }
    try:
        branches = fetch_branches(app_obj.link, known)
    except RepositoryError as error:
        logging.warning("Could not fetch repository metadata for application %s: %s", app_obj.id, error)
        return False, str(error)

    # Reading takes seconds: another tab or the hourly sync may have stored the same branches meanwhile.
    if app_obj.id and app_obj in db.session and app_obj not in db.session.new:
        db.session.refresh(app_obj, ['repository_branches'])
        stored = {branch.branch_name: branch for branch in app_obj.repository_branches}
    checked_at = utc_now()
    for values in branches:
        branch = stored.pop(values['branch_name'], None)
        if branch is None:
            branch = ApplicationRepositoryBranch(branch_name=values['branch_name'])
            app_obj.repository_branches.append(branch)
        for key, value in values.items():
            setattr(branch, key, value)
        branch.last_checked_at = checked_at
    for branch in stored.values():
        app_obj.repository_branches.remove(branch)
    return True, None


def serialize_repository_branch(branch, user=None):
    return {
        'provider': branch.provider,
        'branch_name': branch.branch_name,
        'branch_url': branch.branch_url or '',
        'commit_sha': branch.commit_sha or '',
        'short_commit_sha': (branch.commit_sha or '')[:12],
        'commit_note': commit_title(branch.commit_note),
        'full_commit_note': branch.commit_note or '',
        'last_commit_at': branch.last_commit_at.isoformat() if branch.last_commit_at else None,
        'last_commit_display': format_datetime_for_user(branch.last_commit_at, user) if branch.last_commit_at else 'N/A',
        'branch_status': branch.branch_status or 'active',
        'build_status': branch.build_status or 'unknown',
        'build_status_label': repository_build_status_label(branch.build_status),
        'is_default': bool(branch.is_default),
        'last_checked_at': branch.last_checked_at.isoformat() if branch.last_checked_at else None,
        'last_checked_display': format_datetime_for_user(branch.last_checked_at, user) if branch.last_checked_at else 'N/A',
    }


def deployment_type_label(deployment_type):
    labels = {
        'development': 'Development',
        'testing': 'Testing',
        'staging': 'Staging',
        'production': 'Production',
        'other': 'Other',
    }
    return labels.get(normalize_deployment_type(deployment_type), labels['other'])


def normalize_deployment_type(deployment_type):
    value = str(deployment_type or '').strip().lower()
    value = DEPLOYMENT_TYPE_ALIASES.get(value, value)
    return value if value in DEPLOYMENT_TYPES else 'other'


def normalize_deployment_url(url):
    return (url or '').strip().rstrip('/')


def deployment_check_url(base_url, path=''):
    base = normalize_deployment_url(base_url)
    if not path:
        return base
    return f'{base}/{path.lstrip("/")}'


def truncate_deployment_response(value, limit=6000):
    value = value or ''
    if len(value) <= limit:
        return value
    return value[:limit] + '\n... response truncated ...'


def parse_deployment_json(value):
    try:
        return json.loads(value) if value else None
    except json.JSONDecodeError:
        return None


def deployment_health_status(status_code, response_text):
    parsed = parse_deployment_json(response_text)
    if isinstance(parsed, dict):
        status_value = str(parsed.get('status') or parsed.get('health') or '').lower()
        if status_value in ('ok', 'healthy', 'up', 'pass', 'passing'):
            return 'healthy'
        if status_value:
            return 'unhealthy'
    if status_code and 200 <= status_code < 300:
        return 'reachable'
    return 'unhealthy'


def deployment_type_from_version_response(response_text, current_type):
    # A type chosen by hand wins; /version only fills in deployments left on "Auto-detect" ('other').
    if current_type and current_type != 'other':
        return current_type
    parsed = parse_deployment_json(response_text)
    if isinstance(parsed, dict):
        candidate = (
            parsed.get('environment')
            or parsed.get('deployment_type')
            or parsed.get('deploymentType')
            or parsed.get('type')
        )
        normalized = normalize_deployment_type(str(candidate or '').strip().lower())
        if normalized != 'other':
            return normalized
    return current_type or 'other'


CHECK_TIMEOUT = 8            # seconds per request
CHECK_CONFIRM_DELAY = 3      # seconds before a failed deployment is checked once more
# /health answers that mean "there is no health endpoint", not "the service is down".
HEALTH_ENDPOINT_MISSING = (404, 405, 501)


def fetch_deployment_endpoint(url):
    request_obj = Request(url, headers={'User-Agent': 'Vermicelli deployment check'})
    try:
        with urlopen(request_obj, timeout=CHECK_TIMEOUT) as response:
            body = response.read(65536).decode('utf-8', errors='replace')
            return response.getcode(), truncate_deployment_response(body), None
    except HTTPError as error:
        body = error.read(65536).decode('utf-8', errors='replace')
        return error.code, truncate_deployment_response(body), None
    except (URLError, TimeoutError, ValueError, OSError) as error:
        return None, '', describe_fetch_error(error)


def describe_fetch_error(error):
    """A short reason a request failed, for people: timeout, refused, unknown host, TLS."""
    reason = getattr(error, 'reason', error)
    text = str(reason)
    lowered = text.lower()
    if isinstance(reason, TimeoutError) or 'timed out' in lowered:
        return f'Timed out after {CHECK_TIMEOUT} s'
    if isinstance(reason, ConnectionRefusedError) or 'refused' in lowered:
        return 'Connection refused'
    if 'name or service not known' in lowered or 'nodename nor servname' in lowered or 'getaddrinfo' in lowered or 'no address associated' in lowered:
        return 'Host not found'
    if 'certificate' in lowered or 'ssl' in lowered:
        return f'TLS error: {text}'[:200]
    return text[:200] or error.__class__.__name__


def probe_deployment_once(base_url):
    """Request the base URL, /version and /health. Network only, no database: safe in a thread.
    When the base URL cannot be reached at all, the other two are not requested."""
    results = {}
    for key, path in (('base', ''), ('version', 'version'), ('health', 'health')):
        url = deployment_check_url(base_url, path)
        base = results.get('base')
        if key != 'base' and base and base['error'] and base['status_code'] is None:
            results[key] = {'url': url, 'status_code': None, 'response': '', 'error': base['error'], 'ms': None, 'skipped': True}
            continue
        started = time.monotonic()
        status_code, response_text, error = fetch_deployment_endpoint(url)
        results[key] = {'url': url, 'status_code': status_code, 'response': response_text, 'error': error,
                        'ms': int((time.monotonic() - started) * 1000), 'skipped': False}
    return results


def probe_health(results):
    """healthy, reachable or unhealthy, from one probe. A deployment without a /health endpoint
    is judged by its base URL instead of being reported as down."""
    health = results['health']
    if health['status_code'] in HEALTH_ENDPOINT_MISSING and not isinstance(parse_deployment_json(health['response']), dict):
        base = results['base']
        return 'reachable' if base['status_code'] and 200 <= base['status_code'] < 400 else 'unhealthy'
    return deployment_health_status(health['status_code'], health['response'] or health['error'] or '')


def probe_problem(results, health):
    """Why a probe failed, in words; None when it passed."""
    if health != 'unhealthy':
        return None
    for key, label in (('base', 'Base URL'), ('health', 'Health')):
        result = results[key]
        if result['error']:
            return f'{label}: {result["error"]}'
    status = results['health']['status_code']
    if status and status not in HEALTH_ENDPOINT_MISSING:
        parsed = parse_deployment_json(results['health']['response'])
        said = str(parsed.get('status') or parsed.get('health') or '') if isinstance(parsed, dict) else ''
        return f'Health returned HTTP {status}' + (f' ({said})' if said else '')
    return f'Base URL returned HTTP {results["base"]["status_code"]}'


def probe_deployment(base_url, confirm=True):
    """One check of a deployment. A failure is checked again after CHECK_CONFIRM_DELAY seconds,
    so one dropped request does not mark it down or send a webhook. Returns (results, health)."""
    results = probe_deployment_once(base_url)
    health = probe_health(results)
    if health == 'unhealthy' and confirm:
        delay = 0 if app.config.get('TESTING') else CHECK_CONFIRM_DELAY
        if delay:
            time.sleep(delay)
        results = probe_deployment_once(base_url)
        health = probe_health(results)
    return results, health


def check_application_deployment(deployment, probe=None):
    """Check a deployment and store the result; probe is a (results, health) pair from
    probe_deployment when the network part already ran (scheduled checks run it in threads)."""
    checked_at = utc_now()
    results, health = probe or probe_deployment(deployment.base_url)
    errors = [f'{key}: {result["error"]}' for key, result in results.items() if result['error'] and not result.get('skipped')]

    deployment.base_status_code = results['base']['status_code']
    deployment.base_response = results['base']['response'] or results['base']['error'] or ''
    deployment.version_status_code = results['version']['status_code']
    deployment.version_response = results['version']['response'] or results['version']['error'] or ''
    deployment.health_status_code = results['health']['status_code']
    deployment.health_response = results['health']['response'] or results['health']['error'] or ''
    deployment.response_ms = results['base']['ms']
    deployment.last_error = (probe_problem(results, health) or '')[:255] or None
    previous_health = deployment.health_status
    deployment.health_status = health
    if deployment.application:
        if health == 'unhealthy' and previous_health != 'unhealthy':
            notify_health_failure(deployment)
        elif health in ('healthy', 'reachable') and previous_health == 'unhealthy':
            notify_health_recovery(deployment)
    deployment.deployment_type = deployment_type_from_version_response(
        deployment.version_response,
        deployment.deployment_type,
    )
    deployment.last_checked_at = checked_at
    record_deployment_version(deployment, checked_at)
    reported = reported_deployment_version(deployment.version_response)
    if health in VERIFIED_HEALTH:
        mark_release_verified(deployment, reported, checked_at)
    if deployment.id:
        db.session.add(DeploymentCheck(
            deployment_id=deployment.id, checked_at=checked_at, response_ms=deployment.response_ms,
            health_status=deployment.health_status or 'unknown', version=(reported or '')[:64] or None,
            commit_sha=reported_deployment_commit(deployment.version_response) if reported else None,
            error=deployment.last_error if health == 'unhealthy' else None,
        ))
    return not errors, '; '.join(errors) if errors else None


# --- Scheduled deployment checks ------------------------------------------------------------
SETTING_CHECK_INTERVAL = 'deployment_check_interval'
DEFAULT_CHECK_INTERVAL = 15          # minutes; 0 turns scheduled checks off
CHECK_INTERVAL_CHOICES = (0, 1, 5, 15, 30, 60, 180, 720, 1440)
SETTING_CHECKS_LAST_RUN = 'deployment_checks_last_run'
CHECK_HISTORY_DAYS = 90
CHECK_WORKERS = 8                    # deployments checked at the same time
_scheduler_started = False
_scheduler_lock = threading.Lock()


def deployment_check_interval():
    try:
        value = int(get_system_setting(SETTING_CHECK_INTERVAL, DEFAULT_CHECK_INTERVAL))
    except (TypeError, ValueError):
        value = DEFAULT_CHECK_INTERVAL
    return value if value in CHECK_INTERVAL_CHOICES else DEFAULT_CHECK_INTERVAL


def normalize_check_interval(value):
    """A deployment's own interval from user input: None for the default, else one of the choices. Raises ValueError."""
    if value in (None, '', 'default'):
        return None
    minutes = int(value)
    if minutes not in CHECK_INTERVAL_CHOICES:
        raise ValueError(minutes)
    return minutes


def effective_check_interval(deployment, default=None):
    default = deployment_check_interval() if default is None else default
    return default if deployment.check_interval is None else deployment.check_interval


def run_scheduled_checks(now=None, force=False):
    """Check every deployment that is due, each on its own interval or the instance default. Several
    workers may call this: the last-run marker lets only one of them run per tick (the shortest interval
    in use). Returns how many were checked."""
    now = now or utc_now()
    default = deployment_check_interval()
    in_use = {default} | {row[0] for row in db.session.query(ApplicationDeployment.check_interval).filter(ApplicationDeployment.check_interval.isnot(None)).distinct()}
    active = [minutes for minutes in in_use if minutes]
    if not active and not force:
        return 0
    tick = min(active) if active else DEFAULT_CHECK_INTERVAL
    last_run = get_system_setting(SETTING_CHECKS_LAST_RUN)
    if last_run and not force:
        try:
            if now - datetime.fromisoformat(last_run) < timedelta(minutes=tick) * 0.9:
                return 0
        except ValueError:
            pass
    set_system_setting(SETTING_CHECKS_LAST_RUN, now.isoformat())
    db.session.commit()
    deployments = []
    for deployment in ApplicationDeployment.query.all():
        if force:
            deployments.append(deployment)
            continue
        minutes = effective_check_interval(deployment, default)
        if not minutes:
            continue
        if deployment.last_checked_at is None or deployment.last_checked_at < now - timedelta(minutes=minutes) * 0.9:
            deployments.append(deployment)
    # The requests run in parallel (a slow or unreachable deployment no longer holds up the rest);
    # the results are stored one by one, because the database session belongs to this thread.
    probes = {}
    if deployments:
        from concurrent.futures import ThreadPoolExecutor
        targets = [(deployment.id, deployment.base_url) for deployment in deployments]
        with ThreadPoolExecutor(max_workers=min(CHECK_WORKERS, len(targets))) as pool:
            futures = {deployment_id: pool.submit(probe_deployment, base_url) for deployment_id, base_url in targets}
        for deployment_id, future in futures.items():
            try:
                probes[deployment_id] = future.result()
            except Exception:
                logging.getLogger(__name__).exception('Scheduled check of deployment %s failed', deployment_id)
    for deployment in deployments:
        try:
            check_application_deployment(deployment, probe=probes.get(deployment.id))
            db.session.commit()
        except Exception:  # one broken deployment must not stop the rest
            db.session.rollback()
            logging.getLogger(__name__).exception('Scheduled check of deployment %s failed', deployment.id)
    DeploymentCheck.query.filter(DeploymentCheck.checked_at < now - timedelta(days=CHECK_HISTORY_DAYS)).delete(synchronize_session=False)
    db.session.commit()
    return len(deployments)


# --- Checks while CI waits for a release ------------------------------------------------------
# CI polls release_status. Until the release is verified, each poll also checks the deployments, so the
# answer does not have to wait for the next scheduled check.
AWAITED_CHECK_SECONDS = 10           # an application is checked at most this often (per worker)
AWAITED_CHECK_WAIT = 3               # seconds a poll waits for the result; a slower one is in the next poll
_awaited_checks = {}
_awaited_checks_lock = threading.Lock()


def check_awaited_release(app_id, version_number, environment=None):
    """Look for a release on the deployments of an application. Only a passed check that shows this release
    is stored: a deployment is often down for a moment while it is being updated, and that must not lower its
    uptime or send an alert. Problems are left to the scheduled checks. Returns how many were stored."""
    from concurrent.futures import ThreadPoolExecutor
    wanted = normalize_release_number(version_number)
    default = deployment_check_interval()
    targets = [(d.id, d.base_url) for d in ApplicationDeployment.query.filter_by(application_id=app_id)
               if (d.base_url or '').strip() and effective_check_interval(d, default)      # 0: only manual checks
               and (not environment or normalize_deployment_type(d.deployment_type) == environment)]
    db.session.rollback()       # no open transaction during the requests
    if not targets:
        return 0
    with ThreadPoolExecutor(max_workers=min(CHECK_WORKERS, len(targets))) as pool:
        probes = list(pool.map(lambda target: probe_deployment(target[1], confirm=False), targets))
    stored = 0
    for (deployment_id, _url), (results, health) in zip(targets, probes):
        answer = results['version']['response']
        if health not in VERIFIED_HEALTH or normalize_release_number(reported_deployment_version(answer)) != wanted:
            continue
        deployment = db.session.get(ApplicationDeployment, deployment_id)
        if deployment is None or (deployment.health_status == health
                                  and normalize_release_number(reported_deployment_version(deployment.version_response)) == wanted
                                  and reported_deployment_commit(deployment.version_response) == reported_deployment_commit(answer)):
            continue            # removed meanwhile, or already known
        check_application_deployment(deployment, probe=(results, health))
        db.session.commit()
        stored += 1
    return stored


def request_awaited_release_check(app_id, version_number, environment=None):
    """Start check_awaited_release in the background and give it a moment to finish."""
    if app.config.get('TESTING'):
        return check_awaited_release(app_id, version_number, environment)
    now = time.monotonic()
    with _awaited_checks_lock:
        if now - _awaited_checks.get((app_id, environment), -AWAITED_CHECK_SECONDS) < AWAITED_CHECK_SECONDS:
            return None
        _awaited_checks[(app_id, environment)] = now

    def run():
        with app.app_context():
            try:
                check_awaited_release(app_id, version_number, environment)
            except Exception:
                db.session.rollback()
                logging.getLogger(__name__).exception('Check of application %s for release %s failed', app_id, version_number)

    db.session.rollback()       # the caller reads the stored result in a new transaction
    thread = threading.Thread(target=run, name='awaited-release-check', daemon=True)
    thread.start()
    thread.join(AWAITED_CHECK_WAIT)
    return None


# --- Scheduled repository sync ----------------------------------------------------------------
SETTING_REPOSITORY_SYNC_LAST_RUN = 'repository_sync_last_run'
DEFAULT_REPOSITORY_SYNC_MINUTES = 60


def repository_sync_minutes():
    """VERMICELLI_REPOSITORY_SYNC: minutes between syncs, 0 turns them off."""
    try:
        return max(0, int(os.environ.get('VERMICELLI_REPOSITORY_SYNC', '').strip() or DEFAULT_REPOSITORY_SYNC_MINUTES))
    except ValueError:
        return DEFAULT_REPOSITORY_SYNC_MINUTES


def run_scheduled_repository_sync(now=None):
    """Refresh the branches of every linked repository that was not read within the interval.
    Returns how many were refreshed."""
    now = now or utc_now()
    minutes = repository_sync_minutes()
    if not minutes:
        return 0
    due_before = now - timedelta(minutes=minutes) * 0.9
    last_run = get_system_setting(SETTING_REPOSITORY_SYNC_LAST_RUN)
    if last_run:
        try:
            if datetime.fromisoformat(last_run) > due_before:
                return 0
        except ValueError:
            pass
    set_system_setting(SETTING_REPOSITORY_SYNC_LAST_RUN, now.isoformat())
    db.session.commit()
    fresh = {row[0] for row in db.session.query(ApplicationRepositoryBranch.application_id)
             .filter(ApplicationRepositoryBranch.last_checked_at > due_before).distinct()}
    ids = [row[0] for row in db.session.query(Application.id).filter(Application.link.isnot(None), Application.link != '')]
    refreshed = 0
    for application_id in ids:
        if application_id in fresh:
            continue
        try:
            app_obj = db.session.get(Application, application_id)
            if app_obj is not None and sync_application_repository_branches(app_obj)[0]:
                db.session.commit()
                refreshed += 1
            else:
                db.session.rollback()
        except Exception:  # one repository must not stop the rest
            db.session.rollback()
            logging.getLogger(__name__).exception('Scheduled sync of the repository of application %s failed', application_id)
    return refreshed


_scheduler_lock_handle = None


def holds_scheduler_lock():
    """True when this process runs the scheduled checks for the installation: it holds an
    exclusive lock on instance/.scheduler.lock for as long as it lives."""
    global _scheduler_lock_handle
    if _scheduler_lock_handle is not None:
        return True
    try:
        import fcntl
    except ImportError:
        return True
    try:
        lock_dir = Path(app.instance_path)
        lock_dir.mkdir(parents=True, exist_ok=True)
        handle = open(lock_dir / '.scheduler.lock', 'a+')
    except OSError:
        return True
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        handle.close()
        return False
    _scheduler_lock_handle = handle
    return True


def start_check_scheduler():
    """Run scheduled checks in a background thread of this process (once). Off in tests and
    when VERMICELLI_SCHEDULER=0, for example when cron runs scripts/check_deployments.py instead."""
    global _scheduler_started
    if app.config.get('TESTING') or os.environ.get('VERMICELLI_SCHEDULER', '1').strip() == '0':
        return False
    with _scheduler_lock:
        if _scheduler_started:
            return False
        _scheduler_started = True

    def loop(job):
        time.sleep(20)
        while True:
            try:
                # Every gunicorn worker starts this thread; only the one holding the lock checks,
                # so a deployment is checked once a minute, not once per worker. If that worker
                # exits, another takes the lock on its next round.
                if holds_scheduler_lock():
                    with app.app_context():
                        job()
            except Exception:
                logging.getLogger(__name__).exception('Scheduled job %s failed', job.__name__)
            finally:
                try:
                    with app.app_context():
                        db.session.remove()
                except Exception:
                    pass
            # Short naps: a deployment checked every minute is not left waiting most of another
            # minute; run_scheduled_checks does nothing until something is due.
            time.sleep(20)

    # Separate threads, so a slow Git server, webhook or backup never delays the deployment checks.
    threading.Thread(target=loop, args=(run_scheduled_checks,), name='vermicelli-checks', daemon=True).start()
    threading.Thread(target=loop, args=(run_scheduled_repository_sync,), name='vermicelli-repositories', daemon=True).start()
    threading.Thread(target=loop, args=(run_scheduled_alerts,), name='vermicelli-alerts', daemon=True).start()
    threading.Thread(target=loop, args=(run_scheduled_backup,), name='vermicelli-backups', daemon=True).start()
    return True


@app.before_request
def ensure_check_scheduler():
    if not _scheduler_started:
        start_check_scheduler()


def record_deployment_version(deployment, observed_at=None):
    """Store the first time a deployment reports a version, so promotion time can be measured."""
    version = reported_deployment_version(deployment.version_response)
    if not version or not deployment.application_id or not deployment.id:
        return None
    version = version[:64]
    exists = DeploymentVersionEvent.query.filter_by(deployment_id=deployment.id, version=version).first()
    if exists:
        return exists
    event = DeploymentVersionEvent(
        deployment_id=deployment.id,
        application_id=deployment.application_id,
        deployment_type=normalize_deployment_type(deployment.deployment_type),
        version=version,
        observed_at=observed_at or utc_now(),
    )
    db.session.add(event)
    return event


# --- Release verification -------------------------------------------------------------------
# A release counts as verified once a deployment that passes its health check reports it.
# When CI sent the commit and the deployment reports one, both must match: the same number built from
# other code does not verify the release. A deployment that reports no commit is judged by the number.
# CI can bump the version and then wait for that (GET /app/<id>/release_status, update.sh --wait-verified).
VERIFIED_HEALTH = ('healthy', 'reachable')
SETTING_ROLLOUT_WINDOW = 'rollout_alert_minutes'
DEFAULT_ROLLOUT_WINDOW = 60       # minutes a release may take to reach the deployments before it needs attention
ROLLOUT_WINDOW_CHOICES = (15, 30, 60, 120, 360, 1440, 4320)


def rollout_window_minutes():
    try:
        value = int(get_system_setting(SETTING_ROLLOUT_WINDOW, DEFAULT_ROLLOUT_WINDOW))
    except (TypeError, ValueError):
        value = DEFAULT_ROLLOUT_WINDOW
    return value if value in ROLLOUT_WINDOW_CHOICES else DEFAULT_ROLLOUT_WINDOW

RELEASE_STATUS_LABELS = {
    'verified': 'Verified',
    'pending': 'Waiting for a deployment',
    'failing': 'Deployed, failing checks',
    'mismatch': 'Deployed from another commit',
    'overdue': 'Not deployed',
    'skipped': 'Never deployed',
    'untracked': 'Before monitoring',
    'unmonitored': 'No deployments to verify',
    'withdrawn': 'Withdrawn',
}


def naive_utc(value):
    if value is not None and value.tzinfo is not None:
        return value.astimezone(timezone.utc).replace(tzinfo=None)
    return value


def normalize_release_number(value):
    value = (value or '').strip()
    if value[:1] in ('v', 'V'):
        value = value[1:]
    return value.lower()


def deployment_place_label(deployment):
    environment = deployment_type_label(normalize_deployment_type(deployment.deployment_type))
    return f'{environment} · {deployment.name}'[:160]


def mark_release_verified(deployment, reported_version, checked_at=None):
    """Mark the application's release verified the first time a healthy deployment reports it. A release
    verified by its number alone is confirmed later, once a deployment also reports its commit."""
    wanted = normalize_release_number(reported_version)
    if not wanted or not deployment.application_id:
        return []
    reported_commit = reported_deployment_commit(deployment.version_response)
    open_releases = Version.verified_at.is_(None)
    if reported_commit:
        open_releases = db.or_(open_releases, db.and_(Version.commit_sha.isnot(None), Version.verified_commit.isnot(True)))
    marked = []
    for version in Version.query.filter(Version.application_id == deployment.application_id, open_releases).all():
        if normalize_release_number(version.number) != wanted:
            continue
        check = commit_check(version.commit_sha, reported_commit)
        if check == 'mismatch' or (version.verified_at and check != 'match'):
            continue
        version.verified_at = checked_at or utc_now()
        version.verified_in = deployment_place_label(deployment)
        version.verified_commit = check == 'match'
        marked.append(version)
    return marked


def release_histories(app_ids):
    """application id -> what its deployments reported so far, read once for all the applications:
    deployments by id, the first time each version was seen, the healthy checks grouped by version and
    commit, and since when anything is known."""
    histories = {app_id: {'deployments': {}, 'events': [], 'checks': [], 'since': None} for app_id in app_ids}
    if not histories:
        return histories
    home = {}
    for deployment in ApplicationDeployment.query.filter(ApplicationDeployment.application_id.in_(tuple(histories))).all():
        home[deployment.id] = histories[deployment.application_id]
        home[deployment.id]['deployments'][deployment.id] = deployment
    if not home:
        return histories

    def known_since(history, moment):
        moment = naive_utc(moment)
        history['since'] = min(history['since'], moment) if history['since'] else moment

    for event in DeploymentVersionEvent.query.filter(DeploymentVersionEvent.deployment_id.in_(tuple(home))).all():
        home[event.deployment_id]['events'].append(event)
        known_since(home[event.deployment_id], event.observed_at)
    ours = DeploymentCheck.deployment_id.in_(tuple(home))
    first_check = db.func.min(DeploymentCheck.checked_at)
    for deployment_id, moment in db.session.query(DeploymentCheck.deployment_id, first_check).filter(ours).group_by(DeploymentCheck.deployment_id):
        known_since(home[deployment_id], moment)
    for row in db.session.query(DeploymentCheck.deployment_id, DeploymentCheck.version, DeploymentCheck.commit_sha, first_check).filter(
        ours, DeploymentCheck.version.isnot(None), DeploymentCheck.health_status.in_(VERIFIED_HEALTH),
    ).group_by(DeploymentCheck.deployment_id, DeploymentCheck.version, DeploymentCheck.commit_sha):
        home[row[0]]['checks'].append(row)
    return histories


def _release_sightings(history, environment=None):
    """Normalized version -> deployment id -> the commits it reported with that version while healthy
    (None: no commit), each with the first time. history: one application's entry of release_histories()."""
    sightings = {}
    for event in history['events']:
        if environment and event.deployment_type != environment:
            continue
        sightings.setdefault(normalize_release_number(event.version), {})[event.deployment_id] = {}
    for deployment_id, version, commit, healthy_at in history['checks']:
        deployment = history['deployments'][deployment_id]
        if environment and normalize_deployment_type(deployment.deployment_type) != environment:
            continue
        entry = sightings.setdefault(normalize_release_number(version), {}).setdefault(deployment_id, {})
        if commit not in entry or healthy_at < entry[commit]:
            entry[commit] = healthy_at
    return sightings


def release_verifications(app_id, versions, now=None, environment=None, window_minutes=None, history=None):
    """Version id -> verification status for each release of one application.

    verified    a healthy deployment reported it
    failing     a deployment reported it, but never passed its health check with it
    mismatch    healthy deployments reported it, but every one was built from another commit
    pending     nobody runs it yet, released less than the rollout window ago (System settings)
    overdue     nobody runs it, released longer ago, and it is still the newest release that matters
    skipped     never deployed, a newer release was deployed instead
    untracked   superseded before the deployments were first checked, so nothing is known
    unmonitored the application has no deployments to check

    history: the application's entry of release_histories(), when a page reads many applications at once.
    """
    now = now or utc_now()
    window_seconds = (window_minutes or rollout_window_minutes()) * 60
    environment = normalize_deployment_type(environment) if environment else None
    history = history or release_histories([app_id])[app_id]
    deployments, sightings, monitoring_since = history['deployments'], _release_sightings(history, environment), history['since']
    monitored = [d for d in deployments.values() if (d.base_url or '').strip()]
    ordered = sorted(versions, key=lambda v: (naive_utc(v.change_date) or now, v.id))
    result = {}
    newer_deployed = False
    for version in reversed(ordered):
        key = normalize_release_number(version.number)
        seen = sightings.get(key, {})
        healthy, others, commit_verified = [], [], False
        for dep_id, commits in seen.items():
            for commit, healthy_at in commits.items():
                check = commit_check(version.commit_sha, commit)
                if check == 'mismatch':
                    others.append({'where': deployment_place_label(deployments[dep_id]), 'commit': commit})
                else:
                    healthy.append((check != 'match', naive_utc(healthy_at), dep_id))
        verified_at, verified_in = None, None
        if not environment and version.verified_at:
            verified_at, verified_in, commit_verified = version.verified_at, version.verified_in, bool(version.verified_commit)
        elif healthy:
            # A deployment that also proved the commit counts before one that reported only the number.
            by_number_only, verified_at, dep_id = min(healthy)
            verified_in, commit_verified = deployment_place_label(deployments[dep_id]), not by_number_only
        released = naive_utc(version.change_date) or now
        age_hours = max(0.0, (now - released).total_seconds() / 3600)
        if version.withdrawn_at:
            status = 'withdrawn'    # will not ship: never waited for, and does not hide older releases
        elif verified_at:
            status = 'verified'
        elif others:
            status = 'mismatch'
        elif seen:
            status = 'failing'
        elif not monitored:
            status = 'unmonitored'
        elif newer_deployed:
            status = 'untracked' if monitoring_since is None or released < monitoring_since else 'skipped'
        elif monitoring_since is None or (now - max(released, monitoring_since)).total_seconds() < window_seconds:
            status = 'pending'      # waiting counts from the release, or from the first check if that came later
        else:
            status = 'overdue'
        if (verified_at or seen) and not version.withdrawn_at:
            newer_deployed = True
        running = sorted({deployment_place_label(deployments[dep_id]) for dep_id in seen})
        result[version.id] = {
            'status': status,
            'label': RELEASE_STATUS_LABELS[status],
            'verified': status == 'verified',
            'verified_at': naive_utc(verified_at).isoformat() + 'Z' if verified_at else None,
            'verified_in': verified_in,
            'seen_in': running,
            'commit': version.commit_sha,
            'commit_verified': commit_verified,
            'other_commits': others,
            'age_hours': round(age_hours, 2),
            'environment': environment,
        }
    return result


def release_status_message(version_number, info):
    status = info['status']
    where = f" in {deployment_type_label(info['environment'])}" if info.get('environment') else ''
    if status == 'verified':
        text = f'{version_number} is verified{where}: {info["verified_in"]} passed its health check with it'
        if info['commit_verified']:
            return f'{text} and runs commit {info["commit"][:8]}.'
        return f'{text}.' + (' It does not report a commit, so only the version was compared.' if info['commit'] else '')
    if status == 'mismatch':
        places = ', '.join(f'{other["where"]} runs {other["commit"][:8]}' for other in info['other_commits'])
        return f'{version_number} was released from commit {info["commit"][:8]}, but {places}.'
    if status == 'failing':
        return f'{version_number} is deployed{where} ({", ".join(info["seen_in"])}) but has not passed a health check yet.'
    if status == 'withdrawn':
        return f'{version_number} was withdrawn and will not be deployed.'
    if status == 'unmonitored':
        return f'{version_number} cannot be verified: the application has no deployments with a base URL.'
    if status == 'skipped':
        return f'{version_number} was never deployed{where}; a newer release was deployed instead.'
    if status == 'untracked':
        return f'{version_number} was replaced before Vermicelli started checking the deployments, so it cannot be verified.'
    if status == 'overdue':
        return f'{version_number} has not been reported by any deployment{where} for {release_age_label(info["age_hours"])}.'
    return f'{version_number} is waiting for a deployment{where} to report it.'


def release_age_label(hours):
    if hours < 1:
        return f'{max(1, round(hours * 60))} min'
    if hours < 48:
        return f'{round(hours, 1):g} h'
    return f'{round(hours / 24, 1):g} days'


def serialize_deployment_response(response_text):
    parsed = parse_deployment_json(response_text)
    return {
        'raw': response_text or '',
        'json': parsed if isinstance(parsed, (dict, list)) else None,
    }


UPTIME_DAYS = 30


def deployment_uptime(deployment, days=UPTIME_DAYS, now=None):
    """Share of passing checks over the last `days` days, and one cell per day:
    up (every check passed), down (every check failed), partial, or none (not checked)."""
    now = now or utc_now()
    start = (now - timedelta(days=days - 1)).replace(hour=0, minute=0, second=0, microsecond=0)
    checks = []
    if deployment.id:
        checks = DeploymentCheck.query.filter(
            DeploymentCheck.deployment_id == deployment.id, DeploymentCheck.checked_at >= start,
        ).with_entities(DeploymentCheck.checked_at, DeploymentCheck.health_status).all()
    per_day = {}
    passed = 0
    for checked_at, health in checks:
        ok = health in ('healthy', 'reachable')
        passed += ok
        day = per_day.setdefault(checked_at.date(), [0, 0])
        day[0 if ok else 1] += 1
    cells = []
    for offset in range(days):
        day = (start + timedelta(days=offset)).date()
        up, down = per_day.get(day, (0, 0))
        state = 'none' if not up and not down else ('up' if not down else ('down' if not up else 'partial'))
        cells.append({'date': day.isoformat(), 'state': state, 'up': up, 'down': down})
    return {
        'days': days,
        'checks': len(checks),
        'percent': round(passed * 100 / len(checks), 2) if checks else None,
        'cells': cells,
    }


def serialize_application_deployment(deployment, user=None):
    reported = reported_deployment_version(deployment.version_response)
    latest, known, withdrawn = release_index([deployment.application_id]).get(deployment.application_id, (None, set(), set())) if deployment.application_id else (None, set(), set())
    return {
        'reported_version': reported,
        'latest_release': latest.number if latest else None,
        'release_relation': deployment_release_relation(reported, latest.number, known, withdrawn) if latest else None,
        'uptime': deployment_uptime(deployment),
        'id': deployment.id,
        'application_id': deployment.application_id,
        'name': deployment.name,
        'deployment_type': normalize_deployment_type(deployment.deployment_type),
        'deployment_type_label': deployment_type_label(deployment.deployment_type),
        'base_url': deployment.base_url,
        'base_check_url': deployment_check_url(deployment.base_url),
        'version_check_url': deployment_check_url(deployment.base_url, 'version'),
        'health_check_url': deployment_check_url(deployment.base_url, 'health'),
        'base_status_code': deployment.base_status_code,
        'version_status_code': deployment.version_status_code,
        'health_status_code': deployment.health_status_code,
        'health_status': deployment.health_status or 'unknown',
        'health_status_label': (deployment.health_status or 'unknown').replace('_', ' ').title(),
        'base_response': serialize_deployment_response(deployment.base_response),
        'version_response': serialize_deployment_response(deployment.version_response),
        'health_response': serialize_deployment_response(deployment.health_response),
        'last_checked_at': deployment.last_checked_at.isoformat() if deployment.last_checked_at else None,
        'last_checked_display': format_datetime_for_user(deployment.last_checked_at, user) if deployment.last_checked_at else 'Never checked',
        'check_interval': deployment.check_interval,
        'effective_check_interval': effective_check_interval(deployment),
        'response_ms': deployment.response_ms,
        'last_error': deployment.last_error,
        **deployment_commit_state(deployment, release_commits([deployment.application_id]).get(deployment.application_id, {})),
    }


LIVE_POLL_SECONDS = 10  # how often open pages ask /api/deployments/live (static/js/vm-live.js)


def live_deployment_state(deployment):
    """The few fields a page needs to notice that a deployment went down, came back or changed version."""
    return {
        'id': deployment.id,
        'application_id': deployment.application_id,
        'application_name': deployment.application.name if deployment.application else '',
        'name': deployment.name,
        'deployment_type': normalize_deployment_type(deployment.deployment_type),
        'health_status': deployment.health_status or 'unknown',
        'version': reported_deployment_version(deployment.version_response),
        'response_ms': deployment.response_ms,
        'last_error': deployment.last_error,
        'last_checked_at': deployment.last_checked_at.isoformat() + 'Z' if deployment.last_checked_at else None,
    }


def live_deployments_payload(user, application_id=None, since=None):
    """Every deployment the user can see, in the short live form; with application_id also that
    application's deployments in full, for its Deployments tab: only when one was checked after
    since (ISO time), so a page that polls does not rebuild unchanged rows and uptime bars."""
    applications = visible_applications_for_user(user)
    ids = [app_obj.id for app_obj in applications]
    deployments = ApplicationDeployment.query.filter(ApplicationDeployment.application_id.in_(ids)).order_by(ApplicationDeployment.id).all() if ids else []
    payload = {
        'server_time': utc_now().isoformat() + 'Z',
        'poll_seconds': LIVE_POLL_SECONDS,
        'check_interval': deployment_check_interval(),
        'deployments': [live_deployment_state(deployment) for deployment in deployments],
    }
    index = release_index(ids)
    commits = release_commits(ids)
    for deployment, state in zip(deployments, payload['deployments']):
        own_commits = deployment_commit_state(deployment, commits.get(deployment.application_id, {}))
        state.update({key: own_commits[key] for key in ('commit_short', 'commit_check', 'released_commit_short')})
        latest, known, withdrawn = index.get(state['application_id'], (None, set(), set()))
        state['latest'] = latest.number if latest else None
        state['release_relation'] = deployment_release_relation(state['version'], latest.number, known, withdrawn) if latest else None
    if application_id and application_id in ids:
        try:
            since_at = datetime.fromisoformat(since.rstrip('Z')) if since else None
        except ValueError:
            since_at = None
        own = [deployment for deployment in deployments if deployment.application_id == application_id]
        if since_at and not any(deployment.last_checked_at and deployment.last_checked_at > since_at for deployment in own):
            return payload
        payload['application_deployments'] = [
            serialize_application_deployment(deployment, user)
            for deployment in deployments if deployment.application_id == application_id
        ]
    return payload


def backup_datetime(value):
    return value.isoformat() if value else None


def backup_b64encode(value):
    return base64.b64encode(value).decode('ascii')


def backup_b64decode(value):
    return base64.b64decode(str(value).encode('ascii'), validate=True)


def canonical_backup_bytes(payload):
    return json.dumps(payload, sort_keys=True, separators=(',', ':')).encode('utf-8')


def derive_backup_keys(password, salt, iterations):
    key_material = hashlib.pbkdf2_hmac(
        'sha256',
        str(password).encode('utf-8'),
        salt,
        iterations,
        dklen=64
    )
    return key_material[:32], key_material[32:]


def hmac_stream_xor(data, key, nonce):
    output = bytearray()
    counter = 0
    for index in range(0, len(data), 32):
        counter_bytes = counter.to_bytes(8, 'big')
        block_key = hmac.new(key, nonce + counter_bytes, hashlib.sha256).digest()
        block = data[index:index + 32]
        output.extend(byte ^ block_key[offset] for offset, byte in enumerate(block))
        counter += 1
    return bytes(output)


def encrypt_backup_payload(payload, password):
    if not password:
        return None, 'Backup encryption password is required.'

    salt = os.urandom(16)
    nonce = os.urandom(16)
    encryption_key, mac_key = derive_backup_keys(password, salt, BACKUP_KDF_ITERATIONS)
    ciphertext = hmac_stream_xor(canonical_backup_bytes(payload), encryption_key, nonce)
    encrypted_payload = {
        'format': ENCRYPTED_BACKUP_FORMAT,
        'version': BACKUP_VERSION,
        'algorithm': BACKUP_ENCRYPTION_ALGORITHM,
        'kdf': 'pbkdf2-hmac-sha256',
        'iterations': BACKUP_KDF_ITERATIONS,
        'salt': backup_b64encode(salt),
        'nonce': backup_b64encode(nonce),
        'ciphertext': backup_b64encode(ciphertext),
    }
    encrypted_payload['tag'] = backup_b64encode(
        hmac.new(mac_key, canonical_backup_bytes(encrypted_payload), hashlib.sha256).digest()
    )
    return encrypted_payload, None


def decrypt_backup_payload(encrypted_payload, password):
    if not password:
        return None, 'Backup encryption password is required.'
    if not isinstance(encrypted_payload, dict):
        return None, 'Backup file must contain a JSON object.'
    if encrypted_payload.get('format') != ENCRYPTED_BACKUP_FORMAT:
        return None, 'Backup file must be an encrypted Vermicelli backup.'
    if encrypted_payload.get('version') != BACKUP_VERSION:
        return None, 'This encrypted backup version is not supported.'
    if encrypted_payload.get('algorithm') != BACKUP_ENCRYPTION_ALGORITHM:
        return None, 'This encrypted backup algorithm is not supported.'
    if encrypted_payload.get('kdf') != 'pbkdf2-hmac-sha256':
        return None, 'This encrypted backup key derivation method is not supported.'

    try:
        iterations = int(encrypted_payload.get('iterations', 0))
        salt = backup_b64decode(encrypted_payload.get('salt', ''))
        nonce = backup_b64decode(encrypted_payload.get('nonce', ''))
        ciphertext = backup_b64decode(encrypted_payload.get('ciphertext', ''))
        supplied_tag = backup_b64decode(encrypted_payload.get('tag', ''))
    except (TypeError, ValueError):
        return None, 'Encrypted backup file is malformed.'

    if iterations <= 0 or not salt or not nonce or not ciphertext or not supplied_tag:
        return None, 'Encrypted backup file is malformed.'

    encryption_key, mac_key = derive_backup_keys(password, salt, iterations)
    authenticated_payload = {
        key: encrypted_payload[key]
        for key in ('format', 'version', 'algorithm', 'kdf', 'iterations', 'salt', 'nonce', 'ciphertext')
        if key in encrypted_payload
    }
    expected_tag = hmac.new(mac_key, canonical_backup_bytes(authenticated_payload), hashlib.sha256).digest()
    if not hmac.compare_digest(expected_tag, supplied_tag):
        return None, 'Backup password is incorrect or the backup file is corrupted.'

    plaintext = hmac_stream_xor(ciphertext, encryption_key, nonce)
    try:
        return json.loads(plaintext.decode('utf-8')), None
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None, 'Backup password is incorrect or the backup file is corrupted.'


def parse_backup_datetime(value):
    if not value:
        return None
    try:
        normalized_value = str(value)
        if normalized_value.endswith('Z'):
            normalized_value = normalized_value[:-1] + '+00:00'
        parsed = datetime.fromisoformat(normalized_value)
        if parsed.tzinfo is not None:
            parsed = parsed.astimezone(ZoneInfo(DEFAULT_TIMEZONE)).replace(tzinfo=None)
        return parsed
    except ValueError:
        return None


def database_has_any_data():
    model_counts = [
        User.query.count(),
        Project.query.count(),
        Application.query.count(),
        Version.query.count(),
        VersionIncrement.query.count(),
        ApplicationRepositoryBranch.query.count(),
        ProjectMembership.query.count(),
        ApplicationMembership.query.count(),
    ]
    association_count = db.session.query(project_applications).count()
    return any(count > 0 for count in model_counts) or association_count > 0


def serialize_backup_payload():
    return {
        'format': BACKUP_FORMAT,
        'version': BACKUP_VERSION,
        'exported_at': utc_now().isoformat() + 'Z',
        'data': {
            'users': [
                {
                    'id': user.id,
                    'username': user.username,
                    'full_name': user.full_name or '',
                    'timezone': user.timezone or DEFAULT_TIMEZONE,
                    'datetime_format': normalize_datetime_format(getattr(user, 'datetime_format', DEFAULT_DATETIME_FORMAT)),
                    'email': user.email or '',
                    'is_active': bool(user.is_active),
                    'can_create_projects': bool(user.can_create_projects),
                    'last_login_at': backup_datetime(user.last_login_at),
                    'invited_at': backup_datetime(user.invited_at),
                    'email_pending_at': backup_datetime(user.email_pending_at),
                    'password_hash': user.password_hash,
                    'platform_role': user.platform_role,
                    'created_at': backup_datetime(user.created_at),
                    'updated_at': backup_datetime(user.updated_at),
                }
                for user in User.query.order_by(User.id).all()
            ],
            'projects': [
                {
                    'id': project.id,
                    'name': project.name,
                    'description': project.description or '',
                    'source_link': project.source_link or '',
                    'status': project.status,
                    'created_at': backup_datetime(project.created_at),
                    'updated_at': backup_datetime(project.updated_at),
                    'start_date': backup_datetime(project.start_date),
                    'webhook_url': project.webhook_url or '',
                    'webhook_events': project.webhook_events or '',
                    'webhook_secret': webhook_secret(project),  # readable: the backup itself is encrypted
                }
                for project in Project.query.order_by(Project.id).all()
            ],
            'applications': [
                {
                    'id': app_obj.id,
                    'name': app_obj.name,
                    'created_at': backup_datetime(app_obj.created_at),
                    'updated_at': backup_datetime(app_obj.updated_at),
                    'link': app_obj.link or '',
                    'label': app_obj.label or '',
                    'badge_public': bool(app_obj.badge_public),
                    'owner_user_id': app_obj.owner_user_id,
                    'oncall_contact': app_obj.oncall_contact or '',
                }
                for app_obj in Application.query.order_by(Application.id).all()
            ],
            'versions': [
                {
                    'id': version.id,
                    'application_id': version.application_id,
                    'number': version.number,
                    'version_type': version.version_type or '',
                    'change_date': backup_datetime(version.change_date),
                    'notes': version.notes or '',
                    'actor_username': version.actor_username or '',
                    'source': version.source or '',
                    'commit_sha': version.commit_sha or '',
                    'verified_at': backup_datetime(version.verified_at),
                    'verified_in': version.verified_in or '',
                    'verified_commit': version.verified_commit,
                    'withdrawn_at': backup_datetime(version.withdrawn_at),
                    'withdrawn_reason': version.withdrawn_reason or '',
                    'withdrawn_by': version.withdrawn_by or '',
                }
                for version in Version.query.order_by(Version.id).all()
            ],
            'version_increments': [
                {
                    'id': increment.id,
                    'application_id': increment.application_id,
                    'user_id': increment.user_id,
                    'name': increment.name,
                    'version_part': increment.version_part,
                    'version_type': increment.version_type,
                    'prerelease_identifier': increment.prerelease_identifier or '',
                    'prerelease_pattern': normalize_prerelease_pattern(getattr(increment, 'prerelease_pattern', VERSION_PRERELEASE_PATTERN_DEFAULT)),
                    'build_number': increment.build_number,
                    'build_pattern': normalize_build_pattern(getattr(increment, 'build_pattern', VERSION_BUILD_PATTERN_DEFAULT)),
                    'is_enabled': bool(increment.is_enabled),
                    'api_key_hash': increment.api_key_hash,
                    'api_key_prefix': increment.api_key_prefix,
                    'api_key_last4': increment.api_key_last4,
                    'api_key_nonce': increment.api_key_nonce or '',
                    'api_key_ciphertext': increment.api_key_ciphertext or '',
                    'api_key_tag': increment.api_key_tag or '',
                    'last_used_at': backup_datetime(increment.last_used_at),
                    'created_at': backup_datetime(increment.created_at),
                    'updated_at': backup_datetime(increment.updated_at),
                }
                for increment in VersionIncrement.query.order_by(VersionIncrement.id).all()
            ],
            'application_repository_branches': [
                {
                    'id': branch.id,
                    'application_id': branch.application_id,
                    'provider': branch.provider,
                    'branch_name': branch.branch_name,
                    'branch_url': branch.branch_url or '',
                    'commit_sha': branch.commit_sha or '',
                    'commit_note': branch.commit_note or '',
                    'last_commit_at': backup_datetime(branch.last_commit_at),
                    'branch_status': branch.branch_status or 'active',
                    'build_status': branch.build_status or 'unknown',
                    'is_default': bool(branch.is_default),
                    'last_checked_at': backup_datetime(branch.last_checked_at),
                }
                for branch in ApplicationRepositoryBranch.query.order_by(ApplicationRepositoryBranch.id).all()
            ],
            'application_deployments': [
                {
                    'id': deployment.id,
                    'application_id': deployment.application_id,
                    'name': deployment.name,
                    'deployment_type': normalize_deployment_type(deployment.deployment_type),
                    'base_url': deployment.base_url,
                    'base_status_code': deployment.base_status_code,
                    'base_response': deployment.base_response or '',
                    'version_status_code': deployment.version_status_code,
                    'version_response': deployment.version_response or '',
                    'health_status_code': deployment.health_status_code,
                    'health_response': deployment.health_response or '',
                    'health_status': deployment.health_status or 'unknown',
                    'check_interval': deployment.check_interval,
                    'last_checked_at': backup_datetime(deployment.last_checked_at),
                    'created_at': backup_datetime(deployment.created_at),
                    'updated_at': backup_datetime(deployment.updated_at),
                }
                for deployment in ApplicationDeployment.query.order_by(ApplicationDeployment.id).all()
            ],
            'project_applications': [
                {
                    'project_id': row.project_id,
                    'application_id': row.application_id,
                }
                for row in db.session.query(project_applications).order_by(
                    project_applications.c.project_id,
                    project_applications.c.application_id
                ).all()
            ],
            'project_memberships': [
                {
                    'id': membership.id,
                    'user_id': membership.user_id,
                    'project_id': membership.project_id,
                    'project_role': membership.project_role,
                    'access_level': membership.access_level,
                    'created_at': backup_datetime(membership.created_at),
                    'updated_at': backup_datetime(membership.updated_at),
                }
                for membership in ProjectMembership.query.order_by(ProjectMembership.id).all()
            ],
            'application_memberships': [
                {
                    'id': membership.id,
                    'user_id': membership.user_id,
                    'application_id': membership.application_id,
                    'access_level': membership.access_level,
                    'created_at': backup_datetime(membership.created_at),
                    'updated_at': backup_datetime(membership.updated_at),
                }
                for membership in ApplicationMembership.query.order_by(ApplicationMembership.id).all()
            ],
            'change_logs': [
                {
                    'id': entry.id,
                    'action': entry.action,
                    'entity_type': entry.entity_type,
                    'entity_id': entry.entity_id,
                    'entity_name': entry.entity_name or '',
                    'details': entry.details or '',
                    'actor_user_id': entry.actor_user_id,
                    'actor_username': entry.actor_username or 'system',
                    'created_at': backup_datetime(entry.created_at),
                }
                for entry in ChangeLog.query.order_by(ChangeLog.id).all()
            ],
            'system_settings': [
                {'key': setting.key, 'value': setting.value or ''}
                for setting in SystemSetting.query.order_by(SystemSetting.key).all()
                if setting.key not in (SETTING_MAIL_PASSWORD, SETTING_BACKUP_PASSWORD)  # readable only with this installation's SECRET_KEY
            ],
        }
    }


# --- Scheduled backups --------------------------------------------------------------------------
SETTING_BACKUP_SCHEDULE = 'backup_schedule'
SETTING_BACKUP_KEEP = 'backup_keep'
SETTING_BACKUP_PASSWORD = 'backup_password'        # encrypted with SECRET_KEY, never sent to the browser
SETTING_BACKUP_SINCE = 'backup_since'              # when the schedule was turned on
SETTING_BACKUP_LAST_TRY = 'backup_last_try'
SETTING_BACKUP_LAST_OK = 'backup_last_ok'
SETTING_BACKUP_LAST_ERROR = 'backup_last_error'
BACKUP_SCHEDULES = ('off', 'daily', 'weekly')
BACKUP_KEEP_CHOICES = (3, 7, 14, 30, 60)
DEFAULT_BACKUP_KEEP = 7
BACKUP_HOUR = 2                                    # UTC; weekly backups are made on Sunday
BACKUP_MIN_PASSWORD = 8
BACKUP_LATE_HOURS = 6                              # a backup this late is reported
BACKUP_FILE_PATTERN = re.compile(r'^vermicelli-auto-\d{8}-\d{6}\.vmbak$')


class BackupError(Exception):
    """The backup was not made; the text is meant for people."""


def backup_folder():
    """VERMICELLI_BACKUP_DIR, else a backups folder next to the SQLite file (in Docker: inside the data volume),
    else inside the instance folder."""
    configured = os.environ.get('VERMICELLI_BACKUP_DIR', '').strip()
    if configured:
        return Path(configured) if Path(configured).is_absolute() else BASE_DIR / configured
    if db.engine.dialect.name == 'sqlite' and db.engine.url.database not in (None, '', ':memory:'):
        return Path(db.engine.url.database).resolve().parent / 'backups'
    return Path(app.instance_path) / 'backups'


def backup_schedule():
    value = get_system_setting(SETTING_BACKUP_SCHEDULE, 'off')
    return value if value in BACKUP_SCHEDULES else 'off'


def backup_keep():
    value = get_system_setting(SETTING_BACKUP_KEEP, '')
    return int(value) if value.isdigit() and int(value) in BACKUP_KEEP_CHOICES else DEFAULT_BACKUP_KEEP


def scheduled_backup_password():
    """The saved password; '' when there is none, None when SECRET_KEY has changed since it was saved."""
    stored = get_system_setting(SETTING_BACKUP_PASSWORD)
    return unprotect_secret(stored, 'backup-password') if stored else ''


def _backup_time(key):
    try:
        return datetime.fromisoformat(get_system_setting(key) or '')
    except ValueError:
        return None


def backup_slot(now, schedule):
    """The latest moment a backup was planned for."""
    slot = now.replace(hour=BACKUP_HOUR, minute=0, second=0, microsecond=0)
    if schedule == 'weekly':
        slot -= timedelta(days=(slot.weekday() + 1) % 7)
    if slot > now:
        slot -= timedelta(days=7 if schedule == 'weekly' else 1)
    return slot


def scheduled_backup_files():
    """[(name, size, time)], newest first."""
    files = []
    try:
        for path in backup_folder().iterdir():
            if BACKUP_FILE_PATTERN.match(path.name) and path.is_file():
                made = datetime.strptime(path.name[len('vermicelli-auto-'):-len('.vmbak')], '%Y%m%d-%H%M%S')
                files.append((path.name, path.stat().st_size, made))
    except OSError:
        return []
    return sorted(files, reverse=True)


def write_backup_file(now):
    """Write one encrypted backup, read it back to prove that it can be restored, and delete the oldest ones."""
    password = scheduled_backup_password()
    if password is None:
        raise BackupError('The saved backup password cannot be read because SECRET_KEY has changed. Enter it again.')
    if not password:
        raise BackupError('Enter a password for the backups.')
    payload = serialize_backup_payload()
    encrypted, error = encrypt_backup_payload(payload, password)
    if error:
        raise BackupError(error)
    folder = backup_folder()
    target = folder / f'vermicelli-auto-{now.strftime("%Y%m%d-%H%M%S")}.vmbak'
    partial = target.with_suffix('.partial')
    try:
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        with open(os.open(partial, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), 'w', encoding='utf-8') as handle:
            json.dump(encrypted, handle, indent=2, sort_keys=True)
            handle.flush()
            os.fsync(handle.fileno())
        restored, error = decrypt_backup_payload(json.loads(partial.read_text(encoding='utf-8')), password)
        if not error:
            error = validate_backup_payload(restored)[1]
        if error or canonical_backup_bytes(restored) != canonical_backup_bytes(payload):
            raise BackupError('The backup was written, but could not be read back. Check the disk.')
        os.replace(partial, target)
    except (OSError, ValueError) as failure:
        reason = getattr(failure, 'strerror', None) or 'the file is damaged'
        raise BackupError(f'The backup could not be written to {folder}: {reason}.') from failure
    finally:
        try:
            partial.unlink(missing_ok=True)
        except OSError:
            pass
    for name, _size, _made in scheduled_backup_files()[backup_keep():]:
        try:
            (folder / name).unlink()
        except OSError:
            logging.getLogger(__name__).warning('The old backup %s could not be deleted', name)
    return target.name


def run_scheduled_backup(now=None, force=False):
    """Make a backup when one is due; a failed one is tried again every hour. force: now, whatever the schedule.
    Returns the file name, or None when nothing was made."""
    now = now or utc_now()
    schedule = backup_schedule()
    if not force:
        if schedule == 'off':
            return None
        done, tried = _backup_time(SETTING_BACKUP_LAST_OK), _backup_time(SETTING_BACKUP_LAST_TRY)
        if done and done >= backup_slot(now, schedule):
            return None
        if tried and timedelta(0) <= now - tried < timedelta(hours=1) and not (done and done >= tried):
            return None
    with interprocess_lock('backup', blocking=False) as held:
        if not held:
            return None
        set_system_setting(SETTING_BACKUP_LAST_TRY, now.isoformat())
        db.session.commit()
        try:
            name = write_backup_file(now)
        except Exception as failure:
            db.session.rollback()
            error = str(failure) if isinstance(failure, BackupError) else 'The backup failed. See the server log.'
            logging.getLogger(__name__).error('Backup failed: %s', failure, exc_info=not isinstance(failure, BackupError))
            already_known = bool(get_system_setting(SETTING_BACKUP_LAST_ERROR))
            set_system_setting(SETTING_BACKUP_LAST_ERROR, json.dumps({'at': now.isoformat(), 'text': error}))
            if not already_known:
                db.session.add(ChangeLog(action='failed', entity_type='backup', entity_name='Scheduled backup', details=error, actor_username='system'))
            db.session.commit()
            if not already_known and not force:
                mail_backup_failure(error)
            return None
        set_system_setting(SETTING_BACKUP_LAST_OK, now.isoformat())
        set_system_setting(SETTING_BACKUP_LAST_ERROR, '')
        db.session.commit()
        return name


def backup_problem(now=None):
    """Why the scheduled backups cannot be relied on right now, in words, or None. Also notices that nothing runs
    the schedule at all, which no failed attempt would tell."""
    now = now or utc_now()
    schedule = backup_schedule()
    if schedule == 'off':
        return None
    failed = json.loads(get_system_setting(SETTING_BACKUP_LAST_ERROR) or 'null')
    if failed:
        return failed['text']
    due = backup_slot(now - timedelta(hours=BACKUP_LATE_HOURS), schedule)  # the newest one that had time to be made
    known = [moment for moment in (_backup_time(SETTING_BACKUP_LAST_OK), _backup_time(SETTING_BACKUP_SINCE)) if moment]
    if known and max(known) < due:
        return 'The last scheduled backup was not made. Check that Vermicelli runs its scheduled jobs.'
    return None


def backup_payload_from_request():
    if 'backup' in request.files:
        raw_payload = request.files['backup'].read()
    elif request.is_json:
        payload = request.get_json(silent=True)
        return payload, None if payload is not None else 'Backup JSON is required.'
    else:
        raw_payload = request.get_data()

    if not raw_payload:
        return None, 'Backup file is required.'

    try:
        return json.loads(raw_payload.decode('utf-8')), None
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None, 'Backup file must be valid JSON.'


def encrypted_backup_payload_from_request():
    if request.is_json:
        payload = request.get_json(silent=True)
        if isinstance(payload, dict) and isinstance(payload.get('backup'), dict):
            return payload['backup'], None
        if isinstance(payload, dict) and payload.get('format') == ENCRYPTED_BACKUP_FORMAT:
            return payload, None
        return None, 'Encrypted backup JSON is required.'
    return backup_payload_from_request()


def backup_request_value(name):
    if request.is_json:
        payload = request.get_json(silent=True) or {}
        return payload.get(name, '')
    return request.form.get(name, '')


def get_backup_data(payload):
    if not isinstance(payload, dict):
        return None, 'Backup file must contain a JSON object.'
    if payload.get('format') != BACKUP_FORMAT:
        return None, 'This is not a Vermicelli backup file.'
    if payload.get('version') != BACKUP_VERSION:
        return None, 'This backup version is not supported.'
    data = payload.get('data')
    if not isinstance(data, dict):
        return None, 'Backup data is missing.'
    expected_sections = (
        'users',
        'projects',
        'applications',
        'versions',
        'version_increments',
        'application_repository_branches',
        'application_deployments',
        'project_applications',
        'project_memberships',
        'application_memberships',
        'change_logs',
    )
    for section in expected_sections:
        if section not in data:
            data[section] = []
        if not isinstance(data[section], list):
            return None, f'Backup section {section} must be a list.'
    return data, None


def backup_section_ids(rows, section_name):
    ids = []
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get('id'), int):
            return None, f'Backup section {section_name} contains an invalid id.'
        ids.append(row['id'])
    if len(ids) != len(set(ids)):
        return None, f'Backup section {section_name} contains duplicate ids.'
    return set(ids), None


def validate_backup_data(data):
    user_ids, error = backup_section_ids(data['users'], 'users')
    if error:
        return error
    project_ids, error = backup_section_ids(data['projects'], 'projects')
    if error:
        return error
    application_ids, error = backup_section_ids(data['applications'], 'applications')
    if error:
        return error
    _, error = backup_section_ids(data['versions'], 'versions')
    if error:
        return error
    _, error = backup_section_ids(data['version_increments'], 'version_increments')
    if error:
        return error
    _, error = backup_section_ids(data['application_repository_branches'], 'application_repository_branches')
    if error:
        return error
    _, error = backup_section_ids(data['application_deployments'], 'application_deployments')
    if error:
        return error
    _, error = backup_section_ids(data['project_memberships'], 'project_memberships')
    if error:
        return error
    _, error = backup_section_ids(data['application_memberships'], 'application_memberships')
    if error:
        return error
    _, error = backup_section_ids(data['change_logs'], 'change_logs')
    if error:
        return error

    if not data['users']:
        return 'Backup must contain at least one admin user.'
    if not any(user.get('platform_role') == PLATFORM_ADMIN for user in data['users']):
        return 'Backup must contain at least one admin user.'
    for user in data['users']:
        if not user.get('username') or not user.get('password_hash'):
            return 'Backup contains an invalid user record.'
        if user.get('platform_role') not in PLATFORM_ROLES:
            return 'Backup contains an unsupported user role.'

    for version in data['versions']:
        if version.get('application_id') not in application_ids:
            return 'Backup contains a version for an unknown application.'
    for increment in data['version_increments']:
        if increment.get('application_id') not in application_ids or increment.get('user_id') not in user_ids:
            return 'Backup contains a version increment for an unknown user or application.'
    for branch in data['application_repository_branches']:
        if branch.get('application_id') not in application_ids:
            return 'Backup contains repository metadata for an unknown application.'
    for deployment in data['application_deployments']:
        if deployment.get('application_id') not in application_ids:
            return 'Backup contains deployment checks for an unknown application.'
    for link in data['project_applications']:
        if link.get('project_id') not in project_ids or link.get('application_id') not in application_ids:
            return 'Backup contains an invalid project/application link.'
    for membership in data['project_memberships']:
        if membership.get('user_id') not in user_ids or membership.get('project_id') not in project_ids:
            return 'Backup contains an invalid project membership.'
    for membership in data['application_memberships']:
        if membership.get('user_id') not in user_ids or membership.get('application_id') not in application_ids:
            return 'Backup contains an invalid application membership.'

    return None


def clear_application_data():
    # Sessions and keys belong to the accounts that are replaced: another person may get the same id from the backup.
    for model in (UserSession, WebhookDelivery, AttentionAlert, SignInFailure, AccessToken, AssistantCall):
        model.query.delete(synchronize_session=False)
    set_system_setting(SETTING_ALERTS_STARTED, '')  # problems that come with the backup are not news
    ChangeLog.query.delete(synchronize_session=False)
    db.session.execute(project_applications.delete())
    ApplicationMembership.query.delete(synchronize_session=False)
    ProjectMembership.query.delete(synchronize_session=False)
    ApplicationDeployment.query.delete(synchronize_session=False)
    ApplicationRepositoryBranch.query.delete(synchronize_session=False)
    VersionIncrement.query.delete(synchronize_session=False)
    Version.query.delete(synchronize_session=False)
    Application.query.delete(synchronize_session=False)
    Project.query.delete(synchronize_session=False)
    User.query.delete(synchronize_session=False)
    db.session.flush()
    db.session.expunge_all()


def reset_primary_key_sequences():
    if db.engine.dialect.name != 'postgresql':
        return
    for table_name in ('users', 'project', 'application', 'version', 'version_increments', 'application_repository_branches', 'application_deployments', 'project_memberships', 'application_memberships', 'change_logs'):
        quoted_table_name = f'"{table_name}"'
        db.session.execute(text(
            f"SELECT setval(pg_get_serial_sequence('{quoted_table_name}', 'id'), "
            f"COALESCE((SELECT MAX(id) FROM {quoted_table_name}), 1), "
            f"(SELECT COUNT(*) FROM {quoted_table_name}) > 0)"
        ))


def import_backup_payload(payload):
    data, error = get_backup_data(payload)
    if error:
        return False, error

    error = validate_backup_data(data)
    if error:
        return False, error

    try:
        clear_application_data()

        for row in data['users']:
            db.session.add(User(
                id=row['id'],
                username=str(row.get('username', '')).strip(),
                full_name=row.get('full_name') or '',
                timezone=row.get('timezone') or DEFAULT_TIMEZONE,
                datetime_format=normalize_datetime_format(row.get('datetime_format') or DEFAULT_DATETIME_FORMAT),
                email=row.get('email') or '',
                is_active=bool(row.get('is_active', True)),
                can_create_projects=bool(row.get('can_create_projects', False)),
                last_login_at=parse_backup_datetime(row.get('last_login_at')),
                invited_at=parse_backup_datetime(row.get('invited_at')),
                email_pending_at=parse_backup_datetime(row.get('email_pending_at')),
                password_hash=row.get('password_hash'),
                platform_role=row.get('platform_role') if row.get('platform_role') in PLATFORM_ROLES else PLATFORM_USER,
                created_at=parse_backup_datetime(row.get('created_at')) or utc_now(),
                updated_at=parse_backup_datetime(row.get('updated_at')) or utc_now(),
            ))

        restored_user_ids = {row['id'] for row in data['users']}

        for row in data['projects']:
            db.session.add(Project(
                id=row['id'],
                name=str(row.get('name', '')).strip(),
                description=row.get('description') or '',
                source_link=row.get('source_link') or '',
                status=row.get('status') or 'Draft',
                created_at=parse_backup_datetime(row.get('created_at')) or utc_now(),
                updated_at=parse_backup_datetime(row.get('updated_at')) or parse_backup_datetime(row.get('created_at')) or utc_now(),
                start_date=parse_backup_datetime(row.get('start_date')) or utc_now(),
                webhook_url=row.get('webhook_url') or None,
                webhook_events=row.get('webhook_events') or None,
                webhook_secret=protect_secret(str(row['webhook_secret']), 'webhook-secret') if row.get('webhook_secret') else None,
            ))

        for row in data['applications']:
            db.session.add(Application(
                id=row['id'],
                name=str(row.get('name', '')).strip(),
                created_at=parse_backup_datetime(row.get('created_at')) or utc_now(),
                updated_at=parse_backup_datetime(row.get('updated_at')) or utc_now(),
                link=row.get('link') or '',
                label=row.get('label') or '',
                badge_public=bool(row.get('badge_public')),
                owner_user_id=row.get('owner_user_id') if row.get('owner_user_id') in restored_user_ids else None,
                oncall_contact=(row.get('oncall_contact') or '')[:200] or None,
            ))

        db.session.flush()

        if data['project_applications']:
            db.session.execute(project_applications.insert(), [
                {
                    'project_id': row['project_id'],
                    'application_id': row['application_id'],
                }
                for row in data['project_applications']
            ])

        for row in data['versions']:
            db.session.add(Version(
                id=row['id'],
                application_id=row['application_id'],
                number=row.get('number') or '0.0.0',
                version_type=row.get('version_type') or '',
                change_date=parse_backup_datetime(row.get('change_date')) or utc_now(),
                notes=row.get('notes') or '',
                actor_username=row.get('actor_username') or None,
                source=row.get('source') or None,
                commit_sha=normalize_commit_sha(row.get('commit_sha')),
                verified_at=parse_backup_datetime(row.get('verified_at')),
                verified_in=row.get('verified_in') or None,
                verified_commit=row.get('verified_commit') if isinstance(row.get('verified_commit'), bool) else None,
                withdrawn_at=parse_backup_datetime(row.get('withdrawn_at')),
                withdrawn_reason=row.get('withdrawn_reason') or None,
                withdrawn_by=row.get('withdrawn_by') or None,
            ))

        for row in data['version_increments']:
            increment = VersionIncrement(
                id=row['id'],
                application_id=row['application_id'],
                user_id=row['user_id'],
                name=row.get('name') or 'Release increment',
                version_part=normalize_version_part(row.get('version_part')) or 'major',
                version_type=normalize_versioning_type(row.get('version_type')),
                prerelease_identifier=row.get('prerelease_identifier') or None,
                prerelease_pattern=normalize_prerelease_pattern(row.get('prerelease_pattern')),
                build_number=row.get('build_number'),
                build_pattern=normalize_build_pattern(row.get('build_pattern')),
                is_enabled=request_boolean(row.get('is_enabled'), True),
                api_key_hash=row.get('api_key_hash') or api_key_hash(generate_api_key()),
                api_key_prefix=row.get('api_key_prefix') or f'{API_KEY_PREFIX}_',
                api_key_last4=row.get('api_key_last4') or '****',
                api_key_nonce=row.get('api_key_nonce') or '',
                api_key_ciphertext=row.get('api_key_ciphertext') or '',
                api_key_tag=row.get('api_key_tag') or '',
                last_used_at=parse_backup_datetime(row.get('last_used_at')),
                created_at=parse_backup_datetime(row.get('created_at')) or utc_now(),
                updated_at=parse_backup_datetime(row.get('updated_at')) or utc_now(),
            )
            db.session.add(increment)

        for row in data['application_repository_branches']:
            db.session.add(ApplicationRepositoryBranch(
                id=row['id'],
                application_id=row['application_id'],
                provider=row.get('provider') or 'unknown',
                branch_name=row.get('branch_name') or '',
                branch_url=row.get('branch_url') or '',
                commit_sha=row.get('commit_sha') or '',
                commit_note=row.get('commit_note') or '',
                last_commit_at=parse_backup_datetime(row.get('last_commit_at')),
                branch_status=row.get('branch_status') or 'active',
                build_status=row.get('build_status') or 'unknown',
                is_default=bool(row.get('is_default', False)),
                last_checked_at=parse_backup_datetime(row.get('last_checked_at')) or utc_now(),
            ))

        for row in data['application_deployments']:
            db.session.add(ApplicationDeployment(
                id=row['id'],
                application_id=row['application_id'],
                name=row.get('name') or 'Deployment',
                deployment_type=normalize_deployment_type(row.get('deployment_type')),
                base_url=normalize_deployment_url(row.get('base_url')),
                base_status_code=row.get('base_status_code'),
                base_response=row.get('base_response') or '',
                version_status_code=row.get('version_status_code'),
                version_response=row.get('version_response') or '',
                health_status_code=row.get('health_status_code'),
                health_response=row.get('health_response') or '',
                health_status=row.get('health_status') or 'unknown',
                last_checked_at=parse_backup_datetime(row.get('last_checked_at')),
                check_interval=row.get('check_interval') if row.get('check_interval') in CHECK_INTERVAL_CHOICES else None,
                created_at=parse_backup_datetime(row.get('created_at')) or utc_now(),
                updated_at=parse_backup_datetime(row.get('updated_at')) or utc_now(),
            ))

        for row in data['project_memberships']:
            db.session.add(ProjectMembership(
                id=row['id'],
                user_id=row['user_id'],
                project_id=row['project_id'],
                project_role=row.get('project_role') if row.get('project_role') in PROJECT_ROLES else PROJECT_USER,
                access_level=row.get('access_level') if row.get('access_level') in PROJECT_ACCESS_LEVELS else ACCESS_VIEW_ONLY,
                created_at=parse_backup_datetime(row.get('created_at')) or utc_now(),
                updated_at=parse_backup_datetime(row.get('updated_at')) or utc_now(),
            ))

        for row in data['application_memberships']:
            db.session.add(ApplicationMembership(
                id=row['id'],
                user_id=row['user_id'],
                application_id=row['application_id'],
                access_level=row.get('access_level') if row.get('access_level') in APPLICATION_ACCESS_LEVELS else ACCESS_VIEW_ONLY,
                created_at=parse_backup_datetime(row.get('created_at')) or utc_now(),
                updated_at=parse_backup_datetime(row.get('updated_at')) or utc_now(),
            ))

        for row in data['change_logs']:
            db.session.add(ChangeLog(
                id=row['id'],
                action=row.get('action') or 'changed',
                entity_type=row.get('entity_type') or 'system',
                entity_id=row.get('entity_id'),
                entity_name=row.get('entity_name') or '',
                details=row.get('details') or '',
                actor_user_id=row.get('actor_user_id') if row.get('actor_user_id') in {user['id'] for user in data['users']} else None,
                actor_username=row.get('actor_username') or 'system',
                created_at=parse_backup_datetime(row.get('created_at')) or utc_now(),
            ))

        # Settings are merged, not cleared: an older backup without them keeps the current values.
        for row in data.get('system_settings') or []:
            if isinstance(row, dict) and row.get('key') == SETTING_BASE_URL and normalize_base_url(row.get('value')) is not None:
                set_system_setting(SETTING_BASE_URL, normalize_base_url(row.get('value')))

        db.session.flush()
        reset_primary_key_sequences()
        db.session.commit()
        return True, None
    except (IntegrityError, SQLAlchemyError) as error:
        db.session.rollback()
        logging.error("Backup import failed: %s", error)
        return False, 'Backup could not be imported because it conflicts with the database schema.'
    except Exception as error:
        db.session.rollback()
        logging.error("Backup import failed: %s", error)
        return False, 'Backup could not be imported.'


### Overview dashboard
OVERVIEW_MATRIX_TYPES = DEPLOYMENT_TYPES


def visible_applications_for_user(user, load=()):
    """Applications the user can view, mirroring fetch_applications_data's scoping.

    load: relationships the caller goes through for every application (besides the projects), so each
    is read with one query instead of one per application."""
    query = Application.query.options(selectinload(Application.projects), *(selectinload(relation) for relation in load))
    project_ids = accessible_project_ids(user)
    if project_ids is not None:
        application_ids = [membership.application_id for membership in user.application_memberships] if user else []
        if not project_ids and not application_ids:
            return []
        project_application_ids = db.session.query(project_applications.c.application_id).filter(
            project_applications.c.project_id.in_(project_ids)
        ) if project_ids else []
        query = query.filter(or_(
            Application.id.in_(project_application_ids),
            Application.id.in_(application_ids)
        )).distinct()
    return [app_obj for app_obj in query.order_by(Application.name).all() if can_view_application(user, app_obj)]


PLAIN_VERSION_RE = re.compile(r'v?\d+(?:[.\-+_][0-9A-Za-z]+)*')


def reported_deployment_version(response_text):
    parsed = parse_deployment_json(response_text)
    if isinstance(parsed, dict):
        for key in ('version', 'app_version', 'appVersion', 'build_version'):
            if parsed.get(key):
                return str(parsed[key]).strip()
        return None
    if isinstance(parsed, (str, int, float)):
        return str(parsed).strip() or None
    # Plain text counts only when it looks like a version ("1.2.0", "v2.3", "2024.05.1"), so an
    # error page ("Not Found") or a stored request error ("Connection refused") is never one.
    text = (response_text or '').strip()
    if text and len(text) <= 40 and PLAIN_VERSION_RE.fullmatch(text):
        return text
    return None


COMMIT_KEYS = ('commit', 'commit_sha', 'commitSha', 'sha', 'git_sha', 'gitSha', 'git_commit', 'gitCommit', 'revision')


def reported_deployment_commit(response_text):
    """The commit /version reports next to the version: {"version": "1.4.0", "commit": "4f9c2d1…"}. Also
    read inside "git" or "build", and as {"git": {"commit": {"id": …}}} (Spring Boot). None if it has none."""
    parsed = parse_deployment_json(response_text)
    if not isinstance(parsed, dict):
        return None
    for holder in (parsed, parsed.get('git'), parsed.get('build')):
        if not isinstance(holder, dict):
            continue
        for key in COMMIT_KEYS:
            value = holder.get(key)
            if isinstance(value, dict):
                value = value.get('id') or value.get('sha')
            if isinstance(value, dict):
                value = value.get('full')
            sha = normalize_commit_sha(value)
            if sha:
                return sha
    return None


def same_commit(first, second):
    """Short and full forms of one commit are the same commit."""
    return first.startswith(second) or second.startswith(first)


def commit_check(released, reported):
    """match, mismatch, unreported (the deployment names no commit) or None (the release has no commit)."""
    if not released:
        return None
    if not reported:
        return 'unreported'
    return 'match' if same_commit(released, reported) else 'mismatch'


def release_commits(app_ids):
    """application id -> {normalized release number: commit CI sent with it}."""
    commits = {}
    if app_ids:
        rows = Version.query.filter(Version.application_id.in_(tuple(app_ids)), Version.commit_sha.isnot(None)).with_entities(
            Version.application_id, Version.number, Version.commit_sha).order_by(Version.change_date, Version.id)
        for app_id, number, sha in rows:
            commits.setdefault(app_id, {})[normalize_release_number(number)] = sha.lower()
    return commits


def deployment_commit_state(deployment, commits, app_obj=None):
    """The commit a deployment reports, compared with the commit its version was released from.
    commits: that application's entry of release_commits()."""
    app_obj = app_obj or deployment.application
    reported = reported_deployment_commit(deployment.version_response)
    released = commits.get(normalize_release_number(reported_deployment_version(deployment.version_response)))
    return {
        'commit': reported,
        'commit_short': (reported or '')[:8],
        'commit_url': commit_url(app_obj, reported),
        'commit_check': commit_check(released, reported),
        'released_commit_short': (released or '')[:8],
        'released_commit_url': commit_url(app_obj, released),
    }


def safe_version_tuple(number):
    try:
        major, minor, patch, build, prerelease = parse_version_number(number)
    except (ValueError, TypeError):
        return None
    # A release (no prerelease) sorts above its prereleases.
    return (major, minor, patch, build or 0, 0 if prerelease else 1, prerelease or '')


def changed_version_segment(previous, current):
    before, after = safe_version_tuple(previous), safe_version_tuple(current)
    if not before or not after:
        return None
    for index, name in enumerate(('major', 'minor', 'patch', 'build')):
        if before[index] != after[index]:
            return name
    return 'prerelease' if before[4:] != after[4:] else None


def relative_time_label(value, now=None):
    if not value:
        return ''
    now = now or utc_now()
    if value.tzinfo is not None:
        value = value.astimezone(timezone.utc).replace(tzinfo=None)
    seconds = max(0, int((now - value).total_seconds()))
    if seconds < 60:
        return 'just now'
    for unit_seconds, unit in ((86400 * 30, 'mo'), (86400, 'd'), (3600, 'h'), (60, 'm')):
        if seconds >= unit_seconds:
            return f'{seconds // unit_seconds}{unit} ago'
    return 'just now'


class OverviewProjectNotFound(Exception):
    """The requested project filter is unknown or not visible to the user."""


def overview_projects_for_user(user, applications):
    """Projects the overview can be filtered by: admins see every project with a visible app,
    everyone else only projects they are a member of."""
    member_ids = accessible_project_ids(user)
    projects = {}
    for app_obj in applications:
        for project in app_obj.projects:
            if member_ids is None or project.id in member_ids:
                projects[project.id] = project
    return sorted(projects.values(), key=lambda project: project.name.lower())


def overview_scope(user, project_id=None, load=()):
    """Applications the overview covers (optionally one project), the filterable projects,
    the selected project and every version per application, newest first."""
    applications = visible_applications_for_user(user, load)
    projects = overview_projects_for_user(user, applications)
    selected_project = None
    if project_id is not None:
        selected_project = next((project for project in projects if project.id == project_id), None)
        if selected_project is None:
            raise OverviewProjectNotFound()
        applications = [app_obj for app_obj in applications if any(project.id == project_id for project in app_obj.projects)]
    app_ids = [app_obj.id for app_obj in applications]
    versions_by_app = {app_id: [] for app_id in app_ids}
    if app_ids:
        for version in Version.query.filter(Version.application_id.in_(app_ids)).order_by(Version.change_date.desc(), Version.id.desc()).all():
            versions_by_app[version.application_id].append(version)
    return applications, projects, selected_project, versions_by_app


DRIFT_STATE_RANK = {'down': 4, 'behind': 3, 'unknown': 2, 'unchecked': 1, 'current': 0}
NEST_STATE = {'down': 'down', 'behind': 'behind', 'current': 'ok'}


def application_nest_state(app_obj, latest):
    """One word for an application in a project nest: down, behind, ok, or none (nothing checked)."""
    latest_tuple = safe_version_tuple(latest) if latest else None
    states = [deployment_drift_state(deployment, latest, latest_tuple)[0] for deployment in app_obj.deployments]
    if not states:
        return 'none'
    return NEST_STATE.get(max(states, key=lambda state: DRIFT_STATE_RANK[state]), 'none')


def application_environment_states(app_obj, latest):
    """One entry per environment type, development → production, with the worst state of its
    deployments (down, behind, ok or none) and each deployment's own state, for per-environment badges."""
    latest_tuple = safe_version_tuple(latest) if latest else None
    groups = {}
    for deployment in app_obj.deployments:
        deployment_type = normalize_deployment_type(deployment.deployment_type)
        state = deployment_drift_state(deployment, latest, latest_tuple)[0]
        groups.setdefault(deployment_type, []).append((deployment.name, state))
    order = {deployment_type: index for index, deployment_type in enumerate(DEPLOYMENT_TYPES)}
    result = []
    for deployment_type in sorted(groups, key=lambda item: order.get(item, 99)):
        items = groups[deployment_type]
        worst = max((state for _, state in items), key=lambda state: DRIFT_STATE_RANK[state])
        result.append({
            'type': deployment_type,
            'label': deployment_type_label(deployment_type),
            'state': NEST_STATE.get(worst, 'none'),
            'deployments': [{'name': name, 'state': NEST_STATE.get(state, 'none')} for name, state in sorted(items)],
        })
    return result


def project_nest_states(projects, user):
    """{project id: [state of each visible application, by name]} for drawing project nests."""
    applications = visible_applications_for_user(user)
    app_ids = [app_obj.id for app_obj in applications]
    latest = {}
    if app_ids:
        for version in Version.query.filter(Version.application_id.in_(app_ids), Version.withdrawn_at.is_(None)).order_by(Version.change_date.desc(), Version.id.desc()).all():
            latest.setdefault(version.application_id, version.number)
    wanted = {project.id for project in projects}
    nests = {project_id: [] for project_id in wanted}
    for app_obj in sorted(applications, key=lambda item: item.name.lower()):
        state = None
        for project in app_obj.projects:
            if project.id in wanted:
                if state is None:
                    state = application_nest_state(app_obj, latest.get(app_obj.id))
                nests[project.id].append(state)
    return nests



def deployment_drift_state(deployment, latest, latest_tuple=None):
    """(state, reported version) of one deployment against the application's latest release.
    state: down, unchecked, unknown, current or behind."""
    if latest_tuple is None and latest:
        latest_tuple = safe_version_tuple(latest)
    reported = reported_deployment_version(deployment.version_response)
    if (deployment.health_status or 'unknown') == 'unhealthy':
        return 'down', reported
    if not deployment.last_checked_at:
        return 'unchecked', reported
    if not reported or not latest:
        return 'unknown', reported
    reported_tuple = safe_version_tuple(reported)
    if reported == latest or (reported_tuple and latest_tuple and reported_tuple >= latest_tuple):
        return 'current', reported
    if reported_tuple and latest_tuple:
        return 'behind', reported
    return 'unknown', reported


def application_deployment_states(app_obj, latest, now=None, commits=None):
    """Every deployment of an application with its drift state, ordered production → staging → …
    commits: release_commits() of all the applications a page shows, to read them once."""
    now = now or utc_now()
    latest_tuple = safe_version_tuple(latest) if latest else None
    type_order = {deployment_type: index for index, deployment_type in enumerate(OVERVIEW_MATRIX_TYPES)}
    commits = (release_commits([app_obj.id]) if commits is None else commits).get(app_obj.id, {})
    items = []
    for deployment in app_obj.deployments:
        deployment_type = normalize_deployment_type(deployment.deployment_type)
        state, reported = deployment_drift_state(deployment, latest, latest_tuple)
        items.append({
            'id': deployment.id,
            'name': deployment.name,
            'type': deployment_type,
            'type_label': deployment_type_label(deployment_type),
            'state': state,
            'version': reported,
            'checked': relative_time_label(deployment.last_checked_at, now) if deployment.last_checked_at else 'Never checked',
            **deployment_commit_state(deployment, commits, app_obj),
        })
    items.sort(key=lambda item: (type_order.get(item['type'], len(type_order)), (item['name'] or '').lower()))
    return items


def application_rollout(app_obj, version, now=None):
    """How far one version has rolled out: which deployments run it (or something newer) and which
    still run an older version. relation: exact, newer, older or unknown (no version reported)."""
    now = now or utc_now()
    target = safe_version_tuple(version)
    deployments = []
    for item in application_deployment_states(app_obj, version, now):
        reported = item['version']
        reported_tuple = safe_version_tuple(reported) if reported else None
        if not reported:
            relation = 'unknown'
        elif reported == version:
            relation = 'exact'
        elif reported_tuple and target:
            relation = 'newer' if reported_tuple > target else 'exact' if reported_tuple == target else 'older'
        else:
            relation = 'unknown'
        deployments.append({
            'id': item['id'], 'name': item['name'], 'type': item['type'], 'type_label': item['type_label'],
            'version': reported, 'relation': relation, 'down': item['state'] == 'down', 'checked': item['checked'],
        })
    reached = sum(1 for item in deployments if item['relation'] in ('exact', 'newer'))
    return {
        'version': version,
        'total': len(deployments),
        'reached': reached,
        'older': sum(1 for item in deployments if item['relation'] == 'older'),
        'unknown': sum(1 for item in deployments if item['relation'] == 'unknown'),
        'deployments': deployments,
    }


SEGMENT_LABELS = {'major': 'Major', 'minor': 'Minor', 'patch': 'Patch', 'build': 'Build', 'prerelease': 'Pre-release', 'initial': 'First release'}
COMMIT_SHA = re.compile(r'^[0-9a-fA-F]{7,64}$')


def normalize_commit_sha(value):
    value = str(value or '').strip()
    return value.lower() if COMMIT_SHA.match(value) else None


def repository_url(app_obj):
    link = (getattr(app_obj, 'link', None) or '').strip().rstrip('/')
    if link.endswith('.git'):
        link = link[:-4]
    return link if link.startswith(('http://', 'https://')) else None


def commit_url(app_obj, sha):
    """Link to a commit on GitHub, GitLab, Gitea/Forgejo or Bitbucket, from the application's repository link."""
    repo = repository_url(app_obj)
    if not repo or not sha:
        return None
    provider = link_provider(repo)
    if provider == 'gitlab':
        return f'{repo}/-/commit/{sha}'
    if provider == 'bitbucket':
        return f'{repo}/commits/{sha}'
    return f'{repo}/commit/{sha}'


def compare_url(app_obj, from_sha, to_sha):
    repo = repository_url(app_obj)
    if not repo or not from_sha or not to_sha:
        return None
    provider = link_provider(repo)
    if provider == 'gitlab':
        return f'{repo}/-/compare/{from_sha}...{to_sha}'
    if provider == 'bitbucket':
        return f'{repo}/branches/compare/{to_sha}%0D{from_sha}'
    return f'{repo}/compare/{from_sha}...{to_sha}'


def application_changes(app_obj, from_number, to_number, user=None):
    """Releases after `from_number` up to `to_number` (default: latest), newest first, plus Markdown."""
    versions = Version.query.filter_by(application_id=app_obj.id).order_by(Version.change_date.desc(), Version.id.desc()).all()
    if not versions:
        return {'versions': [], 'markdown': '', 'compare_url': None, 'from': from_number, 'to': to_number}
    by_number = {version.number: version for version in versions}
    to_version = by_number.get(to_number) if to_number else versions[0]
    if to_version is None:
        raise ValueError(f'Version {to_number} was not found.')
    from_version = by_number.get(from_number) if from_number else None
    from_tuple = safe_version_tuple(from_number) if from_number else None
    picked = []
    for version in versions:
        if version.change_date and to_version.change_date and version.change_date > to_version.change_date:
            continue
        if from_version is not None:
            if version.id == from_version.id or (version.change_date and from_version.change_date and version.change_date <= from_version.change_date):
                break
        elif from_tuple is not None:
            own = safe_version_tuple(version.number)
            if own is not None and own <= from_tuple:
                break
        picked.append(version)
        if len(picked) >= 200:
            break
    items = []
    for index, version in enumerate(picked):
        previous = picked[index + 1].number if index + 1 < len(picked) else (from_number or None)
        segment = changed_version_segment(previous, version.number) if previous else 'initial'
        items.append({
            'number': version.number,
            'date': format_datetime_for_user(version.change_date, user) if version.change_date else '',
            'actor': version.actor_username or '',
            'notes': version.notes or '',
            'segment': segment,
            'segment_label': SEGMENT_LABELS.get(segment, segment.title()),
            'commit_short': (version.commit_sha or '')[:8],
            'commit_url': commit_url(app_obj, version.commit_sha),
        })
    title = f'{app_obj.name} {from_number or ""} → {to_version.number}'.replace('  ', ' ')
    lines = [f'## {title}', '']
    for item in items:
        meta = ', '.join(filter(None, [item['segment_label'], item['date'], item['actor'], item['commit_short']]))
        lines.append(f"- **{item['number']}** ({meta})")
        for note_line in (item['notes'] or '').strip().splitlines():
            if note_line.strip():
                lines.append(f'  {note_line.strip()}')
    from_sha = from_version.commit_sha if from_version else None
    return {
        'from': from_number,
        'to': to_version.number,
        'versions': items,
        'markdown': '\n'.join(lines).strip() + '\n' if items else '',
        'compare_url': compare_url(app_obj, from_sha, to_version.commit_sha),
    }


def application_timeline(app_obj, days=90, now=None, user=None):
    """Releases and, per deployment, which version it ran when — for the environment timeline."""
    now = now or utc_now()
    days = max(7, min(int(days or 90), 365))
    start = now - timedelta(days=days)
    releases = Version.query.filter(Version.application_id == app_obj.id, Version.change_date >= start).order_by(Version.change_date).all()
    latest = latest_active_version(app_obj.id)
    lanes = []
    for item in application_deployment_states(app_obj, latest.number if latest else None, now):
        events = DeploymentVersionEvent.query.filter_by(deployment_id=item['id']).order_by(DeploymentVersionEvent.observed_at).all()
        before = [event for event in events if event.observed_at < start]
        inside = [event for event in events if event.observed_at >= start]
        segments = []
        if before:
            segments.append({'version': before[-1].version, 'at': start.isoformat() + 'Z', 'carried': True})
        for event in inside:
            segments.append({'version': event.version, 'at': event.observed_at.isoformat() + 'Z', 'carried': False})
        # What it reports now, when no recorded change covers it (e.g. history started after the deploy).
        reported = item.get('version')
        if reported and (not segments or segments[-1]['version'] != reported):
            deployment = db.session.get(ApplicationDeployment, item['id'])
            seen = deployment.last_checked_at if deployment and deployment.last_checked_at else now
            if not segments or seen < start:
                segments.append({'version': reported, 'at': start.isoformat() + 'Z', 'carried': True})
            else:
                segments.append({'version': reported, 'at': max(seen, start).isoformat() + 'Z', 'carried': False})
        lanes.append(dict(item, segments=segments))
    return {
        'start': start.isoformat() + 'Z',
        'end': now.isoformat() + 'Z',
        'days': days,
        'latest': latest.number if latest else None,
        'releases': [{
            'version': version.number,
            'at': version.change_date.isoformat() + 'Z',
            'date': format_datetime_for_user(version.change_date, user),
        } for version in releases if version.change_date],
        'lanes': lanes,
    }


FEED_DAYS = 7
FEED_LIMIT = 40
FEED_LIMIT_ALL = 100


def update_feed(user, days=FEED_DAYS, now=None, limit=FEED_LIMIT, everything=False, application=None):
    """What happened recently to the applications a user follows: starred ones, else the ones they can change
    (or every visible application with `everything`).
    Events: releases, a deployment reporting a new version, and health turning failing or recovering."""
    now = now or utc_now()
    since = now - timedelta(days=days)
    visible = visible_applications_for_user(user)
    favorite_ids = {favorite.application_id for favorite in user.favorites}
    scope = 'starred'
    apps = [] if everything else [app_obj for app_obj in visible if app_obj.id in favorite_ids]
    if everything:
        scope = 'all'
        apps = visible
    if not apps and not everything:
        scope = 'writable'
        apps = [app_obj for app_obj in visible if can_write_application(user, app_obj)]
    if not apps:
        scope = 'visible'
        apps = visible
    if application is not None:
        scope = 'application'
        apps = [application]
    by_id = {app_obj.id: app_obj for app_obj in apps}
    events = []
    if by_id:
        app_ids = list(by_id)
        released_at = {}
        history = {}
        for version in Version.query.filter(Version.application_id.in_(app_ids)).order_by(Version.change_date, Version.id).all():
            released_at.setdefault((version.application_id, version.number), version.change_date)
            previous = history.get(version.application_id)
            history[version.application_id] = version.number
            if version.change_date and version.change_date >= since:
                events.append({'kind': 'release', 'at': version.change_date, 'application_id': version.application_id,
                               'version': version.number, 'actor': version.actor_username or '', 'previous': previous,
                               'segment': changed_version_segment(previous, version.number) if previous else 'initial',
                               'notes': (version.notes or '').strip()[:400],
                               'commit_short': version.commit_sha[:8] if version.commit_sha else None,
                               'commit_url': commit_url(by_id[version.application_id], version.commit_sha) if version.commit_sha else None})
        deployments = {deployment.id: deployment for deployment in ApplicationDeployment.query.filter(ApplicationDeployment.application_id.in_(app_ids)).all()}
        if deployments:
            for event in DeploymentVersionEvent.query.filter(DeploymentVersionEvent.deployment_id.in_(list(deployments)), DeploymentVersionEvent.observed_at >= since).all():
                deployment = deployments[event.deployment_id]
                released = released_at.get((deployment.application_id, event.version))
                events.append({'kind': 'deployed', 'at': event.observed_at, 'application_id': deployment.application_id,
                               'version': event.version, 'deployment': deployment.name,
                               'environment': deployment_type_label(deployment.deployment_type),
                               'after_release_hours': round((event.observed_at - released).total_seconds() / 3600, 1) if released and event.observed_at >= released else None})
            checks = DeploymentCheck.query.filter(DeploymentCheck.deployment_id.in_(list(deployments)), DeploymentCheck.checked_at >= since) \
                .order_by(DeploymentCheck.deployment_id, DeploymentCheck.checked_at).all()
            previous = {}
            went_down = {}
            for check in checks:
                ok = check.health_status in ('healthy', 'reachable')
                before = previous.get(check.deployment_id)
                previous[check.deployment_id] = ok
                if before is None and ok or before == ok:
                    continue
                deployment = deployments[check.deployment_id]
                down_since = went_down.pop(check.deployment_id, None) if ok else None
                if not ok:
                    went_down[check.deployment_id] = check.checked_at
                events.append({'kind': 'recovered' if ok else 'down', 'at': check.checked_at, 'application_id': deployment.application_id,
                               'deployment': deployment.name, 'environment': deployment_type_label(deployment.deployment_type),
                               'down_hours': round((check.checked_at - down_since).total_seconds() / 3600, 1) if down_since else None})
    events.sort(key=lambda item: item['at'], reverse=True)
    seen_at = user.feed_seen_at
    items = []
    for event in events[:limit]:
        app_obj = by_id[event['application_id']]
        items.append(dict(event,
                          at=event['at'].isoformat() + 'Z',
                          when=relative_time_label(event['at'], now),
                          when_full=format_datetime_for_user(event['at'], user),
                          application_name=app_obj.name,
                          project_name=application_project_name(app_obj),
                          new=seen_at is None or event['at'] > seen_at))
    return {'scope': scope, 'days': days, 'items': items, 'unseen': sum(1 for item in items if item['new']),
            'has_starred': bool(favorite_ids)}


def overview_uptime(applications, now, days=UPTIME_DAYS):
    """Share of passing health checks across every deployment in scope, overall and per day."""
    deployment_types = {
        deployment.id: normalize_deployment_type(deployment.deployment_type)
        for app_obj in applications for deployment in app_obj.deployments
    }
    deployment_ids = list(deployment_types)
    start = (now - timedelta(days=days - 1)).replace(hour=0, minute=0, second=0, microsecond=0)
    per_day = {}
    per_type = {}
    if deployment_ids:
        for deployment_id, checked_at, health in DeploymentCheck.query.filter(
            DeploymentCheck.deployment_id.in_(deployment_ids), DeploymentCheck.checked_at >= start,
        ).with_entities(DeploymentCheck.deployment_id, DeploymentCheck.checked_at, DeploymentCheck.health_status):
            index = 0 if health in ('healthy', 'reachable') else 1
            per_day.setdefault(checked_at.date(), [0, 0])[index] += 1
            per_type.setdefault(deployment_types[deployment_id], [0, 0])[index] += 1
    passed = sum(day[0] for day in per_day.values())
    total = passed + sum(day[1] for day in per_day.values())
    daily = []
    for offset in range(days):
        day = (start + timedelta(days=offset)).date()
        up, down = per_day.get(day, (0, 0))
        daily.append({'date': day.isoformat(), 'percent': round(up * 100 / (up + down), 2) if up + down else None})
    # Per environment type, Production first: what the uptime rings show (outer ring = production).
    ring_order = {deployment_type: index for index, deployment_type in enumerate(('production', 'staging', 'testing', 'development'))}
    environments = [
        {
            'type': deployment_type, 'type_label': deployment_type_label(deployment_type),
            'checks': up + down, 'percent': round(up * 100 / (up + down), 2),
        }
        for deployment_type, (up, down) in sorted(per_type.items(), key=lambda item: ring_order.get(item[0], len(ring_order)))
        if up + down
    ]
    return {
        'days': days, 'checks': total, 'percent': round(passed * 100 / total, 2) if total else None,
        'daily': daily, 'environments': environments,
    }


def application_project_name(app_obj):
    """The project shown next to an application's name (its first project, as on the details page)."""
    return app_obj.projects[0].name if app_obj.projects else None


def build_overview_data(user, project_id=None, heatmap_start=None, heatmap_end=None):
    now = utc_now()
    applications, projects, selected_project, versions_by_app = overview_scope(user, project_id, load=(
        Application.deployments, Application.repository_branches, Application.version_increments))
    app_by_id = {app_obj.id: app_obj for app_obj in applications}
    nests = project_nest_states(projects, user)

    # Releases: this week vs last week, plus a 7-day sparkline.
    today = now.date()
    daily = [0] * 7
    this_week = last_week = 0
    for versions in versions_by_app.values():
        for version in versions:
            if not version.change_date:
                continue
            age_days = (today - version.change_date.date()).days
            if 0 <= age_days < 7:
                this_week += 1
                daily[6 - age_days] += 1
            elif 7 <= age_days < 14:
                last_week += 1

    recent = []
    all_versions = sorted(
        (version for versions in versions_by_app.values() for version in versions),
        key=lambda version: (version.change_date or datetime.min, version.id),
        reverse=True,
    )[:OVERVIEW_RECENT_LIMIT]
    for version in all_versions:
        history = versions_by_app[version.application_id]
        index = history.index(version)
        previous = history[index + 1].number if index + 1 < len(history) else None
        recent.append({
            'application_id': version.application_id,
            'application_name': app_by_id[version.application_id].name,
            'previous': previous,
            'version': version.number,
            'segment': changed_version_segment(previous, version.number) if previous else 'initial',
            'when': relative_time_label(version.change_date, now),
            'when_full': format_datetime_for_user(version.change_date, user) if version.change_date else '',
            'actor': version.actor_username,
            'notes': (version.notes or '').strip()[:400],
            'commit_short': version.commit_sha[:8] if version.commit_sha else None,
            'commit_url': commit_url(app_by_id[version.application_id], version.commit_sha) if version.commit_sha else None,
        })

    # Drift: every deployment of every application, compared with the latest release.
    rows = []
    healthy = total_deployments = down = behind = 0
    type_order = {deployment_type: index for index, deployment_type in enumerate(OVERVIEW_MATRIX_TYPES)}
    state_rank = {'down': 4, 'behind': 3, 'unknown': 2, 'unchecked': 1, 'current': 0}
    for app_obj in applications:
        history = versions_by_app[app_obj.id]
        latest = next((version.number for version in history if not version.withdrawn_at), None)
        latest_tuple = safe_version_tuple(latest) if latest else None
        deployments = []
        for deployment in app_obj.deployments:
            deployment_type = normalize_deployment_type(deployment.deployment_type)
            total_deployments += 1
            health = deployment.health_status or 'unknown'
            if health in ('healthy', 'reachable'):
                healthy += 1
            state, reported = deployment_drift_state(deployment, latest, latest_tuple)
            if state == 'down':
                down += 1
            if state == 'behind':
                behind += 1
            deployments.append({
                'id': deployment.id,
                'name': deployment.name,
                'type': deployment_type,
                'type_label': deployment_type_label(deployment_type),
                'state': state,
                'version': reported,
                'behind_by': releases_behind(history, reported),
                'checked': relative_time_label(deployment.last_checked_at, now) if deployment.last_checked_at else 'Never checked',
            })
        if deployments:
            deployments.sort(key=lambda item: (type_order.get(item['type'], len(type_order)), (item['name'] or '').lower()))
            current = sum(1 for item in deployments if item['state'] == 'current')
            worst = max(deployments, key=lambda item: state_rank[item['state']])['state']
            rows.append({
                'application_id': app_obj.id, 'application_name': app_obj.name, 'latest': latest,
                'deployments': deployments, 'current': current, 'total': len(deployments), 'worst': worst,
            })
    # Applications that drift (down, behind) first, then unknown, then fully current.
    rows.sort(key=lambda row: (-state_rank[row['worst']], row['application_name'].lower()))

    failing_branches = 0
    branch_total = 0
    for app_obj in applications:
        for branch in app_obj.repository_branches:
            if branch.is_default:
                branch_total += 1
                if (branch.build_status or '').lower() in ('failure', 'failed', 'error'):
                    failing_branches += 1

    writable = {app_obj.id for app_obj in applications if can_write_application(user, app_obj)}
    return {
        'generated_at': now.isoformat() + 'Z',
        'application_count': len(applications),
        'app_projects': {str(app_obj.id): application_project_name(app_obj) for app_obj in applications},
        'projects': [{'id': project.id, 'name': project.name, 'nest': nests.get(project.id, [])} for project in projects],
        'project_id': selected_project.id if selected_project else None,
        'project_name': selected_project.name if selected_project else None,
        'my_applications': overview_my_applications(user, applications, versions_by_app, writable, now),
        'heatmap': overview_release_heatmap(applications, versions_by_app, now, heatmap_start, heatmap_end),
        'attention': overview_attention(user, applications, writable, now, versions_by_app),
        'promotion': overview_promotion_times(applications),
        'promotion_pairs': overview_promotion_pairs(applications),
        'uptime': overview_uptime(applications, now),
        'totals': {
            'projects': 1 if selected_project else len(projects),
            'applications': len(applications),
            'deployments': sum(len(app_obj.deployments) for app_obj in applications),
            'releases': sum(len(versions) for versions in versions_by_app.values()),
        },
        'stats': {
            'releases_this_week': this_week,
            'releases_last_week': last_week,
            'releases_daily': daily,
            'deployments_total': total_deployments,
            'deployments_healthy': healthy,
            'deployments_down': down,
            'deployments_unknown': max(0, total_deployments - healthy - down),
            'environments_behind': behind,
            'failing_builds': failing_branches,
            'tracked_branches': branch_total,
        },
        'recent_releases': recent,
        'drift': {
            'rows': rows,
            'drifting': sum(1 for row in rows if row['worst'] in ('down', 'behind')),
        },
    }


OVERVIEW_MY_APPS_LIMIT = 12
OVERVIEW_RECENT_LIMIT = 30
OVERVIEW_HEATMAP_DAYS = 90
OVERVIEW_HEATMAP_PRESETS = (30, 90, 180, 365)
OVERVIEW_HEATMAP_MAX_DAYS = 731
OVERVIEW_HEATMAP_DAILY_LIMIT = 120  # longer periods are shown one square per week
STALE_KEY_DAYS = 90


def application_list_deployments(app_obj, latest):
    """Compact per-deployment signals for the Applications table: health and whether the deployment
    runs the latest release. health: up, down or unknown; on_latest: True, False or None (not known)."""
    latest_tuple = safe_version_tuple(latest) if latest else None
    items = []
    for deployment in app_obj.deployments:
        deployment_type = normalize_deployment_type(deployment.deployment_type)
        state, reported = deployment_drift_state(deployment, latest, latest_tuple)
        health = deployment.health_status or 'unknown'
        items.append({
            'name': deployment.name,
            'type': deployment_type,
            'type_label': deployment_type_label(deployment_type),
            'health': 'down' if health == 'unhealthy' else 'up' if health in ('healthy', 'reachable') else 'unknown',
            'version': reported,
            'on_latest': True if state == 'current' else False if state == 'behind' else None,
        })
    return items


def application_health_summary(app_obj):
    """Worst health across an application's deployments: down, unknown, healthy or none."""
    states = [deployment.health_status or 'unknown' for deployment in app_obj.deployments]
    if not states:
        return 'none'
    if 'unhealthy' in states:
        return 'down'
    if all(state in ('healthy', 'reachable') for state in states):
        return 'healthy'
    return 'unknown'


def overview_my_applications(user, applications, versions_by_app, writable, now):
    """Starred applications first, then every other application the user can open (read-only
    included), most recently released first."""
    favorite_ids = {favorite.application_id for favorite in (user.favorites if user else [])}
    mine = list(applications)
    # A withdrawn release is not the latest one: the pipeline and the details page skip it as well.
    versions_by_app = {app_id: [version for version in versions if not version.withdrawn_at] for app_id, versions in versions_by_app.items()}

    def sort_key(app_obj):
        history = versions_by_app.get(app_obj.id) or []
        last = history[0].change_date if history and history[0].change_date else datetime.min
        return (app_obj.id not in favorite_ids, -last.timestamp() if last != datetime.min else 0, app_obj.name.lower())

    mine.sort(key=sort_key)
    items = []
    for app_obj in mine[:OVERVIEW_MY_APPS_LIMIT]:
        history = versions_by_app.get(app_obj.id) or []
        latest = history[0] if history else None
        items.append({
            'application_id': app_obj.id,
            'application_name': app_obj.name,
            'favorite': app_obj.id in favorite_ids,
            'can_write': app_obj.id in writable,
            'latest': latest.number if latest else None,
            'released': relative_time_label(latest.change_date, now) if latest and latest.change_date else '',
            'health': application_health_summary(app_obj),
            'deployments': len(app_obj.deployments),
        })
    return {'items': items, 'total': len(mine), 'favorite_ids': sorted(favorite_ids)}


def overview_heatmap_range(days=None, start=None, end=None, now=None):
    """Resolve the heatmap period to (first_day, last_day). Accepts a preset length in days
    or an explicit ISO date range; raises ValueError on anything else."""
    today = (now or utc_now()).date()
    if start or end:
        if not (start and end):
            raise ValueError('Choose both a start and an end date.')
        try:
            first = date.fromisoformat(start)
            last = date.fromisoformat(end)
        except (TypeError, ValueError):
            raise ValueError('Dates must look like 2026-01-31.')
        if first > last:
            raise ValueError('The start date must be before the end date.')
        if last > today:
            last = today
        if first > today:
            raise ValueError('The start date is in the future.')
        if (last - first).days + 1 > OVERVIEW_HEATMAP_MAX_DAYS:
            raise ValueError('Choose a period of two years or less.')
        return first, last
    try:
        days = int(days or OVERVIEW_HEATMAP_DAYS)
    except (TypeError, ValueError):
        raise ValueError('Unknown period.')
    if days not in OVERVIEW_HEATMAP_PRESETS:
        raise ValueError('Unknown period.')
    return today - timedelta(days=days - 1), today


def releases_behind(history, reported):
    """How many releases are newer than the version a deployment reports (history is newest
    first). None when the deployment reports nothing usable."""
    if not reported or not history:
        return None
    for index, version in enumerate(history):
        if version.number == reported:
            return index
    reported_tuple = safe_version_tuple(reported)
    if reported_tuple is None:
        return None
    return sum(1 for version in history if (safe_version_tuple(version.number) or ()) > reported_tuple)


OVERVIEW_STRAND_MARKS = 80


def overview_release_heatmap(applications, versions_by_app, now, start=None, end=None):
    """Releases per application for a period (default: the last 90 days), busiest applications
    first. Up to 120 days one square is a day; longer periods use one square per week."""
    if start is None or end is None:
        start, end = overview_heatmap_range(now=now)
    span = (end - start).days + 1
    bucket_days = 1 if span <= OVERVIEW_HEATMAP_DAILY_LIMIT else 7
    buckets = -(-span // bucket_days)
    totals = [0] * buckets
    # Columns of the chart: days up to a month, weeks after that; each split by the kind of bump.
    chart_days = 1 if span <= 31 else 7
    chart_buckets = -(-span // chart_days)
    chart = {segment: [0] * chart_buckets for segment in ('major', 'minor', 'patch', 'other')}
    previous_total = 0
    previous_start = start - timedelta(days=span)
    rows = []
    for app_obj in applications:
        counts = [0] * buckets
        marks = []
        history = versions_by_app.get(app_obj.id) or []
        for index, version in enumerate(history):
            if not version.change_date:
                continue
            day = version.change_date.date()
            offset = (day - start).days
            if 0 <= offset < span:
                counts[offset // bucket_days] += 1
                totals[offset // bucket_days] += 1
                older = history[index + 1].number if index + 1 < len(history) else None
                segment = changed_version_segment(older, version.number) if older else 'other'
                chart[segment if segment in chart else 'other'][offset // chart_days] += 1
                marks.append([offset, segment if segment in chart else 'other'])
            elif previous_start <= day < start:
                previous_total += 1
        total = sum(counts)
        if total:
            # Each release as (day offset, kind of bump), oldest first, for the release strand.
            marks.sort()
            rows.append({'application_id': app_obj.id, 'application_name': app_obj.name, 'counts': counts, 'total': total,
                         'marks': marks[-OVERVIEW_STRAND_MARKS:]})
    rows.sort(key=lambda row: (-row['total'], row['application_name'].lower()))
    return {
        'start': start.isoformat(),
        'end': end.isoformat(),
        'days': span,
        'bucket_days': bucket_days,
        'buckets': buckets,
        'rows': rows,
        'more': 0,
        'totals': totals,
        'chart_days': chart_days,
        'chart': chart,
        'previous_total': previous_total,
        'application_count': len(applications),
        'max': max([count for row in rows for count in row['counts']] or [0]),
    }


def increment_warnings(increment, app_obj=None, now=None):
    """Problems with a release key (increment) that do not stop the application itself:
    - owner: the person the key belongs to is disabled, removed or can no longer change the
      application, so releases sent with this key will be refused;
    - stale: an enabled key unused for more than STALE_KEY_DAYS days, probably safe to turn off.
    A key without an active owner is not also reported as stale."""
    now = now or utc_now()
    app_obj = app_obj or increment.application
    owner = increment.user
    if not (owner and owner.is_active and can_write_application(owner, app_obj)):
        reason = ('disabled' if not owner.is_active else 'no_access') if owner else 'removed'
        text = {
            'disabled': f'{owner.username} is disabled' if owner else '',
            'no_access': f'{owner.username} can no longer release this application' if owner else '',
            'removed': 'The owner was removed',
        }[reason]
        return [{'code': 'owner', 'reason': reason, 'owner': owner.username if owner else None,
                 'text': text + '. Releases sent with this key will be refused.'}]
    if not increment.is_enabled:
        return []
    last_used = increment.last_used_at or increment.created_at
    if last_used and (now - last_used).days > STALE_KEY_DAYS:
        days = (now - last_used).days
        used = relative_time_label(increment.last_used_at, now) if increment.last_used_at else None
        return [{'code': 'stale', 'days': days, 'used': used,
                 'text': ('Never used since it was created' if not increment.last_used_at else f'Last used {used}')
                         + f'. Keys unused for more than {STALE_KEY_DAYS} days are worth turning off.'}]
    return []


def deployment_release_relation(reported, latest_number, known, withdrawn=()):
    """How a reported version compares with the release history: current, behind, ahead (newer than the
    latest release and never released), unreleased (not in the history at all), withdrawn (a release that
    was withdrawn) or None (nothing reported)."""
    if not reported:
        return None
    key = normalize_release_number(reported)
    if key in withdrawn:
        return 'withdrawn'
    if latest_number and key == normalize_release_number(latest_number):
        return 'current'
    reported_tuple, latest_tuple = safe_version_tuple(key), safe_version_tuple(normalize_release_number(latest_number))
    if key not in known:
        return 'ahead' if reported_tuple and latest_tuple and reported_tuple > latest_tuple else 'unreleased'
    if reported_tuple and latest_tuple and reported_tuple > latest_tuple:
        return 'current'     # a newer release that is not the latest by date: nothing to fix
    return 'behind'


def release_index(app_ids):
    """application id -> (latest Version that is not withdrawn, set of normalized released numbers,
    set of normalized withdrawn numbers). Applications whose every release was withdrawn are left out."""
    index = {}
    if not app_ids:
        return index
    rows = Version.query.filter(Version.application_id.in_(tuple(app_ids))).order_by(Version.change_date.desc(), Version.id.desc()).all()
    known, withdrawn, latest = {}, {}, {}
    for version in rows:
        number = normalize_release_number(version.number)
        known.setdefault(version.application_id, set()).add(number)
        if version.withdrawn_at:
            withdrawn.setdefault(version.application_id, set()).add(number)
        else:
            latest.setdefault(version.application_id, version)
    for app_id, version in latest.items():
        index[app_id] = (version, known[app_id], withdrawn.get(app_id, set()))
    return index


def latest_active_version(app_id):
    """The newest release that was not withdrawn: what deployments are compared with."""
    return Version.query.filter(Version.application_id == app_id, Version.withdrawn_at.is_(None)).order_by(
        Version.change_date.desc(), Version.id.desc()).first()


def release_step(latest_number, reported):
    """How a version that was never released follows the latest release, in semantic versioning terms.

    kind: next (the next patch, minor or major), jump (numbers are skipped), prerelease (a pre-release
    or build of a version), older (lower than the latest release) or unknown (not a semantic version).
    """
    latest_key, reported_key = normalize_release_number(latest_number), normalize_release_number(reported)
    try:
        lmaj, lmin, lpat, lbuild, lpre = parse_version_number(latest_key)
        rmaj, rmin, rpat, rbuild, rpre = parse_version_number(reported_key)
    except (ValueError, TypeError):
        return {'kind': 'unknown', 'part': None, 'expected': [],
                'text': f'{reported} is not a semantic version, so Vermicelli cannot tell how it follows {latest_number}.'}
    expected = [f'{lmaj}.{lmin}.{lpat + 1}', f'{lmaj}.{lmin + 1}.0', f'{lmaj + 1}.0.0']
    if lpre:
        expected.insert(0, f'{lmaj}.{lmin}.{lpat}')
    latest_core, reported_core = (lmaj, lmin, lpat), (rmaj, rmin, rpat)
    reported_tuple, latest_tuple = safe_version_tuple(reported_key), safe_version_tuple(latest_key)
    base = {'expected': expected}
    if reported_tuple and latest_tuple and reported_tuple < latest_tuple:
        return dict(base, kind='older', part=None,
                    text=f'{reported} is older than the latest release {latest_number} and was never released: '
                         'usually a hotfix branch, a manual build or a rollback to an unrecorded build.')
    if rpre:
        return dict(base, kind='prerelease', part=None,
                    text=f'{reported} is a pre-release of {rmaj}.{rmin}.{rpat}. Pre-releases usually run on test '
                         'environments and are not recorded as releases.')
    if reported_core == latest_core:
        if lpre:
            return dict(base, kind='next', part='release',
                        text=f'{reported} is the final release of the pre-release {latest_number}: a normal next step.')
        if rbuild is not None and rbuild == (lbuild or 0) + 1:
            return dict(base, kind='next', part='build', text=f'{reported} is the next build of {latest_number}.')
        return dict(base, kind='jump', part='build',
                    text=f'{reported} skips build numbers after {latest_number}.')
    parts = {expected[-3]: 'patch', expected[-2]: 'minor', expected[-1]: 'major'}
    core_text = f'{rmaj}.{rmin}.{rpat}'
    if core_text in parts and (rbuild is None or rbuild <= 1):
        return dict(base, kind='next', part=parts[core_text],
                    text=f'{reported} is the next {parts[core_text]} version after {latest_number}, as semantic versioning expects.')
    return dict(base, kind='jump', part=None,
                text=f'{reported} skips versions: after {latest_number} semantic versioning expects '
                     f'{", ".join(expected[:-1])} or {expected[-1]}. Recording it leaves a gap in the history.')


def _option(option_id, label, text, recommended=False, warning=None):
    return {'id': option_id, 'label': label, 'text': text, 'recommended': recommended, 'warning': warning}


# Vermicelli does not deploy, roll back or touch a registry. The labels say what happens here: a check,
# a change of the release history, or hiding the item. The work to do outside is in the item's "detail".

def unreleased_fix(step, ahead, environment_type):
    """What most likely has to happen: record | accept | redeploy."""
    if step['kind'] == 'next' and ahead:
        return 'record'
    if step['kind'] == 'prerelease' and environment_type != 'production':
        return 'accept'
    return 'redeploy'


def unreleased_options(reported, latest_number, step, ahead, environment_type, window_label):
    """What can be done about a deployment that runs a version that was never released."""
    fix = unreleased_fix(step, ahead, environment_type)
    options = []
    if ahead and step['kind'] in ('next', 'jump', 'prerelease'):
        warning = None
        if step['kind'] == 'jump':
            warning = step['text']
        elif step['kind'] == 'prerelease':
            warning = f'{reported} becomes the latest release, so every deployment is compared with a pre-release.'
        options.append(_option('record', f'Record {reported} as a release',
            'For a legitimate build that was released outside Vermicelli (a manual deploy, a CI job without the '
            f'increment step). Adds {reported} to the release history as the latest release.',
            fix == 'record', warning))
    options.append(_option('check', 'Check now',
        f'Asks the deployment for its version and health. The item closes if it no longer runs {reported}.',
        fix == 'redeploy'))
    options.append(_option('redeploy', f'Hide for {window_label} while I roll back',
        f'You roll back to {latest_number} with your own deploy tool. The item returns if the deployment '
        f'still reports {reported} after {window_label}.'))
    options.append(_option('accept', 'Hide until the version changes',
        f'For a test, pre-release or hotfix build that stays here on purpose. {reported} is not added to the release history.',
        fix == 'accept', 'Production should run released versions.' if environment_type == 'production' else None))
    return options


def commit_options(reported, environment_type, window_label):
    return [
        _option('check', 'Check now',
                'Asks the deployment for its version, commit and health. The item closes if the commit is the released one.', True),
        _option('redeploy', f'Hide for {window_label} while I redeploy',
                f'You deploy the released build of {reported} with your own deploy tool. The item returns if the '
                f'deployment still reports the other commit after {window_label}.'),
        _option('accept', 'Hide until the commit changes',
                'For a build that runs here on purpose, such as a local or debug build.',
                False, 'Production should run released builds.' if environment_type == 'production' else None),
    ]


def behind_options(reported, latest_number, window_label):
    return [
        _option('check', 'Check now',
                f'Asks the deployment for its version and health. The item closes if it already runs {latest_number}.', True),
        _option('deploy', f'Hide for {window_label} while I deploy',
                f'You deploy {latest_number} with your own CI job. The item returns if the deployment still reports '
                f'{reported} after {window_label}.'),
        _option('hold', 'Hide until the next release',
                f'For a deployment that stays on {reported} on purpose (a frozen region, a customer pin). '
                f'The item returns when a release newer than {latest_number} comes out and this deployment is behind it.'),
    ]


def unverified_options(version_number, status, previous_number):
    compared = f' Deployments are compared with {previous_number} again.' if previous_number else ''
    return [
        _option('check', 'Check all deployments now',
                f'Asks every deployment for its version and health. The item closes if a healthy one runs {version_number}.', True),
        _option('snooze', 'Hide for a while',
                'For a slow or scheduled rollout (a release window, a manual approval). '
                f'The item returns if no healthy deployment reports {version_number} by then.'),
        _option('withdraw', f'Mark {version_number} as withdrawn',
                f'For a release that will not ship. Changes the release history in Vermicelli only: tags, images and '
                f'servers stay as they are. {version_number} is no longer expected anywhere and its number is never reused.' + compared),
    ]


ACK_KINDS = ('unreleased', 'commit', 'behind', 'unverified')
ACK_ACTIONS = {'unreleased': ('redeploy', 'accept'), 'commit': ('redeploy', 'accept'), 'behind': ('deploy', 'hold'), 'unverified': ('snooze',)}
ACK_SNOOZE_CHOICES = (60, 240, 1440, 4320)


def active_acknowledgements(app_ids, now):
    """(application id, kind, deployment id, version) -> acknowledgement, for those still in force."""
    if not app_ids:
        return {}
    rows = AttentionAcknowledgement.query.filter(AttentionAcknowledgement.application_id.in_(tuple(app_ids))).all()
    active = {}
    for row in rows:
        if row.until is not None and naive_utc(row.until) <= now:
            continue
        active[(row.application_id, row.kind, row.deployment_id, row.version)] = row
    return active


def acknowledgement_key(item):
    if item['type'] == 'unreleased':
        return (item['application_id'], 'unreleased', item['deployment_id'], normalize_release_number(item['version']))
    if item['type'] == 'commit':
        return (item['application_id'], 'commit', item['deployment_id'], item['ack_version'])
    if item['type'] == 'behind':
        return (item['application_id'], 'behind', item['deployment_id'], normalize_release_number(item['to']))
    if item['type'] == 'unverified':
        return (item['application_id'], 'unverified', None, normalize_release_number(item['version']))
    return None


ACK_ACTION_TEXT = {
    'redeploy': 'Hidden during a rollback', 'accept': 'Hidden until the version changes', 'deploy': 'Hidden during a deploy',
    'hold': 'Hidden until the next release', 'snooze': 'Hidden for a while',
}


def deployment_version_issues(app_obj, now, window_minutes=None, index=None, skip_behind=False, commits=None):
    """Deployments whose version does not match the release history, each with what can be done about it.

    unreleased  reports a version that was never released in Vermicelli (ahead: newer than the latest)
    withdrawn   still runs a release that was withdrawn
    commit      reports a released version, but was built from another commit than that release
    behind      still runs an older release after the rollout window has passed since the latest one
    """
    index = index if index is not None else release_index([app_obj.id])
    if app_obj.id not in index:
        return []
    latest, known, withdrawn = index[app_obj.id]
    commits = (release_commits([app_obj.id]) if commits is None else commits).get(app_obj.id, {})
    window_minutes = window_minutes or rollout_window_minutes()
    window = timedelta(minutes=window_minutes)
    window_label = release_age_label(window_minutes / 60)
    released_for = now - (naive_utc(latest.change_date) or now)
    items = []
    for deployment in sorted(app_obj.deployments, key=lambda d: (d.deployment_type or '', d.name.lower())):
        if not deployment.last_checked_at:
            continue
        reported = reported_deployment_version(deployment.version_response)
        relation = deployment_release_relation(reported, latest.number, known, withdrawn)
        environment_type = normalize_deployment_type(deployment.deployment_type)
        environment = deployment_type_label(environment_type)
        base = {
            'deployment_id': deployment.id, 'deployment': deployment.name, 'environment': environment,
            'environment_type': environment_type,
            'application_id': app_obj.id, 'application_name': app_obj.name,
            'version': reported, 'latest': latest.number,
            'checked': relative_time_label(deployment.last_checked_at, now),
        }
        code = deployment_commit_state(deployment, commits, app_obj)
        if relation in ('ahead', 'unreleased'):
            ahead = relation == 'ahead'
            step = release_step(latest.number, reported)
            options = unreleased_options(reported, latest.number, step, ahead, environment_type, window_label)
            fix = unreleased_fix(step, ahead, environment_type)
            advice = {
                'record': f'If the build is legitimate, record {reported} as a release.',
                'accept': 'If it is a test build, it can stay here without being released.',
                'redeploy': f'Roll back to {latest.number} with your deploy tool, unless the build is here on purpose.',
            }[fix]
            items.append(dict(base, type='unreleased', severity='warning', ahead=ahead, step=step, options=options,
                title=f'{deployment.name} runs {reported}, which was never released',
                detail=step['text'] + ' ' + advice,
                resolution=fix))
        elif relation == 'withdrawn':
            items.append(dict(base, type='unreleased', severity='warning', ahead=False, withdrawn=True,
                step={'kind': 'withdrawn', 'part': None, 'expected': [], 'text': f'{reported} was withdrawn.'},
                options=[
                    _option('check', 'Check now',
                            f'Asks the deployment for its version and health. The item closes if it no longer runs {reported}.', True),
                    _option('redeploy', f'Hide for {window_label} while I roll back',
                            f'You roll back to {latest.number} with your own deploy tool. The item returns if the deployment '
                            f'still reports {reported} after {window_label}.'),
                    _option('restore', f'Undo the withdrawal of {reported}',
                            f'{reported} counts as a normal release again in the release history.'),
                ],
                title=f'{deployment.name} runs {reported}, which was withdrawn',
                detail=f'{reported} was withdrawn, but this deployment still runs it. Roll back to {latest.number} with your deploy tool, or undo the withdrawal.',
                resolution='redeploy'))
        elif code['commit_check'] == 'mismatch':
            items.append(dict(base, type='commit', severity='warning',
                commit_short=code['commit_short'], commit_url=code['commit_url'],
                released_commit_short=code['released_commit_short'], released_commit_url=code['released_commit_url'],
                # Decisions are about this build: another commit under the same number shows the item again.
                ack_version=f'{normalize_release_number(reported)}@{code["commit_short"]}'[:64],
                options=commit_options(reported, environment_type, window_label),
                title=f'{deployment.name} runs {reported} built from another commit',
                detail=f'{reported} was released from commit {code["released_commit_short"]}, but this deployment reports '
                       f'{code["commit_short"]}. Deploy the released build again, or find out who built this one.',
                resolution='redeploy'))
        elif relation == 'behind' and not skip_behind and released_for >= window:
            released = release_age_label(released_for.total_seconds() / 3600)
            items.append(dict(base, type='behind', severity='warning', **{'from': reported, 'to': latest.number},
                released=released, options=behind_options(reported, latest.number, window_label),
                title=f'{deployment.name} still runs {reported}',
                detail=f'{latest.number} was released {released} ago. Run your deploy job for it, unless this deployment stays on {reported} on purpose.',
                resolution='deploy'))
    return items


def unverified_releases(app_obj, versions):
    """[the latest release, the one before it] when no healthy deployment has reported the latest yet, else [].
    versions: newest first."""
    if not any((d.base_url or '').strip() for d in app_obj.deployments):
        return []
    active = [version for version in versions if version.withdrawn_at is None][:2]
    return active if active and active[0].verified_at is None else []


def unverified_release_attention(app_obj, now, active, window_minutes, history):
    """The latest release if no healthy deployment has reported it in time. active: from unverified_releases()."""
    if not active:
        return []
    latest = active[0]
    info = release_verifications(app_obj.id, [latest], now=now, window_minutes=window_minutes, history=history)[latest.id]
    if info['status'] not in ('overdue', 'failing'):
        return []
    previous = active[1].number if len(active) > 1 else None
    return [{
        'type': 'unverified', 'severity': 'warning', 'status': info['status'],
        'version': latest.number, 'previous': previous, 'age': release_age_label(info['age_hours']), 'seen_in': info['seen_in'],
        'application_id': app_obj.id, 'application_name': app_obj.name,
        'deployment_ids': [d.id for d in app_obj.deployments if (d.base_url or '').strip()],
        'title': f'{latest.number} is not verified in any deployment',
        'detail': release_status_message(latest.number, info) + (
            ' Check the deployment\'s health.' if info['status'] == 'failing'
            else ' Check whether the deploy job ran, give it more time, or mark the release as withdrawn if it will not ship.'),
        'resolution': 'health' if info['status'] == 'failing' else 'deploy',
        'options': unverified_options(latest.number, info['status'], previous),
        'snooze_choices': [{'minutes': minutes, 'label': release_age_label(minutes / 60)} for minutes in ACK_SNOOZE_CHOICES],
    }]


def overview_attention(user, applications, writable, now, versions_by_app):
    """Things a person who can change the application should fix. Only writable applications are listed."""
    items = []
    window_minutes = rollout_window_minutes()
    index = release_index(writable)
    commits = release_commits(writable)
    waiting = {app_obj.id: unverified_releases(app_obj, versions_by_app[app_obj.id]) for app_obj in applications if app_obj.id in writable}
    histories = release_histories([app_id for app_id, active in waiting.items() if active])
    for app_obj in applications:
        if app_obj.id not in writable:
            continue
        for deployment in app_obj.deployments:
            if deployment.health_status == 'unhealthy':
                items.append({
                    'type': 'health', 'severity': 'danger', 'deployment_id': deployment.id,
                    'deployment': deployment.name,
                    'environment': deployment_type_label(normalize_deployment_type(deployment.deployment_type)),
                    'checked': relative_time_label(deployment.last_checked_at, now) if deployment.last_checked_at else None,
                    'application_id': app_obj.id, 'application_name': app_obj.name,
                    'app_owner': app_obj.owner.username if app_obj.owner_user_id and app_obj.owner else None,
                    'oncall': app_obj.oncall_contact or None,
                    'title': f'{deployment.name} is failing its health check',
                    'detail': f'Last checked {relative_time_label(deployment.last_checked_at, now)}' if deployment.last_checked_at else 'Never checked',
                })
        for increment in app_obj.version_increments:
            for warning in increment_warnings(increment, app_obj, now):
                if warning['code'] == 'owner':
                    items.append({
                        'type': 'owner', 'severity': 'warning', 'increment': increment.name,
                        'owner': warning['owner'], 'reason': warning['reason'],
                        'application_id': app_obj.id, 'application_name': app_obj.name,
                        'title': f'Increment "{increment.name}" has no active owner',
                        'detail': warning['text'],
                    })
                else:
                    items.append({
                        'type': 'key', 'severity': 'warning', 'increment': increment.name,
                        'days': warning['days'], 'used': warning['used'],
                        'application_id': app_obj.id, 'application_name': app_obj.name,
                        'title': f'Key "{increment.name}" unused for {warning["days"]} days',
                        'detail': warning['text'],
                    })
        unverified = unverified_release_attention(app_obj, now, waiting[app_obj.id], window_minutes, histories.get(app_obj.id))
        items.extend(unverified)
        # While the latest release has reached no deployment, one item for it says enough.
        items.extend(deployment_version_issues(app_obj, now, window_minutes, index, skip_behind=bool(unverified), commits=commits))
    # Items someone already decided about are set aside until the time or the version changes.
    active = active_acknowledgements([app_obj.id for app_obj in applications if app_obj.id in writable], now)
    shown, hidden = [], []
    for item in items:
        key = acknowledgement_key(item)
        ack = active.get(key) if key else None
        if ack is None:
            shown.append(item)
            continue
        hidden.append(dict(item, acknowledgement={
            'id': ack.id, 'action': ack.action, 'action_label': ACK_ACTION_TEXT.get(ack.action, ack.action),
            'by': ack.created_by, 'note': ack.note or '',
            'remaining': release_age_label(max(0.0, (naive_utc(ack.until) - now).total_seconds()) / 3600) if ack.until else None,
            'until_change': ack.until is None,
        }))
    problem = backup_problem(now) if user is not None and has_platform_role(user, PLATFORM_ADMIN) else None
    if problem:
        shown.append({'type': 'backup', 'severity': 'danger', 'application_id': None, 'application_name': '',
                      'title': 'Scheduled backups are failing', 'detail': problem, 'resolution': 'backup'})
    order = {'backup': -1, 'health': 0, 'unverified': 1, 'unreleased': 2, 'commit': 3, 'behind': 4, 'owner': 5, 'key': 6}
    shown.sort(key=lambda item: (order[item['type']], item['application_name'].lower()))
    hidden.sort(key=lambda item: (order[item['type']], item['application_name'].lower()))
    counts = {kind: sum(1 for item in shown if item['type'] == kind) for kind in order if kind != 'backup' or problem}
    return {'items': shown, 'hidden': hidden, 'counts': counts, 'writable_count': len(writable)}


PROMOTION_STAGES = ('development', 'testing', 'staging', 'production')
PROMOTION_PAIRS = tuple((source, target) for i, source in enumerate(PROMOTION_STAGES) for target in PROMOTION_STAGES[i + 1:])


def _first_seen_versions(app_ids, deployment_types):
    first_seen = {}
    events = DeploymentVersionEvent.query.filter(
        DeploymentVersionEvent.application_id.in_(app_ids),
        DeploymentVersionEvent.deployment_type.in_(tuple(deployment_types)),
    ).all()
    for event in events:
        key = (event.application_id, event.version, event.deployment_type)
        if key not in first_seen or event.observed_at < first_seen[key]:
            first_seen[key] = event.observed_at
    return first_seen


def _promotion_rows(first_seen, names, source, target):
    samples = {}
    for (app_id, version, deployment_type), seen in first_seen.items():
        if deployment_type != target:
            continue
        started = first_seen.get((app_id, version, source))
        if started and seen >= started:
            samples.setdefault(app_id, []).append((seen, (seen - started).total_seconds() / 3600, version))
    rows = []
    for app_id, values in samples.items():
        values.sort(reverse=True)
        recent = values[:10]
        rows.append({
            'application_id': app_id,
            'application_name': names[app_id],
            'average_hours': round(sum(hours for _, hours, _ in recent) / len(recent), 1),
            'last_hours': round(recent[0][1], 1),
            'last_version': recent[0][2],
            'samples': len(recent),
        })
    rows.sort(key=lambda row: row['average_hours'], reverse=True)
    return rows


def overview_promotion_times(applications, source='staging', target='production'):
    """Average time between a version first appearing on one environment and first appearing on a later one."""
    app_ids = [app_obj.id for app_obj in applications]
    if not app_ids:
        return {'rows': [], 'source': source, 'target': target}
    names = {app_obj.id: app_obj.name for app_obj in applications}
    first_seen = _first_seen_versions(app_ids, (source, target))
    return {'rows': _promotion_rows(first_seen, names, source, target), 'source': source, 'target': target}


def overview_promotion_pairs(applications):
    """Promotion times for every earlier → later pair of environments, keyed "source>target".
    Pairs without any measured version are left out."""
    app_ids = [app_obj.id for app_obj in applications]
    if not app_ids:
        return {}
    names = {app_obj.id: app_obj.name for app_obj in applications}
    first_seen = _first_seen_versions(app_ids, PROMOTION_STAGES)
    pairs = {}
    for source, target in PROMOTION_PAIRS:
        rows = _promotion_rows(first_seen, names, source, target)
        if rows:
            pairs[f'{source}>{target}'] = {'rows': rows, 'source': source, 'target': target}
    return pairs


SUMMARY_WEEKS = 12
SUMMARY_RECENT = 5
SUMMARY_VERSION_CHOICES = 500
APP_EVENT_DAYS = 30
APP_EVENT_LIMIT = 300
INCIDENT_DAYS = 30
INCIDENT_LIST_LIMIT = 20


def application_summary(app_obj, user=None, now=None):
    """Everything the application page's Overview tab shows at a glance: where each version runs,
    uptime, staging → production time, release rhythm, recent releases and the default branch build."""
    now = now or utc_now()
    versions = sorted((version for version in app_obj.versions if version.change_date), key=lambda version: version.change_date)
    latest = versions[-1] if versions else None
    latest_number = latest.number if latest else None

    deployments = application_deployment_states(app_obj, latest_number, now)
    pipeline = []
    for item in deployments:
        if not pipeline or pipeline[-1]['type'] != item['type']:
            pipeline.append({'type': item['type'], 'type_label': item['type_label'], 'deployments': []})
        pipeline[-1]['deployments'].append(item)
    other_commit = sum(1 for item in deployments if item['commit_check'] == 'mismatch')
    current = sum(1 for item in deployments if item['state'] == 'current' and item['commit_check'] != 'mismatch')

    promotion_rows = overview_promotion_times([app_obj])['rows']
    promotion = promotion_rows[0] if promotion_rows else None

    today = now.date()
    weekly = [0] * SUMMARY_WEEKS
    last_90 = previous_90 = 0
    for version in versions:
        age = (today - version.change_date.date()).days
        if 0 <= age < SUMMARY_WEEKS * 7:
            weekly[SUMMARY_WEEKS - 1 - age // 7] += 1
        if 0 <= age < 90:
            last_90 += 1
        elif 90 <= age < 180:
            previous_90 += 1
    recent_dates = [version.change_date for version in versions[-11:]]
    gaps = [(later - earlier).total_seconds() / 86400 for earlier, later in zip(recent_dates, recent_dates[1:])]

    recent = []
    for index in range(len(versions) - 1, max(-1, len(versions) - 1 - SUMMARY_RECENT), -1):
        version = versions[index]
        previous = versions[index - 1].number if index > 0 else None
        recent.append({
            'version': version.number,
            'previous': previous,
            'segment': changed_version_segment(previous, version.number) if previous else 'initial',
            'when': relative_time_label(version.change_date, now),
            'date': format_datetime_for_user(version.change_date, user),
            'notes': version.notes or '',
            'actor': version.actor_username or '',
            'source': version.source or '',
            'commit_short': (version.commit_sha or '')[:8],
            'commit_url': commit_url(app_obj, version.commit_sha),
            'running_on': list(dict.fromkeys(item['type_label'] for item in deployments if item['version'] == version.number)),
        })

    branch = next((item for item in app_obj.repository_branches if item.is_default), None) or (app_obj.repository_branches[0] if app_obj.repository_branches else None)
    build = None
    if branch:
        build = {
            'branch': branch.branch_name,
            'status': branch.build_status or 'unknown',
            'status_label': repository_build_status_label(branch.build_status),
            'commit_short': (branch.commit_sha or '')[:8],
            'commit_note': branch.commit_note or '',
            'when': relative_time_label(branch.last_commit_at, now) if branch.last_commit_at else None,
            'url': branch.branch_url,
        }

    return {
        'latest': {
            'version': latest_number,
            'when': relative_time_label(latest.change_date, now) if latest else None,
            'segment': recent[0]['segment'] if recent else None,
        },
        'releases': {
            'total': len(versions),
            'last_90_days': last_90,
            'previous_90_days': previous_90,
            'weekly': weekly,
            'average_gap_days': round(sum(gaps) / len(gaps), 1) if gaps else None,
            'first': format_datetime_for_user(versions[0].change_date, user) if versions else None,
        },
        'deployments': {'total': len(deployments), 'current': current, 'other_commit': other_commit, 'pipeline': pipeline},
        'uptime': overview_uptime([app_obj], now),
        'promotion': promotion,
        'recent': recent,
        'build': build,
        'versions': [version.number for version in reversed(versions)][:SUMMARY_VERSION_CHOICES],
        'incidents': application_incidents(app_obj, user, now),
        'ownership': application_ownership(app_obj, user),
    }


def application_incidents(app_obj, user=None, now=None, days=INCIDENT_DAYS):
    """Outages in the last `days` days: each run of consecutive failing checks on a deployment is one incident.
    It starts at the first failing check and ends at the next passing one; with no passing check yet it is ongoing.
    MTTR is the mean duration of the resolved incidents, per environment type."""
    now = now or utc_now()
    since = now - timedelta(days=days)
    deployments = {deployment.id: deployment for deployment in app_obj.deployments}
    items = []
    if deployments:
        checks = (DeploymentCheck.query
                  .filter(DeploymentCheck.deployment_id.in_(list(deployments)), DeploymentCheck.checked_at >= since)
                  .order_by(DeploymentCheck.deployment_id, DeploymentCheck.checked_at)
                  .with_entities(DeploymentCheck.deployment_id, DeploymentCheck.checked_at, DeploymentCheck.health_status)
                  .all())
        open_runs = {}
        for deployment_id, checked_at, status in checks:
            if status == 'unhealthy':
                open_runs.setdefault(deployment_id, checked_at)
            elif status in VERIFIED_HEALTH and deployment_id in open_runs:
                items.append((deployment_id, open_runs.pop(deployment_id), checked_at))
        for deployment_id, started in open_runs.items():
            items.append((deployment_id, started, None))

    rows = []
    by_type = {}
    for deployment_id, started, ended in items:
        deployment = deployments[deployment_id]
        kind = normalize_deployment_type(deployment.deployment_type)
        hours = ((ended or now) - started).total_seconds() / 3600
        rows.append({
            'deployment': deployment.name,
            'type': kind,
            'type_label': deployment_type_label(kind),
            'started': format_datetime_for_user(started, user),
            'when': relative_time_label(started, now),
            'duration_hours': round(hours, 2),
            'ongoing': ended is None,
            '_started': started,
        })
        bucket = by_type.setdefault(kind, {'type': kind, 'type_label': deployment_type_label(kind), 'count': 0, 'resolved': [], 'downtime_hours': 0.0})
        bucket['count'] += 1
        bucket['downtime_hours'] += hours
        if ended is not None:
            bucket['resolved'].append(hours)
    rows.sort(key=lambda row: row['_started'], reverse=True)
    for row in rows:
        del row['_started']
    environments = []
    for kind in DEPLOYMENT_TYPES:
        bucket = by_type.get(kind)
        if not bucket:
            continue
        resolved = bucket.pop('resolved')
        bucket['mttr_hours'] = round(sum(resolved) / len(resolved), 2) if resolved else None
        bucket['downtime_hours'] = round(bucket['downtime_hours'], 2)
        environments.append(bucket)
    resolved_all = [row['duration_hours'] for row in rows if not row['ongoing']]
    return {
        'days': days,
        'total': len(rows),
        'ongoing': sum(1 for row in rows if row['ongoing']),
        'mttr_hours': round(sum(resolved_all) / len(resolved_all), 2) if resolved_all else None,
        'environments': environments,
        'items': rows[:INCIDENT_LIST_LIMIT],
    }


def application_ownership_candidates(app_obj):
    users = User.query.filter_by(is_active=True).order_by(db.func.lower(User.username)).all()
    return [user for user in users if user_state(user) == 'active' and can_view_application(user, app_obj)]


def new_application_owner_candidates(project):
    """People who will see a new application in this project, by the same rule as can_view_application."""
    from types import SimpleNamespace
    stand_in = SimpleNamespace(id=None, projects=[project])
    users = User.query.filter_by(is_active=True).order_by(db.func.lower(User.username)).all()
    return [user for user in users if user_state(user) == 'active' and can_view_application(user, stand_in)]


def application_ownership(app_obj, user=None):
    owner = app_obj.owner if app_obj.owner_user_id else None
    data = {
        'owner': {'id': owner.id, 'username': owner.username, 'full_name': owner.full_name or '', 'active': bool(owner.is_active)} if owner else None,
        'oncall': app_obj.oncall_contact or '',
        'can_edit': bool(user and can_write_application(user, app_obj)),
    }
    if data['can_edit']:
        data['candidates'] = [
            {'id': candidate.id, 'username': candidate.username, 'full_name': candidate.full_name or ''}
            for candidate in application_ownership_candidates(app_obj)
        ]
    return data


def set_application_ownership(app_obj, owner_user_id, oncall_contact):
    """Owner must be an active user who can see the application; the on-call contact is free text."""
    if owner_user_id in (None, '', 0, '0'):
        owner = None
    else:
        try:
            owner = db.session.get(User, int(owner_user_id))
        except (TypeError, ValueError):
            owner = None
        if owner is None or user_state(owner) != 'active' or not can_view_application(owner, app_obj):
            raise ValueError('Choose an active user who can see this application.')
    contact = (oncall_contact or '').strip()
    if len(contact) > 200:
        raise ValueError('The on-call contact must be 200 characters or fewer.')
    app_obj.owner_user_id = owner.id if owner else None
    app_obj.oncall_contact = contact or None
    db.session.commit()
    return application_ownership(app_obj)


### Release features: notifications, timeline, activity, badges
WEBHOOK_EVENTS = ('release', 'health', 'attention')
WEBHOOK_RETRY_MINUTES = (1, 5, 30, 120, 360)   # waits after the first, second, … failed attempt; then it is given up
WEBHOOK_CLAIM_SECONDS = 120                    # an attempt that never reported back is repeated after this
WEBHOOK_LOG_DAYS = 30
WEBHOOK_LOG_SHOWN = 10


def project_webhook_events(project):
    return [event for event in (project.webhook_events or '').split(',') if event in WEBHOOK_EVENTS]


def webhook_secret(project):
    """The signing secret; '' when webhooks are not signed or SECRET_KEY has changed."""
    return (unprotect_secret(project.webhook_secret, 'webhook-secret') or '') if project.webhook_secret else ''


def webhook_signature(secret, timestamp, body):
    """HMAC-SHA256 of "<timestamp>.<body>": the receiver can check the sender, and refuse old messages sent again."""
    return 'sha256=' + hmac.new(secret.encode('utf-8'), str(timestamp).encode('ascii') + b'.' + body, hashlib.sha256).hexdigest()


def post_webhook(url, body, headers=None):
    """Send one webhook. Returns (HTTP status or None, error or None)."""
    request_obj = Request(url, data=body, headers={'Content-Type': 'application/json', 'User-Agent': 'Vermicelli webhook', **(headers or {})}, method='POST')
    try:
        with urlopen(request_obj, timeout=6) as response:
            return response.getcode(), None
    except HTTPError as error:
        return error.code, str(error)
    except Exception as error:  # network errors must never break a release
        return None, str(error) or type(error).__name__


def attempt_webhook(delivery, now=None):
    """Send a delivery that this process has claimed, and store the result."""
    now = now or utc_now()
    project = delivery.project
    delivery_id, url, event = delivery.id, project.webhook_url, delivery.event
    body = delivery.payload.encode('utf-8')
    timestamp = int(now.replace(tzinfo=timezone.utc).timestamp())
    headers = {'X-Vermicelli-Event': event, 'X-Vermicelli-Delivery': str(delivery_id), 'X-Vermicelli-Timestamp': str(timestamp)}
    secret = webhook_secret(project)
    unreadable = bool(project.webhook_secret) and not secret
    if secret:
        headers['X-Vermicelli-Signature'] = webhook_signature(secret, timestamp, body)
    db.session.commit()         # no open transaction during the request
    if not url:
        status, error = None, 'The project has no webhook URL any more.'
    elif unreadable:
        status, error = None, 'The signing secret cannot be read because SECRET_KEY has changed. Create a new one.'
    else:
        status, error = post_webhook(url, body, headers)
    delivery = db.session.get(WebhookDelivery, delivery_id)
    if delivery is None:        # the project was deleted meanwhile
        return None
    delivery.last_attempt_at, delivery.response_status = now, status
    delivery.error = (error or '')[:300] or None
    # An answer such as 404 or 403 will not change by itself; no answer, 408, 429 and 5xx may.
    temporary = url and not unreadable and (status is None or status in (408, 429) or status >= 500)
    if not error:
        delivery.status, delivery.next_attempt_at = 'sent', None
    elif temporary and event != 'test' and delivery.attempts <= len(WEBHOOK_RETRY_MINUTES):
        delivery.next_attempt_at = now + timedelta(minutes=WEBHOOK_RETRY_MINUTES[delivery.attempts - 1])
    else:
        delivery.status, delivery.next_attempt_at = 'failed', None
        logging.getLogger(__name__).warning('Webhook %s of project %s was given up: %s', delivery_id, delivery.project_id, error)
    db.session.commit()
    return delivery


def deliver_due_webhooks(now=None):
    """Send what is waiting. Safe to run in several processes: each delivery is claimed first. Returns how many were tried."""
    tried = 0
    due = [row[0] for row in db.session.query(WebhookDelivery.id).filter(
        WebhookDelivery.status == 'pending', WebhookDelivery.next_attempt_at <= (now or utc_now())).order_by(WebhookDelivery.id).limit(200)]
    for delivery_id in due:
        moment = now or utc_now()
        claimed = WebhookDelivery.query.filter(
            WebhookDelivery.id == delivery_id, WebhookDelivery.status == 'pending', WebhookDelivery.next_attempt_at <= moment,
        ).update({'attempts': WebhookDelivery.attempts + 1, 'next_attempt_at': moment + timedelta(seconds=WEBHOOK_CLAIM_SECONDS)},
                 synchronize_session=False)
        db.session.commit()
        if claimed:
            db.session.expire_all()
            attempt_webhook(db.session.get(WebhookDelivery, delivery_id), moment)
            tried += 1
    return tried


def queue_webhook(project, event, payload):
    """Store a webhook; it is sent as soon as the caller commits, and again later if that fails."""
    db.session.add(WebhookDelivery(project_id=project.id, event=event, payload=json.dumps({**payload, 'project': project.name}),
                                   status='pending', attempts=0, next_attempt_at=utc_now()))
    db.session().info['webhooks_queued'] = True


@sqlalchemy_event.listens_for(db.session, 'after_commit')
def send_queued_webhooks(orm_session):
    if not orm_session.info.pop('webhooks_queued', False) or app.config.get('TESTING'):
        return

    def run():
        with app.app_context():
            try:
                deliver_due_webhooks()
            except Exception:  # the scheduled job tries again
                db.session.rollback()
                logging.getLogger(__name__).exception('Webhooks could not be sent')

    threading.Thread(target=run, name='vermicelli-webhooks', daemon=True).start()


@sqlalchemy_event.listens_for(db.session, 'after_rollback')
def forget_queued_webhooks(orm_session):
    orm_session.info.pop('webhooks_queued', None)


def dispatch_webhooks(app_obj, event, text_message, data):
    """Queue the event for every project of the application that wants it. The caller commits."""
    targets = [project for project in app_obj.projects if project.webhook_url and event in project_webhook_events(project)]
    payload = {
        'text': text_message, 'event': event, 'occurred_at': utc_now().isoformat() + 'Z', 'application': app_obj.name, 'application_id': app_obj.id,
        'url': public_url(f'application/{app_obj.id}'), **data,
    }
    for project in targets:
        queue_webhook(project, event, payload)
    return len(targets)


def serialize_webhook_delivery(delivery, display_user=None):
    return {
        'id': delivery.id, 'event': delivery.event, 'status': delivery.status, 'attempts': delivery.attempts,
        'response_status': delivery.response_status, 'error': delivery.error or '',
        'created_at_display': format_datetime_for_user(delivery.created_at, display_user),
        'next_attempt_display': format_datetime_for_user(delivery.next_attempt_at, display_user)
        if delivery.status == 'pending' and delivery.attempts and delivery.next_attempt_at else None,
    }


# --- Alerts about Needs attention items -----------------------------------------------------------
SETTING_ALERTS_STARTED = 'attention_alerts_started'
ALERT_DELAY_MINUTES = 5            # an item must last this long: during a deploy versions differ for a moment
ALERT_FORGET_MINUTES = 60          # an item that was gone for longer is news again when it returns
_alerts_checked_at = None


def run_attention_alerts(now=None):
    """Send new Needs attention items about releases by email and webhooks, each one once. Items someone has hidden are
    not sent; they are news again if they return. Returns how many were sent."""
    now = now or utc_now()
    started = bool(get_system_setting(SETTING_ALERTS_STARTED))
    applications = Application.query.options(
        selectinload(Application.projects), selectinload(Application.deployments), selectinload(Application.version_increments)).all()
    app_ids = {app_obj.id for app_obj in applications}
    versions_by_app = {app_id: [] for app_id in app_ids}
    for version in Version.query.order_by(Version.change_date.desc(), Version.id.desc()):
        if version.application_id in versions_by_app:
            versions_by_app[version.application_id].append(version)
    attention = overview_attention(None, applications, app_ids, now, versions_by_app)
    found = {acknowledgement_key(item): item for item in attention['items'] if acknowledgement_key(item)}
    hidden = {acknowledgement_key(item) for item in attention['hidden']}

    waiting = {}
    for alert in AttentionAlert.query.all():
        key = (alert.application_id, alert.kind, alert.deployment_id, alert.version)
        if key in found and key not in waiting:
            alert.last_seen_at = now
            waiting[key] = alert
        elif key in found or key in hidden or key[0] not in app_ids or alert.last_seen_at < now - timedelta(minutes=ALERT_FORGET_MINUTES):
            db.session.delete(alert)
        else:
            waiting[key] = alert
    for key in found:
        if key not in waiting:
            waiting[key] = AttentionAlert(application_id=key[0], kind=key[1], deployment_id=key[2], version=key[3],
                                          first_seen_at=now, last_seen_at=now, notified_at=None if started else now)
            db.session.add(waiting[key])
    if not started:  # what was there before this feature, or came with a backup, is not news
        set_system_setting(SETTING_ALERTS_STARTED, now.isoformat())

    news = {}
    for key, item in found.items():
        alert = waiting[key]
        if alert.notified_at is None and alert.first_seen_at <= now - timedelta(minutes=ALERT_DELAY_MINUTES):
            alert.notified_at = now
            news.setdefault(key[0], []).append(item)
    for app_obj in applications:
        items = news.get(app_obj.id)
        if items:
            dispatch_webhooks(app_obj, 'attention', '\n'.join(f'{app_obj.name}: {item["title"]}' for item in items), {'items': [{
                'type': item['type'], 'title': item['title'], 'detail': item['detail'], 'version': item['version'],
                'deployment': item.get('deployment'), 'environment': item.get('environment_type'),
            } for item in items]})
    db.session.commit()
    for app_obj in applications:
        if app_obj.id in news:
            mail_attention_items(app_obj, news[app_obj.id])
    return sum(len(items) for items in news.values())


def run_scheduled_alerts():
    """Webhooks that wait for another attempt, and once a minute new Needs attention items."""
    global _alerts_checked_at
    deliver_due_webhooks()
    if _alerts_checked_at is None or time.monotonic() - _alerts_checked_at >= 60:
        _alerts_checked_at = time.monotonic()
        WebhookDelivery.query.filter(WebhookDelivery.status != 'pending',
                                     WebhookDelivery.created_at < utc_now() - timedelta(days=WEBHOOK_LOG_DAYS)).delete(synchronize_session=False)
        AssistantCall.query.filter(AssistantCall.created_at < utc_now() - timedelta(days=ASSISTANT_LOG_DAYS)).delete(synchronize_session=False)
        db.session.commit()
        run_attention_alerts()


def notify_release(app_obj, previous, new_version, notes, actor_username, source):
    """Call it after the release is committed: a problem here must not undo the release."""
    first_note = (notes or '').strip().splitlines()[0] if notes and notes != DEFAULT_RELEASE_NOTES else ''
    message = f'{app_obj.name} {previous} → {new_version} released by {actor_username}' + (f': {first_note}' if first_note else '')
    try:
        count = dispatch_webhooks(app_obj, 'release', message, {
            'previous_version': previous,
            'version': new_version,
            'notes': notes or '',
            'actor': actor_username,
            'source': source,
        })
        db.session.commit()
        return count
    except SQLAlchemyError:
        db.session.rollback()
        logging.getLogger(__name__).exception('The webhooks of a release could not be queued')
        return 0


def notify_health_failure(deployment):
    app_obj = deployment.application
    mail_deployment_health(deployment, recovered=False)
    message = f'{app_obj.name}: deployment "{deployment.name}" ({deployment_type_label(deployment.deployment_type)}) is unhealthy'
    return dispatch_webhooks(app_obj, 'health', message, {
        'deployment': deployment.name,
        'deployment_type': normalize_deployment_type(deployment.deployment_type),
        'url': deployment.base_url,
        'health_status': deployment.health_status,
    })


def notify_health_recovery(deployment):
    app_obj = deployment.application
    mail_deployment_health(deployment, recovered=True)
    message = f'{app_obj.name}: deployment "{deployment.name}" ({deployment_type_label(deployment.deployment_type)}) is healthy again'
    return dispatch_webhooks(app_obj, 'health', message, {
        'deployment': deployment.name,
        'deployment_type': normalize_deployment_type(deployment.deployment_type),
        'url': deployment.base_url,
        'health_status': deployment.health_status,
        'recovered': True,
    })


def latest_version_for_app(application_id):
    return Version.query.filter_by(application_id=application_id).order_by(Version.change_date.desc(), Version.id.desc()).first()


def deployed_versions_by_number(app_obj):
    deployed = {}
    commits = release_commits([app_obj.id]).get(app_obj.id, {})
    for deployment in app_obj.deployments:
        reported = reported_deployment_version(deployment.version_response)
        if reported and deployment.health_status != 'unhealthy':
            deployed.setdefault(reported, []).append({
                'name': deployment.name,
                'type': normalize_deployment_type(deployment.deployment_type),
                'label': deployment_type_label(normalize_deployment_type(deployment.deployment_type)),
                'commit_short': (reported_deployment_commit(deployment.version_response) or '')[:8],
                'commit_check': deployment_commit_state(deployment, commits, app_obj)['commit_check'],
            })
    return deployed


BADGE_COLOURS = {
    'latest': ('#f59e0b', '#1c1917'),
    'current': ('#15803d', '#ffffff'),
    'behind': ('#b45309', '#ffffff'),
    'down': ('#b91c1c', '#ffffff'),
    'unknown': ('#6b7280', '#ffffff'),
}


def badge_text_width(value, mono=False):
    return int(len(value) * (7.2 if mono else 6.4)) + 12


def render_badge_svg(label, value, state):
    fill, ink = BADGE_COLOURS.get(state, BADGE_COLOURS['unknown'])
    label_width = badge_text_width(label)
    value_width = badge_text_width(value, mono=True)
    width = label_width + value_width
    label_esc, value_esc = html_escape(label), html_escape(value)
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="20" role="img" aria-label="{label_esc}: {value_esc}">
<title>{label_esc}: {value_esc}</title>
<clipPath id="r"><rect width="{width}" height="20" rx="4"/></clipPath>
<g clip-path="url(#r)"><rect width="{label_width}" height="20" fill="#374151"/><rect x="{label_width}" width="{value_width}" height="20" fill="{fill}"/></g>
<g text-anchor="middle" font-size="11">
<text x="{label_width / 2}" y="14" fill="#ffffff" font-family="Outfit,Verdana,DejaVu Sans,sans-serif">{label_esc}</text>
<text x="{label_width + value_width / 2}" y="14" fill="{ink}" font-family="JetBrains Mono,Menlo,Consolas,monospace" font-weight="600">{value_esc}</text>
</g></svg>'''


def api_key_from_request():
    header_value = (request.headers.get('X-API-Key') or '').strip()
    if header_value:
        return header_value
    authorization = (request.headers.get('Authorization') or '').strip()
    for scheme in ('ApiKey ', 'Api-Key ', 'Bearer '):
        if authorization.lower().startswith(scheme.lower()):
            return authorization[len(scheme):].strip()
    payload = request.get_json(silent=True) or {}
    return str(payload.get('api_key') or '').strip()


def version_increment_from_request_key(application_id):
    raw_api_key = api_key_from_request()
    if not raw_api_key:
        return None, None, ('API key is required for version updates.', 401)
    increment = VersionIncrement.query.filter_by(api_key_hash=api_key_hash(raw_api_key)).first()
    if not increment or increment.application_id != application_id:
        return None, None, ('Invalid API key.', 401)
    if not increment.is_enabled:
        return None, None, ('This release increment is disabled.', 403)
    user = increment.user
    if not user or not user.is_active:
        return None, None, ('The API key owner is disabled or missing.', 403)
    return increment, user, None


def serialize_project_application_option(app_obj, current):
    latest_version = Version.query.filter_by(application_id=app_obj.id).order_by(Version.change_date.desc()).first()
    return {
        'id': app_obj.id,
        'name': app_obj.name,
        'current_version': latest_version.number if latest_version else 'No versions available',
        'access_label': access_label(application_access_level_for_user(current, app_obj)),
        'access_code': access_code(application_access_level_for_user(current, app_obj)),
    }

### User and project membership routes
USER_STATES = {'active': 'Active', 'invited': 'Invited', 'unconfirmed': 'Email not confirmed', 'disabled': 'Disabled'}


def user_state(user):
    """'active' only for people who finished signing up; the interface colors the dot next to a name by this."""
    if not user.is_active:
        return 'disabled'
    if user.invited_at:
        return 'invited'
    return 'unconfirmed' if user.email_pending_at else 'active'


def serialize_user(user, display_user=None):
    display_user = display_user or user
    return {
        'id': user.id,
        'username': user.username,
        'full_name': user.full_name or '',
        'email': user.email or '',
        'timezone': user.timezone or DEFAULT_TIMEZONE,
        'datetime_format': normalize_datetime_format(getattr(user, 'datetime_format', DEFAULT_DATETIME_FORMAT)),
        'datetime_format_label': DATETIME_FORMAT_OPTIONS[normalize_datetime_format(getattr(user, 'datetime_format', DEFAULT_DATETIME_FORMAT))]['label'],
        'platform_role': user.platform_role,
        'platform_role_label': PLATFORM_ROLE_LABELS.get(user.platform_role, user.platform_role),
        'is_active': bool(user.is_active),
        'can_create_projects': bool(user.can_create_projects),
        'state': user_state(user),
        'status': USER_STATES[user_state(user)],
        'created_at': user.created_at.isoformat() if user.created_at else None,
        'created_at_display': format_datetime_for_user(user.created_at, display_user) if user.created_at else 'N/A',
        'last_login_at': user.last_login_at.isoformat() if user.last_login_at else None,
        'last_login_display': format_datetime_for_user(user.last_login_at, display_user) if user.last_login_at else 'Never',
        'language': user.language if user.language in LANGUAGES else '',
        'start_page': user_start_page(user),
        'table_density': user_table_density(user),
        'overview_hidden': user_overview_hidden(user),
        'avatar_color': user_avatar_color(user),
        'initials': user_initials(user),
        'avatar_letter': user.avatar_letter or '',
        'avatar_text': user_avatar_text(user),
        'job_title': user.job_title or '',
        'organization': user.organization or '',
        'department': user.department or '',
        'location': user.location or '',
    }


def serialize_user_details(user, display_user=None):
    data = serialize_user(user, display_user)
    waiting_since = user.invited_at or user.email_pending_at
    data['waiting_since_display'] = format_datetime_for_user(waiting_since, display_user) if waiting_since else None
    data['email_shared_with'] = [other.username for other in accounts_with_email(user.email, exclude_id=user.id)]
    data['can_send_link'] = bool(waiting_since and user.is_active and password_reset_available() and mailer.is_address(user.email))
    explicit_application_access = {
        membership.application_id: membership
        for membership in user.application_memberships
        if membership.application is not None
    }
    applications = {}
    project_map = {}

    for membership in user.project_memberships:
        if membership.project is None:
            continue
        project_map[membership.project_id] = {
            'id': membership.project_id,
            'name': membership.project.name,
            'project_role': membership.project_role,
            'project_role_label': project_role_label(membership.project_role),
            'project_role_code': project_role_code(membership.project_role),
            'access_level': membership.access_level,
            'access_code': project_role_code(membership.project_role),
            'access_label': project_role_label(membership.project_role),
            'sort_updated_at': (membership.updated_at or membership.created_at or datetime.min).isoformat(),
            'applications': []
        }
        for app_obj in membership.project.applications:
            explicit_membership = explicit_application_access.get(app_obj.id)
            app_access = (
                explicit_membership.access_level
                if explicit_membership is not None
                else ACCESS_READ_WRITE if membership.project_role == PROJECT_ADMIN else ACCESS_NO_ACCESS
            )
            app_data = {
                'id': app_obj.id,
                'name': app_obj.name,
                'project_id': membership.project_id,
                'project_name': membership.project.name,
                'access_level': app_access,
                'access_code': access_code(app_access),
                'access_label': access_label(app_access),
                'sort_updated_at': (
                    (explicit_membership.updated_at or explicit_membership.created_at)
                    if explicit_membership is not None
                    else (app_obj.updated_at or app_obj.created_at or membership.updated_at or membership.created_at or datetime.min)
                ).isoformat()
            }
            applications[app_obj.id] = app_data
            project_map[membership.project_id]['applications'].append(app_data)

    for membership in user.application_memberships:
        if membership.application is None:
            continue
        project = membership.application.projects[0] if membership.application.projects else None
        if project is None:
            continue
        project_id = project.id if project else None
        project_name = project.name if project else 'No project'
        app_data = {
            'id': membership.application_id,
            'name': membership.application.name,
            'project_id': project_id,
            'project_name': project_name,
            'access_level': membership.access_level,
            'access_code': access_code(membership.access_level),
            'access_label': access_label(membership.access_level),
            'sort_updated_at': (membership.updated_at or membership.created_at or datetime.min).isoformat()
        }
        applications[membership.application_id] = app_data
        if project_id is not None and project_id in project_map:
            existing_items = {
                item['id']: item
                for item in project_map[project_id]['applications']
            }
            existing_items[membership.application_id] = app_data
            project_map[project_id]['applications'] = list(existing_items.values())
        elif project_id is not None:
            project_map[project_id] = {
                'id': project_id,
                'name': project_name,
                'project_role': None,
                'project_role_label': 'No Project Membership',
                'project_role_code': 'No Access',
                'access_level': None,
                'access_code': 'No Access',
                'access_label': 'No Project Membership',
                'sort_updated_at': (membership.updated_at or membership.created_at or datetime.min).isoformat(),
                'applications': [app_data]
            }

    data['assigned_applications'] = sorted(
        applications.values(),
        key=lambda item: item.get('sort_updated_at') or '',
        reverse=True
    )
    assigned_projects = sorted(
        project_map.values(),
        key=lambda item: item.get('sort_updated_at') or '',
        reverse=True
    )
    for project in assigned_projects:
        project['applications'] = sorted(
            project['applications'],
            key=lambda item: item.get('sort_updated_at') or '',
            reverse=True
        )
    data['assigned_projects'] = assigned_projects
    return data


def serialize_membership(membership):
    return {
        'id': membership.id,
        'user_id': membership.user_id,
        'username': membership.user.username,
        'full_name': membership.user.full_name or '',
        'project_id': membership.project_id,
        'project_name': membership.project.name,
        'project_role': membership.project_role,
        'project_role_label': project_role_label(membership.project_role),
        'access_level': membership.access_level
    }


def serialize_application_membership(membership):
    project = membership.application.projects[0] if membership.application.projects else None
    return {
        'id': membership.id,
        'user_id': membership.user_id,
        'username': membership.user.username,
        'application_id': membership.application_id,
        'application_name': membership.application.name,
        'project_id': project.id if project else None,
        'project_name': project.name if project else 'No project',
        'access_level': membership.access_level,
        'access_code': access_code(membership.access_level),
        'access_label': access_label(membership.access_level)
    }


def serialize_application_access_summary(app_obj, viewer=None):
    project = app_obj.projects[0] if app_obj.projects else None
    can_manage_access = can_manage_application_membership(viewer, app_obj, project_id=project.id) if project else has_platform_role(viewer, PLATFORM_ADMIN)
    project_memberships = []
    if project:
        project_memberships = ProjectMembership.query.join(User).filter(
            ProjectMembership.project_id == project.id
        ).order_by(User.username).all()

    project_managers = []
    project_operators = []
    for membership in project_memberships:
        user_data = {
            'membership_id': membership.id,
            'can_remove_access': can_manage_project_membership(viewer, project.id, membership.user),
            'user_id': membership.user_id,
            'username': membership.user.username,
            'full_name': membership.user.full_name or '',
            'is_active': bool(membership.user.is_active),
            'state': user_state(membership.user),
            'project_role': membership.project_role,
            'project_role_label': project_role_label(membership.project_role),
            'access_level': membership.access_level,
            'access_label': access_label(membership.access_level),
        }
        if membership.project_role == PROJECT_ADMIN:
            project_managers.append(user_data)
        elif membership.project_role == PROJECT_USER:
            project_operators.append(user_data)

    include_platform_admins = has_platform_role(viewer, PLATFORM_ADMIN)
    platform_admins = []
    if include_platform_admins:
        platform_admins = [
            {
                'user_id': user.id,
                'username': user.username,
                'full_name': user.full_name or '',
                'is_active': bool(user.is_active),
                'state': user_state(user),
                'platform_role': user.platform_role,
                'platform_role_label': PLATFORM_ROLE_LABELS.get(user.platform_role, user.platform_role),
            }
            for user in User.query.filter_by(is_active=True, platform_role=PLATFORM_ADMIN).order_by(User.username).all()
        ]

    effective_read_write = []
    effective_read_only = []
    for user in User.query.filter_by(is_active=True).order_by(User.username).all():
        if user.platform_role == PLATFORM_ADMIN:
            continue
        effective_access = application_access_level_for_user(user, app_obj)
        if effective_access not in (ACCESS_READ_WRITE, ACCESS_VIEW_ONLY):
            continue
        project_membership = get_project_membership(user, project.id) if project else None
        application_membership = get_application_membership(user, app_obj.id)
        user_data = {
            'membership_id': application_membership.id if application_membership else None,
            'project_membership_id': project_membership.id if project_membership else None,
            'can_remove_access': can_manage_application_membership(viewer, app_obj, user, project_id=project.id if project else None),
            'user_id': user.id,
            'username': user.username,
            'full_name': user.full_name or '',
            'is_active': bool(user.is_active),
            'state': user_state(user),
            'platform_role': user.platform_role,
            'platform_role_label': PLATFORM_ROLE_LABELS.get(user.platform_role, user.platform_role),
            'project_role': project_membership.project_role if project_membership else None,
            'project_role_label': project_role_label(project_membership.project_role) if project_membership else 'No Project Membership',
            'access_level': effective_access,
            'access_label': access_label(effective_access),
            'is_project_manager': bool(project_membership and project_membership.project_role == PROJECT_ADMIN),
        }
        if effective_access == ACCESS_READ_WRITE:
            effective_read_write.append(user_data)
        else:
            effective_read_only.append(user_data)

    return {
        'project_name': project.name if project else 'No project',
        'can_manage_access': can_manage_access,
        'platform_admins': platform_admins,
        'show_platform_admin_names': include_platform_admins,
        'project_managers': project_managers,
        'project_operators': project_operators,
        'application_read_write': effective_read_write,
        'application_read_only': effective_read_only,
    }


def serialize_project_access_summary(project, viewer=None):
    project_memberships = ProjectMembership.query.join(User).filter(
        ProjectMembership.project_id == project.id
    ).order_by(User.username).all()

    managers = []
    operators = []
    for membership in project_memberships:
        user_data = {
            'membership_id': membership.id,
            'can_remove_access': can_manage_project_membership(viewer, project.id, membership.user),
            'user_id': membership.user_id,
            'username': membership.user.username,
            'full_name': membership.user.full_name or '',
            'is_active': bool(membership.user.is_active),
            'state': user_state(membership.user),
            'project_role': membership.project_role,
            'project_role_label': project_role_label(membership.project_role),
            'access_level': membership.access_level,
            'access_label': access_label(membership.access_level),
        }
        if membership.project_role == PROJECT_ADMIN:
            managers.append(user_data)
        elif membership.project_role == PROJECT_USER:
            operators.append(user_data)

    include_platform_admins = has_platform_role(viewer, PLATFORM_ADMIN)
    platform_admins = []
    if include_platform_admins:
        platform_admins = [
            {
                'user_id': user.id,
                'username': user.username,
                'full_name': user.full_name or '',
                'is_active': bool(user.is_active),
                'state': user_state(user),
                'platform_role': user.platform_role,
                'platform_role_label': PLATFORM_ROLE_LABELS.get(user.platform_role, user.platform_role),
            }
            for user in User.query.filter_by(is_active=True, platform_role=PLATFORM_ADMIN).order_by(User.username).all()
        ]

    return {
        'platform_admins': platform_admins,
        'show_platform_admin_names': include_platform_admins,
        'managers': managers,
        'operators': operators,
    }


def ensure_project_applications_read_write_access(user_id, project):
    """Give a user explicit read-write access to every application in a project."""
    updated_memberships = []
    for app_obj in project.applications:
        app_membership = ApplicationMembership.query.filter_by(
            user_id=user_id,
            application_id=app_obj.id,
        ).first()
        if app_membership:
            app_membership.access_level = ACCESS_READ_WRITE
        else:
            app_membership = ApplicationMembership(
                user_id=user_id,
                application_id=app_obj.id,
                access_level=ACCESS_READ_WRITE,
            )
            db.session.add(app_membership)
        updated_memberships.append(app_membership)
    return updated_memberships


def project_membership_application_access(membership):
    project_applications = sorted(membership.project.applications, key=lambda app_obj: app_obj.name.lower())
    project_application_ids = [app_obj.id for app_obj in project_applications]
    if not project_application_ids:
        return []
    memberships = ApplicationMembership.query.join(Application).filter(
        ApplicationMembership.user_id == membership.user_id,
        ApplicationMembership.application_id.in_(project_application_ids)
    ).order_by(Application.name).all()
    memberships_by_application = {
        app_membership.application_id: app_membership
        for app_membership in memberships
    }
    if membership.project_role == PROJECT_ADMIN:
        return [
            {
                'membership_id': memberships_by_application.get(app_obj.id).id if memberships_by_application.get(app_obj.id) else None,
                'application_id': app_obj.id,
                'application_name': app_obj.name,
                'access_level': ACCESS_READ_WRITE,
                'access_code': access_code(ACCESS_READ_WRITE),
                'access_label': access_label(ACCESS_READ_WRITE),
            }
            for app_obj in project_applications
        ]
    return [
        {
            'membership_id': app_membership.id,
            'application_id': app_membership.application_id,
            'application_name': app_membership.application.name,
            'access_level': app_membership.access_level,
            'access_code': access_code(app_membership.access_level),
            'access_label': access_label(app_membership.access_level),
        }
        for app_membership in memberships
        if app_membership.access_level in (ACCESS_READ_WRITE, ACCESS_VIEW_ONLY)
    ]


def create_application_membership():
    current = get_current_user()
    data = request.get_json() or {}
    user_id = data.get('user_id')
    application_id = data.get('application_id')
    project_id = data.get('project_id')
    access_level = data.get('access_level', ACCESS_VIEW_ONLY)

    target_user = db.get_or_404(User, user_id)
    app_obj = db.get_or_404(Application, application_id)
    if target_user.platform_role == PLATFORM_ADMIN:
        return json_error('Admin accounts already have platform-wide access.', 400)
    if access_level not in APPLICATION_ACCESS_LEVELS:
        return json_error('Invalid application access level.', 400)
    if project_id:
        project = db.get_or_404(Project, project_id)
        if app_obj not in project.applications:
            return json_error('Application must belong to the selected project.', 400)
    if not can_manage_application_membership(current, app_obj, target_user, project_id):
        return json_error('You do not have permission to create this application membership.', 403)
    if ApplicationMembership.query.filter_by(user_id=user_id, application_id=application_id).first():
        return json_error('User is already assigned to this application.', 400)

    membership = ApplicationMembership(
        user_id=user_id,
        application_id=application_id,
        access_level=access_level
    )
    db.session.add(membership)
    if project_id:
        touch_project(project)
    else:
        touch_projects(app_obj.projects)
    log_change('created', 'application access', None, app_obj.name, f'Granted {access_label(access_level)} application access to {target_user.username}.', current)
    db.session.commit()
    return jsonify(serialize_application_membership(membership)), 201
