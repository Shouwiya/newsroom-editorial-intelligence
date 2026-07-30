from __future__ import annotations

from typing import Any

from fastapi.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send


class RequestBodyLimitMiddleware:
    """Reject oversized HTTP bodies before route parsing or validation begins."""

    def __init__(self, app: ASGIApp, *, max_bytes: int) -> None:
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        content_lengths = self._content_lengths(scope)
        if content_lengths is None:
            await self._send_error(
                scope,
                receive,
                send,
                status_code=400,
                code="invalid_content_length",
                message="The Content-Length header is invalid or ambiguous.",
            )
            return
        if content_lengths and content_lengths[0] > self.max_bytes:
            await self._send_too_large(scope, receive, send)
            return

        body = bytearray()
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            if message["type"] != "http.request":
                continue
            body.extend(message.get("body", b""))
            if len(body) > self.max_bytes:
                await self._send_too_large(scope, receive, send)
                return
            if not message.get("more_body", False):
                break

        replayed = False

        async def replay_receive() -> Message:
            nonlocal replayed
            if not replayed:
                replayed = True
                return {
                    "type": "http.request",
                    "body": bytes(body),
                    "more_body": False,
                }
            return {"type": "http.disconnect"}

        await self.app(scope, replay_receive, send)

    @staticmethod
    def _content_lengths(scope: Scope) -> list[int] | None:
        raw_values = [
            raw_value.decode("latin-1")
            for raw_name, raw_value in scope.get("headers", [])
            if raw_name.lower() == b"content-length"
        ]
        if not raw_values:
            return []
        tokens = [token.strip() for raw_value in raw_values for token in raw_value.split(",")]
        if not tokens:
            return None
        try:
            parsed = [int(token) for token in tokens]
        except ValueError:
            return None
        if any(value < 0 for value in parsed) or len(set(parsed)) != 1:
            return None
        return parsed

    async def _send_too_large(
        self,
        scope: Scope,
        receive: Receive,
        send: Send,
    ) -> None:
        await self._send_error(
            scope,
            receive,
            send,
            status_code=413,
            code="request_body_too_large",
            message=f"The request body exceeds the {self.max_bytes}-byte limit.",
            details={"maximum_bytes": self.max_bytes},
        )

    @staticmethod
    async def _send_error(
        scope: Scope,
        receive: Receive,
        send: Send,
        *,
        status_code: int,
        code: str,
        message: str,
        details: dict[str, Any] | None = None,
    ) -> None:
        state = scope.get("state", {})
        correlation_id = (
            state.get("correlation_id", "unavailable") if isinstance(state, dict) else "unavailable"
        )
        response = JSONResponse(
            status_code=status_code,
            content={
                "error": {
                    "code": code,
                    "message": message,
                    "correlation_id": correlation_id,
                    "field_errors": [],
                    "details": details or {},
                }
            },
        )
        await response(scope, receive, send)
