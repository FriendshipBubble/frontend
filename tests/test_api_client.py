"""Offline regression tests for user-authenticated Mira requests."""

import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from flask import Flask

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from services.api_client import APIClient, APIError, get_api_client


class APIClientTests(unittest.TestCase):
    def setUp(self):
        self.request = self.enterContext(patch("services.api_client.requests.request"))
        self.request.return_value = Mock(content=b"{}")
        self.request.return_value.json.return_value = {"commands": [{"name": "test"}]}

    def test_commands_use_discord_bearer_token_without_service_key(self):
        client = APIClient("https://mira.invalid/", token="discord-user-token")
        self.assertEqual(client.list_commands(), [{"name": "test"}])
        kwargs = self.request.call_args.kwargs
        self.assertEqual(kwargs["url"], "https://mira.invalid/commands")
        self.assertEqual(kwargs["headers"]["Authorization"], "Bearer discord-user-token")
        self.assertNotIn("X-API-Key", kwargs["headers"])

    def test_missing_user_token_does_not_make_protected_requests(self):
        client = APIClient("https://mira.invalid")
        for action in (client.list_commands, lambda: client.send_message("Hello")):
            with self.assertRaisesRegex(APIError, "Sign in with Discord"):
                action()
        self.request.assert_not_called()

    def test_factory_works_without_service_key_configuration(self):
        app = Flask(__name__)
        app.config.update(API_BASE_URL="https://mira.invalid", API_TIMEOUT=12, USE_MOCK_API=False)
        with app.app_context():
            client = get_api_client("session-token")
            client.list_commands()
        self.assertEqual(self.request.call_args.kwargs["headers"]["Authorization"], "Bearer session-token")
        self.assertEqual(self.request.call_args.kwargs["timeout"], 12)

    def test_messages_use_same_signed_in_identity(self):
        APIClient("https://mira.invalid", token="user-token").send_message("Hello")
        self.assertEqual(self.request.call_args.kwargs["headers"]["Authorization"], "Bearer user-token")
        self.assertEqual(self.request.call_args.kwargs["json"], {"message": "Hello"})

    def test_random_command_endpoints_use_user_token(self):
        client = APIClient("https://mira.invalid", token="user-token")
        for action, method, path in (
            (client.list_random_commands, "GET", "/admin/random-commands"),
            (lambda: client.get_random_command(7), "GET", "/admin/random-commands/7"),
            (lambda: client.update_random_command(7, {"description": "Updated"}), "PATCH", "/admin/random-commands/7"),
        ):
            action()
            kwargs = self.request.call_args.kwargs
            self.assertEqual(kwargs["method"], method)
            self.assertEqual(kwargs["url"], f"https://mira.invalid{path}")
            self.assertEqual(kwargs["headers"]["Authorization"], "Bearer user-token")
        self.assertEqual(self.request.call_args.kwargs["json"], {"description": "Updated"})

    def test_create_and_delete_random_command(self):
        client = APIClient("https://mira.invalid", token="user-token")
        definition = {"command_name": "hello", "description": "Hello", "options": ["Hi"]}
        client.create_random_command(definition)
        self.assertEqual(self.request.call_args.kwargs["method"], "POST")
        self.assertEqual(self.request.call_args.kwargs["url"], "https://mira.invalid/admin/random-commands")
        self.assertEqual(self.request.call_args.kwargs["json"], definition)
        self.assertEqual(self.request.call_args.kwargs["headers"]["Authorization"], "Bearer user-token")
        self.request.return_value.content = b""  # Backend DELETE returns 204 with no body.
        self.request.return_value.json.reset_mock()
        self.assertIsNone(client.delete_random_command(7))
        self.assertEqual(self.request.call_args.kwargs["method"], "DELETE")
        self.assertEqual(self.request.call_args.kwargs["url"], "https://mira.invalid/admin/random-commands/7")
        self.assertEqual(self.request.call_args.kwargs["headers"]["Authorization"], "Bearer user-token")
        self.request.return_value.json.assert_not_called()

    def test_random_commands_require_login(self):
        client = APIClient("https://mira.invalid")
        for action in (
            client.list_random_commands,
            lambda: client.get_random_command(1),
            lambda: client.update_random_command(1, {}),
            lambda: client.create_random_command({}),
            lambda: client.delete_random_command(1),
        ):
            with self.assertRaises(APIError):
                action()
        self.request.assert_not_called()

    def test_cog_list_and_reload_use_user_token_and_separate_post_endpoint(self):
        client = APIClient("https://mira.invalid", token="user-token")
        self.request.return_value.json.return_value = [{"name": "ping", "extension": "cogs.ping"}]
        self.assertEqual(client.list_cogs()[0]["name"], "ping")
        self.assertEqual(self.request.call_args.kwargs["method"], "GET")
        self.assertEqual(self.request.call_args.kwargs["url"], "https://mira.invalid/admin/cogs")
        self.request.return_value.json.return_value = {"reloaded": True, "synced": True}
        self.assertTrue(client.reload_cog("ping")["reloaded"])
        self.assertEqual(self.request.call_args.kwargs["method"], "POST")
        self.assertEqual(
            self.request.call_args.kwargs["url"], "https://mira.invalid/admin/cogs/ping/reload?sync_commands=false"
        )
        self.assertEqual(self.request.call_args.kwargs["headers"]["Authorization"], "Bearer user-token")
        client.reload_cog("ping", sync_commands=True)
        self.assertEqual(
            self.request.call_args.kwargs["url"], "https://mira.invalid/admin/cogs/ping/reload?sync_commands=true"
        )

    def test_cog_operations_require_login_and_safe_names(self):
        client = APIClient("https://mira.invalid")
        for action in (client.list_cogs, lambda: client.reload_cog("ping")):
            with self.assertRaises(APIError):
                action()
        client.token = "user-token"
        for name in ("../ping", "ping?sync=false", "https://evil.invalid", "x" * 101):
            with self.assertRaisesRegex(APIError, "Invalid cog name"):
                client.reload_cog(name)
        self.request.assert_not_called()
