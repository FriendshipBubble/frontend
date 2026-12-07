import requests
from typing import Optional, Dict
from authlib.integrations.flask_client import OAuth
from flask import current_app

oauth = OAuth()

def init_discord_oauth(app):
    """Initialize Discord OAuth"""
    oauth.init_app(app)
    
    # Only register if credentials are available
    if app.config.get('DISCORD_CLIENT_ID') and app.config.get('DISCORD_CLIENT_SECRET'):
        oauth.register(
            name='discord',
            client_id=app.config['DISCORD_CLIENT_ID'],
            client_secret=app.config['DISCORD_CLIENT_SECRET'],
            authorize_url='https://discord.com/api/oauth2/authorize',
            authorize_params=None,
            access_token_url='https://discord.com/api/oauth2/token',
            access_token_params=None,
            redirect_uri=app.config['DISCORD_REDIRECT_URI'],
            client_kwargs={'scope': app.config['DISCORD_OAUTH_SCOPES']},
        )

def get_discord_user_info(token: str) -> Optional[Dict]:
    """Fetch user info from Discord using access token"""
    try:
        response = requests.get(
            'https://discord.com/api/users/@me',
            headers={'Authorization': f'Bearer {token}'},
            timeout=10
        )
        response.raise_for_status()
        return response.json()
    except requests.exceptions.RequestException as e:
        print(f'Failed to fetch Discord user info: {e}')
        return None

def get_discord_user_guilds(token: str) -> list:
    """Fetch user's guilds from Discord"""
    try:
        response = requests.get(
            'https://discord.com/api/users/@me/guilds',
            headers={'Authorization': f'Bearer {token}'},
            timeout=10
        )
        response.raise_for_status()
        return response.json()
    except requests.exceptions.RequestException as e:
        print(f'Failed to fetch Discord guilds: {e}')
        return []
