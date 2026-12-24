"""Celery wiring and document task lifecycle tests without a live Redis broker."""

import importlib
import uuid
from collections.abc import Iterator
from types import ModuleType, SimpleNamespace

import pytest
from pydantic import SecretStr

from app.core.config import get_settings
from app.core.errors import ServiceUnavailableError


@pytest.fixture
def worker_modules(monkeypatch: pytest.MonkeyPatch) -> Iterator[tuple[ModuleType, ModuleType]]:
    monkeypatch.setenv("APP_ENV", "local")
    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://worker:worker@localhost/db")
    monkeypatch.setenv("SESSION_SECRET", "worker-test-secret-" + "x" * 40)
    monkeypatch.setenv("REDIS_URL", "redis://127.0.0.1:6379/15")
    get_settings.cache_clear()

    celery_module = importlib.import_module("app.workers.celery_app")
    celery_module = importlib.reload(celery_module)
    tasks_module = importlib.import_module("app.workers.tasks")
    tasks_module = importlib.reload(tasks_module)
    yield celery_module, tasks_module
    get_settings.cache_clear()


def test_celery_uses_json_messages_and_late_acknowledgements(
    worker_modules: tuple[ModuleType, ModuleType],
) -> None:
    celery_module, _ = worker_modules
    assert celery_module.celery_app.conf.accept_content == ["json"]
    assert celery_module.celery_app.conf.task_serializer == "json"
    assert celery_module.celery_app.conf.task_acks_late is True
    assert celery_module.celery_app.conf.task_reject_on_worker_lost is True


async def test_queue_publishes_workspace_and_document_ids(
    worker_modules: tuple[ModuleType, ModuleType], monkeypatch: pytest.MonkeyPatch
) -> None:
    _, tasks_module = worker_modules
    from app.services import documents

    queued: list[tuple[str, str]] = []

    def record(workspace_id: str, document_id: str) -> None:
        queued.append((workspace_id, document_id))

    monkeypatch.setattr(tasks_module.ingest_document_task, "delay", record)
    workspace_id = "a12f024e-2db2-46b8-b748-d184711c41c0"
    document_id = "63bea3d5-4b0c-4ecf-b871-d33352f154a2"
    await documents.enqueue_document_processing(
        workspace_id=uuid.UUID(workspace_id),
        document_id=uuid.UUID(document_id),
    )
    assert queued == [(workspace_id, document_id)]


async def test_queue_failure_returns_a_safe_service_error(
    worker_modules: tuple[ModuleType, ModuleType], monkeypatch: pytest.MonkeyPatch
) -> None:
    _, tasks_module = worker_modules
    from app.services import documents

    def reject(*_: str) -> None:
        raise RuntimeError("private Redis connection details")

    monkeypatch.setattr(tasks_module.ingest_document_task, "delay", reject)
    with pytest.raises(ServiceUnavailableError) as error:
        await documents.enqueue_document_processing(
            workspace_id=uuid.UUID("a12f024e-2db2-46b8-b748-d184711c41c0"),
            document_id=uuid.UUID("63bea3d5-4b0c-4ecf-b871-d33352f154a2"),
        )
    assert "private Redis" not in str(error.value)


