"""A learner's languages, paths and placement test (Phase 7: §19, §20, §22, §26, DEC-009,
DEC-012, DEC-027, DEC-070).

Every language has its own level: the school's starting level (§24), the placement test or
"complete beginner" (A1). The test is adaptive: one block of items per level, starting at A2,
items and keys from the versioned bank on the server. A level found by the test replaces an
empty level at once; a level that already exists changes only when the learner accepts it
(§21: never changed without the learner's control)."""

import random
import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator
from sqlalchemy import and_, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.authz import Principal
from app.core.clock import utcnow
from app.core.errors import AppError, not_found
from app.core.ids import uuid7
from app.core.rate_limit import hit
from app.domain import placement as rule
from app.domain.exercises import ExerciseSpecError
from app.domain.presentation import grade_learner, present
from app.modules.content.models import ContentScope, Course, PublicationStatus
from app.modules.identity.schemas import StrictModel
from app.modules.learning import placement_bank as bank
from app.modules.learning.models import (
    LearnerLanguage,
    LevelSource,
    PlacementSession,
    PlacementStatus,
)
from app.modules.organization.models import (
    ClassEnrollment,
    ClassStatus,
    EnrollmentStatus,
    SchoolClass,
)
from app.modules.platform.models import Language
from app.modules.platform.settings_store import load_pedagogy_settings
from app.modules.progress.models import LevelProposal, ProposalStatus

PLACEMENT_STARTS_PER_DAY = 10

SchoolPath = Literal["school", "library", "unavailable"]


# --- schemas -------------------------------------------------------------------------------


class OpenPlacement(BaseModel):
    id: uuid.UUID
    status: PlacementStatus
    result_level: str | None


class LearnerLanguageOut(BaseModel):
    language_code: str
    name_fr: str
    level: str | None
    level_source: LevelSource | None
    path_school_enabled: bool
    path_communication_enabled: bool
    # Where Parcours 1 comes from: the learner's classes, the platform library at their level
    # (autonomous learner, DEC-009), or nowhere yet ("indisponible pour le moment").
    school_path: SchoolPath
    library_course_count: int
    managed_by_school: bool  # taught in one of the learner's active classes
    archived: bool
    started_at: datetime
    # A finished test whose level the learner has not accepted yet, or a test in progress.
    placement: OpenPlacement | None


class AvailableLanguage(BaseModel):
    code: str
    name_fr: str
    native_name: str


class LanguagesOut(BaseModel):
    languages: list[LearnerLanguageOut]
    available: list[AvailableLanguage]
    # No active language with a level yet: the dashboard sends the learner to onboarding.
    needs_onboarding: bool


class LanguageIn(StrictModel):
    language_code: str = Field(min_length=2, max_length=8)
    path_school_enabled: bool = True
    path_communication_enabled: bool = True

    @model_validator(mode="after")
    def _one_path(self) -> "LanguageIn":
        if not (self.path_school_enabled or self.path_communication_enabled):
            raise ValueError("at_least_one_path")
        return self


class LanguagePatch(StrictModel):
    path_school_enabled: bool | None = None
    path_communication_enabled: bool | None = None

    @model_validator(mode="after")
    def _not_empty(self) -> "LanguagePatch":
        if not self.model_fields_set:
            raise ValueError("no_change")
        return self


class PlacementStart(StrictModel):
    mode: Literal["test", "complete_beginner"]


class PlacementItemOut(BaseModel):
    key: str
    type: str
    skill: str
    prompt: dict[str, Any]


class PlacementResult(BaseModel):
    level: str
    applied: bool  # False: the learner already has a level and must accept this one
    current_level: str | None


class PlacementOut(BaseModel):
    id: uuid.UUID | None  # None for "complete beginner" (no test)
    language_code: str
    status: PlacementStatus
    block_number: int  # 1-based number of the block being served
    max_blocks: int
    items: list[PlacementItemOut]
    result: PlacementResult | None


