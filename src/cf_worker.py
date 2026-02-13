"""Cloudflare Workers entry point for LINE translation bot.

This module handles HTTP routing only. Business logic is in services.py.
"""

import traceback

from workers import Response, WorkerEntrypoint

from services import handle_webhook


class Default(WorkerEntrypoint):
    """Main worker entry point - HTTP routing only."""

    async def fetch(self, request):
        """Handle HTTP requests."""
        try:
            if not hasattr(self, "env") or self.env is None:
                return Response.json({"error": "Environment not initialized"}, status=500)

            url = request.url
            method = request.method

            if method == "POST" and "/webhook" in url:
                return await self._handle_webhook(request)

            if method == "GET":
                return Response.json({"status": "ok", "service": "ai-translation-line-bot"})

            return Response.json({"error": "Not found"}, status=404)

        except Exception as e:
            print(f"[fetch] Error: {e}")
            print(f"[fetch] Traceback: {traceback.format_exc()}")
            return Response.json(
                {"error": "Internal server error", "message": str(e)}, status=500
            )

    async def _handle_webhook(self, request):
        """POST /webhook - Handle LINE webhook events.

        Returns 200 immediately and processes events in background via waitUntil.
        """
        body = await request.text()
        signature = request.headers.get("x-line-signature", "")

        # Process in background so LINE gets 200 immediately
        self.ctx.waitUntil(
            handle_webhook(
                body=body,
                signature=signature,
                channel_secret=self.env.LINE_CHANNEL_SECRET,
                channel_access_token=self.env.LINE_CHANNEL_ACCESS_TOKEN,
                gemini_api_key=self.env.GEMINI_API_KEY,
                kv=self.env.MESSAGE_HISTORY,
            )
        )

        return Response.json({"status": "ok"})
