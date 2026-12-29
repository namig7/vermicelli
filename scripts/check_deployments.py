"""Check every deployment, refresh every repository, send alerts and make the backup that is due, once, and exit —
for cron or a Kubernetes CronJob.

    python scripts/check_deployments.py          # respects the interval in System settings
    python scripts/check_deployments.py --all    # check every deployment now

Run the app with VERMICELLI_SCHEDULER=0 when cron does this instead of the built-in scheduler.
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault('VERMICELLI_SCHEDULER', '0')

from main import app  # noqa: E402
from core import run_migrations, run_scheduled_alerts, run_scheduled_backup, run_scheduled_checks, run_scheduled_repository_sync  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('--all', action='store_true', help='check every deployment now, even if scheduled checks are off')
    args = parser.parse_args()
    with app.app_context():
        run_migrations()
        count = run_scheduled_checks(force=args.all)
        repositories = run_scheduled_repository_sync()
        run_scheduled_backup()
        run_scheduled_alerts()
    print(f'Checked {count} deployment{"" if count == 1 else "s"}, refreshed {repositories} repositor{"y" if repositories == 1 else "ies"}.')


if __name__ == '__main__':
    main()
