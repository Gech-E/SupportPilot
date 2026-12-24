import httpx
import pytest
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.limits import MAX_ANSWER_REQUEST_BYTES
from app.core.middleware import RequestBodySizeMiddleware


async def _echo_body(scope: Scope, receive: Receive, send: Send) -> None:
    body = bytearray()
    while True:
        message = await receive()
        if message["type"] == "http.disconnect":
            return
        if message["type"] != "http.request":
            continue
        body.extend(message.get("body", b""))
        if not message.get("more_body", False):
            break
    await send({"type": "http.response.start", "status": 200, "headers": []})
    await send({"type": "http.response.body", "body": bytes(body)})


def _limited_app(app: ASGIApp) -> ASGIApp:
    return RequestBodySizeMiddleware(app)


@pytest.mark.asyncio
async def test_answer_body_limit_rejects_large_content_length() -> None:
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=_limited_app(_echo_body)),
        base_url="http://testserver",
    ) as client:
        response = await client.post(
            "/api/v1/workspaces/00000000-0000-0000-0000-000000000001/answers",
            content=b"x" * (MAX_ANSWER_REQUEST_BYTES + 1),
        )

    assert response.status_code == 413
    assert response.json()["error"]["code"] == "request_too_large"


@pytest.mark.asyncio
async def test_answer_body_limit_allows_small_requests() -> None:
    body = b'{"question":"Where is my order?"}'
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=_limited_app(_echo_body)),
        base_url="http://testserver",
    ) as client:
        response = await client.post(
            "/api/v1/workspaces/00000000-0000-0000-0000-000000000001/answers",
            content=body,
        )

    assert response.status_code == 200
    assert response.content == body
