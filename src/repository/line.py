"""LINE Messaging API repository using workers.fetch."""

import base64
import hashlib
import hmac
import json
from typing import Optional

from workers import fetch


class LineSignatureError(Exception):
    pass


class LineSendError(Exception):
    pass


class LineRepository:
    """LINE Messaging API client using workers.fetch."""

    def __init__(self, channel_secret: str, channel_access_token: str):
        self.channel_secret = channel_secret
        self.channel_access_token = channel_access_token

    def validate_signature(self, body: str, signature: str) -> None:
        """Validate LINE webhook signature. Raises LineSignatureError if invalid."""
        hash_val = hmac.new(
            self.channel_secret.encode("utf-8"),
            body.encode("utf-8"),
            hashlib.sha256,
        ).digest()
        expected = base64.b64encode(hash_val).decode("utf-8")

        if not hmac.compare_digest(expected, signature):
            raise LineSignatureError("Invalid signature")

    def parse_events(self, body: str) -> list[dict]:
        data = json.loads(body)
        return data.get("events", [])

    async def reply_message(self, reply_token: str, text: str) -> None:
        url = "https://api.line.me/v2/bot/message/reply"
        payload = {
            "replyToken": reply_token,
            "messages": [{"type": "text", "text": text}],
        }
        await self._send(url, payload)

    async def push_message(self, to: str, text: str) -> None:
        url = "https://api.line.me/v2/bot/message/push"
        payload = {
            "to": to,
            "messages": [{"type": "text", "text": text}],
        }
        await self._send(url, payload)

    async def get_display_name(self, user_id: str, group_id: Optional[str] = None) -> str:
        if group_id:
            url = f"https://api.line.me/v2/bot/group/{group_id}/member/{user_id}"
        else:
            url = f"https://api.line.me/v2/bot/profile/{user_id}"

        headers = {"Authorization": f"Bearer {self.channel_access_token}"}
        response = await fetch(url, method="GET", headers=headers)

        if response.status != 200:
            print(f"[LINE] Profile fetch failed: {response.status}")
            return "Unknown"

        data = await response.json()
        return data.get("displayName", "Unknown")

    async def _send(self, url: str, payload: dict) -> None:
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.channel_access_token}",
        }
        response = await fetch(url, method="POST", headers=headers, body=json.dumps(payload))

        if response.status not in (200, 201):
            error_text = await response.text()
            print(f"[LINE] HTTP {response.status}: {error_text}")
            raise LineSendError(f"LINE API returned {response.status}: {error_text}")
