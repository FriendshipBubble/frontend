import secrets
from functools import wraps

from flask import Blueprint, current_app, flash, redirect, render_template, request, session, url_for

from services.api_client import APIError, abort_if_forbidden, get_api_client

dashboard_bp = Blueprint("dashboard", __name__)


def login_required(f):
    """Decorator to check if user is logged in"""

    @wraps(f)
    def decorated_function(*args, **kwargs):
        if "access_token" not in session:
            # Allow localhost bypass
            if request.host.startswith("127.0.0.1") or request.host.startswith("localhost"):
                if current_app.debug:
                    return redirect(url_for("auth.login"))
            return redirect(url_for("auth.login_page"))
        return f(*args, **kwargs)

    return decorated_function


@dashboard_bp.route("/")
@login_required
def index():
    """Show the health and controls for the single Mira bot."""
    client = get_api_client(session.get("access_token"))
    api_error = None
    health = {}
    try:
        health = client.get_health()
    except APIError as e:
        abort_if_forbidden(e)
        api_error = str(e)

    try:
        commands = client.list_commands()
    except APIError as e:
        abort_if_forbidden(e)
        commands = []
        api_error = api_error or str(e)

    csrf_token = session.setdefault("csrf_token", secrets.token_urlsafe(32))

    return render_template(
        "dashboard/index.html",
        user=session.get("username"),
        bot_name=current_app.config["BOT_NAME"],
        api_reachable=bool(health),
        health=health,
        commands=commands,
        api_error=api_error,
        csrf_token=csrf_token,
    )


@dashboard_bp.route("/send-message", methods=["POST"])
@login_required
def send_message():
    """Send a Discord message through Mira (Mira verifies guild admin access)."""
    csrf_token = session.get("csrf_token", "")
    submitted_token = request.form.get("csrf_token", "")
    if not csrf_token or not secrets.compare_digest(csrf_token, submitted_token):
        return "Invalid CSRF token", 400

    message = request.form.get("message", "").strip()
    if not message:
        flash("Enter a message before sending.", "warning")
    elif len(message) > 2000:
        flash("Discord messages must be 2,000 characters or fewer.", "warning")
    else:
        try:
            get_api_client(session.get("access_token")).send_message(message)
            flash("Message sent to the configured Discord channel.", "success")
        except APIError as e:
            abort_if_forbidden(e)
            flash(f"Could not send message: {e}", "danger")
    return redirect(url_for("dashboard.index"))
