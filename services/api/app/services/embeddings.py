"""Text embedding providers used by ingestion and retrieval."""

from __future__ import annotations

import hashlib
import math
import re
from typing import Protocol

import httpx
from pydantic import BaseModel, ValidationError

from app.core.config import get_settings
from app.models.chunk import VECTOR_DIMENSIONS

OPENAI_EMBEDDING_MODEL = "text-embedding-3-small"
MAX_EMBEDDING_BATCH_SIZE = 128
_OPENAI_EMBEDDINGS_URL = "https://api.openai.com/v1/embeddings"
_WORD_SPLIT_RE = re.compile(r"\w+", re.UNICODE)


class EmbeddingProviderError(Exception):
    """Raised when an embedding provider cannot return a valid response."""


class Embedder(Protocol):
    """Protocol for generating document and query embeddings."""

    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        """Generate one embedding per input text, preserving input order."""
        ...

    async def embed_query(self, text: str) -> list[float]:
        """Generate an embedding for one search query."""
        ...


class MockEmbedder:
    """Deterministic feature-hash embeddings for local development and tests."""

    def __init__(self, dimensions: int = VECTOR_DIMENSIONS) -> None:
        self.dimensions = dimensions

    def _embed_single(self, text: str) -> list[float]:
        tokens = [token.lower() for token in _WORD_SPLIT_RE.findall(text)]
        if not tokens:
            vector = [0.0] * self.dimensions
            vector[0] = 1.0
            return vector

        vector = [0.0] * self.dimensions
        features = list(tokens)
        features.extend(f"{tokens[index]}_{tokens[index + 1]}" for index in range(len(tokens) - 1))

        for feature in features:
            hashed = int(hashlib.sha256(feature.encode("utf-8")).hexdigest(), 16)
            dimension = hashed % self.dimensions
            sign = 1.0 if ((hashed >> 16) & 1) == 1 else -1.0
            vector[dimension] += sign

        norm = math.sqrt(sum(value * value for value in vector))
        if norm < 1e-9:
            vector[0] = 1.0
            return vector
        return [round(value / norm, 6) for value in vector]

    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        return [self._embed_single(text) for text in texts]

    async def embed_query(self, text: str) -> list[float]:
        return self._embed_single(text)


class _EmbeddingItem(BaseModel):
    index: int
    embedding: list[float]


class _EmbeddingResponse(BaseModel):
    data: list[_EmbeddingItem]


class OpenAIEmbedder:
    """OpenAI embeddings adapter with bounded batches and response validation."""

    def __init__(self, api_key: str, client: httpx.AsyncClient | None = None) -> None:
        self._api_key = api_key
        self._client = client

    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        if self._client is not None:
            return await self._embed_with_client(self._client, texts)

        timeout = httpx.Timeout(15.0, connect=5.0)
        async with httpx.AsyncClient(timeout=timeout) as client:
            return await self._embed_with_client(client, texts)

    async def embed_query(self, text: str) -> list[float]:
        vectors = await self.embed_texts([text])
        if len(vectors) != 1:
            raise EmbeddingProviderError("Embedding provider returned an invalid query response.")
        return vectors[0]

    async def _embed_with_client(
        self, client: httpx.AsyncClient, texts: list[str]
    ) -> list[list[float]]:
        vectors: list[list[float]] = []
        for start in range(0, len(texts), MAX_EMBEDDING_BATCH_SIZE):
            batch = texts[start : start + MAX_EMBEDDING_BATCH_SIZE]
            try:
                response = await client.post(
                    _OPENAI_EMBEDDINGS_URL,
                    headers={"Authorization": f"Bearer {self._api_key}"},
                    json={"model": OPENAI_EMBEDDING_MODEL, "input": batch},
                )
                response.raise_for_status()
                payload = _EmbeddingResponse.model_validate(response.json())
            except (httpx.HTTPError, ValidationError, ValueError) as exc:
                raise EmbeddingProviderError("Embedding provider request failed.") from exc

            indices = sorted(item.index for item in payload.data)
            if indices != list(range(len(batch))):
                raise EmbeddingProviderError("Embedding provider returned an invalid response.")

            for item in sorted(payload.data, key=lambda value: value.index):
                if len(item.embedding) != VECTOR_DIMENSIONS or not all(
                    math.isfinite(value) for value in item.embedding
                ):
                    raise EmbeddingProviderError("Embedding provider returned an invalid vector.")
                vectors.append(item.embedding)
        return vectors


def get_embedder(provider: str | None = None, api_key: str | None = None) -> Embedder:
    """Build the configured provider; unsupported choices fail instead of silently mocking."""
    if provider is None:
        settings = get_settings()
        provider = settings.embedding_provider
        api_key = settings.openai_api_key.get_secret_value()

    if provider == "mock":
        return MockEmbedder()
    if provider == "openai" and api_key and api_key.strip():
        return OpenAIEmbedder(api_key)
    if provider == "openai":
        raise ValueError("OPENAI_API_KEY is required when EMBEDDING_PROVIDER=openai")
    raise ValueError("Unsupported embedding provider.")