class PlacementAnswer(StrictModel):
    key: str = Field(min_length=1, max_length=40)
    answer: Any


class PlacementAnswersIn(StrictModel):
    answers: list[PlacementAnswer] = Field(min_length=1, max_length=rule.BLOCK_SIZE)


# --- languages -----------------------------------------------------------------------------


async def _active_languages(session: AsyncSession) -> dict[str, Language]:
    rows = await session.scalars(select(Language).where(Language.is_active.is_(True)))
    # Only languages the placement bank covers can be started (en, de at launch).
    return {lang.code: lang for lang in rows.all() if lang.code in bank.languages()}


async def _school_languages(session: AsyncSession, principal: Principal) -> set[str]:
    if not principal.student_school_ids:
        return set()
    rows = await session.scalars(
        select(SchoolClass.language_code)
        .join(ClassEnrollment, ClassEnrollment.class_id == SchoolClass.id)
        .where(
            ClassEnrollment.user_id == principal.user_id,
            ClassEnrollment.status == EnrollmentStatus.ACTIVE,
            SchoolClass.status == ClassStatus.ACTIVE,
            SchoolClass.school_id.in_(principal.student_school_ids),
        )
    )
    return set(rows.all())


async def _library_counts(session: AsyncSession, rows: list[LearnerLanguage]) -> dict[str, int]:
    pairs = [(r.language_code, r.level) for r in rows if r.level and r.archived_at is None]
    if not pairs:
        return {}
    counts: dict[str, int] = {}
    for language, level in pairs:
        counts[language] = int(
            await session.scalar(
                select(func.count())
                .select_from(Course)
                .where(
                    Course.scope == ContentScope.GLOBAL,
                    Course.status == PublicationStatus.PUBLISHED,
                    Course.language_code == language,
                    Course.cefr_level == level,
                )
            )
            or 0
        )
    return counts


async def _open_placements(
    session: AsyncSession, principal: Principal
) -> dict[str, PlacementSession]:
    """Per language: the test in progress, else the latest finished test not yet accepted."""
    rows = await session.scalars(
        select(PlacementSession)
        .where(
            PlacementSession.user_id == principal.user_id,
            (PlacementSession.status == PlacementStatus.IN_PROGRESS)
            | and_(
                PlacementSession.status == PlacementStatus.COMPLETED,
                PlacementSession.applied.is_(False),
            ),
        )
        .order_by(PlacementSession.started_at)
    )
    found: dict[str, PlacementSession] = {}
    for row in rows.all():
        current = found.get(row.language_code)
        if current is None or current.status != PlacementStatus.IN_PROGRESS:
            found[row.language_code] = row
    return found


async def list_languages(session: AsyncSession, principal: Principal) -> LanguagesOut:
    rows = list(
        (
            await session.scalars(
                select(LearnerLanguage)
                .where(LearnerLanguage.user_id == principal.user_id)
                .order_by(LearnerLanguage.started_at, LearnerLanguage.language_code)
            )
        ).all()
    )
    active = await _active_languages(session)
    names = {lang.code: lang.name_fr for lang in (await session.scalars(select(Language))).all()}
    school = await _school_languages(session, principal)
    library = await _library_counts(session, rows)
    placements = await _open_placements(session, principal)
    out = []
    for row in rows:
        count = library.get(row.language_code, 0)
        if row.language_code in school:
            path: SchoolPath = "school"
        elif not principal.student_school_ids and count > 0:
            path = "library"
        else:
            path = "unavailable"
        placement = placements.get(row.language_code)
        out.append(
            LearnerLanguageOut(
                language_code=row.language_code,
                name_fr=names.get(row.language_code, row.language_code),
                level=row.level,
                level_source=row.level_source,
                path_school_enabled=row.path_school_enabled,
                path_communication_enabled=row.path_communication_enabled,
                school_path=path,
                library_course_count=count,
                managed_by_school=row.language_code in school,
                archived=row.archived_at is not None,
                started_at=row.started_at,
                placement=(
                    OpenPlacement(
                        id=placement.id,
                        status=placement.status,
                        result_level=placement.result_level,
                    )
                    if placement is not None
                    else None
                ),
            )
        )
    taken = {row.language_code for row in rows if row.archived_at is None}
    return LanguagesOut(
        languages=out,
        available=[
            AvailableLanguage(code=lang.code, name_fr=lang.name_fr, native_name=lang.native_name)
            for code, lang in sorted(active.items())
            if code not in taken
        ],
        needs_onboarding=not any(r.level and r.archived_at is None for r in rows),
    )


