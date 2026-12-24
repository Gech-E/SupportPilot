import uuid
from collections.abc import Callable
from typing import Any

import asyncpg
from httpx import AsyncClient

from app.services.parser import MAX_DOCUMENT_BYTES
from tests.integration.helpers import create_workspace, csrf_headers, signup


async def test_owner_can_upload_and_list_indexed_document(
    client: AsyncClient, admin_connection: asyncpg.Connection
) -> None:
    await signup(client)
    workspace = await create_workspace(client)

    uploaded = await client.post(
        f"/api/v1/workspaces/{workspace['id']}/documents",
        files={"file": ("guide.txt", b"Reset a password from account settings.", "text/plain")},
        headers=csrf_headers(client),
    )

    assert uploaded.status_code == 201
    document = uploaded.json()
    assert document["filename"] == "guide.txt"
    assert document["content_type"] == "text/plain"
    assert document["status"] == "indexed"
    assert document["size_bytes"] == len(b"Reset a password from account settings.")
    chunk_count = await admin_connection.fetchval(
        "SELECT count(*) FROM document_chunks WHERE document_id = $1",
        uuid.UUID(document["id"]),
    )
    assert chunk_count > 0

    listed = await client.get(f"/api/v1/workspaces/{workspace['id']}/documents")
    assert [item["id"] for item in listed.json()] == [document["id"]]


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
