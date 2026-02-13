"""Cloudflare KV repository for message history per group."""

import json

from constants import KV_KEY_PREFIX, MAX_CONTEXT_MESSAGES
from domain import ChatMessage


class MessageHistoryRepository:
    """Stores and retrieves recent messages per group from Cloudflare KV."""

    def __init__(self, kv):
        self.kv = kv

    def _key(self, group_id: str) -> str:
        return f"{KV_KEY_PREFIX}{group_id}"

    async def get_recent_messages(self, group_id: str) -> list[ChatMessage]:
        raw = await self.kv.get(self._key(group_id))
        if not raw:
            return []

        try:
            data = json.loads(raw)
            return [ChatMessage(**msg) for msg in data]
        except (json.JSONDecodeError, Exception) as e:
            print(f"[KV] Error parsing messages for {group_id}: {e}")
            return []

    async def append_message(self, group_id: str, message: ChatMessage) -> None:
        messages = await self.get_recent_messages(group_id)
        messages.append(message)

        if len(messages) > MAX_CONTEXT_MESSAGES:
            messages = messages[-MAX_CONTEXT_MESSAGES:]

        data = [msg.to_dict() for msg in messages]
        await self.kv.put(self._key(group_id), json.dumps(data, ensure_ascii=False))
