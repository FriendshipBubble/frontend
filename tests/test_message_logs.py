"""Message log pages tested offline with an authenticated Flask session."""

import unittest
from unittest.mock import Mock, patch

from test_random_commands import make_test_app

from routes.message_logs import diff_segments
from services.api_client import APIClient, APIError


def message(message_id, content, **changes):
    data = {
        "message_id": str(message_id),
        "channel_id": "200",
        "channel_name": "general",
        "author_id": "300",
        "author_name": "sven",
        "author_is_bot": False,
        "content": content,
        "current_content": content,
        "reply_to_message_id": None,
        "attachment_count": 0,
        "created_at": "2026-11-23T10:00:00Z",
        "edits": [],
        "deletion": None,
    }
    data.update(changes)
    return data


class MessageLogPageTests(unittest.TestCase):
    def setUp(self):
        self.app = make_test_app()
        self.client = self.app.test_client()
        self.api = Mock()
        self.factory = self.enterContext(patch("routes.message_logs.get_api_client", return_value=self.api))
        self.api.list_log_authors.return_value = []
        self.api.list_log_channels.return_value = []
        with self.client.session_transaction() as session:
            session.update(access_token="discord-token", username="Tester")

    def test_index_lists_channels_and_members(self):
        self.api.list_log_channels.return_value = [
            {
                "channel_id": "200",
                "channel_name": "general",
                "message_count": 12,
                "edited_count": 2,
                "deleted_count": 1,
                "last_message_at": "2026-11-23T10:00:00Z",
            }
        ]
        self.api.list_log_authors.return_value = [
            {
                "author_id": "300",
                "author_name": "<sven>",
                "author_is_bot": True,
                "message_count": 5,
                "last_message_at": "2026-11-23T10:00:00Z",
            }
        ]
        response = self.client.get("/message-logs/")
        html = response.get_data(as_text=True)
        self.assertEqual(response.status_code, 200)
        for text in (
            "/message-logs/channels/200",
            "#general",
            "/message-logs/members/300",
            "&lt;sven&gt;",
            "BOT",
            "2026-11-23 10:00:00 UTC",
        ):
            self.assertIn(text, html)
        self.factory.assert_called_once_with("discord-token")

    def test_index_shows_api_error(self):
        self.api.list_log_channels.side_effect = APIError("HTTP 503: Message log database is unavailable")
        response = self.client.get("/message-logs/")
        self.assertEqual(response.status_code, 502)
        self.assertIn(b"Message log database is unavailable", response.data)

    def test_channel_conversation_marks_edits_and_deletions_with_modals(self):
        self.api.get_channel_messages.return_value = {
            "messages": [
                message(
                    1,
                    "hello <b>world</b>",
                    current_content="hello there",
                    edits=[{"content": "hello there", "edited_at": "2026-11-23T10:01:00Z"}],
                ),
                message(
                    2, "oops", deletion={"deleted_at": "2026-11-23T10:02:00Z", "bulk": True}, reply_to_message_id="1"
                ),
                message(3, "plain"),
            ],
            "next_before": "1",
        }
        response = self.client.get("/message-logs/channels/200")
        html = response.get_data(as_text=True)
        self.assertEqual(response.status_code, 200)
        self.api.get_channel_messages.assert_called_once_with(200, before=None, author_id=None)
        self.api.list_log_authors.assert_called_once_with(channel_id=200)
        self.assertIn('<h1 class="mt-2">', html)
        self.assertIn("#general", html)
        self.assertIn('data-target="#history-1"', html)
        self.assertIn('data-target="#history-2"', html)
        self.assertNotIn('id="history-3"', html)
        self.assertIn('<del class="log-removed">&lt;b&gt;world&lt;/b&gt;</del>', html)
        self.assertIn('<ins class="log-added">there</ins>', html)
        self.assertNotIn("<b>world</b>", html)
        self.assertIn("as part of a bulk delete (purge)", html)
        self.assertIn('replying to <a href="#msg-1">', html)
        self.assertIn("?before=1", html)

    def test_member_view_links_to_message_in_channel(self):
        self.api.get_author_messages.return_value = {"messages": [message(41, "hi")], "next_before": None}
        response = self.client.get("/message-logs/members/300?before=99")
        html = response.get_data(as_text=True)
        self.api.get_author_messages.assert_called_once_with(300, before=99, channel_id=None)
        self.assertIn("/message-logs/channels/200?before=42#msg-41", html)
        self.assertIn("Newest messages", html)

    def test_channel_view_filters_on_member_and_keeps_filter_when_paging(self):
        self.api.list_log_authors.return_value = [
            {"author_id": "300", "author_name": "sven", "author_is_bot": False, "message_count": 4},
            {"author_id": "301", "author_name": "mira", "author_is_bot": True, "message_count": 2},
        ]
        self.api.get_channel_messages.return_value = {"messages": [message(8, "hi")], "next_before": "8"}
        response = self.client.get("/message-logs/channels/200?member=300")
        html = response.get_data(as_text=True)
        self.api.get_channel_messages.assert_called_once_with(200, before=None, author_id=300)
        self.assertIn('name="member"', html)
        self.assertIn('<option value="300" selected>sven (4)</option>', html)
        self.assertIn('<option value="301">mira (bot) (2)</option>', html)
        self.assertIn("/message-logs/channels/200?before=8&amp;member=300", html)
        self.assertIn("Clear filters", html)

    def test_member_view_filters_on_channel(self):
        self.api.list_log_channels.return_value = [
            {"channel_id": "200", "channel_name": "general", "message_count": 3},
            {"channel_id": "201", "channel_name": None, "message_count": 1},
        ]
        self.api.get_author_messages.return_value = {"messages": [], "next_before": None}
        response = self.client.get("/message-logs/members/300?channel=201")
        html = response.get_data(as_text=True)
        self.api.get_author_messages.assert_called_once_with(300, before=None, channel_id=201)
        self.api.list_log_channels.assert_called_once_with(author_id=300)
        self.assertIn('name="channel"', html)
        self.assertIn('<option value="201" selected>#201 (1)</option>', html)
        self.assertIn("No logged messages match these filters.", html)

    def test_invalid_filter_is_ignored(self):
        self.api.get_channel_messages.return_value = {"messages": [], "next_before": None}
        self.client.get("/message-logs/channels/200?member=abc")
        self.api.get_channel_messages.assert_called_once_with(200, before=None, author_id=None)

    def test_changes_view_filters_and_keeps_filter_when_paging(self):
        self.api.get_changed_messages.return_value = {
            "messages": [
                message(5, "gone", deletion={"deleted_at": "2026-11-23T10:02:00Z", "bulk": False}),
            ],
            "next_before": "5",
        }
        response = self.client.get("/message-logs/changes?kind=deleted&before=9")
        html = response.get_data(as_text=True)
        self.assertEqual(response.status_code, 200)
        self.api.get_changed_messages.assert_called_once_with("deleted", before=9, channel_id=None, author_id=None)
        self.assertIn("Deleted messages", html)
        self.assertIn('class="btn btn-danger log-kind-active" aria-current="page"', html)
        self.assertIn('class="btn btn-outline-warning"', html)
        self.assertIn('class="btn btn-outline-secondary ml-1"', html)
        self.assertIn("/message-logs/changes?before=5&amp;kind=deleted", html)
        self.assertIn("/message-logs/channels/200?before=6#msg-5", html)
        self.assertIn('data-target="#history-5"', html)

    def test_unknown_change_filter_falls_back_to_all(self):
        self.api.get_changed_messages.return_value = {"messages": [], "next_before": None}
        response = self.client.get("/message-logs/changes?kind=<script>")
        self.api.get_changed_messages.assert_called_once_with("all", before=None, channel_id=None, author_id=None)
        self.assertIn(b"No edited or deleted messages", response.data)

    def test_changes_view_combines_channel_and_member_filters(self):
        self.api.list_log_channels.return_value = [{"channel_id": "200", "channel_name": "general", "message_count": 9}]
        self.api.list_log_authors.return_value = [
            {"author_id": "300", "author_name": "sven", "author_is_bot": False, "message_count": 4},
        ]
        self.api.get_changed_messages.return_value = {
            "messages": [
                message(5, "gone", deletion={"deleted_at": "2026-11-23T10:02:00Z", "bulk": False}),
            ],
            "next_before": "5",
        }
        response = self.client.get("/message-logs/changes?kind=edited&channel=200&member=300")
        html = response.get_data(as_text=True)
        self.api.get_changed_messages.assert_called_once_with("edited", before=None, channel_id=200, author_id=300)
        # Each dropdown is narrowed by the other selection.
        self.api.list_log_channels.assert_called_once_with(author_id=300)
        self.api.list_log_authors.assert_called_once_with(channel_id=200)
        self.assertIn('<input type="hidden" name="kind" value="edited">', html)
        self.assertIn('<option value="200" selected>#general</option>', html)
        self.assertIn('<option value="300" selected>sven</option>', html)
        self.assertIn("/message-logs/changes?kind=deleted&amp;channel=200&amp;member=300", html)
        self.assertIn("before=5", html)
        self.assertIn("channel=200", html)
        self.assertIn('href="/message-logs/changes?kind=edited">Clear filters', html)

    def test_invalid_ids_are_rejected(self):
        self.assertEqual(self.client.get("/message-logs/channels/abc").status_code, 404)
        self.assertEqual(self.client.get("/message-logs/channels/0").status_code, 404)
        self.api.get_channel_messages.assert_not_called()