async def test_worker_processes_with_configured_database_and_embedder(
    worker_modules: tuple[ModuleType, ModuleType], monkeypatch: pytest.MonkeyPatch
) -> None:
    _, tasks_module = worker_modules
    calls: list[tuple[object, object, object, object]] = []
    failure_calls: list[tuple[object, object, object, str]] = []
    disposal_count = 0

    class FakeEngine:
        async def dispose(self) -> None:
            nonlocal disposal_count
            disposal_count += 1

    settings = SimpleNamespace(
        database_url=SecretStr("postgresql+asyncpg://worker:worker@localhost/db"),
        embedding_provider="mock",
        openai_api_key=SecretStr(""),
    )
    engine = FakeEngine()

    async def process(session_factory: object, **values: object) -> None:
        calls.append(
            (
                session_factory,
                values["workspace_id"],
                values["document_id"],
                values["embedder"],
            )
        )

    async def fail_document(
        session_factory: object,
        *,
        workspace_id: object,
        document_id: object,
        error_message: str,
    ) -> None:
        failure_calls.append((session_factory, workspace_id, document_id, error_message))

    embedder = object()
    monkeypatch.setattr(tasks_module, "get_settings", lambda: settings)
    monkeypatch.setattr(tasks_module, "create_engine", lambda _: engine)
    monkeypatch.setattr(tasks_module, "create_session_factory", lambda _: "sessions")
    monkeypatch.setattr(tasks_module, "get_embedder", lambda *_args, **_kwargs: embedder)
    monkeypatch.setattr(tasks_module, "process_document", process)
    monkeypatch.setattr(tasks_module, "mark_document_failed", fail_document)

    workspace_id = uuid.UUID("a12f024e-2db2-46b8-b748-d184711c41c0")
    document_id = uuid.UUID("63bea3d5-4b0c-4ecf-b871-d33352f154a2")
    await tasks_module._process(workspace_id, document_id)
    await tasks_module._fail(workspace_id, document_id, "terminal")

    assert calls == [("sessions", workspace_id, document_id, embedder)]
    assert failure_calls == [("sessions", workspace_id, document_id, "terminal")]
    assert disposal_count == 2


async def test_worker_retries_transient_failure_then_marks_terminal_failure(
    worker_modules: tuple[ModuleType, ModuleType], monkeypatch: pytest.MonkeyPatch
) -> None:
    _, tasks_module = worker_modules
    task = tasks_module.ingest_document_task
    failed: list[tuple[object, object, str]] = []

    async def fail_process(*_: object, **__: object) -> None:
        raise RuntimeError("database temporarily unavailable")

    async def record_failure(workspace_id: object, document_id: object, message: str) -> None:
        failed.append((workspace_id, document_id, message))

    class RetryRequested(Exception):
        pass

    def retry(**values: object) -> None:
        assert values["countdown"] == 1
        raise RetryRequested

    monkeypatch.setattr(tasks_module, "_process", fail_process)
    monkeypatch.setattr(tasks_module, "_fail", record_failure)
    monkeypatch.setattr(task, "retry", retry)
    task.push_request(retries=0)
    try:
        with pytest.raises(RetryRequested):
            task.run(
                "a12f024e-2db2-46b8-b748-d184711c41c0",
                "63bea3d5-4b0c-4ecf-b871-d33352f154a2",
            )
    finally:
        task.pop_request()

    monkeypatch.setattr(task, "max_retries", 0)
    task.push_request(retries=0)
    try:
        with pytest.raises(RuntimeError, match="database temporarily unavailable"):
            task.run(
                "a12f024e-2db2-46b8-b748-d184711c41c0",
                "63bea3d5-4b0c-4ecf-b871-d33352f154a2",
            )
    finally:
        task.pop_request()

    assert len(failed) == 1
    assert failed[0][2] == tasks_module.TERMINAL_WORKER_ERROR


def test_ingestion_task_runs_the_processor(
    worker_modules: tuple[ModuleType, ModuleType], monkeypatch: pytest.MonkeyPatch
) -> None:
    _, tasks_module = worker_modules
    processed: list[tuple[uuid.UUID, uuid.UUID]] = []

    async def process(workspace_id: uuid.UUID, document_id: uuid.UUID) -> None:
        processed.append((workspace_id, document_id))

    monkeypatch.setattr(tasks_module, "_process", process)
    task = tasks_module.ingest_document_task
    task.push_request(retries=0)
    try:
        task.run(
            "a12f024e-2db2-46b8-b748-d184711c41c0",
            "63bea3d5-4b0c-4ecf-b871-d33352f154a2",
        )
    finally:
        task.pop_request()
    assert processed == [
        (
            uuid.UUID("a12f024e-2db2-46b8-b748-d184711c41c0"),
            uuid.UUID("63bea3d5-4b0c-4ecf-b871-d33352f154a2"),
        )
    ]
