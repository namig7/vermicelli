"""Fill the database with realistic test data: projects, applications, a year of releases,
deployments in several environments, promotion history, repository branches, increment keys,
activity and a few extra users with different access.

Existing users (the admin account included) are never changed. Records that already exist
(by name) are skipped, so running the script twice does not duplicate anything.

Usage:
    python scripts/seed_demo.py              # uses the same database settings as the app
    python scripts/seed_demo.py --no-backup  # skip the copy of a SQLite file before writing
    python scripts/seed_demo.py --refresh    # remove the sample projects and applications first, then
                                             # create them again with fresh dates (other records stay)
    python scripts/seed_demo.py --remove     # only remove the sample projects and applications
                                             # (the sample users stay; nothing else is touched)

New users get random passwords that are not printed; an admin can set one on the Users page.
"""
from datetime import timedelta
from pathlib import Path
import argparse
import json
import random
import secrets
import shutil
import sys

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from core import (  # noqa: E402
    ACCESS_READ_WRITE, ACCESS_VIEW_ONLY, PLATFORM_USER, PROJECT_ADMIN, PROJECT_USER,
    Application, ApplicationDeployment, ApplicationMembership, ApplicationRepositoryBranch, ChangeLog,
    DeploymentCheck, DeploymentVersionEvent, Project, ProjectMembership, User, Version, VersionIncrement,
    app, db, generate_api_key, run_migrations, store_increment_api_key, utc_now,
)

SEED_TAG = '[sample data]'

USERS = [
    # username, full name, can create projects, active
    ('sam.patel', 'Sam Patel', True, True),
    ('riley.kim', 'Riley Kim', False, True),
    ('jordan.lee', 'Jordan Lee', False, True),
    ('casey.ng', 'Casey Ng', False, True),
    ('taylor.carter', 'Taylor Carter', False, False),
    ('morgan.diaz', 'Morgan Diaz', True, True),
    ('alexis.chen', 'Alexis Chen', False, True),
    ('drew.okafor', 'Drew Okafor', False, True),
    ('jamie.rossi', 'Jamie Rossi', False, True),
    ('avery.novak', 'Avery Novak', False, True),
    ('quinn.harper', 'Quinn Harper', True, True),
    ('robin.sato', 'Robin Sato', False, True),
    ('kai.andersen', 'Kai Andersen', False, False),
    ('emery.silva', 'Emery Silva', False, True),
    ('noa.levi', 'Noa Levi', False, True),
]

PROJECTS = [
    ('Checkout', 'In Progress', 'Payments, cart and order services for the web shop.'),
    ('Mobile', 'In Progress', 'iOS and Android apps and their backend.'),
    ('Platform', 'Completed', 'Shared infrastructure: sign-in, gateway and notifications.'),
    ('Analytics', 'Planned', 'Event pipeline and reporting dashboards.'),
    ('Search', 'In Progress', 'Product search, ranking and suggestions.'),
    ('Logistics', 'In Progress', 'Warehouses, shipping labels and delivery tracking.'),
    ('Customer Care', 'Completed', 'Help centre, tickets and live chat.'),
    ('Marketing', 'Draft', 'Campaigns, e-mail and landing pages.'),
    ('Internal Tools', 'In Progress', 'Back-office tools for operations and finance.'),
    ('Security', 'Planned', 'Secrets, scanning and audit services.'),
    ('Billing', 'In Progress', 'Invoices, subscriptions and tax.'),
    ('Partners', 'Draft', 'Public API and partner integrations.'),
]

