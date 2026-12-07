"""Random-command pages tested offline with an authenticated Flask session."""

import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from flask import Flask, render_template
from werkzeug.datastructures import MultiDict

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from routes.cogs import cogs_bp
from routes.dashboard import dashboard_bp
from routes.message_logs import message_logs_bp
from routes.random_commands import random_commands_bp
from services.api_client import APIError


def make_test_app():
    app = Flask(__name__, template_folder=str(Path(__file__).resolve().parents[1] / "templates"))
    app.config.update(TESTING=True, SECRET_KEY="test-secret", BOT_NAME="Mira", USE_MOCK_API=True)

    @app.errorhandler(403)
    def forbidden(_error):
        return render_template("403.html"), 403

    app.register_blueprint(dashboard_bp)
    app.register_blueprint(cogs_bp)
    app.register_blueprint(random_commands_bp)
    app.register_blueprint(message_logs_bp)
    for endpoint in ("auth.logout", "auth.login", "auth.login_page", "settings.index"):
        app.add_url_rule("/" + endpoint.replace(".", "/"), endpoint, lambda: "Test page")
    return app


class RandomCommandPageTests(unittest.TestCase):
    def setUp(self):
        self.app = make_test_app()
        self.client = self.app.test_client()
        self.api = Mock()
        self.factory = self.enterContext(patch("routes.random_commands.get_api_client", return_value=self.api))
        self.command = {
            "id": 7,
            "command_name": "greeting",
            "description": "Say hello",
            "options": ["Hello\nfriend", "Welcome <friend>"],
        }
        self.api.list_random_commands.return_value = [self.command]
        self.api.get_random_command.return_value = self.command
        with self.client.session_transaction() as session:
            session.update(access_token="discord-token", username="Tester", csrf_token="test-csrf")

    def form(self, **changes):
        data = {
            "csrf_token": "test-csrf",
            "command_name": "greeting",
            "description": "Updated description",
            "options": ["New\nresponse", "Second"],
        }
        data.update(changes)
        return MultiDict(
            (key, item) for key, value in data.items() for item in (value if isinstance(value, list) else [value])
        )

    def test_list_renders_three_columns_and_dynamic_edit_link(self):
        response = self.client.get("/random-commands/")
        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        for text in ("Command name", "Description", ">Edit</th>", "/greeting", "Say hello", "/random-commands/7/edit"):
            self.assertIn(text, html)
        self.factory.assert_called_once_with("discord-token")
        self.api.list_random_commands.assert_called_once_with()

    def test_list_is_fetched_on_each_visit(self):
        self.client.get("/random-commands/")
        self.api.list_random_commands.return_value = []
        response = self.client.get("/random-commands/")
        self.assertIn(b"No random commands", response.data)
        self.assertNotIn(b"/greeting", response.data)
        self.assertEqual(self.api.list_random_commands.call_count, 2)

    def test_edit_fetches_specific_command_and_escapes_contents(self):
        response = self.client.get("/random-commands/7/edit")
        self.assertEqual(response.status_code, 200)
        self.api.get_random_command.assert_called_once_with(7)
        for text in ('value="greeting"', 'value="Say hello"', "Hello\nfriend", "Welcome &lt;friend&gt;"):
            self.assertIn(text, response.get_data(as_text=True))

    def test_response_fields_are_compact_with_inline_remove_buttons(self):
        html = self.client.get("/random-commands/7/edit").get_data(as_text=True)
        # Both rendered responses and the add-response template use compact rows.
        self.assertEqual(html.count("input-group input-group-sm mb-2 response-option"), 3)
        self.assertEqual(html.count('rows="1"'), 3)
        self.assertEqual(html.count("input-group-append"), 3)
        self.assertIn('aria-label="Remove response 1"', html)
        self.assertIn('aria-label="Remove response 2"', html)
        self.assertNotIn('rows="3"', html)

    def test_save_patches_command_and_redirects(self):
        response = self.client.post("/random-commands/7/edit", data=self.form())
        self.assertEqual(response.status_code, 302)
        self.assertTrue(response.location.endswith("/random-commands/"))
        self.api.update_random_command.assert_called_once_with(
            7,
            {
                "command_name": "greeting",
                "description": "Updated description",
                "options": ["New\nresponse", "Second"],
            },
        )

    def test_invalid_csrf_never_updates(self):
        for token in ("", "incorrect"):
            response = self.client.post("/random-commands/7/edit", data=self.form(csrf_token=token))
            self.assertEqual(response.status_code, 400)
        self.api.update_random_command.assert_not_called()

    def test_validation_preserves_inputs_and_never_updates(self):
        for changes in (
            {"command_name": ""},
            {"description": "x" * 101},
            {"options": []},
            {"options": [" "]},
            {"options": ["x" * 2001]},
        ):
            response = self.client.post("/random-commands/7/edit", data=self.form(**changes))
            self.assertEqual(response.status_code, 400)
            self.assertIn(
                b'value="greeting"' if "command_name" not in changes else b'name="command_name"', response.data
            )
        self.api.update_random_command.assert_not_called()

    def test_api_errors_show_feedback_and_keep_submitted_values(self):
        self.api.list_random_commands.side_effect = APIError("HTTP 403: Admin required")
        response = self.client.get("/random-commands/")
        self.assertEqual(response.status_code, 403)
        self.assertIn(b"You\xe2\x80\x99re not authorized", response.data)
        self.assertNotIn(b"Admin required", response.data)
        self.api.get_random_command.side_effect = APIError("HTTP 404: Command not found")
        response = self.client.get("/random-commands/7/edit")
        self.assertIn(b"Command not found", response.data)
        self.assertNotIn(b"Save changes", response.data)
        self.api.update_random_command.side_effect = APIError("HTTP 409: Duplicate name")
        response = self.client.post("/random-commands/7/edit", data=self.form())
        self.assertEqual(response.status_code, 502)
        self.assertIn(b"Duplicate name", response.data)
        self.assertIn(b"Updated description", response.data)
        self.assertIn(b"New\nresponse", response.data)

    def test_logged_out_users_cannot_load_or_update(self):
        with self.client.session_transaction() as session:
            session.clear()
        for method, path in (
            ("GET", "/random-commands/"),
            ("GET", "/random-commands/7/edit"),
            ("POST", "/random-commands/7/edit"),
            ("GET", "/random-commands/new"),
            ("POST", "/random-commands/new"),
            ("POST", "/random-commands/7/delete"),
        ):
            self.assertEqual(self.client.open(path, method=method).status_code, 302)
        self.factory.assert_not_called()

    def test_mock_edits_survive_redirect_and_are_session_isolated(self):
        self.factory.side_effect = None
        from services.mock_api import MockAPIClient

        self.factory.return_value = MockAPIClient()
        response = self.client.post("/random-commands/1/edit", data=self.form(), follow_redirects=True)
        self.assertIn(b"Updated description", response.data)
        response = self.client.get("/random-commands/1/edit")
        self.assertIn(b"New\nresponse", response.data)
        other_client = self.app.test_client()
        with other_client.session_transaction() as session:
            session["access_token"] = "another-user"
        response = other_client.get("/random-commands/")
        self.assertIn(b"/kindness", response.data)
        self.assertNotIn(b"Updated description", response.data)

    def test_dashboard_has_random_command_tile(self):
        with patch("routes.dashboard.get_api_client") as factory:
            factory.return_value.get_health.return_value = {"message": "Hello"}
            factory.return_value.list_commands.return_value = []
            response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Manage random commands", response.data)

    def test_new_command_button_and_empty_form(self):
        response = self.client.get("/random-commands/")
        self.assertIn(b'href="/random-commands/new"', response.data)
        response = self.client.get("/random-commands/new")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"New random command", response.data)
        self.assertIn(b"Create command", response.data)
        self.assertIn(b'rows="1"', response.data)
        self.assertNotIn(b"Delete command", response.data)
        self.api.get_random_command.assert_not_called()

    def test_create_sends_definition_and_redirects(self):
        response = self.client.post("/random-commands/new", data=self.form())
        self.assertEqual(response.status_code, 302)
        self.assertTrue(response.location.endswith("/random-commands/"))
        self.api.create_random_command.assert_called_once_with(
            {
                "command_name": "greeting",
                "description": "Updated description",
                "options": ["New\nresponse", "Second"],
            }
        )
        self.api.update_random_command.assert_not_called()

    def test_create_rejects_bad_csrf_and_invalid_input(self):
        for changes in (
            {"csrf_token": ""},
            {"csrf_token": "bad"},
            {"command_name": ""},
            {"description": ""},
            {"options": []},
            {"options": [" "]},
        ):
            response = self.client.post("/random-commands/new", data=self.form(**changes))
            self.assertEqual(response.status_code, 400)
        self.api.create_random_command.assert_not_called()

    def test_create_error_preserves_input(self):
        self.api.create_random_command.side_effect = APIError("HTTP 409: Duplicate name")
        response = self.client.post("/random-commands/new", data=self.form())
        self.assertEqual(response.status_code, 502)
        self.assertIn(b"Duplicate name", response.data)
        self.assertIn(b"Updated description", response.data)
        self.assertIn(b"New\nresponse", response.data)

    def test_edit_has_separate_delete_confirmation_form(self):
        response = self.client.get("/random-commands/7/edit")
        self.assertIn(b'data-target="#delete-command-modal"', response.data)
        self.assertIn(b'action="/random-commands/7/delete"', response.data)
        self.assertIn(b'name="confirmed" value="yes"', response.data)
        self.assertIn(b"This cannot be undone.", response.data)

    def test_delete_requires_post_csrf_and_explicit_confirmation(self):
        self.assertEqual(self.client.get("/random-commands/7/delete").status_code, 405)
        for data in (
            {},
            {"confirmed": "yes"},
            {"csrf_token": "bad", "confirmed": "yes"},
            {"csrf_token": "test-csrf"},
            {"csrf_token": "test-csrf", "confirmed": "no"},
        ):
            response = self.client.post("/random-commands/7/delete", data=data)
            self.assertEqual(response.status_code, 400)
        self.api.delete_random_command.assert_not_called()

    def test_confirmed_delete_calls_api_and_refreshes_list(self):
        response = self.client.post(
            "/random-commands/7/delete",
            data={
                "csrf_token": "test-csrf",
                "confirmed": "yes",
            },
            follow_redirects=True,
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Random command deleted.", response.data)
        self.api.delete_random_command.assert_called_once_with(7)
        self.api.list_random_commands.assert_called_once_with()

    def test_delete_error_returns_to_edit_without_success_message(self):
        self.api.delete_random_command.side_effect = APIError("HTTP 503: Database unavailable")
        response = self.client.post(
            "/random-commands/7/delete",
            data={
                "csrf_token": "test-csrf",
                "confirmed": "yes",
            },
            follow_redirects=True,
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Could not delete random command", response.data)
        self.assertIn(b"Database unavailable", response.data)
        self.assertNotIn(b"Random command deleted.", response.data)

    def test_mock_create_and_delete_persist_across_requests(self):
        from services.mock_api import MockAPIClient

        self.factory.return_value = MockAPIClient()
        response = self.client.post("/random-commands/new", data=self.form(), follow_redirects=True)
        self.assertIn(b"/greeting", response.data)
        with self.client.session_transaction() as session:
            command_id = session["mock_random_commands"][-1]["id"]
        response = self.client.post(
            f"/random-commands/{command_id}/delete",
            data={
                "csrf_token": "test-csrf",
                "confirmed": "yes",
            },
            follow_redirects=True,
        )
        self.assertIn(b"Random command deleted.", response.data)
        self.assertNotIn(b"/greeting", response.data)
        response = self.client.get(f"/random-commands/{command_id}/edit")
        self.assertEqual(response.status_code, 502)
        self.assertIn(b"Command not found", response.data)
