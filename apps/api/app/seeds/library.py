"""Demo courses of the platform library (DEC-003: starts nearly empty, with a few demo courses in
English and German). Autonomous learners follow them at their level (DEC-009). Written by the
CTO for demonstration: to be reviewed by a language teacher before any real use."""

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import utcnow
from app.core.ids import uuid7
from app.domain.exercises import validate_exercise
from app.modules.content.models import (
    BlockKind,
    ContentScope,
    Course,
    Exercise,
    ExerciseNotion,
    ExerciseOrigin,
    ExerciseType,
    ExerciseUsage,
    Lesson,
    LessonBlock,
    Notion,
    NotionKind,
    PublicationStatus,
    ReviewStatus,
    Skill,
)
from app.modules.content.notions import normalized_key
from app.modules.identity.models import User

Ex = tuple[str, str, str, dict[str, Any], dict[str, Any]]  # usage, type, skill, prompt, key


def _mcq(usage: str, question: str, options: list[str], correct: int, why: str) -> Ex:
    return (
        usage,
        "mcq",
        "grammar",
        {"question": question, "options": options},
        {"correct_index": correct, "explanation": why},
    )


def _fill(usage: str, text: str, answer: str, hint: str, why: str) -> Ex:
    return (
        usage,
        "fill_blank",
        "grammar",
        {"text": text, "hint": hint},
        {"answers": [[answer]], "explanation": why},
    )


COURSES: list[dict[str, Any]] = [
    {
        "language": "de",
        "level": "A1",
        "title": "Sich vorstellen — se présenter",
        "description": "Dire son nom, son origine et son âge en allemand.",
        "lessons": [
            {
                "title": "Ich heiße … — je m'appelle …",
                "objective": "Se présenter avec heißen, sein et kommen.",
                "notions": [
                    (
                        "grammar_rule",
                        "heißen : ich heiße, du heißt",
                        "s'appeler : ich heiße, du heißt, er/sie heißt",
                        "Ich heiße Amel.",
                    ),
                    (
                        "grammar_rule",
                        "sein : ich bin, du bist",
                        "être : ich bin, du bist, er/sie ist",
                        "Ich bin 16 Jahre alt.",
                    ),
                    (
                        "grammar_rule",
                        "kommen : ich komme, du kommst",
                        "venir : ich komme, du kommst, er/sie kommt",
                        "Ich komme aus Algerien.",
                    ),
                ],
                "links": [[0], [2], [1], [2]],
                "text": (
                    "Pour se présenter : « Ich heiße Amel » (je m'appelle Amel), « Ich bin "
                    "16 Jahre alt » (j'ai 16 ans), « Ich komme aus Algerien » (je viens "
                    "d'Algérie). Le verbe se conjugue avec le sujet : ich heiße, du heißt, "
                    "er/sie heißt ; ich bin, du bist, er/sie ist."
                ),
                "exercises": [
                    _fill(
                        "practice", "Ich ___ Amel.", "heiße", "(heißen)", "ich → -e : ich heiße."
                    ),
                    _fill("practice", "Du ___ aus Oran.", "kommst", "(kommen)", "du → -st."),
                    _mcq(
                        "assessment",
                        "Complétez : Ich ___ 16 Jahre alt.",
                        ["bin", "bist", "ist"],
                        0,
                        "sein : ich bin.",
                    ),
                    _mcq(
                        "assessment",
                        "Complétez : Woher ___ du?",
                        ["komme", "kommst", "kommt"],
                        1,
                        "du kommst.",
                    ),
                ],
            },
            {
                "title": "Fragen stellen — poser des questions",
                "objective": "Demander le nom, l'origine et l'âge de quelqu'un.",
                "notions": [
                    (
                        "expression",
                        "Wie heißt du?",
                        "Comment t'appelles-tu ?",
                        "Wie heißt du? — Ich heiße Yanis.",
                    ),
                    (
                        "expression",
                        "Woher kommst du?",
                        "D'où viens-tu ?",
                        "Woher kommst du? — Aus Oran.",
                    ),
                    (
                        "expression",
                        "Wie alt bist du?",
                        "Quel âge as-tu ?",
                        "Wie alt bist du? — Ich bin 17.",
                    ),
                ],
                "links": [[0], [2], [1]],
                "text": (
                    "Les questions commencent par un mot interrogatif suivi du verbe : « Wie "
                    "heißt du? », « Woher kommst du? », « Wie alt bist du? »."
                ),
                "exercises": [
                    _fill("practice", "Wie ___ du?", "heißt", "(heißen)", "du heißt."),
                    _mcq(
                        "assessment",
                        "Pour demander l'âge, on dit :",
                        ["Wie alt bist du?", "Woher bist du?", "Wie heißt du?"],
                        0,
                        "alt = âgé.",
                    ),
                    _mcq(
                        "assessment",
                        "« Woher kommst du? » signifie :",
                        ["D'où viens-tu ?", "Où vas-tu ?", "Comment vas-tu ?"],
                        0,
                        "woher = d'où.",
                    ),
                ],
            },
        ],
    },
    {
        "language": "en",
        "level": "A2",
        "title": "Daily routines",
        "description": "Parler de ses habitudes au présent simple.",
        "lessons": [
            {
                "title": "Present simple: habits",
                "objective": "Utiliser le présent simple pour les habitudes (he/she/it + -s).",
                "notions": [
                    (
                        "grammar_rule",
                        "he / she / it + -s",
                        "Présent simple : à la 3e personne du singulier, le verbe prend -s.",
                        "She walks to school.",
                    ),
                    (
                        "grammar_rule",
                        "Does + sujet + verbe ?",
                        "Question au présent simple avec he / she / it.",
                        "Does she like coffee?",
                    ),
                    (
                        "expression",
                        "have breakfast",
                        "prendre le petit-déjeuner",
                        "They have breakfast at 7.",
                    ),
                ],
                "links": [[0], [2], [0], [1]],
                "text": (
                    "We use the present simple for habits: « I get up at seven », « She "
                    "walks to school ». With he, she and it the verb takes -s: he plays, she "
                    "watches. Questions and negatives use do/does: « Does he work? », « I "
                    "don't drive »."
                ),
                "exercises": [
                    _fill(
                        "practice", "She ___ to school every day.", "walks", "(walk)", "she → -s."
                    ),
                    _fill("practice", "They ___ breakfast at 7.", "have", "(have)", "they have."),
                    _mcq(
                        "assessment",
                        "Complétez : He ___ football on Sundays.",
                        ["play", "plays", "playing"],
                        1,
                        "he → plays.",
                    ),
                    _mcq(
                        "assessment",
                        "Complétez : ___ she like coffee?",
                        ["Do", "Does", "Is"],
                        1,
                        "she → does.",
                    ),
                ],
            },
        ],
    },
    {
        "language": "en",
        "level": "B1",
        "title": "Travel and plans",
        "description": "Parler de ses projets de voyage avec going to et will.",
        "lessons": [
            {
                "title": "Going to for plans",
                "objective": "Exprimer une intention décidée avec be going to.",
                "notions": [
                    (
                        "grammar_rule",
                        "be going to",
                        "Projet déjà décidé.",
                        "We're going to visit Constantine next summer.",
                    ),
                    (
                        "grammar_rule",
                        "will (décision immédiate)",
                        "Décision prise au moment où l'on parle.",
                        "It's cold — I'll take a jacket.",
                    ),
                ],
                "links": [[0], [1], [0]],
                "text": (
                    "Use be going to for plans already decided: « We're going to visit "
                    "Constantine next summer ». Use will for decisions made now: « It's "
                    "cold — I'll take a jacket »."
                ),
                "exercises": [
                    _fill(
                        "practice",
                        "We ___ visit Tlemcen next week.",
                        "are going to",
                        "(be going to)",
                        "plan → are going to.",
                    ),
                    _mcq(
                        "assessment",
                        "The phone is ringing. — I ___ answer it.",
                        ["will", "am going to", "answer"],
                        0,
                        "Décision immédiate → will.",
                    ),
                    _mcq(
                        "assessment",
                        "I've booked the tickets: we ___ fly to Paris.",
                        ["will", "are going to", "go"],
                        1,
                        "Projet décidé → going to.",
                    ),
                ],
            },
        ],
    },
]


