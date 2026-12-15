"""Vermicelli entrypoint: builds the app from core and registers its blueprints.

Application setup, models and shared helpers live in core.py; routes live in blueprints/.
Everything in core is re-exported here so `from main import app, db, ...` keeps working.
"""
import os

from core import *  # noqa: F401,F403 - re-export the app, models and helpers
from core import app, require_writable_data_paths, run_migrations, test_database_connection
from blueprints import register_blueprints

register_blueprints(app)


if __name__ == '__main__':
    require_writable_data_paths()
    test_database_connection()
    with app.app_context():
        run_migrations()
    def env_flag(name, default):
        return os.environ.get(name, default).strip().lower() in ('1', 'true', 'yes')

    # The Werkzeug debugger runs code from the browser, so it is off unless FLASK_DEBUG=1 (local development only).
    debug = env_flag('FLASK_DEBUG', '')
    # Reloading code and templates on change is safe and on by default for `python main.py`;
    # the Docker image sets FLASK_RELOAD=0.
    reload = debug or env_flag('FLASK_RELOAD', '1')
    app.config['TEMPLATES_AUTO_RELOAD'] = reload
    app.run(debug=debug, use_reloader=reload, host=os.environ.get('HOST', '0.0.0.0'), port=int(os.environ.get('PORT', 8000)))
