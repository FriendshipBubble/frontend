"""User-authenticated pages for Mira's persisted random commands."""

import secrets

from flask import Blueprint, flash, redirect, render_template, request, session, url_for

from routes.dashboard import login_required
from services.api_client import APIError, abort_if_forbidden, get_api_client

random_commands_bp = Blueprint("random_commands", __name__, url_prefix="/random-commands")


@random_commands_bp.route("/")
@login_required
def index():
    commands = []
    error = None
    try:
        commands = get_api_client(session.get("access_token")).list_random_commands()
    except APIError as exc:
        abort_if_forbidden(exc)
        error = str(exc)
    return render_template(
        "random_commands/index.html",
        commands=commands,
        api_error=error,
        user=session.get("username"),
    ), 502 if error else 200


@random_commands_bp.route("/<int(min=1):command_id>/edit", methods=["GET", "POST"])
@login_required
def edit(command_id):
    return command_editor(command_id)


@random_commands_bp.route("/new", methods=["GET", "POST"])
@login_required
def create():
    return command_editor()


def command_editor(command_id=None):
    csrf_token = session.setdefault("csrf_token", secrets.token_urlsafe(32))
    error = None
    status = 200
    command = None
    if request.method == "POST":
        if not secrets.compare_digest(csrf_token, request.form.get("csrf_token", "")):
            return "Invalid CSRF token", 400
        command = {
            "command_name": request.form.get("command_name", "").strip(),
            "description": request.form.get("description", "").strip(),
            "options": request.form.getlist("options"),
        }
        if not command["command_name"] or len(command["command_name"]) > 32:
            error = "Command name must contain 1–32 characters."
        elif not command["description"] or len(command["description"]) > 100:
            error = "Description must contain 1–100 characters."
        elif not command["options"] or any(not item.strip() or len(item) > 2000 for item in command["options"]):
            error = "Add at least one response. Each response must contain 1–2,000 characters."
        if error:
            status = 400
        else:
            try:
                client = get_api_client(session.get("access_token"))
                if command_id is None:
                    client.create_random_command(command)
                else:
                    client.update_random_command(command_id, command)
            except APIError as exc:
                abort_if_forbidden(exc)
                error = str(exc)
                status = 502
            else:
                flash("Random command created." if command_id is None else "Random command saved.", "success")
                return redirect(url_for("random_commands.index"))
    elif command_id is None:
        command = {"command_name": "", "description": "", "options": [""]}
    else:
        try:
            command = get_api_client(session.get("access_token")).get_random_command(command_id)
        except APIError as exc:
            abort_if_forbidden(exc)
            error = str(exc)
            status = 502
    return render_template(
        "random_commands/edit.html",
        command=command,
        command_id=command_id,
        api_error=error,
        csrf_token=csrf_token,
        user=session.get("username"),
    ), status


@random_commands_bp.route("/<int(min=1):command_id>/delete", methods=["POST"])
@login_required
def delete(command_id):
    csrf_token = session.get("csrf_token", "")
    if not csrf_token or not secrets.compare_digest(csrf_token, request.form.get("csrf_token", "")):
        return "Invalid CSRF token", 400
    if request.form.get("confirmed") != "yes":
        return "Confirm deletion before removing a command", 400
    try:
        get_api_client(session.get("access_token")).delete_random_command(command_id)
    except APIError as exc:
        abort_if_forbidden(exc)
        flash(f"Could not delete random command: {exc}", "danger")
        return redirect(url_for("random_commands.edit", command_id=command_id))
    flash("Random command deleted.", "success")
    return redirect(url_for("random_commands.index"))