async def _row(session: AsyncSession, principal: Principal, code: str) -> LearnerLanguage:
    row = await session.scalar(
        select(LearnerLanguage).where(
            LearnerLanguage.user_id == principal.user_id, LearnerLanguage.language_code == code
        )
    )
    if row is None:
        raise not_found()
    return row


async def _one(session: AsyncSession, principal: Principal, code: str) -> LearnerLanguageOut:
    for item in (await list_languages(session, principal)).languages:
        if item.language_code == code:
            return item
    raise not_found()


async def add_language(
    session: AsyncSession, principal: Principal, body: LanguageIn
) -> LearnerLanguageOut:
    """§22: several languages at once. Adding a stopped language resumes it (level kept)."""
    if body.language_code not in await _active_languages(session):
        raise AppError(
            422,
            "language_unavailable",
            "Cette langue n'est pas proposée pour le moment.",
            errors=[{"field": "language_code", "code": "language_unavailable", "message": ""}],
        )
    row = await session.scalar(
        select(LearnerLanguage).where(
            LearnerLanguage.user_id == principal.user_id,
            LearnerLanguage.language_code == body.language_code,
        )
    )
    if row is not None and row.archived_at is None:
        raise AppError(409, "language_exists", "Vous apprenez déjà cette langue.")
    if row is None:
        row = LearnerLanguage(
            id=uuid7(),
            user_id=principal.user_id,
            language_code=body.language_code,
            level=None,
            level_source=None,
        )
        session.add(row)
    row.archived_at = None
    row.path_school_enabled = body.path_school_enabled
    row.path_communication_enabled = body.path_communication_enabled
    await session.flush()
    return await _one(session, principal, body.language_code)


async def update_language(
    session: AsyncSession, principal: Principal, code: str, body: LanguagePatch
) -> LearnerLanguageOut:
    row = await _row(session, principal, code)
    if row.archived_at is not None:
        raise not_found()
    school = body.path_school_enabled if body.path_school_enabled is not None else None
    talk = body.path_communication_enabled
    new_school = row.path_school_enabled if school is None else school
    new_talk = row.path_communication_enabled if talk is None else talk
    if not (new_school or new_talk):
        raise AppError(
            422,
            "validation_error",
            "Gardez au moins un parcours actif pour cette langue.",
            errors=[{"field": "paths", "code": "at_least_one_path", "message": ""}],
        )
    row.path_school_enabled = new_school
    row.path_communication_enabled = new_talk
    await session.flush()
    return await _one(session, principal, code)


async def archive_language(session: AsyncSession, principal: Principal, code: str) -> None:
    """Stop learning a language: history kept (§22). A language taught in one of the
    learner's classes is the school's to manage."""
    row = await _row(session, principal, code)
    if row.archived_at is not None:
        raise not_found()
    if code in await _school_languages(session, principal):
        raise AppError(
            409,
            "managed_by_school",
            "Cette langue est enseignée dans votre classe : votre école la gère.",
        )
    row.archived_at = utcnow()
    for open_test in (await _open_placements(session, principal)).values():
        if open_test.language_code == code and open_test.status == PlacementStatus.IN_PROGRESS:
            open_test.status = PlacementStatus.ABANDONED
            open_test.finished_at = utcnow()


# --- placement test ------------------------------------------------------------------------


