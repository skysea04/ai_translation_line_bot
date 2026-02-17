"""Gemini API repository for translation."""

import json

from workers import fetch

from constants import GEMINI_API_URL, GEMINI_MODEL, TRANSLATION_PROMPT
from domain import ChatMessage, TranslationResult


class GeminiApiError(Exception):
    pass


class GeminiRepository:
    """Gemini API client for context-aware translation."""

    def __init__(self, api_key: str):
        self.api_key = api_key

    def _build_prompt(self, current_text: str, sender_name: str, context_messages: list[ChatMessage]) -> str:
        if context_messages:
            context_lines = [f"[{msg.timestamp}] {msg.sender_name}: {msg.text}" for msg in context_messages]
            context_str = "\n".join(context_lines)
        else:
            context_str = "（無先前對話紀錄）"

        return TRANSLATION_PROMPT.format(
            context_messages=context_str,
            sender_name=sender_name,
            current_message=current_text,
        )

    async def translate(self, text: str, sender_name: str, context_messages: list[ChatMessage]) -> TranslationResult:
        if context_messages:
            for msg in context_messages:
                print(f"[Gemini] context: {msg.sender_name}: {msg.text}")
        else:
            print("[Gemini] context: (none)")
        prompt = self._build_prompt(text, sender_name, context_messages)
        print(f"[Gemini] model={GEMINI_MODEL}, prompt_len={len(prompt)}")

        url = f"{GEMINI_API_URL}/{GEMINI_MODEL}:generateContent?key={self.api_key}"
        payload = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {
                "temperature": 0.3,
                "maxOutputTokens": 1024,
            },
        }

        print("[Gemini] Sending request...")
        response = await fetch(
            url,
            method="POST",
            headers={"Content-Type": "application/json"},
            body=json.dumps(payload),
        )
        print(f"[Gemini] Response status: {response.status}")

        if response.status != 200:
            error_text = await response.text()
            print(f"[Gemini] HTTP {response.status}: {error_text}")
            raise GeminiApiError(f"Gemini API returned {response.status}")

        result = await response.json()

        translated_text = ""
        try:
            candidates = result.get("candidates", [])
            if candidates:
                parts = candidates[0].get("content", {}).get("parts", [])
                if parts:
                    translated_text = parts[0].get("text", "").strip()
        except (KeyError, IndexError) as e:
            print(f"[Gemini] Error parsing response: {e}")
            raise GeminiApiError(f"Failed to parse Gemini response: {e}")

        source_lang = _detect_source_lang(text)

        return TranslationResult(
            original_text=text,
            translated_text=translated_text,
            source_lang=source_lang,
        )


def _detect_source_lang(text: str) -> str:
    """Simple CJK character ratio heuristic. Used only for KV metadata."""
    cjk_count = sum(1 for ch in text if "\u4e00" <= ch <= "\u9fff")
    total = len(text.strip())
    if total == 0:
        return "unknown"
    if cjk_count / total > 0.3:
        return "zh"
    return "id"
