"""Services layer - orchestrates webhook handling, translation, and reply."""

import traceback
from datetime import datetime

from domain import ChatMessage
from repository.gemini import GeminiApiError, GeminiRepository
from repository.kv import MessageHistoryRepository
from repository.line import LineRepository, LineSignatureError


async def handle_webhook(
    body: str,
    signature: str,
    channel_secret: str,
    channel_access_token: str,
    gemini_api_key: str,
    kv,
) -> None:
    """Handle a LINE webhook request.

    Flow: validate signature → parse events → for each text message:
    fetch context from KV → translate via Gemini → store original in KV
    → reply with translation.
    """
    print(f"[webhook] Received body: {body[:200]}")
    print(f"[webhook] Signature: {signature}")

    line_repo = LineRepository(channel_secret, channel_access_token)
    gemini_repo = GeminiRepository(gemini_api_key)
    kv_repo = MessageHistoryRepository(kv)

    try:
        line_repo.validate_signature(body, signature)
    except LineSignatureError:
        print("[webhook] Invalid signature, ignoring request")
        return

    print("[webhook] Signature valid")
    events = line_repo.parse_events(body)
    print(f"[webhook] Events count: {len(events)}")

    for event in events:
        try:
            await _process_event(event, line_repo, gemini_repo, kv_repo)
        except Exception as e:
            print(f"[webhook] Error processing event: {e}")
            print(f"[webhook] Traceback: {traceback.format_exc()}")


async def _process_event(
    event: dict,
    line_repo: LineRepository,
    gemini_repo: GeminiRepository,
    kv_repo: MessageHistoryRepository,
) -> None:
    print(f"[event] type={event.get('type')}, source={event.get('source')}")

    if event.get("type") != "message":
        print("[event] Skipping: not a message event")
        return

    message = event.get("message", {})
    if message.get("type") != "text":
        print(f"[event] Skipping: message type is {message.get('type')}")
        return

    text = message.get("text", "").strip()
    if not text:
        return

    source = event.get("source", {})
    user_id = source.get("userId", "")
    reply_token = event.get("replyToken", "")
    group_id = source.get("groupId") or source.get("roomId")

    print(f"[event] text='{text}', user={user_id}, group={group_id}")

    # Only translate in group/room context
    if not group_id:
        print("[event] Skipping: not in a group")
        return

    # Get sender display name
    print("[step] Getting display name...")
    try:
        sender_name = await line_repo.get_display_name(user_id, group_id)
    except Exception as e:
        print(f"[step] get_display_name error: {e}")
        sender_name = "Unknown"
    print(f"[step] sender_name={sender_name}")

    # Fetch recent context from KV
    print("[step] Fetching KV context...")
    context_messages = await kv_repo.get_recent_messages(group_id)
    print(f"[step] context_messages count={len(context_messages)}")

    # Translate via Gemini
    print(f"[step] Calling Gemini (model={gemini_repo.api_key[:8]}...)...")
    try:
        result = await gemini_repo.translate(text, sender_name, context_messages)
        print(f"[step] Gemini returned: translated='{result.translated_text}', should_reply={result.should_reply}")
    except GeminiApiError as e:
        print(f"[translate] Gemini error for group {group_id}: {e}")
        return
    except Exception as e:
        print(f"[translate] Unexpected error: {e}")
        print(f"[translate] Traceback: {traceback.format_exc()}")
        return

    # Store original message in KV for future context
    chat_message = ChatMessage(
        sender_name=sender_name,
        text=text,
        timestamp=datetime.now().isoformat(),
        source_lang=result.source_lang,
    )
    await kv_repo.append_message(group_id, chat_message)
    print("[step] Message stored in KV")

    # Reply with translation
    if result.should_reply:
        reply_text = result.translated_text
        print(f"[step] Sending reply: {reply_text}")
        try:
            await line_repo.reply_message(reply_token, reply_text)
            print("[step] Reply sent!")
        except Exception as e:
            print(f"[reply] Error sending reply for group {group_id}: {e}")
    else:
        print("[step] No reply needed (empty translation)")
