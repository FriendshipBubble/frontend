import unittest
from unittest.mock import Mock, patch

from flask import Flask

from routes.auth import auth_bp


class AuthConfigurationTests(unittest.TestCase):
    def test_login_uses_configured_discord_callback_url(self):
        app = Flask(__name__)
        app.config.update(
            TESTING=True,
            SECRET_KEY="test-secret",
            DEBUG=False,
            DISCORD_REDIRECT_URI="https://portal.example.com/oauth/discord/callback",
        )
        app.register_blueprint(auth_bp)
        discord = Mock()
        discord.authorize_redirect.return_value = "OAuth redirect"

        with patch("routes.auth.oauth.create_client", return_value=discord):
            response = app.test_client().get("/auth/login", headers={"Host": "portal.example.com"})

        self.assertEqual(response.status_code, 200)
        discord.authorize_redirect.assert_called_once_with("https://portal.example.com/oauth/discord/callback")

    def test_login_returns_actionable_error_when_discord_client_is_not_registered(self):
        app = Flask(__name__)
        app.config.update(TESTING=True, SECRET_KEY="test-secret", DEBUG=False)
        app.register_blueprint(auth_bp)

        with patch("routes.auth.oauth.create_client", return_value=None):
            response = app.test_client().get("/auth/login", headers={"Host": "portal.example.com"})

        self.assertEqual(response.status_code, 503)
        self.assertIn(b"DISCORD_CLIENT_ID", response.data)
        self.assertIn(b"DISCORD_CLIENT_SECRET", response.data)


if __name__ == "__main__":
    unittest.main()
