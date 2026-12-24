import json
import math

import httpx
import pytest

from app.models.chunk import VECTOR_DIMENSIONS
from app.services.embeddings import (
    MAX_EMBEDDING_BATCH_SIZE,
    EmbeddingProviderError,
    MockEmbedder,
    OpenAIEmbedder,
    get_embedder,
)
from app.services.mock_vectors import embed_mock_text


def _cosine_similarity(vec_a: list[float], vec_b: list[float]) -> float:
    dot = sum(a * b for a, b in zip(vec_a, vec_b, strict=True))
    norm_a = math.sqrt(sum(a * a for a in vec_a))
    norm_b = math.sqrt(sum(b * b for b in vec_b))
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return dot / (norm_a * norm_b)


@pytest.mark.asyncio
async def test_mock_embedder_dimensions_and_norm() -> None:
    embedder = MockEmbedder()
    vec = await embedder.embed_query("SupportPilot multi-tenant AI support")
    assert len(vec) == VECTOR_DIMENSIONS

    norm = math.sqrt(sum(x * x for x in vec))
    assert abs(norm - 1.0) < 1e-4


@pytest.mark.asyncio
async def test_mock_embedder_empty_input() -> None:
    embedder = MockEmbedder()
    vec = await embedder.embed_query("")
    assert len(vec) == VECTOR_DIMENSIONS
    assert vec[0] == 1.0
    assert sum(abs(x) for x in vec[1:]) == 0.0


@pytest.mark.asyncio
async def test_mock_embedder_determinism() -> None:
    embedder = MockEmbedder()
    text = "Resetting your password requires your email address."
    vec1 = await embedder.embed_query(text)
    vec2 = await embedder.embed_query(text)
    assert vec1 == vec2


@pytest.mark.asyncio
async def test_offline_eval_vector_matches_mock_embedder() -> None:
    text = "Refund requests are reviewed within seven business days."
    assert await MockEmbedder().embed_query(text) == embed_mock_text(text, VECTOR_DIMENSIONS)


@pytest.mark.asyncio
async def test_mock_embedder_semantic_similarity() -> None:
    embedder = MockEmbedder()
    q = "How do I reset my password?"
    doc_similar = "Instructions for how to reset your account password."
    doc_unrelated = "Our datacenter uses solar and wind renewable energy."

    vec_q = await embedder.embed_query(q)
    vec_sim = await embedder.embed_query(doc_similar)
    vec_unrel = await embedder.embed_query(doc_unrelated)

    sim_high = _cosine_similarity(vec_q, vec_sim)
    sim_low = _cosine_similarity(vec_q, vec_unrel)

    assert sim_high > sim_low
    assert sim_high > 0.2


@pytest.mark.asyncio
async def test_mock_embedder_batch_embedding() -> None:
    embedder = MockEmbedder()
    texts = [
        "First chunk of documentation.",
        "Second chunk of documentation.",
        "Third chunk with completely different keywords.",
    ]
    vecs = await embedder.embed_texts(texts)
    assert len(vecs) == 3
    for v in vecs:
        assert len(v) == VECTOR_DIMENSIONS
        norm = math.sqrt(sum(x * x for x in v))
        assert abs(norm - 1.0) < 1e-4


def test_get_embedder_factory() -> None:
    embedder = get_embedder("mock")
    assert isinstance(embedder, MockEmbedder)


@pytest.mark.asyncio
async def test_openai_embedder_sorts_vectors_by_input_index() -> None:
    def respond(request: httpx.Request) -> httpx.Response:
        payload = {
            "data": [
                {"index": 1, "embedding": [0.0] * VECTOR_DIMENSIONS},
                {"index": 0, "embedding": [1.0] * VECTOR_DIMENSIONS},
            ]
        }
        return httpx.Response(200, json=payload)

    async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
        embedder = OpenAIEmbedder("test-key", client)
        vectors = await embedder.embed_texts(["first", "second"])

    assert vectors[0][0] == 1.0
    assert vectors[1][0] == 0.0
    assert len(vectors[0]) == VECTOR_DIMENSIONS


@pytest.mark.asyncio
async def test_openai_embedder_batches_large_inputs() -> None:
    batch_sizes: list[int] = []

    def respond(request: httpx.Request) -> httpx.Response:
        batch_size = len(json.loads(request.content)["input"])
        batch_sizes.append(batch_size)
        return httpx.Response(
            200,
            json={
                "data": [
                    {"index": index, "embedding": [0.0] * VECTOR_DIMENSIONS}
                    for index in range(batch_size)
                ]
            },
        )

    texts = [f"text-{index}" for index in range(MAX_EMBEDDING_BATCH_SIZE + 1)]
    async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
        vectors = await OpenAIEmbedder("test-key", client).embed_texts(texts)

    assert len(vectors) == len(texts)
    assert batch_sizes == [MAX_EMBEDDING_BATCH_SIZE, 1]


@pytest.mark.asyncio
async def test_openai_embedder_rejects_provider_errors_without_echoing_response() -> None:
    def respond(_: httpx.Request) -> httpx.Response:
        return httpx.Response(429, text="private provider diagnostic")

    async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
        with pytest.raises(EmbeddingProviderError, match="request failed") as error:
            await OpenAIEmbedder("test-key", client).embed_query("hello")

    assert "private provider diagnostic" not in str(error.value)
