"""Read by gunicorn from the folder it starts in; options on the command line still win."""


def post_worker_init(worker):
    """Start the scheduled jobs with the server, not with the first visitor: after a restart at night
    the checks, alerts and backups must not wait until someone opens the site."""
    from core import start_check_scheduler
    start_check_scheduler()
