from functools import wraps

from flask import Blueprint, current_app, redirect, render_template, session, url_for

from services.api_client import APIError, abort_if_forbidden, get_api_client

settings_bp = Blueprint("settings", __name__, url_prefix="/settings")


def login_required(f):
    """Decorator to check if user is logged in"""

    @wraps(f)
    def decorated_function(*args, **kwargs):
        if "access_token" not in session:
            return redirect(url_for("auth.login_page"))
        return f(*args, **kwargs)

    return decorated_function


@settings_bp.route("/")
@login_required
def index():
    """Show the single bot's supported commands; runtime settings live in Mira."""
    try:
        client = get_api_client(session.get("access_token"))
        commands = client.list_commands()
        return render_template(
            "settings/index.html",
            bot_name=current_app.config["BOT_NAME"],
            commands=commands,
        )
    except APIError as e:
        abort_if_forbidden(e)
        return render_template("error.html", error=str(e)), 500