# name, project, label, first version, release every N days (average), deployments
# deployment: (name, type, lag) where lag = how many releases behind the environment runs,
# 'down' for a failing health check, 'unchecked' for never checked, 'noversion' for no version endpoint.
APPLICATIONS = [
    ('payments-api', 'Checkout', 'backend', (1, 0, 0), 4,
     [('prod-eu', 'production', 0), ('prod-us', 'production', 1), ('staging', 'staging', 0), ('qa', 'testing', 0)]),
    ('cart-service', 'Checkout', 'backend', (1, 2, 0), 6,
     [('Production', 'production', 0), ('Staging', 'staging', 0)]),
    ('web-storefront', 'Checkout', 'frontend', (2, 0, 0), 3,
     [('Production', 'production', 2), ('Staging', 'staging', 0), ('preview', 'development', 'unchecked')]),
    ('order-service', 'Checkout', 'backend', (2, 3, 0), 5,
     [('prod-eu', 'production', 0), ('prod-us', 'production', 0), ('Staging', 'staging', 0), ('QA', 'testing', 1)]),
    ('promo-engine', 'Checkout', 'backend', (0, 4, 0), 9,
     [('Production', 'production', 1), ('Staging', 'staging', 0)]),
    ('ios-app', 'Mobile', 'mobile', (4, 0, 0), 9,
     [('App Store', 'production', 1), ('TestFlight', 'staging', 0)]),
    ('android-app', 'Mobile', 'mobile', (4, 1, 0), 8,
     [('Play Store', 'production', 0), ('Internal track', 'staging', 0)]),
    ('mobile-bff', 'Mobile', 'backend', (0, 9, 0), 5,
     [('Production', 'production', 0), ('Staging', 'staging', 'down')]),
    ('push-gateway', 'Mobile', 'backend', (1, 1, 0), 14,
     [('Production', 'production', 0), ('Staging', 'staging', 0)]),
    ('auth-gateway', 'Platform', 'infra', (1, 5, 0), 12,
     [('prod-eu', 'production', 0), ('prod-us', 'production', 0), ('prod-ap', 'production', 0), ('Staging', 'staging', 0)]),
    ('notifier', 'Platform', 'infra', (0, 6, 0), 10,
     [('Production', 'production', 'down'), ('Staging', 'staging', 0), ('dev', 'development', 'noversion')]),
    ('api-gateway', 'Platform', 'infra', (3, 0, 0), 7,
     [('prod-eu', 'production', 0), ('prod-us', 'production', 2), ('Staging', 'staging', 0)]),
    ('config-service', 'Platform', 'infra', (1, 0, 0), 20,
     [('Production', 'production', 0), ('Staging', 'staging', 0)]),
    ('events-pipeline', 'Analytics', 'data', (0, 1, 0), 7,
     [('Staging', 'staging', 0), ('dev', 'development', 1)]),
    ('reports-ui', 'Analytics', 'frontend', (0, 1, 0), 15, []),
    ('metrics-collector', 'Analytics', 'data', (1, 2, 0), 6,
     [('Production', 'production', 0), ('Staging', 'staging', 0)]),
    ('search-api', 'Search', 'backend', (2, 0, 0), 4,
     [('prod-eu', 'production', 0), ('prod-us', 'production', 0), ('Staging', 'staging', 0)]),
    ('indexer', 'Search', 'data', (1, 4, 0), 6,
     [('Production', 'production', 1), ('Staging', 'staging', 0)]),
    ('suggest-service', 'Search', 'backend', (0, 7, 0), 11,
     [('Production', 'production', 0), ('Staging', 'staging', 0), ('QA', 'testing', 'unchecked')]),
    ('shipping-api', 'Logistics', 'backend', (1, 8, 0), 5,
     [('Production', 'production', 0), ('Staging', 'staging', 0), ('QA', 'testing', 0)]),
    ('warehouse-portal', 'Logistics', 'frontend', (3, 2, 0), 8,
     [('Production', 'production', 1), ('Staging', 'staging', 0)]),
    ('tracking-service', 'Logistics', 'backend', (0, 3, 0), 6,
     [('Production', 'production', 'down'), ('Staging', 'staging', 0)]),
    ('help-centre', 'Customer Care', 'frontend', (2, 1, 0), 10,
     [('Production', 'production', 0), ('Staging', 'staging', 0)]),
    ('ticketing-api', 'Customer Care', 'backend', (1, 3, 0), 9,
     [('Production', 'production', 0), ('Staging', 'staging', 1)]),
    ('campaign-manager', 'Marketing', 'frontend', (0, 2, 0), 12,
     [('Staging', 'staging', 0), ('preview', 'development', 0)]),
    ('newsletter-worker', 'Marketing', 'backend', (1, 0, 0), 18,
     [('Production', 'production', 0)]),
    ('backoffice', 'Internal Tools', 'frontend', (4, 0, 0), 6,
     [('Production', 'production', 0), ('Staging', 'staging', 0)]),
    ('finance-exports', 'Internal Tools', 'backend', (0, 5, 0), 16,
     [('Production', 'production', 'noversion')]),
    ('secrets-broker', 'Security', 'infra', (1, 1, 0), 21,
     [('Production', 'production', 0), ('Staging', 'staging', 0)]),
    ('invoice-service', 'Billing', 'backend', (2, 2, 0), 7,
     [('prod-eu', 'production', 0), ('prod-us', 'production', 1), ('Staging', 'staging', 0)]),
    ('subscriptions', 'Billing', 'backend', (1, 6, 0), 8,
     [('Production', 'production', 0), ('Staging', 'staging', 0)]),
    ('partner-api', 'Partners', 'backend', (0, 9, 0), 10,
     [('Sandbox', 'staging', 0), ('Production', 'production', 1)]),
]

