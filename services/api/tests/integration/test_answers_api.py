import uuid
from collections.abc import Callable

import asyncpg
from fastapi import FastAPI
from httpx import AsyncClient

from app.models.document import DocumentStatus
from app.services.documents import process_document
from app.services.embeddings import MockEmbedder
from tests.integration.helpers import create_workspace, csrf_headers, signup


async def test_member_gets_workspace_scoped_cited_answer(
    app: FastAPI, client: AsyncClient, admin_connection: asyncpg.Connection
) -> None:
    await signup(client)
    workspace = await create_workspace(client)
    uploaded = await client.post(
        f"/api/v1/workspaces/{workspace['id']}/documents",
        files={
            "file": (
                "account-guide.txt",
                b"Reset your account password from Account Settings. Choose Reset Password.",
                "text/plain",
            )
        },
        headers=csrf_headers(client),
    )
    assert uploaded.status_code == 202
    document_id = uuid.UUID(uploaded.json()["id"])
    await process_document(
        app.state.session_factory,
        workspace_id=uuid.UUID(workspace["id"]),
        document_id=document_id,
        embedder=MockEmbedder(),
    )

    response = await client.post(
        f"/api/v1/workspaces/{workspace['id']}/answers",
        json={"question": "How do I reset my account password?"},
        headers=csrf_headers(client),
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "answered"
    assert payload["handoff_required"] is False
    assert payload["citations"][0]["document_id"] == str(document_id)
    assert payload["citations"][0]["filename"] == "account-guide.txt"
    status = await admin_connection.fetchval(
        "SELECT status FROM documents WHERE id = $1", document_id
    )
    assert status == DocumentStatus.INDEXED
    analytics = (await client.get(f"/api/v1/workspaces/{workspace['id']}/analytics")).json()
    assert analytics["total_questions"] == 1
    assert analytics["answered"] == 1
    assert analytics["handoffs"] == 0
    assert analytics["answer_rate"] == 1
    assert analytics["daily"][0]["answered"] == 1

    updated = await client.patch(
        f"/api/v1/workspaces/{workspace['id']}",
        json={"confidence_threshold": 1.0},
        headers=csrf_headers(client),
    )
    assert updated.status_code == 200
    above_threshold = await client.post(
        f"/api/v1/workspaces/{workspace['id']}/answers",
        json={"question": "How do I reset my account password?"},
        headers=csrf_headers(client),
    )
    assert above_threshold.status_code == 200
    assert above_threshold.json()["status"] == "insufficient_evidence"
    analytics = (await client.get(f"/api/v1/workspaces/{workspace['id']}/analytics")).json()
    assert analytics["total_questions"] == 2
    assert analytics["answered"] == 1
    assert analytics["handoffs"] == 1


async def test_answer_endpoint_abstains_without_indexed_evidence(client: AsyncClient) -> None:
    await signup(client)
    workspace = await create_workspace(client)

    response = await client.post(
        f"/api/v1/workspaces/{workspace['id']}/answers",
        json={"question": "Where is the moon made?"},
        headers=csrf_headers(client),
    )

    assert response.status_code == 200
    assert response.json() == {
        "status": "insufficient_evidence",
        "answer": "",
        "citations": [],
        "handoff_required": True,
    }
    analytics = (await client.get(f"/api/v1/workspaces/{workspace['id']}/analytics")).json()
    assert analytics["total_questions"] == 1
    assert analytics["answered"] == 0
    assert analytics["handoffs"] == 1


async def test_answers_require_authentication_and_csrf(client: AsyncClient) -> None:
    workspace_id = "3f2a9c1e-5b7d-4e8a-9c21-7d4e5f6a8b90"
    path = f"/api/v1/workspaces/{workspace_id}/answers"
    unauthenticated = await client.post(path, json={"question": "How do I reset?"})
    assert unauthenticated.status_code == 401

    await signup(client)
    missing_csrf = await client.post(path, json={"question": "How do I reset?"})
    assert missing_csrf.status_code == 403


async def test_answer_endpoint_hides_other_workspace(
    client_factory: Callable[[], AsyncClient],
) -> None:
    owner, other = client_factory(), client_factory()
    await signup(owner, "owner@example.com")
    await signup(other, "other@example.com")
    workspace = await create_workspace(owner)

    response = await other.post(
        f"/api/v1/workspaces/{workspace['id']}/answers",
        json={"question": "How do I reset?"},
        headers=csrf_headers(other),
    )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


async def test_answer_question_validation_rejects_too_long_input(client: AsyncClient) -> None:
    await signup(client)
    workspace = await create_workspace(client)
    response = await client.post(
        f"/api/v1/workspaces/{workspace['id']}/answers",
        json={"question": "x" * 2_001},
        headers=csrf_headers(client),
    )
    assert response.status_code == 422
