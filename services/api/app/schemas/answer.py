import uuid
from typing import Literal

from pydantic import BaseModel, Field

MAX_QUESTION_LENGTH = 2_000


class AnswerIn(BaseModel):
    question: str = Field(min_length=3, max_length=MAX_QUESTION_LENGTH)


class CitationOut(BaseModel):
    document_id: uuid.UUID
    filename: str
    chunk_index: int
    excerpt: str


class AnswerOut(BaseModel):
    status: Literal["answered", "insufficient_evidence"]
    answer: str
    citations: list[CitationOut]
    handoff_required: bool