NOTES = [
    'Fix rounding of tax totals', 'Add Apple Pay support', 'Retry failed webhooks with backoff',
    'Upgrade runtime and dependencies', 'Faster cart recalculation', 'New order confirmation e-mail',
    'Patch session fixation issue', 'Drop legacy v1 endpoints', 'Improve error messages on checkout',
    'Cache product images at the edge', 'Add audit log for refunds', 'Reduce cold start time',
    'Fix crash when the network is offline', 'Support dark mode', 'Paginate the order history',
]


def backup_sqlite():
    uri = app.config['SQLALCHEMY_DATABASE_URI']
    if not uri.startswith('sqlite:///'):
        return None
    with app.app_context():
        path = Path(db.engine.url.database)
    if not path.exists():
        return None
    target = path.with_name(f'{path.stem}.before-seed-{utc_now():%Y%m%d-%H%M%S}{path.suffix}')
    shutil.copy2(path, target)
    return target


def bump(version, part):
    major, minor, patch = version
    if part == 'major':
        return (major + 1, 0, 0)
    if part == 'minor':
        return (major, minor + 1, 0)
    return (major, minor, patch + 1)


def text(version):
    return '.'.join(str(part) for part in version)


CHECK_DAYS = 30
CHECK_EVERY = timedelta(hours=1)


def add_check_history(rnd, deployment, health, reported, now):
    """Hourly checks for the last 30 days with a few short outages, so uptime has something to show."""
    outages = []
    for _ in range(rnd.choice((0, 0, 1, 1, 2, 3))):
        start = now - timedelta(hours=rnd.randint(6, CHECK_DAYS * 24))
        outages.append((start, start + timedelta(hours=rnd.choice((1, 1, 2, 3, 5)))))
    if health == 'unhealthy':
        outages.append((now - timedelta(hours=rnd.randint(2, 16)), now + timedelta(hours=1)))
    rows = []
    when = now - timedelta(days=CHECK_DAYS)
    while when <= now:
        down = any(start <= when < end for start, end in outages)
        rows.append({'deployment_id': deployment.id, 'checked_at': when, 'version': reported,
                     'health_status': 'unhealthy' if down else 'healthy'})
        when += CHECK_EVERY
    db.session.bulk_insert_mappings(DeploymentCheck, rows)
    return len(rows)


def clear_samples():
    """Remove the sample projects and applications (by name) and everything that hangs off them."""
    removed = {'projects': 0, 'applications': 0}
    app_names = [entry[0] for entry in APPLICATIONS]
    for app_obj in Application.query.filter(Application.name.in_(app_names)).all():
        deployment_ids = [deployment.id for deployment in app_obj.deployments]
        if deployment_ids:
            DeploymentCheck.query.filter(DeploymentCheck.deployment_id.in_(deployment_ids)).delete(synchronize_session=False)
        ChangeLog.query.filter_by(entity_type='application', entity_id=app_obj.id).delete(synchronize_session=False)
        db.session.delete(app_obj)
        removed['applications'] += 1
    for project in Project.query.filter(Project.name.in_([entry[0] for entry in PROJECTS])).all():
        ChangeLog.query.filter_by(entity_type='project', entity_id=project.id).delete(synchronize_session=False)
        db.session.delete(project)
        removed['projects'] += 1
    db.session.flush()
    # Checks left behind by deployments deleted earlier would attach to new deployments that reuse the id.
    live = db.session.query(ApplicationDeployment.id)
    DeploymentCheck.query.filter(~DeploymentCheck.deployment_id.in_(live)).delete(synchronize_session=False)
    db.session.commit()
    return removed


