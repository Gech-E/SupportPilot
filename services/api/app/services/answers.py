"""Workspace-scoped retrieval and citation-validated answer generation."""

from __future__ import annotations

import json
import math
import re
import uuid
from dataclasses import dataclass
from importlib.resources import files
from typing import Annotated, Literal, Protocol

import httpx
import structlog
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import bind_workspace
from app.core.errors import ServiceUnavailableError
from app.models.chunk import VECTOR_DIMENSIONS, DocumentChunk
from app.models.document import Document, DocumentStatus
from app.services.embeddings import Embedder, EmbeddingProviderError

RETRIEVAL_LIMIT = 5
MAX_CONTEXT_CHARS = 12_000
MAX_SOURCE_CHARS = 2_400
MAX_ANSWER_CHARS = 2_000
_ANTHROPIC_MESSAGES_URL = "https://api.anthropic.com/v1/messages"
_ANTHROPIC_API_VERSION = "2023-06-01"
_GEMINI_INTERACTIONS_URL = "https://generativelanguage.googleapis.com/v1beta/interactions"
_WORD_RE = re.compile(r"\w+", re.UNICODE)
_ANSWER_STOP_WORDS = frozenset(
    {
        "a",
        "about",
        "after",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "can",
        "do",
        "does",
        "for",
        "from",
        "how",
        "i",
        "in",
        "is",
        "it",
        "me",
        "my",
        "of",
        "on",
        "or",
        "the",
        "their",
        "there",
        "this",
        "to",
        "was",
        "what",
        "when",
        "where",
        "which",
        "who",
        "why",
        "with",
        "would",
        "you",
        "your",
    }
)
_ANSWER_PROMPT = files("app.prompts").joinpath("answer_v1.txt").read_text(encoding="utf-8")
logger = structlog.get_logger(__name__)
CitationId = Annotated[str, Field(min_length=2, max_length=3, pattern=r"^C[1-5]$")]
_GEMINI_ANSWER_SCHEMA = {
    "type": "object",
    "properties": {
        "answer": {"type": "string"},
        "citation_ids": {
            "type": "array",
            "items": {"type": "string", "enum": ["C1", "C2", "C3", "C4", "C5"]},
        },
        "abstain": {"type": "boolean"},
    },
    "required": ["answer", "citation_ids", "abstain"],
    "additionalProperties": False,
}


class AnswerProviderError(Exception):
    """Raised when an answer provider fails or returns an invalid response."""


@dataclass(frozen=True)
class RetrievedChunk:
    id: uuid.UUID
    document_id: uuid.UUID
    filename: str
    chunk_index: int
    content: str
    similarity: float


@dataclass(frozen=True)
class AnswerContext:
    citation_id: str
    chunk: RetrievedChunk


@dataclass(frozen=True)
class AnswerCitation:
    document_id: uuid.UUID
    filename: str
    chunk_index: int
    excerpt: str


@dataclass(frozen=True)
class AnswerResult:
    status: Literal["answered", "insufficient_evidence"]
    answer: str
    citations: list[AnswerCitation]


class GeneratedAnswer(BaseModel):
    model_config = ConfigDict(extra="forbid")

    answer: str = Field(max_length=MAX_ANSWER_CHARS)
    citation_ids: list[CitationId] = Field(max_length=RETRIEVAL_LIMIT)
    abstain: bool


class AnswerGenerator(Protocol):
    async def generate(self, question: str, contexts: list[AnswerContext]) -> GeneratedAnswer:
        """Generate a proposed answer and references to supplied context only."""
        ...


class MockAnswerGenerator:
    """Local-only answerer that requires multiple matching details before citing a source."""

    async def generate(self, question: str, contexts: list[AnswerContext]) -> GeneratedAnswer:
        question_terms = _answer_terms(question)
        if len(question_terms) < 2:
            return GeneratedAnswer(answer="", citation_ids=[], abstain=True)

        for context in contexts:
            passages = [
                passage.strip()
                for passage in re.split(r"(?<=[.!?])\s+|[\r\n]+", context.chunk.content)
                if passage.strip()
            ]
            ranked_passages = sorted(
                (
                    (len(question_terms & _answer_terms(passage)), passage)
                    for passage in passages
                ),
                reverse=True,
            )
            if not ranked_passages:
                continue

            overlap, passage = ranked_passages[0]
            if overlap >= 2 and overlap / len(question_terms) >= 0.5:
                return GeneratedAnswer(
                    answer=passage[:MAX_ANSWER_CHARS],
                    citation_ids=[context.citation_id],
                    abstain=False,
                )
        return GeneratedAnswer(answer="", citation_ids=[], abstain=True)


def _answer_terms(text: str) -> set[str]:
    return {
        term.casefold()
        for term in _WORD_RE.findall(text)
        if len(term) >= 3 and term.casefold() not in _ANSWER_STOP_WORDS
    }


class _AnthropicContent(BaseModel):
    type: str
    text: str | None = None


class _AnthropicResponse(BaseModel):
    content: list[_AnthropicContent]


