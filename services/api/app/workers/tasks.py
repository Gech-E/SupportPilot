"""Celery task entry points for asynchronous document ingestion."""

import asyncio
import uuid
from typing import Protocol

from app.core.config import get_settings
from app.core.db import create_engine, create_session_factory
from app.core.errors import ServiceUnavailableError
from app.services.documents import mark_document_failed, process_document
from app.services.embeddings import get_embedder
from app.workers.celery_app import celery_app

MAX_INGESTION_RETRIES = 3
TERMINAL_WORKER_ERROR = "Document processing failed. Please retry the upload."


class _TaskRequest(Protocol):
    retries: int


class _BoundTask(Protocol):
    request: _TaskRequest
    max_retries: int

    def retry(self, *, exc: Exception, countdown: int) -> BaseException: ...


async def _process(workspace_id: uuid.UUID, document_id: uuid.UUID) -> None:
    settings = get_settings()
    engine = create_engine(settings.database_url.get_secret_value())
    session_factory = create_session_factory(engine)
    try:
        await process_document(
            session_factory,
            workspace_id=workspace_id,
            document_id=document_id,
            embedder=get_embedder(
                settings.embedding_provider,
                api_key=settings.openai_api_key.get_secret_value(),
            ),
        )
    finally:
        await engine.dispose()


async def _fail(workspace_id: uuid.UUID, document_id: uuid.UUID, error_message: str) -> None:
    settings = get_settings()
    engine = create_engine(settings.database_url.get_secret_value())
    session_factory = create_session_factory(engine)
    try:
        await mark_document_failed(
            session_factory,
            workspace_id=workspace_id,
            document_id=document_id,
            error_message=error_message,
        )
    finally:
        await engine.dispose()


@celery_app.task(
    bind=True,
    name="supportpilot.documents.ingest",
    max_retries=MAX_INGESTION_RETRIES,
)
def ingest_document_task(  # type: ignore[untyped-decorator]
    task: _BoundTask, workspace_id: str, document_id: str
) -> None:
    """Retry transient worker failures and clear source bytes after a terminal error."""
    workspace_uuid = uuid.UUID(workspace_id)
    document_uuid = uuid.UUID(document_id)
    try:
        asyncio.run(_process(workspace_uuid, document_uuid))
    except Exception as error:
        retries = task.request.retries
        max_retries = task.max_retries
        if retries < max_retries:
            raise task.retry(exc=error, countdown=min(2**retries, 30)) from error
        if isinstance(error, ServiceUnavailableError):
            message = error.message
        else:
            message = TERMINAL_WORKER_ERROR
        asyncio.run(_fail(workspace_uuid, document_uuid, message))
        raise
