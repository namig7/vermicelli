"""Alembic environment.

Runs in two ways:
  * from the command line (`alembic upgrade head`): imports the app and uses its database URL;
  * from the app itself (`run_migrations()`): the app passes an open connection in
    `config.attributes['connection']`.
"""
from logging.config import fileConfig

from alembic import context

config = context.config
if config.config_file_name is not None and not config.attributes.get('connection'):
    fileConfig(config.config_file_name, disable_existing_loggers=False)


def _metadata():
    # Import core, not main: when the server runs as `python main.py`, importing `main`
    # would load it a second time and register the blueprints again on a running app.
    from core import db
    return db.metadata


def run_with_connection(connection):
    context.configure(
        connection=connection,
        target_metadata=_metadata(),
        render_as_batch=True,  # SQLite needs batch mode to alter or drop columns
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


connection = config.attributes.get('connection')
if connection is not None:
    run_with_connection(connection)
else:
    from core import app, db
    with app.app_context():
        with db.engine.connect() as conn:
            run_with_connection(conn)
            conn.commit()
