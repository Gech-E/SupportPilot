from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import SessionDep, WorkspaceAccessDep
from app.schemas.analytics import WorkspaceAnalyticsOut
from app.services.analytics import workspace_answer_analytics

router = APIRouter(prefix="/workspaces", tags=["analytics"])


@router.get("/{workspace_id}/analytics", response_model=WorkspaceAnalyticsOut)
async def read_workspace_analytics(
    access: WorkspaceAccessDep,
    session: SessionDep,
    days: Annotated[int, Query(ge=7, le=90)] = 30,
) -> WorkspaceAnalyticsOut:
    result = await workspace_answer_analytics(session, workspace_id=access.workspace_id, days=days)
    return WorkspaceAnalyticsOut.model_validate(result)
