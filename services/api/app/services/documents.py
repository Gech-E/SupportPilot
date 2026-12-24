"""Document ingestion and workspace-scoped document management."""

import asyncio
import uuid
from dataclasses import dataclass

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.db import bind_workspace
from app.core.errors import BadRequestError, NotFoundError, ServiceUnavailableError
from app.models.chunk import VECTOR_DIMENSIONS, DocumentChunk
from app.models.document import Document, DocumentStatus
from app.services.chunker import Chunk, chunk_text
from app.services.embeddings import Embedder, EmbeddingProviderError
from app.services.parser import MAX_DOCUMENT_BYTES, normalize_content_type, parse_document

MAX_FILENAME_LENGTH = 255
DOCUMENT_LIST_LIMIT = 100
DOCUMENT_QUEUE_UNAVAILABLE = "Document processing is temporarily unavailable. Please retry."


@dataclass(frozen=True)
class PreparedDocument:
    filename: str
    content_type: str
    size_bytes: int
    chunks: list[Chunk]
    embeddings: list[list[float]]


def _normalise_filename(filename: str) -> str:
    basename = filename.replace("\\", "/").rsplit("/", maxsplit=1)[-1].strip()
    cleaned = "".join(character for character in basename if character.isprintable())
    if not cleaned or cleaned in {".", ".."}:
        raise BadRequestError("A valid filename is required.")
    if len(cleaned) > MAX_FILENAME_LENGTH:
        raise BadRequestError("Filename may not exceed 255 characters.")
    return cleaned


async def prepare_document(
    *, filename: str, content_type: str, content: bytes, embedder: Embedder
) -> PreparedDocument:
    """Parse, chunk, and embed a bounded upload before opening a write transaction."""
    safe_filename = _normalise_filename(filename)
    resolved_content_type = normalize_content_type(content_type, safe_filename)
    if len(content) > MAX_DOCUMENT_BYTES:
        raise BadRequestError("Document exceeds maximum size of 10MB.")
    parsed_text = await asyncio.to_thread(
        parse_document, content, resolved_content_type, safe_filename
    )
    chunks = chunk_text(parsed_text)
    if not chunks:
        raise BadRequestError("Document contains no extractable text.")

    try:
        embeddings = await embedder.embed_texts([chunk.content for chunk in chunks])
    except EmbeddingProviderError:
        raise ServiceUnavailableError("Document indexing is temporarily unavailable.") from None

    if len(embeddings) != len(chunks) or any(
        len(embedding) != VECTOR_DIMENSIONS for embedding in embeddings
    ):
        raise ServiceUnavailableError("Document indexing is temporarily unavailable.")

    return PreparedDocument(
        filename=safe_filename,
        content_type=resolved_content_type,
        size_bytes=len(content),
        chunks=chunks,
        embeddings=embeddings,
    )


async def store_uploaded_document(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    filename: str,
    content_type: str,
    content: bytes,
) -> Document:
    """Store a bounded upload under workspace RLS for the background worker to process."""
    safe_filename = _normalise_filename(filename)
    resolved_content_type = normalize_content_type(content_type, safe_filename)
    if not content or len(content) > MAX_DOCUMENT_BYTES:
        raise BadRequestError("The uploaded document is empty or exceeds the 10 MB limit.")
    if resolved_content_type == "application/pdf" and not content.startswith(b"%PDF-"):
        raise BadRequestError("The uploaded file is not a valid PDF document.")
    if resolved_content_type.startswith("text/") and b"\x00" in content:
        raise BadRequestError("Text documents may not contain binary data.")

    await bind_workspace(session, workspace_id)
    document = Document(
        workspace_id=workspace_id,
        filename=safe_filename,
        content_type=resolved_content_type,
        size_bytes=len(content),
        source_content=content,
        status=DocumentStatus.PENDING,
    )
    session.add(document)
    await session.flush()
    return document


