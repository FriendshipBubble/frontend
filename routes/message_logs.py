"""Read-only message log pages: conversation per channel and messages per member."""

import difflib
import re
from datetime import datetime

from flask import Blueprint, render_template, request, session, url_for

from routes.dashboard import login_required
from services.api_client import CHANGE_KINDS, APIError, abort_if_forbidden, get_api_client

message_logs_bp = Blueprint("message_logs", __name__, url_prefix="/message-logs")

SNOWFLAKE = "int(min=1, max=18446744073709551615)"


@message_logs_bp.app_template_filter("logtime")
def logtime(value):
    if not value:
        return ""
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).strftime("%Y-%m-%d %H:%M:%S UTC")
    except ValueError:
        return value


def diff_segments(old, new):
    """Word-level diff as (kind, text) pairs; kind is 'same', 'removed' or 'added'."""
    before, after = re.split(r"(\s+)", old), re.split(r"(\s+)", new)
    segments = []
    matcher = difflib.SequenceMatcher(None, before, after, autojunk=False)
    for op, i1, i2, j1, j2 in matcher.get_opcodes():
        if op == "equal":
            segments.append(("same", "".join(before[i1:i2])))
            continue
        if i2 > i1:
            segments.append(("removed", "".join(before[i1:i2])))
        if j2 > j1:
            segments.append(("added", "".join(after[j1:j2])))
    return segments


def add_versions(messages):
    for message in messages:
        versions = [{"label": "Original", "content": message["content"], "at": message["created_at"], "diff": None}]
        for number, edit in enumerate(message.get("edits") or [], start=1):
            versions.append(
                {
                    "label": f"Edit {number}",
                    "content": edit["content"],
                    "at": edit["edited_at"],
                    "diff": diff_segments(versions[-1]["content"], edit["content"]),
                }
            )
        message["versions"] = versions
    return messages


def render_page(template, status=200, **context):
    return render_template(template, user=session.get("username"), **context), status


@message_logs_bp.route("/")
@login_required
def index():
    try:
        client = get_api_client(session.get("access_token"))
        channels, authors = client.list_log_channels(), client.list_log_authors()
    except APIError as exc:
        abort_if_forbidden(exc)
        return render_page("message_logs/index.html", 502, channels=[], authors=[], api_error=str(exc))
    return render_page("message_logs/index.html", channels=channels, authors=authors, api_error=None)


@message_logs_bp.route(f"/channels/<{SNOWFLAKE}:channel_id>")
@login_required
def channel(channel_id):
    return conversation("channel", channel_id)


@message_logs_bp.route(f"/members/<{SNOWFLAKE}:author_id>")
@login_required
def member(author_id):
    return conversation("member", author_id)


@message_logs_bp.route("/changes")
@login_required
def changes():
    kind = request.args.get("kind", "all")
    if kind not in CHANGE_KINDS:
        kind = "all"
    return conversation("changes", None, kind=kind)


CHANGE_TITLES = {"all": "Edited & deleted messages", "edited": "Edited messages", "deleted": "Deleted messages"}


def positive_arg(name):
    value = request.args.get(name, type=int)
    return value if value is not None and value >= 1 else None


def member_options(authors, with_count=True):
    return [
        {
            "id": a["author_id"],
            "label": a["author_name"] + (" (bot)" if a.get("author_is_bot") else ""),
            "count": a["message_count"] if with_count else None,
        }
        for a in authors
    ]


def channel_options(channels, with_count=True):
    return [
        {
            "id": c["channel_id"],
            "label": f"#{c['channel_name'] or c['channel_id']}",
            "count": c["message_count"] if with_count else None,
        }
        for c in channels
    ]


def conversation(mode, target_id, kind=None):
    before = positive_arg("before")
    # Channel view filters on a member, member view on a channel, the changes view on both.
    filter_names = {"channel": ["member"], "member": ["channel"], "changes": ["channel", "member"]}[mode]
    selected = {name: positive_arg(name) for name in filter_names}
    # Keep the current filters when paging.
    page_args = {**(request.view_args or {}), **({"kind": kind} if kind else {})}
    page_args.update({name: value for name, value in selected.items() if value})
    context = {
        "mode": mode,
        "kind": kind,
        "kinds": CHANGE_TITLES,
        "target_id": target_id,
        "before": before,
        "newest_url": url_for(request.endpoint, **page_args),
        "filters": [],
        "filtered": any(selected.values()),
        # Tabs switch the change type but keep the channel/member filters.
        "tab_args": {name: value for name, value in selected.items() if value},
    }
    try:
        client = get_api_client(session.get("access_token"))
        if mode == "changes":
            page = client.get_changed_messages(
                kind,
                before=before,
                channel_id=selected["channel"],
                author_id=selected["member"],
            )
            # Each dropdown only offers options that combine with the other selection.
            options = {
                "channel": channel_options(client.list_log_channels(author_id=selected["member"]), False),
                "member": member_options(client.list_log_authors(channel_id=selected["channel"]), False),
            }
        elif mode == "channel":
            page = client.get_channel_messages(target_id, before=before, author_id=selected["member"])
            options = {"member": member_options(client.list_log_authors(channel_id=target_id))}
        else:
            page = client.get_author_messages(target_id, before=before, channel_id=selected["channel"])
            options = {"channel": channel_options(client.list_log_channels(author_id=target_id))}
    except APIError as exc:
        abort_if_forbidden(exc)
        return render_page(
            "message_logs/conversation.html",
            502,
            messages=[],
            older_url=None,
            title=CHANGE_TITLES.get(kind) or str(target_id),
            api_error=str(exc),
            **context,
        )
    context["filters"] = [
        {
            "name": name,
            "label": "Member" if name == "member" else "Channel",
            "all_label": "All members" if name == "member" else "All channels",
            "selected": selected[name],
            "options": options[name],
        }
        for name in filter_names
    ]
    messages = add_versions(page.get("messages", []))
    if mode == "changes":
        title = CHANGE_TITLES[kind]
    elif mode == "channel":
        name = next((m["channel_name"] for m in messages if m.get("channel_name")), None)
        title = name or f"Channel {target_id}"
    else:
        title = messages[-1]["author_name"] if messages else f"Member {target_id}"
    next_before = page.get("next_before")
    return render_page(
        "message_logs/conversation.html",
        messages=messages,
        by_id={m["message_id"]: m for m in messages},
        older_url=url_for(request.endpoint, before=next_before, **page_args) if next_before else None,
        title=title,
        api_error=None,
        **context,
    )
