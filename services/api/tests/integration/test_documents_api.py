import uuid
from collections.abc import Callable
from typing import Any

import asyncpg
import pytest
from fastapi import FastAPI
from httpx import AsyncClient

from app.core.errors import ServiceUnavailableError
from app.models.document import DocumentStatus
from app.services.documents import process_document
from app.services.embeddings import MockEmbedder
from app.services.parser import MAX_DOCUMENT_BYTES
from tests.integration.helpers import create_workspace, csrf_headers, signup


async def test_owner_can_upload_and_worker_indexes_document(
    app: FastAPI, client: AsyncClient, admin_connection: asyncpg.Connection
) -> None:
    await signup(client)
    workspace = await create_workspace(client)

    uploaded = await client.post(
        f"/api/v1/workspaces/{workspace['id']}/documents",
        files={"file": ("guide.txt", b"Reset a password from account settings.", "text/plain")},
        headers=csrf_headers(client),
    )

    assert uploaded.status_code == 202
    document = uploaded.json()
    assert document["filename"] == "guide.txt"
    assert document["content_type"] == "text/plain"
    assert document["status"] == "pending"
    assert "source_content" not in document
    assert document["size_bytes"] == len(b"Reset a password from account settings.")
    document_uuid = uuid.UUID(document["id"])
    stored_source = await admin_connection.fetchval(
        "SELECT source_content FROM documents WHERE id = $1", document_uuid
    )
    assert stored_source == b"Reset a password from account settings."

    await process_document(
        app.state.session_factory,
        workspace_id=uuid.UUID(workspace["id"]),
        document_id=document_uuid,
        embedder=MockEmbedder(),
    )

    listed = await client.get(f"/api/v1/workspaces/{workspace['id']}/documents")
    assert listed.json()[0]["status"] == DocumentStatus.INDEXED
    chunk_count = await admin_connection.fetchval(
        "SELECT count(*) FROM document_chunks WHERE document_id = $1",
        document_uuid,
    )
    assert chunk_count > 0
    assert [item["id"] for item in listed.json()] == [document["id"]]
    cleared_source = await admin_connection.fetchval(
        "SELECT source_content FROM documents WHERE id = $1", document_uuid
    )
    assert cleared_source is None