class DiffTests(unittest.TestCase):
    def test_word_diff(self):
        self.assertEqual(
            diff_segments("see you at 8", "see you at 9 ok"),
            [
                ("same", "see you at "),
                ("removed", "8"),
                ("added", "9 ok"),
            ],
        )


class ClientTests(unittest.TestCase):
    def test_paths_use_integer_ids_and_before_cursor(self):
        client = APIClient("http://mira", token="t")
        with patch.object(client, "_request", return_value={}) as request:
            client.get_channel_messages(200, before=5)
            client.get_author_messages(300)
            client.get_changed_messages("edited", before=7)
            client.get_channel_messages(200, before=5, author_id=300)
            client.list_log_channels(author_id=300)
            client.list_log_authors()
            client.get_changed_messages("deleted", channel_id=200, author_id=300)
        self.assertEqual(request.call_args_list[0].args, ("GET", "/admin/message-logs/channels/200/messages?before=5"))
        self.assertEqual(request.call_args_list[1].args, ("GET", "/admin/message-logs/authors/300/messages"))
        self.assertEqual(request.call_args_list[2].args, ("GET", "/admin/message-logs/changes?kind=edited&before=7"))
        self.assertEqual(
            request.call_args_list[3].args,
            ("GET", "/admin/message-logs/channels/200/messages?author_id=300&before=5"),
        )
        self.assertEqual(request.call_args_list[4].args, ("GET", "/admin/message-logs/channels?author_id=300"))
        self.assertEqual(request.call_args_list[5].args, ("GET", "/admin/message-logs/authors"))
        self.assertEqual(
            request.call_args_list[6].args,
            ("GET", "/admin/message-logs/changes?kind=deleted&channel_id=200&author_id=300"),
        )
        with self.assertRaises(APIError):
            client.get_changed_messages("bogus")


class MockClientTests(unittest.TestCase):
    def test_mock_data_has_edits_and_deletions(self):
        from services.mock_api import MockAPIClient

        app = make_test_app()
        with app.test_request_context():
            client = MockAPIClient()
            channel = client.list_log_channels()[0]
            page = client.get_channel_messages(int(channel["channel_id"]))
        self.assertTrue(any(m["edits"] for m in page["messages"]))
        self.assertTrue(any(m["deletion"] for m in page["messages"]))
        with app.test_request_context():
            deleted = MockAPIClient().get_changed_messages("deleted")["messages"]
        self.assertTrue(deleted)
        self.assertTrue(all(m["deletion"] for m in deleted))


if __name__ == "__main__":
    unittest.main()
