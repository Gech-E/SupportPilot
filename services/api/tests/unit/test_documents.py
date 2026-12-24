import pytest

from app.services.documents import prepare_document
from app.services.embeddings import MockEmbedder


@pytest.mark.asyncio
async def test_prepare_document_removes_client_path_from_filename() -> None:
    prepared = await prepare_document(
        filename=r"C:\private\support-guide.txt",
        content_type="text/plain",
        content=b"Contact support to reset your password.",
        embedder=MockEmbedder(),
    )

    assert prepared.filename == "support-guide.txt"
    assert prepared.content_type == "text/plain"
    assert prepared.size_bytes == len(b"Contact support to reset your password.")
    assert prepared.chunks
    assert len(prepared.chunks) == len(prepared.embeddings)