class _GeminiContent(BaseModel):
    type: str
    text: str | None = None


class _GeminiStep(BaseModel):
    type: str
    content: list[_GeminiContent] = Field(default_factory=list)


class _GeminiResponse(BaseModel):
    status: str
    steps: list[_GeminiStep]


class AnthropicAnswerGenerator:
    """Bounded Anthropic Messages API adapter with strict output validation."""

    def __init__(self, api_key: str, model: str, client: httpx.AsyncClient | None = None) -> None:
        self._api_key = api_key
        self._model = model
        self._client = client

    async def generate(self, question: str, contexts: list[AnswerContext]) -> GeneratedAnswer:
        source_payload: list[dict[str, str]] = []
        remaining = MAX_CONTEXT_CHARS
        for context in contexts:
            excerpt = context.chunk.content[: min(MAX_SOURCE_CHARS, remaining)]
            if not excerpt:
                break
            source_payload.append(
                {
                    "citation_id": context.citation_id,
                    "filename": context.chunk.filename,
                    "text": excerpt,
                }
            )
            remaining -= len(excerpt)
        payload = {
            "model": self._model,
            "max_tokens": 700,
            "system": _ANSWER_PROMPT,
            "messages": [
                {
                    "role": "user",
                    "content": json.dumps(
                        {"question": question, "sources": source_payload}, ensure_ascii=False
                    ),
                }
            ],
        }
        try:
            if self._client is None:
                timeout = httpx.Timeout(20.0, connect=5.0)
                async with httpx.AsyncClient(timeout=timeout) as client:
                    response = await client.post(
                        _ANTHROPIC_MESSAGES_URL,
                        headers=self._headers(),
                        json=payload,
                    )
            else:
                response = await self._client.post(
                    _ANTHROPIC_MESSAGES_URL,
                    headers=self._headers(),
                    json=payload,
                )
            response.raise_for_status()
            message = _AnthropicResponse.model_validate(response.json())
            text = next(
                (item.text for item in message.content if item.type == "text" and item.text), None
            )
            if text is None:
                raise AnswerProviderError("Answer provider returned an invalid response.")
            result = GeneratedAnswer.model_validate_json(text)
        except (httpx.HTTPError, ValidationError, ValueError) as exc:
            logger.warning(
                "answer_provider_request_failed",
                provider="anthropic",
                error_type=type(exc).__name__,
                status_code=(
                    exc.response.status_code if isinstance(exc, httpx.HTTPStatusError) else None
                ),
            )
            raise AnswerProviderError("Answer provider request failed.") from exc
        return result

    def _headers(self) -> dict[str, str]:
        return {
            "x-api-key": self._api_key,
            "anthropic-version": _ANTHROPIC_API_VERSION,
            "content-type": "application/json",
        }


class GeminiAnswerGenerator:
    """Stateless Gemini Interactions adapter with bounded, citation-validated output."""

    def __init__(self, api_key: str, model: str, client: httpx.AsyncClient | None = None) -> None:
        self._api_key = api_key
        self._model = model
        self._client = client

    async def generate(self, question: str, contexts: list[AnswerContext]) -> GeneratedAnswer:
        source_payload: list[dict[str, str]] = []
        remaining = MAX_CONTEXT_CHARS
        for context in contexts:
            excerpt = context.chunk.content[: min(MAX_SOURCE_CHARS, remaining)]
            if not excerpt:
                break
            source_payload.append(
                {
                    "citation_id": context.citation_id,
                    "filename": context.chunk.filename,
                    "text": excerpt,
                }
            )
            remaining -= len(excerpt)
        payload = {
            "model": self._model,
            "store": False,
            "system_instruction": _ANSWER_PROMPT,
            "input": json.dumps(
                {"question": question, "sources": source_payload}, ensure_ascii=False
            ),
            "generation_config": {"max_output_tokens": 700, "thinking_level": "low"},
            "response_format": {
                "type": "text",
                "mime_type": "application/json",
                "schema": _GEMINI_ANSWER_SCHEMA,
            },
        }
        try:
            if self._client is None:
                timeout = httpx.Timeout(45.0, connect=5.0)
                async with httpx.AsyncClient(timeout=timeout) as client:
                    response = await client.post(
                        _GEMINI_INTERACTIONS_URL,
                        headers=self._headers(),
                        json=payload,
                    )
            else:
                response = await self._client.post(
                    _GEMINI_INTERACTIONS_URL,
                    headers=self._headers(),
                    json=payload,
                )
            response.raise_for_status()
            interaction = _GeminiResponse.model_validate(response.json())
            if interaction.status != "completed":
                raise AnswerProviderError("Answer provider returned an incomplete response.")
            text = next(
                (
                    content.text
                    for step in reversed(interaction.steps)
                    if step.type == "model_output"
                    for content in reversed(step.content)
                    if content.type == "text" and content.text
                ),
                None,
            )
            if text is None:
                raise AnswerProviderError("Answer provider returned an invalid response.")
            result = GeneratedAnswer.model_validate_json(text)
        except (httpx.HTTPError, ValidationError, ValueError) as exc:
            logger.warning(
                "answer_provider_request_failed",
                provider="gemini",
                error_type=type(exc).__name__,
                status_code=(
                    exc.response.status_code if isinstance(exc, httpx.HTTPStatusError) else None
                ),
            )
            raise AnswerProviderError("Answer provider request failed.") from exc
        return result

    def _headers(self) -> dict[str, str]:
        return {"x-goog-api-key": self._api_key, "content-type": "application/json"}