def _items_out(keys: list[str], session_id: uuid.UUID, block: int) -> list[PlacementItemOut]:
    # Seeded per session and block: a reload serves the same order.
    rng = random.Random(f"{session_id}:{block}")  # noqa: S311 - presentation order only
    out = []
    for key in keys:
        item = bank.item(key)
        if item is None:  # the bank changed under an open session: skip the stale key
            continue
        out.append(
            PlacementItemOut(
                key=item.key,
                type=item.type,
                skill=item.skill,
                prompt=present(item.type, item.prompt, rng),
            )
        )
    return out


def _out(row: PlacementSession, current_level: str | None) -> PlacementOut:
    block = len(row.results) + (1 if row.status == PlacementStatus.IN_PROGRESS else 0)
    result = None
    if row.status == PlacementStatus.COMPLETED and row.result_level:
        result = PlacementResult(
            level=row.result_level, applied=row.applied, current_level=current_level
        )
    return PlacementOut(
        id=row.id,
        language_code=row.language_code,
        status=row.status,
        block_number=max(block, 1),
        max_blocks=len(rule.LEVELS),
        items=(
            _items_out(row.block_keys, row.id, block)
            if row.status == PlacementStatus.IN_PROGRESS
            else []
        ),
        result=result,
    )


def _keys(language: str, level: str) -> list[str]:
    return [item.key for item in bank.items_for(language, level)][: rule.BLOCK_SIZE]


async def start_placement(
    session: AsyncSession, principal: Principal, code: str, body: PlacementStart
) -> tuple[PlacementOut, bool]:
    """Returns (state, created). "Complete beginner" skips the test: A1 at once (§20)."""
    row = await _row(session, principal, code)
    if row.archived_at is not None:
        raise not_found()
    if body.mode == "complete_beginner":
        if row.level is not None:
            raise AppError(
                409,
                "level_already_set",
                "Votre niveau est déjà défini : passez le test pour le réévaluer.",
            )
        row.level = "A1"
        row.level_source = LevelSource.COMPLETE_BEGINNER
        row.placement_note = "Débutant complet (A1), sans test"
        await session.flush()
        return (
            PlacementOut(
                id=None,
                language_code=code,
                status=PlacementStatus.COMPLETED,
                block_number=1,
                max_blocks=len(rule.LEVELS),
                items=[],
                result=PlacementResult(level="A1", applied=True, current_level="A1"),
            ),
            True,
        )
    open_test = await session.scalar(
        select(PlacementSession).where(
            PlacementSession.user_id == principal.user_id,
            PlacementSession.language_code == code,
            PlacementSession.status == PlacementStatus.IN_PROGRESS,
        )
    )
    if open_test is not None:  # resume: same block, same items
        return _out(open_test, row.level), False
    await hit(
        "placement_start",
        str(principal.user_id),
        limit=PLACEMENT_STARTS_PER_DAY,
        window_seconds=86400,
    )
    test = PlacementSession(
        id=uuid7(),
        user_id=principal.user_id,
        language_code=code,
        status=PlacementStatus.IN_PROGRESS,
        bank_version=bank.BANK_VERSION,
        current_level=rule.START,
        block_keys=_keys(code, rule.START),
        results={},
        answers=[],
        applied=False,
    )
    session.add(test)
    await session.flush()
    return _out(test, row.level), True


async def _session_of(
    session: AsyncSession, principal: Principal, session_id: uuid.UUID
) -> PlacementSession:
    row = await session.get(PlacementSession, session_id)
    if row is None or row.user_id != principal.user_id:
        raise not_found()
    return row


async def get_placement(
    session: AsyncSession, principal: Principal, session_id: uuid.UUID
) -> PlacementOut:
    test = await _session_of(session, principal, session_id)
    language = await _row(session, principal, test.language_code)
    return _out(test, language.level)


def _closed() -> AppError:
    return AppError(409, "placement_closed", "Ce test est terminé.")


