"""Check every deployment that is due, once, and exit — for cron or a Kubernetes CronJob.

    python scripts/check_deployments.py          # respects the interval in System settings
    python scripts/check_deployments.py --all    # check every deployment now

Run the app with VERMICELLI_SCHEDULER=0 when cron does the checks instead of the built-in scheduler.
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault('VERMICELLI_SCHEDULER', '0')

from main import app  # noqa: E402
from core import run_migrations, run_scheduled_checks  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--all', action='store_true', help='check every deployment now, even if scheduled checks are off')
    args = parser.parse_args()
    with app.app_context():
        run_migrations()
        count = run_scheduled_checks(force=args.all)
    print(f'Checked {count} deployment{"" if count == 1 else "s"}.')


if __name__ == '__main__':
    main()
