import unittest
from unittest.mock import Mock, patch

from flask import Flask

from app import create_app
from routes.auth import auth_bp
from services.api_client import APIError


class AuthConfigurationTests(unittest.TestCase):
    def test_backend_permission_denial_renders_clean_not_found_page(self):
        app = create_app("testing")
        client = app.test_client()
        api = Mock()
        api.get_health.return_value = {"status": "ok"}
        api.list_commands.side_effect = APIError("HTTP 403: Authenticated user is not in the configured server")
        with client.session_transaction() as session:
            session["access_token"] = "test-token"

        with patch("routes.dashboard.get_api_client", return_value=api):
            response = client.get("/")

        self.assertEqual(response.status_code, 403)
        self.assertIn(b"You\xe2\x80\x99re not authorized", response.data)
        self.assertIn(b"Log out and try another account", response.data)
        self.assertNotIn(b"configured server", response.data)
        self.assertNotIn(b"role", response.data.lower())

    def test_unknown_url_uses_same_clean_not_found_page(self):
        app = create_app("testing")
        response = app.test_client().get("/does-not-exist")

        self.assertEqual(response.status_code, 404)
        self.assertIn(b"This page isn\xe2\x80\x99t available", response.data)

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

    def test_login_can_prompt_for_another_discord_account(self):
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
            response = app.test_client().get(
                "/auth/login?switch_account=1", headers={"Host": "portal.example.com"}
            )

        self.assertEqual(response.status_code, 200)
        discord.authorize_redirect.assert_called_once_with(
            "https://portal.example.com/oauth/discord/callback", prompt="select_account"
        )

    def test_logout_clears_session_and_returns_to_login_page(self):
        app = create_app("testing")
        client = app.test_client()
        with client.session_transaction() as session:
            session["access_token"] = "test-token"

        response = client.get("/auth/logout")

        self.assertEqual(response.status_code, 302)
        self.assertTrue(response.location.endswith("/auth/login-page"))
        with client.session_transaction() as session:
            self.assertNotIn("access_token", session)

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