async def process_document(
    session_factory: async_sessionmaker[AsyncSession],
    *,
    workspace_id: uuid.UUID,
    document_id: uuid.UUID,
    embedder: Embedder,
) -> None:
    """Parse and index a queued upload, clearing its temporary source bytes when finished."""
    async with session_factory() as session:
        await bind_workspace(session, workspace_id)
        document = await session.get(Document, document_id)
        if document is None or document.workspace_id != workspace_id:
            return
        if document.status == DocumentStatus.INDEXED or document.source_content is None:
            return

        filename = document.filename
        content_type = document.content_type
        content = bytes(document.source_content)
        document.status = DocumentStatus.PROCESSING
        document.error_message = None
        await session.commit()

    try:
        prepared = await prepare_document(
            filename=filename,
            content_type=content_type,
            content=content,
            embedder=embedder,
        )
    except BadRequestError as error:
        await mark_document_failed(
            session_factory,
            workspace_id=workspace_id,
            document_id=document_id,
            error_message=error.message,
        )
        return

    async with session_factory() as session:
        await bind_workspace(session, workspace_id)
        document = await session.get(Document, document_id, with_for_update=True)
        if (
            document is None
            or document.workspace_id != workspace_id
            or document.source_content is None
            or document.status == DocumentStatus.INDEXED
        ):
            return

        await session.execute(
            delete(DocumentChunk).where(DocumentChunk.document_id == document_id)
        )
        session.add_all(
            DocumentChunk(
                workspace_id=workspace_id,
                document_id=document_id,
                chunk_index=chunk.chunk_index,
                content=chunk.content,
                token_count=chunk.token_count,
                embedding=embedding,
            )
            for chunk, embedding in zip(prepared.chunks, prepared.embeddings, strict=True)
        )
        document.status = DocumentStatus.INDEXED
        document.error_message = None
        document.source_content = None
        await session.commit()


async def mark_document_failed(
    session_factory: async_sessionmaker[AsyncSession],
    *,
    workspace_id: uuid.UUID,
    document_id: uuid.UUID,
    error_message: str,
) -> None:
    """Record a terminal worker failure and discard the temporary raw upload."""
    async with session_factory() as session:
        await bind_workspace(session, workspace_id)
        document = await session.get(Document, document_id, with_for_update=True)
        if document is None or document.workspace_id != workspace_id:
            return
        if document.status == DocumentStatus.INDEXED:
            return
        document.status = DocumentStatus.FAILED
        document.error_message = error_message
        document.source_content = None
        await session.commit()


async def enqueue_document_processing(
    *, workspace_id: uuid.UUID, document_id: uuid.UUID
) -> None:
    """Publish an ID-only task without blocking the API event loop."""
    try:
        from app.workers.tasks import ingest_document_task

        await asyncio.to_thread(
            ingest_document_task.delay, str(workspace_id), str(document_id)
        )
    except Exception:
        raise ServiceUnavailableError(DOCUMENT_QUEUE_UNAVAILABLE) from None


async def fail_queued_document(
    session: AsyncSession, *, workspace_id: uuid.UUID, document_id: uuid.UUID
) -> None:
    """Undo a queued upload when its broker refused the task publication."""
    await bind_workspace(session, workspace_id)
    document = await session.get(Document, document_id, with_for_update=True)
    if document is None or document.workspace_id != workspace_id:
        return
    if document.status == DocumentStatus.INDEXED:
        return
    document.status = DocumentStatus.FAILED
    document.error_message = DOCUMENT_QUEUE_UNAVAILABLE
    document.source_content = None
    await session.commit()


async def list_documents(session: AsyncSession, *, workspace_id: uuid.UUID) -> list[Document]:
    statement = (
        select(Document)
        .where(Document.workspace_id == workspace_id)
        .order_by(Document.created_at.desc(), Document.id.desc())
        .limit(DOCUMENT_LIST_LIMIT)
    )
    result = await session.scalars(statement)
    return list(result)


async def delete_document(
    session: AsyncSession, *, workspace_id: uuid.UUID, document_id: uuid.UUID
) -> None:
    document = await session.get(Document, document_id)
    if document is None or document.workspace_id != workspace_id:
        raise NotFoundError("Document not found.")
    await session.delete(document)