async def answer_block(
    session: AsyncSession, principal: Principal, session_id: uuid.UUID, body: PlacementAnswersIn
) -> PlacementOut:
    """Grade the whole block on the server, then move up, down, or stop (domain rule)."""
    test = await _session_of(session, principal, session_id)
    if test.status != PlacementStatus.IN_PROGRESS:
        raise _closed()
    language = await _row(session, principal, test.language_code)
    given = {a.key: a.answer for a in body.answers}
    if len(given) != len(body.answers) or not set(given) <= set(test.block_keys):
        raise AppError(
            422,
            "validation_error",
            "Les réponses ne correspondent pas aux questions de ce bloc.",
            errors=[{"field": "answers", "code": "unknown_item", "message": ""}],
        )
    correct = 0
    graded = []
    for key in test.block_keys:
        item = bank.item(key)
        if item is None:
            continue
        response = given.get(key)  # unanswered = wrong
        try:
            grade = (
                grade_learner(item.type, item.prompt, item.answer_key, response)
                if response is not None
                else None
            )
        except ExerciseSpecError:  # a malformed answer counts as wrong
            grade = None
        ok = grade is not None and grade.correct
        correct += 1 if ok else 0
        graded.append({"key": key, "level": test.current_level, "correct": ok})
    total = len(graded) or 1
    ratio = correct / total
    settings = await load_pedagogy_settings(session)
    step = rule.after_block(
        dict(test.results),
        test.current_level,
        ratio,
        up=settings.placement_up_threshold / 100,
        down=settings.placement_down_threshold / 100,
    )
    test.results = {**test.results, test.current_level: ratio}
    test.answers = [*test.answers, *graded]
    if step.next_level is not None:
        test.current_level = step.next_level
        test.block_keys = _keys(test.language_code, step.next_level)
    else:
        assert step.result is not None
        test.status = PlacementStatus.COMPLETED
        test.result_level = step.result
        test.block_keys = []
        test.finished_at = utcnow()
        if language.level is None:  # first level: applied at once (§26)
            _apply(language, test)
        elif language.level == test.result_level:  # confirmed: nothing to accept
            test.applied = True
    await session.flush()
    return _out(test, language.level)


async def expire_outdated_proposals(
    session: AsyncSession, user_id: uuid.UUID, language: LearnerLanguage
) -> None:
    """A level change makes the pending proposals made from another level obsolete (KI-027):
    they expire here, when the level changes, never when they are read."""
    await session.execute(
        update(LevelProposal)
        .where(
            LevelProposal.user_id == user_id,
            LevelProposal.language_code == language.language_code,
            LevelProposal.status == ProposalStatus.PENDING,
            LevelProposal.from_level != language.level,
        )
        .values(status=ProposalStatus.EXPIRED, decided_at=utcnow())
    )


def _apply(language: LearnerLanguage, test: PlacementSession) -> None:
    assert test.result_level is not None
    language.level = test.result_level
    language.level_source = LevelSource.PLACEMENT
    language.placement_note = f"Test de niveau du {utcnow():%d/%m/%Y} : {test.result_level}"
    test.applied = True


async def abandon_placement(
    session: AsyncSession, principal: Principal, session_id: uuid.UUID
) -> None:
    test = await _session_of(session, principal, session_id)
    if test.status != PlacementStatus.IN_PROGRESS:
        raise _closed()
    test.status = PlacementStatus.ABANDONED
    test.finished_at = utcnow()


async def accept_placement(
    session: AsyncSession, principal: Principal, session_id: uuid.UUID
) -> LearnerLanguageOut:
    """The learner accepts the level found by a new test (their level already existed)."""
    test = await _session_of(session, principal, session_id)
    if test.status != PlacementStatus.COMPLETED or test.applied:
        raise AppError(409, "nothing_to_accept", "Aucun résultat en attente pour ce test.")
    language = await _row(session, principal, test.language_code)
    if language.archived_at is not None:
        raise not_found()
    _apply(language, test)
    await expire_outdated_proposals(session, principal.user_id, language)
    await session.flush()
    return await _one(session, principal, test.language_code)