async def seed_library(session: AsyncSession, owner: User) -> int:
    """Create the demo library courses, published. Returns the number of courses."""
    now = utcnow()
    for spec in COURSES:
        course = Course(
            id=uuid7(),
            scope=ContentScope.GLOBAL,
            school_id=None,
            owner_id=owner.id,
            language_code=spec["language"],
            cefr_level=spec["level"],
            title=spec["title"],
            description=spec["description"],
            sequential_unlock=True,
            status=PublicationStatus.PUBLISHED,
            published_at=now,
        )
        session.add(course)
        await session.flush()
        for position, lesson_spec in enumerate(spec["lessons"]):
            lesson = Lesson(
                id=uuid7(),
                course_id=course.id,
                school_id=None,
                position=position,
                title=lesson_spec["title"],
                objective=lesson_spec["objective"],
                estimated_minutes=15,
                status=PublicationStatus.PUBLISHED,
            )
            session.add(lesson)
            await session.flush()
            session.add(
                LessonBlock(
                    id=uuid7(),
                    lesson_id=lesson.id,
                    school_id=None,
                    position=0,
                    kind=BlockKind.TEXT,
                    body={"text": lesson_spec["text"]},
                )
            )
            notions = []
            for kind_, front, back, example in lesson_spec["notions"]:
                notion = Notion(
                    id=uuid7(),
                    language_code=spec["language"],
                    kind=NotionKind(kind_),
                    normalized_key=normalized_key(front),
                    scope=ContentScope.GLOBAL,
                    school_id=None,
                    front=front,
                    back=back,
                    examples=[example],
                    cefr_level=spec["level"],
                    base_difficulty=2,
                    created_by=owner.id,
                )
                session.add(notion)
                notions.append(notion)
            await session.flush()
            for index, (usage, kind, skill, prompt, key) in enumerate(lesson_spec["exercises"]):
                prompt, key = validate_exercise(kind, prompt, key)
                exercise_id = uuid7()
                session.add(
                    Exercise(
                        id=exercise_id,
                        lesson_id=lesson.id,
                        school_id=None,
                        usage=ExerciseUsage(usage),
                        type=ExerciseType(kind),
                        skill=Skill(skill),
                        prompt=prompt,
                        answer_key=key,
                        origin=ExerciseOrigin.MANUAL,
                        review_status=ReviewStatus.PUBLISHED,
                        position=index,
                    )
                )
                await session.flush()
                for notion_index in lesson_spec["links"][index]:
                    session.add(
                        ExerciseNotion(
                            exercise_id=exercise_id,
                            notion_id=notions[notion_index].id,
                            school_id=None,
                        )
                    )
    await session.flush()
    return len(COURSES)
