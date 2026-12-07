"""List and reload Mira's loaded Discord extensions."""

import re
import secrets

from flask import Blueprint, flash, redirect, render_template, request, session, url_for

from routes.dashboard import login_required
from services.api_client import APIError, abort_if_forbidden, get_api_client

cogs_bp = Blueprint("cogs", __name__, url_prefix="/cogs")


@cogs_bp.route("/")
@login_required
def index():
    cogs = []
    error = None
    try:
        cogs = get_api_client(session.get("access_token")).list_cogs()
    except APIError as exc:
        abort_if_forbidden(exc)
        error = str(exc)
    return render_template(
        "cogs/index.html",
        cogs=cogs,
        api_error=error,
        user=session.get("username"),
        csrf_token=session.setdefault("csrf_token", secrets.token_urlsafe(32)),
    ), 502 if error else 200


@cogs_bp.route("/<cog_name>/reload", methods=["POST"])
@login_required
def reload(cog_name):
    csrf_token = session.get("csrf_token", "")
    if not csrf_token or not secrets.compare_digest(csrf_token, request.form.get("csrf_token", "")):
        return "Invalid CSRF token", 400
    if len(cog_name) > 100 or not re.fullmatch(r"(?:cogs\.)?[a-z][a-z0-9_]*", cog_name):
        return "Invalid cog name", 400
    try:
        result = get_api_client(session.get("access_token")).reload_cog(
            cog_name,
            sync_commands=request.form.get("sync_commands") == "true",
        )
    except APIError as exc:
        abort_if_forbidden(exc)
        # A sync failure can mean reload succeeded; preserve the API's error detail.
        flash(f"Could not complete cog reload: {exc}", "danger")
    else:
        if result.get("reloaded"):
            message = f"Cog {cog_name} reloaded."
            if result.get("synced"):
                message += " Discord commands synced."
            else:
                message += " Command-tree sync skipped."
            flash(message, "success")
        else:
            flash(f"Mira did not confirm reloading cog {cog_name}.", "warning")
    return redirect(url_for("cogs.index"))
