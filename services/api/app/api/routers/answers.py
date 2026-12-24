"""Workspace member question answering routes."""

from fastapi import APIRouter, Depends

from app.api.deps import LimitersDep, SessionDep, SettingsDep, WorkspaceAccessDep, verify_csrf
from app.core.db import bind_workspace
from app.models.answer_event import AnswerEvent
from app.schemas.answer import AnswerIn, AnswerOut, CitationOut
from app.services import answers as answer_service
from app.services import workspaces as workspace_service
from app.services.embeddings import get_embedder

router = APIRouter(prefix="/workspaces", tags=["answers"], dependencies=[Depends(verify_csrf)])


@router.post(
    "/{workspace_id}/answers",
    response_model=AnswerOut,
)
async def answer_workspace_question(
    request: AnswerIn,
    access: WorkspaceAccessDep,
    session: SessionDep,
    settings: SettingsDep,
    limiters: LimitersDep,
) -> AnswerOut:
    limiters.answers.check(str(access.user.id))
    if settings.answer_provider == "gemini":
        answer_api_key = settings.gemini_api_key.get_secret_value()
        answer_model = settings.gemini_model
    else:
        answer_api_key = settings.anthropic_api_key.get_secret_value()
        answer_model = settings.anthropic_model
    generator = answer_service.get_answer_generator(
        settings.answer_provider, answer_api_key, answer_model
    )
    workspace = await workspace_service.get_workspace(session, access.workspace_id)
    result = await answer_service.answer_question(
        session,
        workspace_id=access.workspace_id,
        question=request.question,
        embedder=get_embedder(
            settings.embedding_provider,
            settings.openai_api_key.get_secret_value(),
        ),
        generator=generator,
        confidence_threshold=workspace.confidence_threshold,
    )
    # Keep analytics useful while avoiding retention of customer question text.
    await bind_workspace(session, access.workspace_id)
    session.add(
        AnswerEvent(
            workspace_id=access.workspace_id,
            outcome=result.status,
            citation_count=len(result.citations),
        )
    )
    await session.commit()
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
