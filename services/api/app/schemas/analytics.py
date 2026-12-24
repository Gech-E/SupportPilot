import datetime

from pydantic import BaseModel


class DailyAnswerStats(BaseModel):
    date: datetime.date
    answered: int
    handoffs: int


class WorkspaceAnalyticsOut(BaseModel):
    days: int
    total_questions: int
    answered: int
    handoffs: int
    answer_rate: float
    daily: list[DailyAnswerStats]
