"""The learner's home dashboard (REQ-GEN-007, REQ-PROG-009, §45): for each language, what to
learn next (next lesson), what is at risk of being forgotten, what to review today and how to
use it (a recommended communication situation). Owner data only; everything is computed by the
backend from the same services as the dedicated pages, so the figures always agree."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.authz import Principal
from app.core.clock import utcnow
from app.domain.srs import Status, recompute_status
from app.modules.communication import service as communication
from app.modules.content import learner as content
from app.modules.memory import engine
from app.modules.memory import service as memory
from app.modules.memory.models import NotionStatus
from app.modules.progress.overview import _languages

AT_RISK_SHOWN = 5
COURSES_SCANNED = 10


class NextLesson(BaseModel):
    course_id: uuid.UUID
    course_title: str
    lesson_id: uuid.UUID
    title: str
    status: content.LessonState
    estimated_minutes: int | None


class AtRiskNotion(BaseModel):
    learner_notion_id: uuid.UUID
    front: str
    status: NotionStatus
    due_at: datetime | None
    reason: Literal["fragile", "overdue"]


class DashboardLanguage(BaseModel):
    language_code: str
    name_fr: str
    level: str | None
    next_lesson: NextLesson | None
    due_today: int
    new_today: int
    at_risk_count: int
    at_risk: list[AtRiskNotion]
    path_communication_enabled: bool
    recommendation: communication.RecommendationOut | None


class DashboardOut(BaseModel):
    languages: list[DashboardLanguage]


# Lessons to resume come first, then the first one open that is not done yet.
_PRIORITY: dict[str, int] = {"needs_reinforcement": 0, "in_progress": 1, "available": 2}


async def _next_lesson(session: AsyncSession, principal: Principal, code: str) -> NextLesson | None:
    best: tuple[int, int, NextLesson] | None = None
    courses = await content.list_courses(session, principal, language=code)
    for rank, course in enumerate(courses[:COURSES_SCANNED]):
        if course.lesson_count and course.progress_pct >= 100:
            continue
        detail = await content.get_course(session, principal, course.id)
        for lesson in detail.lessons:
            priority = _PRIORITY.get(lesson.status)
            if priority is None or not lesson.unlocked:
                continue
            candidate = NextLesson(
                course_id=course.id,
                course_title=course.title,
                lesson_id=lesson.id,
                title=lesson.title,
                status=lesson.status,
                estimated_minutes=lesson.estimated_minutes,
            )
            if best is None or (priority, rank) < best[:2]:
                best = (priority, rank, candidate)
            break  # the first open lesson of a course is the one to do next in it
    return best[2] if best else None


async def _at_risk(
    session: AsyncSession, principal: Principal, code: str, now: datetime
) -> list[AtRiskNotion]:
    config = await engine.srs_config(session)
    items: list[AtRiskNotion] = []
    for row, notion in await memory._rows(session, principal, code):
        if row.suspended_at is not None:
            continue
        state = recompute_status(engine.card_state(row), now, config)
        if state.status is Status.FRAGILE:
            reason: Literal["fragile", "overdue"] = "fragile"
        elif state.status is not Status.NEW and row.due_at is not None and row.due_at < now:
            reason = "overdue"
        else:
            continue
        items.append(
            AtRiskNotion(
                learner_notion_id=row.id,
                front=notion.front,
                status=NotionStatus(state.status.value),
                due_at=row.due_at,
                reason=reason,
            )
        )
    # Fragile first, then the longest overdue.
    items.sort(key=lambda i: (i.reason != "fragile", i.due_at or now))
    return items


async def dashboard(session: AsyncSession, principal: Principal) -> DashboardOut:
    now = utcnow()
    out: list[DashboardLanguage] = []
    for language, name in await _languages(session, principal.user_id):
        code = language.language_code
        due = await memory.due(session, principal, code, limit=1)
        risky = await _at_risk(session, principal, code, now)
        recommendation = None
        if language.level and language.path_communication_enabled:
            level = communication.conversation_level(language)
            recommendation = await communication.recommendation(
                session, principal.user_id, code, level, now
            )
        out.append(
            DashboardLanguage(
                language_code=code,
                name_fr=name,
                level=language.level,
                next_lesson=await _next_lesson(session, principal, code),
                due_today=due.due_count,
                new_today=due.new_count,
                at_risk_count=len(risky),
                at_risk=risky[:AT_RISK_SHOWN],
                path_communication_enabled=language.path_communication_enabled,
                recommendation=recommendation,
            )
        )
    return DashboardOut(languages=out)
