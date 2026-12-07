"""Offline page tests for API-loaded cogs and individual reloads."""

import unittest
from unittest.mock import Mock, patch

from test_random_commands import make_test_app

from services.api_client import APIError


class CogPageTests(unittest.TestCase):
    def setUp(self):
        self.app = make_test_app()
        self.client = self.app.test_client()
        self.api = Mock()
        self.api.list_cogs.return_value = [
            {"name": "ping", "extension": "cogs.ping", "reload_url": "https://untrusted.invalid/reload"},
            {"name": "database_commands", "extension": "cogs.database_commands"},
        ]
        self.api.reload_cog.return_value = {"reloaded": True, "synced": True}
        self.factory = self.enterContext(patch("routes.cogs.get_api_client", return_value=self.api))
        with self.client.session_transaction() as session:
            session.update(access_token="discord-token", username="Tester", csrf_token="test-csrf")

    def test_list_loads_cogs_and_renders_separate_post_forms(self):
        response = self.client.get("/cogs/")
        self.assertEqual(response.status_code, 200)
        for text in (
            b"cogs.ping",
            b"cogs.database_commands",
            b'action="/cogs/ping/reload"',
            b'action="/cogs/database_commands/reload"',
            b'method="POST"',
            b'value="test-csrf"',
        ):
            self.assertIn(text, response.data)
        self.assertNotIn(b"untrusted.invalid", response.data)
        self.factory.assert_called_once_with("discord-token")
        self.api.list_cogs.assert_called_once_with()

    def test_list_refreshes_and_handles_empty_result(self):
        self.client.get("/cogs/")
        self.api.list_cogs.return_value = []
        response = self.client.get("/cogs/")
        self.assertIn(b"No loaded cogs", response.data)
        self.assertEqual(self.api.list_cogs.call_count, 2)

    def test_reload_one_cog_redirects_to_fresh_list_with_feedback(self):
        response = self.client.post("/cogs/ping/reload", data={"csrf_token": "test-csrf"}, follow_redirects=True)
        self.assertEqual(response.status_code, 200)
        self.api.reload_cog.assert_called_once_with("ping", sync_commands=False)
        self.api.list_cogs.assert_called_once_with()
        self.assertIn(b"Cog ping reloaded.", response.data)
        self.assertIn(b"Discord commands synced.", response.data)

    def test_modal_sync_is_optional_and_unchecked_by_default(self):
        response = self.client.get("/cogs/")
        self.assertIn(b'data-target="#reload-cog-1"', response.data)
        self.assertIn(b'name="sync_commands" value="true"', response.data)
        self.assertIn(b"Sync command tree to Discord", response.data)
        self.assertIn(b"Confirm reload", response.data)
        self.assertNotIn(b" checked", response.data)
        self.api.reload_cog.assert_not_called()

    def test_reload_with_sync_selected(self):
        response = self.client.post(
            "/cogs/ping/reload",
            data={
                "csrf_token": "test-csrf",
                "sync_commands": "true",
            },
            follow_redirects=True,
        )
        self.api.reload_cog.assert_called_once_with("ping", sync_commands=True)
        self.assertIn(b"Discord commands synced.", response.data)

    def test_reload_without_sync_shows_skipped_feedback(self):
        self.api.reload_cog.return_value = {"reloaded": True, "synced": False}
        response = self.client.post("/cogs/ping/reload", data={"csrf_token": "test-csrf"}, follow_redirects=True)
        self.api.reload_cog.assert_called_once_with("ping", sync_commands=False)
        self.assertIn(b"Command-tree sync skipped.", response.data)
        self.assertNotIn(b"Discord commands synced.", response.data)

    def test_reload_get_and_invalid_csrf_never_call_api(self):
        self.assertEqual(self.client.get("/cogs/ping/reload").status_code, 405)
        for token in ("", "bad"):
            self.assertEqual(self.client.post("/cogs/ping/reload", data={"csrf_token": token}).status_code, 400)
        self.factory.assert_not_called()

    def test_invalid_cog_names_never_call_api(self):
        for name in ("nested.module", "bad-name", "x" * 101):
            response = self.client.post(f"/cogs/{name}/reload", data={"csrf_token": "test-csrf"})
            self.assertEqual(response.status_code, 400)
        self.factory.assert_not_called()

    def test_login_is_required(self):
        with self.client.session_transaction() as session:
            session.clear()
        self.assertEqual(self.client.get("/cogs/").status_code, 302)
        self.assertEqual(self.client.post("/cogs/ping/reload").status_code, 302)
        self.factory.assert_not_called()

    def test_api_list_error_renders_retry(self):
        self.api.list_cogs.side_effect = APIError("HTTP 503: Discord bot is not ready")
        response = self.client.get("/cogs/")
        self.assertEqual(response.status_code, 502)
        self.assertIn(b"Could not load cogs.", response.data)
        self.assertIn(b"Discord bot is not ready", response.data)
        self.assertIn(b"Try again", response.data)

    def test_reload_error_preserves_partial_failure_detail(self):
        self.api.reload_cog.side_effect = APIError("HTTP 502: Cog reloaded, but Discord command sync failed")
        response = self.client.post("/cogs/ping/reload", data={"csrf_token": "test-csrf"}, follow_redirects=True)
        self.assertIn(b"Could not complete cog reload", response.data)
        self.assertIn(b"Cog reloaded, but Discord command sync failed", response.data)
        self.assertNotIn(b"Cog ping reloaded.", response.data)

    def test_unconfirmed_reload_is_not_reported_as_success(self):
        self.api.reload_cog.return_value = {"reloaded": False, "synced": False}
        response = self.client.post("/cogs/ping/reload", data={"csrf_token": "test-csrf"}, follow_redirects=True)
        self.assertIn(b"did not confirm", response.data)
        self.assertNotIn(b"Cog ping reloaded.", response.data)

    def test_mock_reload_flow(self):
        from services.mock_api import MockAPIClient

        self.factory.return_value = MockAPIClient()
        response = self.client.post("/cogs/ping/reload", data={"csrf_token": "test-csrf"}, follow_redirects=True)
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Cog ping reloaded.", response.data)
        self.assertIn(b"cogs.database_commands", response.data)

    def test_sidebar_and_dashboard_have_cog_links(self):
        with patch("routes.dashboard.get_api_client") as factory:
            factory.return_value.get_health.return_value = {"message": "Hello"}
            factory.return_value.list_commands.return_value = []
            response = self.client.get("/")
        self.assertIn(b'href="/cogs/"', response.data)
        self.assertIn(b"Manage cogs", response.data)
