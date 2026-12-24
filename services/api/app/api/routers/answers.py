"""Workspace member question answering routes."""

from fastapi import APIRouter, Depends

from app.api.deps import LimitersDep, SessionDep, SettingsDep, WorkspaceAccessDep, verify_csrf
from app.schemas.answer import AnswerIn, AnswerOut, CitationOut
from app.services import answers as answer_service
from app.services.embeddings import get_embedder

router = APIRouter(prefix="/workspaces", tags=["answers"], dependencies=[Depends(verify_csrf)])
ANSWER_REQUEST_MAX_BYTES = 16 * 1024


@router.post(
    "/{workspace_id}/answers",
    response_model=AnswerOut,
    max_body_size=ANSWER_REQUEST_MAX_BYTES,
)
async def answer_workspace_question(
    request: AnswerIn,
    access: WorkspaceAccessDep,
    session: SessionDep,
    settings: SettingsDep,
    limiters: LimitersDep,
) -> AnswerOut:
    limiters.answers.check(str(access.user.id))
    generator = answer_service.get_answer_generator(
        settings.answer_provider,
        settings.anthropic_api_key.get_secret_value(),
        settings.anthropic_model,
    )
    result = await answer_service.answer_question(
        session,
        workspace_id=access.workspace_id,
        question=request.question,
        embedder=get_embedder(
            settings.embedding_provider,
            settings.openai_api_key.get_secret_value(),
        ),
        generator=generator,
    )
    citations = [
        CitationOut(
            document_id=citation.document_id,
            filename=citation.filename,
            chunk_index=citation.chunk_index,
            excerpt=citation.excerpt,
        )
        for citation in result.citations
    ]
    return AnswerOut(
        status=result.status,
        answer=result.answer,
        citations=citations,
        handoff_required=result.status == "insufficient_evidence",
    )