async def test_worker_marks_unreadable_upload_failed_and_discards_source(
    app: FastAPI, client: AsyncClient, admin_connection: asyncpg.Connection
) -> None:
    await signup(client)
    workspace = await create_workspace(client)
    uploaded = await client.post(
        f"/api/v1/workspaces/{workspace['id']}/documents",
        files={"file": ("corrupt.pdf", b"%PDF-1.4 corrupt content", "application/pdf")},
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

    listed = await client.get(f"/api/v1/workspaces/{workspace['id']}/documents")
    assert listed.json()[0]["status"] == DocumentStatus.FAILED
    assert listed.json()[0]["error_message"]
    cleared_source = await admin_connection.fetchval(
        "SELECT source_content FROM documents WHERE id = $1", document_id
    )
    assert cleared_source is None


async def test_upload_is_marked_failed_when_queue_is_unavailable(
    client: AsyncClient,
    admin_connection: asyncpg.Connection,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    await signup(client)
    workspace = await create_workspace(client)

    async def reject_enqueue(**_: object) -> None:
        raise ServiceUnavailableError("Document processing is temporarily unavailable.")

    monkeypatch.setattr("app.services.documents.enqueue_document_processing", reject_enqueue)
    response = await client.post(
        f"/api/v1/workspaces/{workspace['id']}/documents",
        files={"file": ("guide.txt", b"Reset a password from account settings.", "text/plain")},
        headers=csrf_headers(client),
    )

    assert response.status_code == 503
    document = await admin_connection.fetchrow(
        "SELECT status, source_content FROM documents WHERE workspace_id = $1",
        uuid.UUID(workspace["id"]),
    )
    assert document["status"] == DocumentStatus.FAILED
    assert document["source_content"] is None


async def test_document_upload_validates_csrf_and_file_type(client: AsyncClient) -> None:
    await signup(client)
    workspace = await create_workspace(client)
    path = f"/api/v1/workspaces/{workspace['id']}/documents"

    no_csrf = await client.post(path, files={"file": ("guide.txt", b"Some text", "text/plain")})
    assert no_csrf.status_code == 403
    assert no_csrf.json()["error"]["code"] == "csrf_failed"

    unsupported = await client.post(
        path,
        files={"file": ("archive.zip", b"not a document", "application/zip")},
        headers=csrf_headers(client),
    )
    assert unsupported.status_code == 400
    assert unsupported.json()["error"]["code"] == "bad_request"

    oversized = await client.post(
        path,
        files={
            "file": (
                "oversized.txt",
                b"x" * (MAX_DOCUMENT_BYTES + 64 * 1024),
                "text/plain",
            )
        },
        headers=csrf_headers(client),
    )
    assert oversized.status_code == 413


async def test_document_routes_require_authentication(client: AsyncClient) -> None:
    workspace_id = "3f2a9c1e-5b7d-4e8a-9c21-7d4e5f6a8b90"
    response = await client.get(f"/api/v1/workspaces/{workspace_id}/documents")
    assert response.status_code == 401


async def test_agent_can_list_but_cannot_upload_or_delete_documents(
    client_factory: Callable[[], AsyncClient], admin_connection: asyncpg.Connection
) -> None:
    owner, agent = client_factory(), client_factory()
    await signup(owner, "owner@example.com")
    agent_user: dict[str, Any] = (await signup(agent, "agent@example.com")).json()
    workspace = await create_workspace(owner)
    await admin_connection.execute(
        "INSERT INTO memberships (workspace_id, user_id, role) VALUES ($1, $2, 'agent')",
        uuid.UUID(workspace["id"]),
        uuid.UUID(agent_user["id"]),
    )
    path = f"/api/v1/workspaces/{workspace['id']}/documents"
    uploaded = await owner.post(
        path,
        files={"file": ("guide.txt", b"Reset a password from account settings.", "text/plain")},
        headers=csrf_headers(owner),
    )
    document_id = uploaded.json()["id"]

    assert (await agent.get(path)).status_code == 200
    upload_by_agent = await agent.post(
        path,
        files={"file": ("another.txt", b"More help text.", "text/plain")},
        headers=csrf_headers(agent),
    )
    delete_by_agent = await agent.delete(f"{path}/{document_id}", headers=csrf_headers(agent))
    assert upload_by_agent.status_code == 403
    assert delete_by_agent.status_code == 403
    assert (await owner.get(path)).json()[0]["id"] == document_id


async def test_document_is_hidden_from_another_workspace(
    client_factory: Callable[[], AsyncClient],
) -> None:
    owner, other = client_factory(), client_factory()
    await signup(owner, "owner@example.com")
    await signup(other, "other@example.com")
    workspace = await create_workspace(owner)
    uploaded = await owner.post(
        f"/api/v1/workspaces/{workspace['id']}/documents",
        files={"file": ("guide.txt", b"Reset a password from account settings.", "text/plain")},
        headers=csrf_headers(owner),
    )

    path = f"/api/v1/workspaces/{workspace['id']}/documents"
    assert (await other.get(path)).status_code == 404
    hidden_delete = await other.delete(
        f"{path}/{uploaded.json()['id']}", headers=csrf_headers(other)
    )
    assert hidden_delete.status_code == 404


async def test_owner_can_delete_document_and_chunks(
    client: AsyncClient, admin_connection: asyncpg.Connection
) -> None:
    await signup(client)
    workspace = await create_workspace(client)
    uploaded = await client.post(
        f"/api/v1/workspaces/{workspace['id']}/documents",
        files={"file": ("guide.txt", b"Reset a password from account settings.", "text/plain")},
        headers=csrf_headers(client),
    )
    document_id = uploaded.json()["id"]
    document_uuid = uuid.UUID(document_id)

    deleted = await client.delete(
        f"/api/v1/workspaces/{workspace['id']}/documents/{document_id}",
        headers=csrf_headers(client),
    )

    assert deleted.status_code == 204
    assert (
        await admin_connection.fetchval(
            "SELECT count(*) FROM documents WHERE id = $1", document_uuid
        )
        == 0
    )
    assert (
        await admin_connection.fetchval(
            "SELECT count(*) FROM document_chunks WHERE document_id = $1", document_uuid
        )
        == 0
    )
