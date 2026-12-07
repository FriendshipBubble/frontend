import re
from typing import Any

import requests
from flask import abort, current_app


class APIClient:
    """Client for Mira's single-bot FastAPI service."""

    def __init__(self, base_url: str, token: str = None, timeout: int = 30):
        self.base_url = base_url.rstrip("/")
        self.token = token
        self.timeout = timeout

    def _request(
        self,
        method: str,
        endpoint: str,
        data: dict[str, Any] | None = None,
        extra_headers: dict[str, str] | None = None,
    ) -> Any:
        """Make a request to Mira and convert transport/API failures."""
        url = f"{self.base_url}/{endpoint.lstrip('/')}"
        headers = {"Content-Type": "application/json"}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        headers.update(extra_headers or {})

        try:
            response = requests.request(
                method=method,
                url=url,
                json=data,
                headers=headers,
                timeout=self.timeout,
            )
            response.raise_for_status()
            if not response.content:
                return None
            return response.json()
        except requests.exceptions.HTTPError as e:
            detail = e.response.text
            try:
                detail = e.response.json().get("detail", detail)
            except ValueError:
                pass
            raise APIError(f"HTTP {e.response.status_code}: {detail}", status_code=e.response.status_code) from e
        except requests.exceptions.Timeout:
            raise APIError("Mira API request timed out")
        except requests.exceptions.ConnectionError:
            raise APIError("Could not connect to the Mira API")
        except requests.exceptions.RequestException as e:
            raise APIError(f"Mira API request failed: {e}") from e

    def get_health(self) -> dict[str, Any]:
        """Check that Mira's API process is reachable."""
        return self._request("GET", "/")

    def list_commands(self) -> list[dict[str, Any]]:
        """List commands using the signed-in Discord user's permissions."""
        if not self.token:
            raise APIError("Sign in with Discord before listing commands")
        result = self._request("GET", "/commands")
        return result.get("commands", [])

    def send_message(self, message: str) -> dict[str, Any]:
        """Send a message using the signed-in Discord user's admin privileges."""
        if not self.token:
            raise APIError("Sign in with Discord before sending a message")
        return self._request("POST", "/message/", data={"message": message})

    def list_random_commands(self) -> list[dict[str, Any]]:
        """Fetch persisted random-command summaries from Mira."""
        self._require_user_token()
        return self._request("GET", "/admin/random-commands")

    def get_random_command(self, command_id: int) -> dict[str, Any]:
        """Fetch one complete command, including its response options."""
        self._require_user_token()
        return self._request("GET", f"/admin/random-commands/{command_id}")

    def update_random_command(self, command_id: int, changes: dict[str, Any]) -> dict[str, Any]:
        self._require_user_token()
        return self._request("PATCH", f"/admin/random-commands/{command_id}", data=changes)

    def create_random_command(self, definition: dict[str, Any]) -> dict[str, Any]:
        self._require_user_token()
        return self._request("POST", "/admin/random-commands", data=definition)

    def delete_random_command(self, command_id: int) -> None:
        self._require_user_token()
        self._request("DELETE", f"/admin/random-commands/{command_id}")

    def _require_user_token(self):
        if not self.token:
            raise APIError("Sign in with Discord before managing Mira")

    def list_cogs(self) -> list[dict[str, Any]]:
        self._require_user_token()
        return self._request("GET", "/admin/cogs")

    def reload_cog(self, cog_name: str, *, sync_commands: bool = False) -> dict[str, Any]:
        self._require_user_token()
        if len(cog_name) > 100 or not re.fullmatch(r"(?:cogs\.)?[a-z][a-z0-9_]*", cog_name):
            raise APIError("Invalid cog name")
        # Construct a known API path rather than trusting a remote reload_url.
        sync = "true" if sync_commands else "false"
        return self._request("POST", f"/admin/cogs/{cog_name}/reload?sync_commands={sync}")

    def list_log_channels(self, author_id: int | None = None) -> list[dict[str, Any]]:
        self._require_user_token()
        return self._request("GET", f"/admin/message-logs/channels{_query(author_id=author_id)}")

    def list_log_authors(self, channel_id: int | None = None) -> list[dict[str, Any]]:
        self._require_user_token()
        return self._request("GET", f"/admin/message-logs/authors{_query(channel_id=channel_id)}")

    def get_channel_messages(
        self,
        channel_id: int,
        before: int | None = None,
        author_id: int | None = None,
    ) -> dict[str, Any]:
        self._require_user_token()
        query = _query(author_id=author_id, before=before)
        return self._request("GET", f"/admin/message-logs/channels/{int(channel_id)}/messages{query}")

    def get_author_messages(
        self,
        author_id: int,
        before: int | None = None,
        channel_id: int | None = None,
    ) -> dict[str, Any]:
        self._require_user_token()
        query = _query(channel_id=channel_id, before=before)
        return self._request("GET", f"/admin/message-logs/authors/{int(author_id)}/messages{query}")

    def get_changed_messages(
        self,
        kind: str = "all",
        before: int | None = None,
        channel_id: int | None = None,
        author_id: int | None = None,
    ) -> dict[str, Any]:
        self._require_user_token()
        if kind not in CHANGE_KINDS:
            raise APIError("Invalid change filter")
        query = _query(channel_id=channel_id, author_id=author_id, before=before)
        return self._request("GET", f"/admin/message-logs/changes?kind={kind}{query.replace('?', '&', 1)}")


CHANGE_KINDS = ("all", "edited", "deleted")


def _query(**params: int | None) -> str:
    """Query string of the given snowflake IDs, skipping empty ones."""
    pairs = [f"{key}={int(value)}" for key, value in params.items() if value]
    return f"?{'&'.join(pairs)}" if pairs else ""


class APIError(Exception):
    """Exception raised for API errors"""

    def __init__(self, message: str, status_code: int | None = None):
        super().__init__(message)
        self.status_code = status_code or _status_code_from_message(message)


def _status_code_from_message(message: str) -> int | None:
    match = re.match(r"HTTP (\d{3}):", message)
    return int(match.group(1)) if match else None


def abort_if_forbidden(error: APIError) -> None:
    """Show the unauthorized page when Mira denies access to a protected resource."""
    if error.status_code == 403:
        abort(403)


def get_api_client(token: str = None):
    """Factory function to create API client with app config"""
    # Check if using mock API
    use_mock = current_app.config.get("USE_MOCK_API", False)

    if use_mock:
        try:
            from services.mock_api import MockAPIClient

            return MockAPIClient()
        except Exception as e:
            print(f"Error loading mock API: {e}")
            raise APIError(f"Failed to load mock API: {str(e)}")

    return APIClient(
        base_url=current_app.config["API_BASE_URL"],
        token=token,
        timeout=current_app.config["API_TIMEOUT"],
    )
