"""Flask blueprints: one module per area of the app."""


def register_blueprints(app):
    from blueprints.auth import bp as auth_bp
    from blueprints.pages import bp as pages_bp
    from blueprints.apps import bp as apps_bp
    from blueprints.projects import bp as projects_bp
    from blueprints.users import bp as users_bp
    from blueprints.system import bp as system_bp
    from blueprints.assistants import bp as assistants_bp
    for bp in (auth_bp, pages_bp, apps_bp, projects_bp, users_bp, system_bp, assistants_bp):
        if bp.name not in app.blueprints:  # main.py can be imported twice (as __main__ and as main)
            app.register_blueprint(bp)
