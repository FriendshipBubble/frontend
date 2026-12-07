# Mira Admin Panel

A Flask admin panel for the single Discord bot hosted by the adjacent `mira` FastAPI service.

## Features

- Discord OAuth login
- Mira API reachability indicator
- Discoverable Mira command descriptions
- Send a message to Mira's configured Discord channel
- Random Commands menu and dashboard tile: API-loaded command-name/description/edit table
- Cogs menu and dashboard tile: API-loaded extensions with an individual Reload button
- Edit a specific random command's name, description and response options; save changes to Mira
- Mira performs the Discord guild/admin authorization check before sending
- Message Logs: read each channel's conversation or a member's messages; edited and deleted messages are marked and open a history modal

The panel does not create bots or expose analytics or runtime configuration: those endpoints are not implemented by Mira. The bot token and target channel remain configured in Mira's environment.

## Configure

1. Install dependencies with `pip install -r requirements.txt`.
2. Copy `.env.example` to `.env`.
3. Configure `SECRET_KEY`, the Discord client ID/secret, and the callback URL. Add that exact callback URL in the Discord Developer Portal.
4. Set `API_BASE_URL` to the Mira API root (use an address reachable from the Flask process; for Compose containers, both services must share a Docker network to use the Mira service hostname).
5. Set `DISCORD_OAUTH_SCOPES` to include `identify guilds guilds.members.read`; Mira verifies the signed-in user's identity and server permissions. Sign out and back in after changing scopes.
6. No `SERVICE_API_KEY` is needed. The panel forwards the user's Discord access token server-to-server in the `Authorization: Bearer` header.

For local UI work without Mira or Discord OAuth, set `USE_MOCK_API=True`. Mock mode does not send messages to Discord.

## Run

```bash
python app.py
```

The Flask app listens on `http://localhost:8080`. For production, use the provided Docker configuration and a secure `SECRET_KEY`; keep both `.env` files private and use HTTPS for OAuth.

## Mira API calls used

- `GET /` — API reachability check
- `GET /commands` — list command metadata; requires the signed-in Discord user's bearer token and Mira admin/allowed-role authorization
- `POST /message/` — send `{"message": "..."}`; requires the signed-in Discord user's bearer token and Mira admin authorization
- `GET /admin/random-commands` — load random-command summaries (Discord server admin only)
- `GET /admin/random-commands/{id}` — retrieve one command and its response options for editing
- `PATCH /admin/random-commands/{id}` — save edited command fields using the signed-in user's token
- `POST /admin/random-commands` — create a command with its name, description and responses
- `DELETE /admin/random-commands/{id}` — permanently remove a command after confirmation
- `GET /admin/cogs` — list loaded cog names and extensions (Discord server admin only)
- `POST /admin/cogs/{cog_name}/reload?sync_commands=false|true` — reload a single loaded cog with optional Discord command-tree sync
- `GET /admin/message-logs/channels` and `GET /admin/message-logs/authors` — channels and members that have logged messages (Discord server admin only)
- `GET /admin/message-logs/channels/{id}/messages?before=` and `GET /admin/message-logs/authors/{id}/messages?before=` — one page of messages, each with its edits and deletion
- `GET /admin/message-logs/changes?kind=all|edited|deleted&channel_id=&author_id=&before=` — one page of only edited and/or deleted messages, optionally per channel and/or member

### Message Logs

Open **Message Logs** from the sidebar. The page lists every channel (with counts of
edited and deleted messages) and every member, each with a quick filter box.

- **Channel view** shows the conversation chat-style, oldest message at the top, and
  scrolls to the newest message. It shows 100 messages per page; **Older messages**
  loads the previous page. Replies link to the message they answer.
- **Member view** shows everything one member typed, across channels. The channel
  link opens the conversation at that message.
- **Filter inside a view:** the channel view has a *Member* dropdown that shows only
  that member's messages in the channel. The member view has a *Channel* dropdown
  that shows only their messages in that channel. The dropdowns list only members
  and channels with messages, with their counts. Paging keeps the filter, and
  *Clear filter* resets it.
- **Edited** messages have a yellow border and show their current text. The
  **edited** badge opens a modal with the original and every edit, with a
  word-level diff: removed words are red and struck through, added words are
  green.
- **Deleted** messages are tinted red. The **deleted** badge opens a modal with the
  time of deletion, whether it was part of a bulk purge, the content at that moment,
  and the edit history if there was one.
- **Edited / Deleted messages** (buttons on the overview page) open a view with
  only changed messages across all channels. Tabs switch between *Edited &
  deleted*, *Edited* and *Deleted*, and paging keeps the selected tab. A
  *Channel* and a *Member* dropdown narrow the list, separately or combined. Each
  dropdown lists only options that fit the other selection, and switching tabs
  keeps both filters. Each message has the same history modal and a link to its
  place in the channel conversation.
- All times are UTC. Message text is always HTML-escaped.

The data comes from the message log written by `backend_2_0` (see its README). Mock
mode includes a sample `#general` conversation with edited and deleted messages, so
you can work on the UI without Mira, RabbitMQ, or MySQL.

Open **Cogs** from the sidebar or dashboard and select **Reload** beside an extension.
In the confirmation modal, optionally select **Sync command tree to Discord**,
then choose **Confirm reload**. Sync is unchecked by default; Cancel does nothing.
Reload uses a CSRF-protected POST and your Discord OAuth token. Buttons are disabled
while submitting to avoid repeated clicks; the refreshed list shows success or API
error feedback, including partial failures where reload succeeded but syncing failed.
Mock mode simulates reloads without touching the bot.

Open **Random Commands** in the sidebar or dashboard, then select **Edit** beside a command.
Choose **New command** above the list to create a command. In the edit screen,
**Delete command** opens a confirmation dialog; only **Yes, delete command** submits
the deletion to Mira. Cancel leaves the command unchanged. Both operations require
Discord server administrator access and CSRF-protected form submissions.
The form loads that command from Mira; responses support multiline text and can be added or removed.
Save changes returns to a freshly loaded command list. API errors keep submitted edits on screen.
In mock mode, sample commands and saved edits are scoped to your development session.

Both protected calls use the user's Discord OAuth token. Mira logs the verified user ID, username, HTTP method, path and response status for authenticated API requests (including admin/cog operations). Tokens and message contents are not included in these audit records. These are server logs, not a persistent database audit history; retain them in your deployment's logging system.

If Discord reports an expired/invalid token, sign out and back in. Local development login creates a fake token: use mock mode for that login, or real Discord OAuth to call Mira.
