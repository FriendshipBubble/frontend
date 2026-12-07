import os

from dotenv import load_dotenv

load_dotenv()


class Config:
    """Base configuration"""

    SECRET_KEY = os.getenv("SECRET_KEY", "dev-key-change-in-production")
    SESSION_PERMANENT = os.getenv("SESSION_PERMANENT", False)
    SESSION_TYPE = os.getenv("SESSION_TYPE", "filesystem")

    # Discord OAuth
    DISCORD_CLIENT_ID = os.getenv("DISCORD_CLIENT_ID")
    DISCORD_CLIENT_SECRET = os.getenv("DISCORD_CLIENT_SECRET")
    DISCORD_REDIRECT_URI = os.getenv("DISCORD_REDIRECT_URI", "http://localhost:8080/auth/callback")

    # Mira runs one bot instance; this is its display name in the panel.
    BOT_NAME = os.getenv("BOT_NAME", "Mira")
    DISCORD_OAUTH_SCOPES = os.getenv(
        "DISCORD_OAUTH_SCOPES",
        "identify email guilds guilds.members.read",
    )

    # API Configuration
    API_BASE_URL = os.getenv("API_BASE_URL", "http://localhost:8000")
    API_TIMEOUT = int(os.getenv("API_TIMEOUT", 30))

    # Mock API for development
    USE_MOCK_API = os.getenv("USE_MOCK_API", "False").lower() == "true"


class DevelopmentConfig(Config):
    """Development configuration"""

    DEBUG = True
    TESTING = False


class ProductionConfig(Config):
    """Production configuration"""

    DEBUG = False
    TESTING = False


class TestingConfig(Config):
    """Testing configuration"""

    DEBUG = True
    TESTING = True
    DISCORD_CLIENT_ID = "test-client-id"
    DISCORD_CLIENT_SECRET = "test-client-secret"


config = {
    "development": DevelopmentConfig,
    "production": ProductionConfig,
    "testing": TestingConfig,
    "default": DevelopmentConfig,
}