def seed(rnd):
    now = utc_now()
    created = {'users': 0, 'projects': 0, 'applications': 0, 'versions': 0, 'deployments': 0, 'checks': 0}

    users = {}
    for username, full_name, can_create, active in USERS:
        user = User.query.filter_by(username=username).first()
        if user is None:
            user = User(username=username, full_name=full_name, email=f'{username}@example.com', platform_role=PLATFORM_USER,
                        can_create_projects=can_create, is_active=active,
                        created_at=now - timedelta(days=rnd.randint(60, 400)), last_login_at=now - timedelta(hours=rnd.randint(1, 300)))
            user.set_password(secrets.token_urlsafe(18))
            db.session.add(user)
            created['users'] += 1
        users[username] = user
    db.session.flush()
    actors = [user for user in users.values() if user.is_active][:10]

    projects = {}
    for name, status, description in PROJECTS:
        project = Project.query.filter_by(name=name).first()
        if project is None:
            project = Project(name=name, status=status, description=f'{description} {SEED_TAG}',
                              source_link=f'https://git.example.com/{name.lower()}', start_date=now - timedelta(days=420))
            db.session.add(project)
            created['projects'] += 1
        projects[name] = project
    db.session.flush()

    def member(username, project_name, role, access):
        user, project = users[username], projects[project_name]
        if not ProjectMembership.query.filter_by(user_id=user.id, project_id=project.id).first():
            db.session.add(ProjectMembership(user_id=user.id, project_id=project.id, project_role=role, access_level=access))

    for username, project_name, role, access in (
        ('sam.patel', 'Checkout', PROJECT_ADMIN, ACCESS_READ_WRITE),
        ('sam.patel', 'Billing', PROJECT_USER, ACCESS_READ_WRITE),
        ('jordan.lee', 'Platform', PROJECT_ADMIN, ACCESS_READ_WRITE),
        ('jordan.lee', 'Security', PROJECT_ADMIN, ACCESS_READ_WRITE),
        ('riley.kim', 'Mobile', PROJECT_USER, ACCESS_VIEW_ONLY),
        ('riley.kim', 'Checkout', PROJECT_USER, ACCESS_VIEW_ONLY),
        ('casey.ng', 'Analytics', PROJECT_USER, ACCESS_VIEW_ONLY),
        ('morgan.diaz', 'Search', PROJECT_ADMIN, ACCESS_READ_WRITE),
        ('morgan.diaz', 'Analytics', PROJECT_USER, ACCESS_READ_WRITE),
        ('alexis.chen', 'Logistics', PROJECT_USER, ACCESS_READ_WRITE),
        ('alexis.chen', 'Search', PROJECT_USER, ACCESS_VIEW_ONLY),
        ('drew.okafor', 'Customer Care', PROJECT_ADMIN, ACCESS_READ_WRITE),
        ('jamie.rossi', 'Marketing', PROJECT_USER, ACCESS_READ_WRITE),
        ('jamie.rossi', 'Customer Care', PROJECT_USER, ACCESS_VIEW_ONLY),
        ('avery.novak', 'Internal Tools', PROJECT_ADMIN, ACCESS_READ_WRITE),
        ('quinn.harper', 'Billing', PROJECT_ADMIN, ACCESS_READ_WRITE),
        ('quinn.harper', 'Partners', PROJECT_ADMIN, ACCESS_READ_WRITE),
        ('robin.sato', 'Mobile', PROJECT_USER, ACCESS_READ_WRITE),
        ('robin.sato', 'Platform', PROJECT_USER, ACCESS_VIEW_ONLY),
        ('kai.andersen', 'Logistics', PROJECT_USER, ACCESS_VIEW_ONLY),
        ('emery.silva', 'Security', PROJECT_USER, ACCESS_VIEW_ONLY),
        ('noa.levi', 'Partners', PROJECT_USER, ACCESS_VIEW_ONLY),
        ('noa.levi', 'Billing', PROJECT_USER, ACCESS_VIEW_ONLY),
    ):
        member(username, project_name, role, access)

    for index, (name, project_name, label, first, every, deployments) in enumerate(APPLICATIONS):
        if Application.query.filter_by(name=name).first():
            continue
        app_obj = Application(name=name, label=label, link=f'https://git.example.com/{project_name.lower()}/{name}',
                              created_at=now - timedelta(days=400), badge_public=index == 0)
        app_obj.projects.append(projects[project_name])
        db.session.add(app_obj)
        db.session.flush()
        created['applications'] += 1

        # A year of releases, oldest first, with increasing version numbers.
        when = now - timedelta(days=rnd.randint(360, 400))
        version = first
        history = []
        while True:
            history.append((text(version), when))
            when += timedelta(days=max(1, round(rnd.expovariate(1 / every))), hours=rnd.randint(0, 8))
            if when > now - timedelta(hours=2):
                break
            roll = rnd.random()
            version = bump(version, 'major' if roll < 0.03 else 'minor' if roll < 0.25 else 'patch')
        for number_index, (number, change_date) in enumerate(history):
            actor = actors[(number_index + index) % len(actors)]
            db.session.add(Version(application_id=app_obj.id, number=number, version_type='semver', change_date=change_date,
                                   notes='Initial release' if number_index == 0 else NOTES[(number_index * 7 + index) % len(NOTES)],
                                   actor_username=actor.username, source='API · CI' if number_index % 3 else 'Web'))
        created['versions'] += len(history)
        latest_index = len(history) - 1

        by_type = {}
        for dep_name, dep_type, lag in deployments:
            reported = None
            health = 'healthy'
            checked = now - timedelta(minutes=rnd.randint(2, 40))
            if lag == 'down':
                health = 'unhealthy'
                reported = history[latest_index - 1][0] if latest_index else history[0][0]
            elif lag == 'unchecked':
                checked = None
                health = 'unknown'
            elif lag == 'noversion':
                reported = None
            else:
                reported = history[max(0, latest_index - lag)][0]
            deployment = ApplicationDeployment(
                application_id=app_obj.id, name=dep_name, deployment_type=dep_type,
                base_url=f'https://{dep_name.lower().replace(" ", "-")}.{name}.example.com',
                base_status_code=200 if checked else None,
                version_status_code=(200 if reported else 404) if checked else None,
                version_response=json.dumps({'version': reported}) if reported else ('Not found' if checked else None),
                health_status_code=(200 if health == 'healthy' else 503) if checked else None,
                health_response=json.dumps({'status': 'ok' if health == 'healthy' else 'down'}) if checked else None,
                health_status=health, last_checked_at=checked, created_at=now - timedelta(days=300))
            deployment.check_interval = rnd.choice((None, None, None, 5, 15, 60))
            db.session.add(deployment)
            db.session.flush()
            created['deployments'] += 1
            by_type.setdefault(dep_type, deployment)
            if checked:
                created['checks'] += add_check_history(rnd, deployment, health, reported, now)

        # Promotion history: each of the last versions walks through the environments the
        # application has, development → testing → staging → production.
        path = [by_type[t] for t in ('development', 'testing', 'staging', 'production') if t in by_type]
        if len(path) > 1:
            for number, change_date in history[-12:-1]:
                observed = change_date + timedelta(minutes=rnd.randint(10, 90))
                for step, deployment in enumerate(path):
                    if step:
                        observed += timedelta(hours=rnd.choice((1, 2, 4, 8, 20, 26, 44, 70)) * (1 + index % 3) / (2 if deployment.deployment_type == 'production' else 4))
                    if observed < now:
                        db.session.add(DeploymentVersionEvent(deployment_id=deployment.id, application_id=app_obj.id,
                                                              deployment_type=deployment.deployment_type, version=number, observed_at=observed))

        build = 'failed' if name in ('web-storefront', 'notifier') else 'success'
        db.session.add(ApplicationRepositoryBranch(
            application_id=app_obj.id, provider='github', branch_name='main', branch_url=f'https://git.example.com/{name}/tree/main',
            commit_sha=secrets.token_hex(20), commit_note=f'Merge pull request #{140 + index * 7}',
            last_commit_at=now - timedelta(hours=index * 3 + 1), build_status=build, is_default=True))

        if index % 3 == 0:
            owner = users['taylor.carter'] if name == 'auth-gateway' else actors[index % len(actors)]
            increment = VersionIncrement(application_id=app_obj.id, user_id=owner.id, name='CI pipeline', version_part='patch',
                                         created_at=now - timedelta(days=200), last_used_at=now - timedelta(days=120 if index == 3 else 1))
            store_increment_api_key(increment, generate_api_key())
            db.session.add(increment)

        for offset, (who, action, detail) in enumerate([
            (actors[index % len(actors)], 'created', 'Created application.'),
            (actors[(index + 1) % len(actors)], 'updated', 'Updated deployment settings.'),
            (actors[(index + 2) % len(actors)], 'updated', 'Changed repository branch.'),
            (actors[(index + 3) % len(actors)], 'updated', 'Changed release increment.'),
            (actors[(index + 4) % len(actors)], 'updated', 'Updated access for a user.'),
            (actors[(index + 5) % len(actors)], 'updated', 'Edited application label.'),
        ]):
            db.session.add(ChangeLog(action=action, entity_type='application', entity_id=app_obj.id, entity_name=name, details=detail,
                                     actor_user_id=who.id, actor_username=who.username,
                                     created_at=now - timedelta(days=rnd.randint(0, 60), hours=offset)))

    db.session.flush()
    # Application-level access on top of project roles.
    for username, app_name, access in (('riley.kim', 'payments-api', ACCESS_READ_WRITE), ('riley.kim', 'ios-app', ACCESS_VIEW_ONLY),
                                       ('riley.kim', 'cart-service', ACCESS_VIEW_ONLY), ('casey.ng', 'events-pipeline', ACCESS_VIEW_ONLY),
                                       ('casey.ng', 'reports-ui', ACCESS_READ_WRITE),
                                       ('alexis.chen', 'search-api', ACCESS_READ_WRITE), ('alexis.chen', 'indexer', ACCESS_VIEW_ONLY),
                                       ('jamie.rossi', 'help-centre', ACCESS_VIEW_ONLY), ('jamie.rossi', 'ticketing-api', ACCESS_VIEW_ONLY),
                                       ('robin.sato', 'ios-app', ACCESS_READ_WRITE), ('robin.sato', 'auth-gateway', ACCESS_VIEW_ONLY),
                                       ('kai.andersen', 'shipping-api', ACCESS_VIEW_ONLY), ('emery.silva', 'secrets-broker', ACCESS_VIEW_ONLY),
                                       ('noa.levi', 'partner-api', ACCESS_VIEW_ONLY), ('noa.levi', 'invoice-service', ACCESS_VIEW_ONLY),
                                       ('morgan.diaz', 'metrics-collector', ACCESS_READ_WRITE)):
        user, app_obj = users[username], Application.query.filter_by(name=app_name).first()
        if app_obj and not ApplicationMembership.query.filter_by(user_id=user.id, application_id=app_obj.id).first():
            db.session.add(ApplicationMembership(user_id=user.id, application_id=app_obj.id, access_level=access))

    db.session.commit()
    return created


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--no-backup', action='store_true', help='do not copy a SQLite database file before writing')
    parser.add_argument('--seed', type=int, default=7, help='random seed for repeatable data')
    parser.add_argument('--refresh', action='store_true', help='remove the sample projects and applications first and create them again')
    parser.add_argument('--remove', action='store_true', help='only remove the sample projects and applications')
    args = parser.parse_args()

    with app.app_context():
        if not run_migrations():
            raise SystemExit('Database migration failed; see the log above.')
    if not args.no_backup:
        backup = backup_sqlite()
        if backup:
            print(f'Backup: {backup}')
    with app.app_context():
        if args.remove:
            removed = clear_samples()
            print('Removed: ' + ', '.join(f'{count} {kind}' for kind, count in removed.items()))
            return
        if args.refresh:
            removed = clear_samples()
            print('Removed: ' + ', '.join(f'{count} {kind}' for kind, count in removed.items()))
        created = seed(random.Random(args.seed))
    print('Created: ' + ', '.join(f'{count} {kind}' for kind, count in created.items()))
    print('Existing users were not changed. New users have random passwords; set one on the Users page if you need to sign in as them.')


if __name__ == '__main__':
    main()
