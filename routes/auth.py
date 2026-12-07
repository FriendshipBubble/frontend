from flask import Blueprint, redirect, session, url_for, request, render_template, current_app
from services.discord_auth import oauth, get_discord_user_info, get_discord_user_guilds

auth_bp = Blueprint('auth', __name__, url_prefix='/auth')

def is_localhost():
    """Check if running on localhost"""
    return request.host.startswith('127.0.0.1') or request.host.startswith('localhost')

@auth_bp.route('/login')
def login():
    """Redirect to Discord OAuth login (or dev login if localhost)"""
    if is_localhost() and current_app.debug:
        return render_template('auth/dev_login.html')
    
    discord = oauth.create_client('discord')
    redirect_uri = url_for('auth.callback', _external=True)
    return discord.authorize_redirect(redirect_uri)

@auth_bp.route('/dev-login', methods=['POST'])
def dev_login():
    """Development mode login (localhost only)"""
    if not (is_localhost() and current_app.debug):
        return redirect(url_for('auth.login_page'))
    
    username = request.form.get('username', 'DevUser')
    
    # Create mock session
    session['user_id'] = 'dev_user_123'
    session['username'] = username
    session['email'] = 'dev@localhost'
    session['access_token'] = 'dev_token_' + username
    session['is_dev'] = True
    
    return redirect(url_for('dashboard.index'))

@auth_bp.route('/callback')
def callback():
    """Handle Discord OAuth callback"""
    try:
        discord = oauth.create_client('discord')
        token = discord.authorize_access_token()
        
        if not token:
            return redirect(url_for('auth.login'))
        
        # Get user info
        user_info = get_discord_user_info(token['access_token'])
        if not user_info:
            return redirect(url_for('auth.login'))
        
        # Store in session
        session['user_id'] = user_info['id']
        session['username'] = user_info['username']
        session['email'] = user_info.get('email')
        session['access_token'] = token['access_token']
        session['refresh_token'] = token.get('refresh_token')
        session['is_dev'] = False
        
        # Get user's guilds
        guilds = get_discord_user_guilds(token['access_token'])
        session['guilds'] = guilds
        
        return redirect(url_for('dashboard.index'))
    except Exception as e:
        print(f'OAuth callback error: {e}')
        return redirect(url_for('auth.login'))

@auth_bp.route('/logout')
def logout():
    """Logout user"""
    session.clear()
    return redirect(url_for('auth.login_page'))

@auth_bp.route('/login-page')
def login_page():
    """Display login page"""
    return render_template('auth/login.html')
