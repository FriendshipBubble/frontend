import requests
from authlib.integrations.flask_client import OAuth

oauth = OAuth()


def init_discord_oauth(app):
    """Initialize Discord OAuth"""
    oauth.init_app(app)

    client_id = app.config.get("DISCORD_CLIENT_ID")
    client_secret = app.config.get("DISCORD_CLIENT_SECRET")
    if not client_id or not client_secret:
        app.logger.error(
            "Skipping Discord OAuth registration: DISCORD_CLIENT_ID present=%s, "
            "DISCORD_CLIENT_SECRET present=%s",
            bool(client_id),
            bool(client_secret),
        )
        return

    oauth.register(
        name="discord",
        client_id=client_id,
        client_secret=client_secret,
        authorize_url="https://discord.com/api/oauth2/authorize",
        authorize_params=None,
        access_token_url="https://discord.com/api/oauth2/token",
        access_token_params=None,
        redirect_uri=app.config["DISCORD_REDIRECT_URI"],
        client_kwargs={"scope": app.config["DISCORD_OAUTH_SCOPES"]},
    )


def get_discord_user_info(token: str) -> dict | None:
    """Fetch user info from Discord using access token"""
    try:
        response = requests.get(
            "https://discord.com/api/users/@me", headers={"Authorization": f"Bearer {token}"}, timeout=10
        )
        response.raise_for_status()
        return response.json()
    except requests.exceptions.RequestException as e:
        print(f"Failed to fetch Discord user info: {e}")
        return None


def get_discord_user_guilds(token: str) -> list:
    """Fetch user's guilds from Discord"""
    try:
        response = requests.get(
            "https://discord.com/api/users/@me/guilds", headers={"Authorization": f"Bearer {token}"}, timeout=10
        )
        response.raise_for_status()
        return response.json()
    except requests.exceptions.RequestException as e:
        print(f"Failed to fetch Discord guilds: {e}")
        return []
