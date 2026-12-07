from copy import deepcopy

from flask import session

from services.api_client import APIError


def _mock_message(message_id, channel, author, content, minute, edits=(), deletion=None, reply_to=None):
    edits = [{"content": text, "edited_at": f"2026-11-23T10:{edit_minute:02d}:00Z"} for text, edit_minute in edits]
    return {
        "message_id": str(message_id),
        "channel_id": channel[0],
        "channel_name": channel[1],
        "author_id": author[0],
        "author_name": author[1],
        "author_is_bot": author[2],
        "content": content,
        "current_content": edits[-1]["content"] if edits else content,
        "reply_to_message_id": str(reply_to) if reply_to else None,
        "attachment_count": 0,
        "created_at": f"2026-11-23T10:{minute:02d}:00Z",
        "edits": edits,
        "deletion": deletion,
    }


MOCK_CHANNELS = {"1200000000000000001": "general", "1200000000000000002": "memes"}
MOCK_AUTHORS = {
    "1000000000000000001": ("1000000000000000001", "sven", False),
    "1000000000000000002": ("1000000000000000002", "mira", True),
    "1000000000000000003": ("1000000000000000003", "alex", False),
}
_general = ("1200000000000000001", "general")
_sven, _mira, _alex = MOCK_AUTHORS.values()
MOCK_MESSAGES = [
    _mock_message(1300000000000000001, _general, _sven, "Goedemorgen allemaal 👋", 0),
    _mock_message(
        1300000000000000002,
        _general,
        _alex,
        "Morgen! Wie gaat er vanavond mee?",
        1,
        edits=[
            ("Morgen! Wie gaat er vanavond mee naar de film?", 2),
            ("Morgen! Wie gaat er vanavond mee naar de film? 🎬", 3),
        ],
    ),
    _mock_message(
        1300000000000000003,
        _general,
        _sven,
        "Dit bericht was niet zo aardig",
        4,
        deletion={"deleted_at": "2026-11-23T10:05:00Z", "bulk": False},
    ),
    _mock_message(1300000000000000004, _general, _mira, "Pong!", 6),
    _mock_message(
        1300000000000000005,
        _general,
        _sven,
        "Ik ga mee!",
        7,
        reply_to=1300000000000000002,
        edits=[("Ik ga mee! Hoe laat?", 8)],
        deletion={"deleted_at": "2026-11-23T10:09:00Z", "bulk": True},
    ),
    _mock_message(1300000000000000006, ("1200000000000000002", "memes"), _alex, "😂😂😂", 10),
]


