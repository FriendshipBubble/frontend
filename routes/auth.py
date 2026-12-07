from flask import Blueprint, abort, current_app, redirect, render_template, request, session, url_for

from services.discord_auth import get_discord_user_guilds, get_discord_user_info, oauth

auth_bp = Blueprint("auth", __name__, url_prefix="/auth")


def _get_discord_client():
    discord = oauth.create_client("discord")
    if discord is None:
        current_app.logger.error("Discord OAuth is unavailable; check DISCORD_CLIENT_ID and DISCORD_CLIENT_SECRET")
        abort(
            503,
            description="Discord OAuth is not configured. Set DISCORD_CLIENT_ID and DISCORD_CLIENT_SECRET.",
        )
    return discord


def is_localhost():
    """Check if running on localhost"""
    return request.host.startswith("127.0.0.1") or request.host.startswith("localhost")


@auth_bp.route("/login")
def login():
    """Redirect to Discord OAuth login (or dev login if localhost)"""
    if is_localhost() and current_app.debug:
        return render_template("auth/dev_login.html")

    discord = _get_discord_client()
    redirect_uri = current_app.config["DISCORD_REDIRECT_URI"]
    if request.args.get("switch_account") == "1":
        return discord.authorize_redirect(redirect_uri, prompt="select_account")
    return discord.authorize_redirect(redirect_uri)


@auth_bp.route("/dev-login", methods=["POST"])
def dev_login():
    """Development mode login (localhost only)"""
    if not (is_localhost() and current_app.debug):
        return redirect(url_for("auth.login_page"))

    username = request.form.get("username", "DevUser")

    # Create mock session
    session["user_id"] = "dev_user_123"
    session["username"] = username
    session["email"] = "dev@localhost"
    session["access_token"] = "dev_token_" + username
    session["is_dev"] = True

    return redirect(url_for("dashboard.index"))


@auth_bp.route("/callback")
def callback():
    """Handle Discord OAuth callback"""
    discord = _get_discord_client()
    try:
        token = discord.authorize_access_token()

        if not token:
            return redirect(url_for("auth.login"))

        # Get user info
        user_info = get_discord_user_info(token["access_token"])
        if not user_info:
            return redirect(url_for("auth.login"))

        # Store in session
        session["user_id"] = user_info["id"]
        session["username"] = user_info["username"]
        session["email"] = user_info.get("email")
        session["access_token"] = token["access_token"]
        session["refresh_token"] = token.get("refresh_token")
        session["is_dev"] = False

        # Get user's guilds
        guilds = get_discord_user_guilds(token["access_token"])
        session["guilds"] = guilds

        return redirect(url_for("dashboard.index"))
    except Exception as e:
        print(f"OAuth callback error: {e}")
        return redirect(url_for("auth.login"))


@auth_bp.route("/logout")
def logout():
    """Logout user"""
    session.clear()
    return redirect(url_for("auth.login_page"))


@auth_bp.route("/login-page")
def login_page():
    """Display login page"""
    return render_template("auth/login.html")
