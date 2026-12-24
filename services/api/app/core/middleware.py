"""Request context middleware (pure ASGI, so streaming responses keep working later).

For every HTTP request it:
* assigns a request id (accepting a well-formed client one, otherwise generating one),
* adds security headers to the response,
* logs one structured line when the request completes (method, path, status, duration only).
"""

import json
import re
import time
import uuid

import structlog
from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.limits import (
    MAX_ANSWER_REQUEST_BYTES,
    MAX_DOCUMENT_REQUEST_BYTES,
)

logger = structlog.get_logger()

_REQUEST_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{8,64}$")
_DOCS_PATHS = frozenset({"/docs", "/docs/oauth2-redirect", "/openapi.json"})

_SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cross-Origin-Resource-Policy": "same-site",
    # API responses carry personal data: never let a shared cache store them.
    "Cache-Control": "no-store",
}
_API_CSP = "default-src 'none'; frame-ancestors 'none'"
_HSTS = "max-age=63072000; includeSubDomains"


class RequestContextMiddleware:
    def __init__(self, app: ASGIApp, *, hsts: bool = False) -> None:
        self.app = app
        self._hsts = hsts

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request_id = self._resolve_request_id(scope)
        scope.setdefault("state", {})["request_id"] = request_id
        structlog.contextvars.clear_contextvars()
        structlog.contextvars.bind_contextvars(request_id=request_id)

        started = time.perf_counter()
        status_code = 500
        extra_headers = self._response_headers(scope["path"])

        async def send_with_headers(message: Message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = message["status"]
                headers = MutableHeaders(scope=message)
                headers["X-Request-Id"] = request_id
                for name, value in extra_headers.items():
                    headers.setdefault(name, value)
            await send(message)

        try:
            await self.app(scope, receive, send_with_headers)
        finally:
            logger.info(
                "request_completed",
                method=scope["method"],
                path=scope["path"],
                status=status_code,
                duration_ms=round((time.perf_counter() - started) * 1000, 1),
            )

    @staticmethod
    def _resolve_request_id(scope: Scope) -> str:
        for name, value in scope.get("headers", ()):
            if name == b"x-request-id":
                candidate = str(value.decode("latin-1"))
                if _REQUEST_ID_PATTERN.fullmatch(candidate):
                    return candidate
                break
        return uuid.uuid4().hex

    def _response_headers(self, path: str) -> dict[str, str]:
        headers = dict(_SECURITY_HEADERS)
        if path not in _DOCS_PATHS:
            # The interactive docs (local development only) need scripts and styles to load.
            headers["Content-Security-Policy"] = _API_CSP
        if self._hsts:
            headers["Strict-Transport-Security"] = _HSTS
        return headers


class RequestBodySizeMiddleware:
    """Limit answer and document request bodies before route parsing or file spooling."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        limit = self._limit_for(scope)
        if limit is None:
            await self.app(scope, receive, send)
            return

        declared_length = next(
            (value for name, value in scope.get("headers", ()) if name == b"content-length"),
            None,
        )
        if declared_length is not None:
            try:
                if int(declared_length) > limit:
                    await self._reject(scope, send)
                    return
            except ValueError:
                pass

        received_bytes = 0
        response_started = False

        async def receive_with_limit() -> Message:
            nonlocal received_bytes
            message = await receive()
            if message["type"] == "http.request":
                received_bytes += len(message.get("body", b""))
                if received_bytes > limit:
                    raise _RequestBodyTooLarge
            return message

        async def track_response(message: Message) -> None:
            nonlocal response_started
            if message["type"] == "http.response.start":
                response_started = True
            await send(message)

        try:
            await self.app(scope, receive_with_limit, track_response)
        except _RequestBodyTooLarge:
            if not response_started:
                await self._reject(scope, send)

    @staticmethod
    def _limit_for(scope: Scope) -> int | None:
        if scope.get("method") != "POST":
            return None
        segments = scope["path"].strip("/").split("/")
        if len(segments) != 5 or segments[:3] != ["api", "v1", "workspaces"]:
            return None
        if segments[4] == "answers":
            return MAX_ANSWER_REQUEST_BYTES
        if segments[4] == "documents":
            return MAX_DOCUMENT_REQUEST_BYTES
        return None

    @staticmethod
    async def _reject(scope: Scope, send: Send) -> None:
        request_id = scope.get("state", {}).get("request_id", "")
        body = json.dumps(
            {
                "error": {
                    "code": "request_too_large",
                    "message": "The request body exceeds the allowed size.",
                    "request_id": request_id,
                }
            }
        ).encode("utf-8")
        await send(
            {
                "type": "http.response.start",
                "status": 413,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"content-length", str(len(body)).encode("ascii")),
                ],
            }
        )
        await send({"type": "http.response.body", "body": body})


class _RequestBodyTooLarge(Exception):
    """Raised internally when a streamed request exceeds its route limit."""
