"""Workspace document routes."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, File, Response, UploadFile

from app.api.deps import OwnerAccessDep, SessionDep, SettingsDep, WorkspaceAccessDep, verify_csrf
from app.core.errors import BadRequestError
from app.schemas.document import DocumentOut
from app.services import documents as document_service
from app.services.embeddings import get_embedder
from app.services.parser import MAX_DOCUMENT_BYTES

router = APIRouter(prefix="/workspaces", tags=["documents"], dependencies=[Depends(verify_csrf)])
UPLOAD_REQUEST_OVERHEAD_BYTES = 64 * 1024


@router.post(
    "/{workspace_id}/documents",
    response_model=DocumentOut,
    status_code=201,
    max_body_size=MAX_DOCUMENT_BYTES + UPLOAD_REQUEST_OVERHEAD_BYTES,
    form_limits={"max_files": 1, "max_fields": 0},
)
async def upload_document(
    file: Annotated[UploadFile, File()],
    access: OwnerAccessDep,
    session: SessionDep,
    settings: SettingsDep,
) -> DocumentOut:
    if file.filename is None:
        raise BadRequestError("A valid filename is required.")

    try:
        content = await file.read(MAX_DOCUMENT_BYTES + 1)
    finally:
        await file.close()

    # The workspace dependency has already verified membership. End its read transaction before
    # parsing or calling an embedding provider, then bind that verified workspace for the write.
    await session.commit()
    prepared = await document_service.prepare_document(
        filename=file.filename,
        content_type=file.content_type or "application/octet-stream",
        content=content,
        embedder=get_embedder(
            settings.embedding_provider,
            api_key=settings.openai_api_key.get_secret_value(),
        ),
    )
    document = await document_service.store_prepared_document(
        session, workspace_id=access.workspace_id, prepared=prepared
    )
    response = DocumentOut.model_validate(document)
    await session.commit()
    return response


@router.get("/{workspace_id}/documents", response_model=list[DocumentOut])
async def list_workspace_documents(
    access: WorkspaceAccessDep, session: SessionDep
) -> list[DocumentOut]:
    documents = await document_service.list_documents(session, workspace_id=access.workspace_id)
    return [DocumentOut.model_validate(document) for document in documents]


@router.delete("/{workspace_id}/documents/{document_id}", status_code=204)
async def delete_workspace_document(
    document_id: uuid.UUID,
    access: OwnerAccessDep,
    session: SessionDep,
) -> Response:
    await document_service.delete_document(
        session,
        workspace_id=access.workspace_id,
        document_id=document_id,
    )
    await session.commit()
    return Response(status_code=204)