def get_answer_generator(provider: str, api_key: str, model: str) -> AnswerGenerator:
    """Build the configured answer provider; never silently fall back to mock in production."""
    if provider == "mock":
        return MockAnswerGenerator()
    if provider == "anthropic" and api_key.strip():
        return AnthropicAnswerGenerator(api_key, model)
    if provider == "anthropic":
        raise ValueError("ANTHROPIC_API_KEY is required when ANSWER_PROVIDER=anthropic")
    if provider == "gemini" and api_key.strip():
        return GeminiAnswerGenerator(api_key, model)
    if provider == "gemini":
        raise ValueError("GEMINI_API_KEY is required when ANSWER_PROVIDER=gemini")
    raise ValueError("Unsupported answer provider.")


async def retrieve_chunks(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    question: str,
    embedder: Embedder,
) -> list[RetrievedChunk]:
    """Retrieve only indexed chunks visible to the already-authorized workspace transaction."""
    available_chunks = (
        select(DocumentChunk.id)
        .join(Document, Document.id == DocumentChunk.document_id)
        .where(
            DocumentChunk.workspace_id == workspace_id,
            Document.workspace_id == workspace_id,
            Document.status == DocumentStatus.INDEXED,
        )
        .limit(1)
    )
    if await session.scalar(available_chunks) is None:
        return []

    # The route has already verified membership. End that transaction before making a provider
    # request, then bind the same verified workspace for the tenant-scoped vector search.
    await session.commit()
    try:
        query_embedding = await embedder.embed_query(question)
    except EmbeddingProviderError:
        raise ServiceUnavailableError("Knowledge search is temporarily unavailable.") from None
    if len(query_embedding) != VECTOR_DIMENSIONS or not all(
        math.isfinite(value) for value in query_embedding
    ):
        raise ServiceUnavailableError("Knowledge search is temporarily unavailable.")

    await bind_workspace(session, workspace_id)
    distance = DocumentChunk.embedding.cosine_distance(query_embedding)
    statement = (
        select(DocumentChunk, Document.filename, distance)
        .join(Document, Document.id == DocumentChunk.document_id)
        .where(
            DocumentChunk.workspace_id == workspace_id,
            Document.workspace_id == workspace_id,
            Document.status == DocumentStatus.INDEXED,
        )
        .order_by(distance, DocumentChunk.id)
        .limit(RETRIEVAL_LIMIT)
    )
    rows = (await session.execute(statement)).all()
    return [
        RetrievedChunk(
            id=chunk.id,
            document_id=chunk.document_id,
            filename=filename,
            chunk_index=chunk.chunk_index,
            content=chunk.content,
            similarity=1.0 - float(chunk_distance),
        )
        for chunk, filename, chunk_distance in rows
    ]


def _answer_result(generated: GeneratedAnswer, contexts: list[AnswerContext]) -> AnswerResult:
    if generated.abstain or not generated.answer.strip() or not generated.citation_ids:
        return AnswerResult(status="insufficient_evidence", answer="", citations=[])

    context_by_id = {context.citation_id: context for context in contexts}
    if any(citation_id not in context_by_id for citation_id in generated.citation_ids):
        return AnswerResult(status="insufficient_evidence", answer="", citations=[])

    citations = [
        AnswerCitation(
            document_id=context_by_id[citation_id].chunk.document_id,
            filename=context_by_id[citation_id].chunk.filename,
            chunk_index=context_by_id[citation_id].chunk.chunk_index,
            excerpt=context_by_id[citation_id].chunk.content[:MAX_SOURCE_CHARS],
        )
        for citation_id in dict.fromkeys(generated.citation_ids)
    ]
    return AnswerResult(status="answered", answer=generated.answer.strip(), citations=citations)


async def answer_question(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    question: str,
    embedder: Embedder,
    generator: AnswerGenerator,
    confidence_threshold: float = 0.55,
) -> AnswerResult:
    """Retrieve bounded workspace evidence, then require valid citations or abstain."""
    chunks = await retrieve_chunks(
        session,
        workspace_id=workspace_id,
        question=question,
        embedder=embedder,
    )
    chunks = [chunk for chunk in chunks if chunk.similarity >= confidence_threshold]
    if not chunks:
        return AnswerResult(status="insufficient_evidence", answer="", citations=[])

    contexts = [
        AnswerContext(citation_id=f"C{index}", chunk=chunk) for index, chunk in enumerate(chunks, 1)
    ]
    try:
        generated = await generator.generate(question, contexts)
    except AnswerProviderError:
        raise ServiceUnavailableError("Answer generation is temporarily unavailable.") from None
    return _answer_result(generated, contexts)