class MockAPIClient:
    """Mock Mira's single-bot API for local development."""

    def __init__(self):
        self.sent_messages = []

    def get_health(self) -> dict:
        return {"message": "Hello"}

    def list_cogs(self):
        return [
            {"name": name, "extension": f"cogs.{name}", "reload_url": f"/admin/cogs/{name}/reload"}
            for name in ("database_commands", "ping", "report")
        ]

    def reload_cog(self, cog_name, *, sync_commands=False):
        name = cog_name.removeprefix("cogs.")
        if name not in {cog["name"] for cog in self.list_cogs()}:
            raise APIError("HTTP 404: Cog extension is not loaded")
        return {
            "extension": f"cogs.{name}",
            "reloaded": True,
            "synced": sync_commands,
            "scope": "guild" if sync_commands else None,
            "guild_id": 123 if sync_commands else None,
            "command_count": 3 if sync_commands else None,
        }

    def list_commands(self) -> list[dict]:
        return [
            {
                "name": "send_message",
                "description": "Post a message to the configured Discord channel.",
                "params": {"message": "string, required - the text to send"},
            }
        ]

    def send_message(self, message: str) -> dict:
        self.sent_messages.append(message)
        return {"message": message}

    def _random_commands(self):
        # Session-backed so mock edits survive redirects without sharing users' data.
        return session.setdefault(
            "mock_random_commands",
            [
                {
                    "id": 1,
                    "command_name": "kindness",
                    "description": "Share a little encouragement.",
                    "options": ["You are doing great!", "Take it one step at a time."],
                },
                {
                    "id": 2,
                    "command_name": "snack",
                    "description": "Pick your next snack.",
                    "options": ["An apple", "Some popcorn"],
                },
            ],
        )

    def list_random_commands(self):
        return [
            {key: command[key] for key in ("id", "command_name", "description")} for command in self._random_commands()
        ]

    def get_random_command(self, command_id):
        for command in self._random_commands():
            if command["id"] == command_id:
                return deepcopy(command)
        raise APIError("HTTP 404: Command not found")

    def update_random_command(self, command_id, changes):
        for command in self._random_commands():
            if command["id"] == command_id:
                command.update(deepcopy(changes))
                session.modified = True
                return deepcopy(command)
        raise APIError("HTTP 404: Command not found")

    def create_random_command(self, definition):
        commands = self._random_commands()
        if any(command["command_name"] == definition["command_name"] for command in commands):
            raise APIError("HTTP 409: A command with that name already exists")
        next_id = max(
            session.get("mock_random_command_next_id", 1), max((command["id"] for command in commands), default=0) + 1
        )
        command = {"id": next_id, **deepcopy(definition)}
        commands.append(command)
        session["mock_random_command_next_id"] = next_id + 1
        session.modified = True
        return deepcopy(command)

    def delete_random_command(self, command_id):
        commands = self._random_commands()
        for index, command in enumerate(commands):
            if command["id"] == command_id:
                del commands[index]
                session.modified = True
                return
        raise APIError("HTTP 404: Command not found")

    def list_log_channels(self, author_id=None):
        channels = []
        for channel_id, name in MOCK_CHANNELS.items():
            rows = [
                m
                for m in MOCK_MESSAGES
                if m["channel_id"] == channel_id and (author_id is None or m["author_id"] == str(author_id))
            ]
            if not rows:
                continue
            channels.append(
                {
                    "channel_id": channel_id,
                    "channel_name": name,
                    "message_count": len(rows),
                    "edited_count": sum(bool(m["edits"]) for m in rows),
                    "deleted_count": sum(bool(m["deletion"]) for m in rows),
                    "last_message_at": max(m["created_at"] for m in rows),
                }
            )
        return channels

    def list_log_authors(self, channel_id=None):
        authors = []
        for author_id, (_, name, is_bot) in MOCK_AUTHORS.items():
            rows = [
                m
                for m in MOCK_MESSAGES
                if m["author_id"] == author_id and (channel_id is None or m["channel_id"] == str(channel_id))
            ]
            if not rows:
                continue
            authors.append(
                {
                    "author_id": author_id,
                    "author_name": name,
                    "author_is_bot": is_bot,
                    "message_count": len(rows),
                    "last_message_at": max(m["created_at"] for m in rows),
                }
            )
        return authors

    def get_channel_messages(self, channel_id, before=None, author_id=None):
        return self._message_page({"channel_id": channel_id, "author_id": author_id}, before)

    def get_author_messages(self, author_id, before=None, channel_id=None):
        return self._message_page({"author_id": author_id, "channel_id": channel_id}, before)

    def get_changed_messages(self, kind="all", before=None, channel_id=None, author_id=None):
        wanted = {
            "all": lambda m: m["edits"] or m["deletion"],
            "edited": lambda m: m["edits"],
            "deleted": lambda m: m["deletion"],
        }[kind]
        page = self._message_page({"channel_id": channel_id, "author_id": author_id}, before)
        page["messages"] = [m for m in page["messages"] if wanted(m)]
        return page

    def _message_page(self, filters, before):
        rows = [
            m
            for m in MOCK_MESSAGES
            if all(value is None or m[key] == str(value) for key, value in filters.items())
            and (before is None or int(m["message_id"]) < int(before))
        ]
        return {"messages": deepcopy(rows), "next_before": None}
