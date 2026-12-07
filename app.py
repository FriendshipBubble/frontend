import os

from flask import Flask, render_template

from config import config
from flask_session import Session


def create_app(config_name=None):
    """Application factory"""
    if config_name is None:
        config_name = os.getenv("FLASK_ENV", "development")

    app = Flask(__name__)
    app.config.from_object(config[config_name])

    @app.errorhandler(403)
    def forbidden(_error):
        return render_template("403.html"), 403

    @app.errorhandler(404)
    def not_found(_error):
        return render_template("404.html"), 404

    # Initialize session
    Session(app)

    # Initialize Discord OAuth
    from services.discord_auth import init_discord_oauth

    init_discord_oauth(app)

    # Register blueprints
    from routes.auth import auth_bp
    from routes.cogs import cogs_bp
    from routes.dashboard import dashboard_bp
    from routes.message_logs import message_logs_bp
    from routes.random_commands import random_commands_bp
    from routes.settings import settings_bp

    app.register_blueprint(auth_bp)
    app.add_url_rule(
        "/oauth/discord/callback",
        endpoint="auth.oauth_callback",
        view_func=app.view_functions["auth.callback"],
    )
    app.register_blueprint(cogs_bp)
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(message_logs_bp)
    app.register_blueprint(random_commands_bp)
    app.register_blueprint(settings_bp)

    return app


if __name__ == "__main__":
    app = create_app()
    app.run(debug=True, host="0.0.0.0", port=8080)
