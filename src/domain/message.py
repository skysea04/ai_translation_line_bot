"""Domain entities for translation bot."""

from dataclasses import asdict, dataclass
from typing import Optional


@dataclass
class ChatMessage:
    """A chat message stored in KV for context."""

    sender_name: str
    text: str
    timestamp: str
    source_lang: Optional[str] = None

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class TranslationResult:
    """Result of a translation operation."""

    original_text: str
    translated_text: str
    source_lang: str

    @property
    def should_reply(self) -> bool:
        return bool(self.translated_text.strip())
