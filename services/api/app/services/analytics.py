"""Workspace-scoped answer activity summaries."""

import datetime
import uuid

from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.answer_event import AnswerEvent


async def workspace_answer_analytics(
    session: AsyncSession, *, workspace_id: uuid.UUID, days: int
) -> dict[str, object]:
    """Summarize recorded answer outcomes without retaining or returning question content."""
    cutoff = datetime.datetime.now(datetime.UTC) - datetime.timedelta(days=days)
    answered_expr = case((AnswerEvent.outcome == "answered", 1), else_=0)
    handoff_expr = case((AnswerEvent.outcome == "insufficient_evidence", 1), else_=0)
    total, answered, handoffs = (
        await session.execute(
            select(
                func.count(AnswerEvent.id),
                func.coalesce(func.sum(answered_expr), 0),
                func.coalesce(func.sum(handoff_expr), 0),
            ).where(AnswerEvent.workspace_id == workspace_id, AnswerEvent.created_at >= cutoff)
        )
    ).one()
    daily_rows = (
        await session.execute(
            select(
                func.date(AnswerEvent.created_at),
                func.coalesce(func.sum(answered_expr), 0),
                func.coalesce(func.sum(handoff_expr), 0),
            )
            .where(AnswerEvent.workspace_id == workspace_id, AnswerEvent.created_at >= cutoff)
            .group_by(func.date(AnswerEvent.created_at))
            .order_by(func.date(AnswerEvent.created_at))
        )
    ).all()
    total_count, answered_count, handoff_count = int(total), int(answered), int(handoffs)
    return {
        "days": days,
        "total_questions": total_count,
        "answered": answered_count,
        "handoffs": handoff_count,
        "answer_rate": answered_count / total_count if total_count else 0,
        "daily": [
            {"date": day, "answered": int(day_answered), "handoffs": int(day_handoffs)}
            for day, day_answered, day_handoffs in daily_rows
        ],
    }
