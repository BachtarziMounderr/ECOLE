"""Parcours 1 for the learner (Phase 8): practice answers, assessment and the pass threshold,
unlocking, reinforcement, free-text correction and AI practice (mock provider), isolation."""

import uuid
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.ids import uuid7
from app.modules.content.models import BlockKind, Lesson, LessonBlock, PublicationStatus
from app.modules.identity.models import UserRole
from app.modules.learning.models import LessonProgress
from app.modules.platform.models import PlatformSetting
from tests.factories import enroll, make_class, make_user
from tests.helpers import login
from tests.integration.test_content import _course, _school, _teacher

API = "/api/v1/content"
LEARN = "/api/v1/learning"

ASSESS_MCQ = {
    "usage": "assessment",
    "type": "mcq",
    "skill": "grammar",
    "prompt": {"question": "Past of 'go'?", "options": ["goed", "went", "gone"]},
    "answer_key": {"correct_index": 1, "explanation": "go est irrégulier : went."},
}
ASSESS_ORDER = {
    "usage": "assessment",
    "type": "ordering",
    "skill": "grammar",
    "prompt": {"items": ["I", "went", "home", "yesterday"]},
    "answer_key": {"order": [0, 1, 2, 3]},
}
PRACTICE_FILL = {
    "usage": "practice",
    "type": "fill_blank",
    "skill": "grammar",
    "prompt": {"text": "She ___ to school yesterday.", "hint": "(walk)"},
    "answer_key": {"answers": [["walked"]], "explanation": "Verbe régulier : -ed."},
}
PRACTICE_MATCH = {
    "usage": "practice",
    "type": "matching",
    "skill": "vocabulary",
    "prompt": {"left": ["go", "see", "eat"], "right": ["went", "saw", "ate"]},
    "answer_key": {"pairs": [0, 1, 2]},
}
FREE_TEXT = {
    "usage": "practice",
    "type": "free_text",
    "skill": "writing",
    "prompt": {"instructions": "Racontez votre week-end.", "min_words": 5, "max_words": 80},
    "answer_key": {"criteria": ["Utilise le prétérit", "Au moins trois phrases"]},
}
LESSON_TEXT = (
    "The simple past tells about finished actions. Regular verbs take -ed: I walked to "
    "school. Irregular verbs change: I went home, she saw a film, we ate pizza yesterday."
)


@pytest.fixture(autouse=True)
def _no_queue(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake_enqueue(*_args: str) -> None:
        return None

    monkeypatch.setattr("app.modules.content.router.enqueue", fake_enqueue)


async def _exercise(client: AsyncClient, lesson_id: str, body: dict[str, Any], notion: str) -> str:
    created = await client.post(
        f"{API}/lessons/{lesson_id}/exercises", json={**body, "notion_ids": [notion]}
    )
    assert created.status_code == 201, created.text
    published = await client.post(f"{API}/exercises/{created.json()['id']}/publish")
    assert published.status_code == 200, published.text
    return str(created.json()["id"])


async def _setup(client: AsyncClient, owner_db: AsyncSession) -> dict[str, Any]:
    """École A, class B1, a learner; a course of two lessons. Lesson 1: two assessment items
    (MCQ, ordering) and three practice items (fill blank, matching, free text)."""
    school = await _school(owner_db, "École A")
    cls = await make_class(owner_db, school)
    teacher = await _teacher(owner_db, school, (cls,))
    learner = await make_user(owner_db, UserRole.STUDENT, school=school)
    await enroll(owner_db, cls, learner)
    await login(client, teacher.email)
    course = await _course(client, title="Past simple")
    notions = {}
    for front in ("go / went", "word order"):
        notions[front] = (
            await client.post(
                f"{API}/notions",
                json={"language_code": "en", "kind": "grammar_rule", "front": front, "back": "x"},
            )
        ).json()["id"]
    lessons = []
    for title in ("Past simple 1", "Past simple 2"):
        lesson = (
            await client.post(
                f"{API}/courses/{course['id']}/lessons",
                json={"title": title, "objective": "Talk about the past"},
            )
        ).json()
        await client.post(
            f"{API}/lessons/{lesson['id']}/blocks",
            json={"kind": "text", "body": {"text": LESSON_TEXT}},
        )
        lessons.append(lesson["id"])
    ids = {
        "mcq": await _exercise(client, lessons[0], ASSESS_MCQ, notions["go / went"]),
        "order": await _exercise(client, lessons[0], ASSESS_ORDER, notions["word order"]),
        "fill": await _exercise(client, lessons[0], PRACTICE_FILL, notions["go / went"]),
        "match": await _exercise(client, lessons[0], PRACTICE_MATCH, notions["go / went"]),
        "free": await _exercise(client, lessons[0], FREE_TEXT, notions["go / went"]),
        "l2": await _exercise(client, lessons[1], ASSESS_MCQ, notions["go / went"]),
    }
    assert (await client.post(f"{API}/courses/{course['id']}/publish")).status_code == 200
    assigned = await client.post(
        f"{API}/courses/{course['id']}/assignments", json={"class_id": str(cls.id)}
    )
    assert assigned.status_code == 201, assigned.text
    await login(client, learner.email)
    return {
        "school": school,
        "class": cls,
        "teacher": teacher,
        "learner": learner,
        "course": course["id"],
        "lessons": lessons,
        "ids": ids,
        "notions": notions,
    }


def _good(exercise: dict[str, Any]) -> dict[str, Any]:
    if exercise["type"] == "mcq":
        return {"choice": exercise["prompt"]["options"].index("went")}
    return {"sequence": ["I", "went", "home", "yesterday"]}


async def test_practice_answers_are_graded_by_the_server(
    client: AsyncClient, owner_db: AsyncSession
) -> None:
    s = await _setup(client, owner_db)
    lesson = (await client.get(f"{LEARN}/lessons/{s['lessons'][0]}")).json()
    # Only practice items are served before the assessment.
    assert {e["id"] for e in lesson["exercises"]} == {
        s["ids"]["fill"],
        s["ids"]["match"],
        s["ids"]["free"],
    }
    assert lesson["assessment"]["mode"] == "assessment"
    assert lesson["assessment"]["exercise_count"] == 2

    event = str(uuid.uuid4())
    url = f"{LEARN}/exercises/{s['ids']['fill']}/answer"
    wrong = await client.post(url, json={"answer": {"answers": ["walk"]}, "client_event_id": event})
    assert wrong.status_code == 200, wrong.text
    body = wrong.json()
    assert body["is_correct"] is False and body["score"] == 0
    assert body["correct_answer"] == {"answers": ["walked"]}
    assert body["explanation"] == "Verbe régulier : -ed."
    # The same event sent twice is recorded once and gives the same result.
    again = await client.post(
        url, json={"answer": {"answers": ["walked"]}, "client_event_id": event}
    )
    assert again.json()["is_correct"] is False
    right = await client.post(url, json={"answer": {"answers": [" Walked "]}})
    assert right.json()["is_correct"] is True
    count = await owner_db.scalar(
        text("SELECT count(*) FROM exercise_attempts WHERE exercise_id = :e"),
        {"e": s["ids"]["fill"]},
    )
    assert count == 2

    # Malformed answers are refused; assessment items cannot be answered one by one.
    bad = await client.post(url, json={"answer": {"choice": 1}})
    assert bad.status_code == 422 and bad.json()["code"] == "invalid_answer"
    hidden = await client.post(
        f"{LEARN}/exercises/{s['ids']['mcq']}/answer", json={"answer": {"choice": 1}}
    )
    assert hidden.status_code == 404
    # The progress shows the lesson in progress.
    lesson = (await client.get(f"{LEARN}/lessons/{s['lessons'][0]}")).json()
    assert lesson["progress"]["status"] == "in_progress"


async def test_matching_is_shuffled_and_answered_by_text(
    client: AsyncClient, owner_db: AsyncSession
) -> None:
    """KI-019: the served order reveals nothing; the answer is the text of the items."""
    s = await _setup(client, owner_db)
    seen = set()
    for _ in range(8):
        lesson = (await client.get(f"{LEARN}/lessons/{s['lessons'][0]}")).json()
        match = next(e for e in lesson["exercises"] if e["type"] == "matching")
        assert sorted(match["prompt"]["right"]) == ["ate", "saw", "went"]
        seen.add(tuple(match["prompt"]["right"]))
    assert len(seen) > 1
    answer = {"pairs": [["see", "saw"], ["eat", "ate"], ["go", "went"]]}
    result = await client.post(
        f"{LEARN}/exercises/{s['ids']['match']}/answer", json={"answer": answer}
    )
    assert result.json()["is_correct"] is True
    positions = await client.post(
        f"{LEARN}/exercises/{s['ids']['match']}/answer", json={"answer": {"pairs": [0, 1, 2]}}
    )
    assert positions.status_code == 422


async def test_failing_then_passing_the_assessment_unlocks_the_next_lesson(
    client: AsyncClient, owner_db: AsyncSession
) -> None:
    s = await _setup(client, owner_db)
    first, second = s["lessons"]
    assert (await client.get(f"{LEARN}/lessons/{second}")).status_code == 423

    started = await client.post(f"{LEARN}/lessons/{first}/assessment")
    assert started.status_code == 201, started.text
    attempt = started.json()
    assert attempt["pass_threshold"] == 70
    assert {e["id"] for e in attempt["exercises"]} == {s["ids"]["mcq"], s["ids"]["order"]}
    assert "answer_key" not in str(attempt) and "correct_index" not in str(attempt)
    # Reloading resumes the same attempt.
    resumed = await client.post(f"{LEARN}/lessons/{first}/assessment")
    assert resumed.status_code == 200 and resumed.json()["attempt_id"] == attempt["attempt_id"]

    # 50 %: right MCQ, wrong order → below 70 %, reinforcement on the failed notion.
    mcq = next(e for e in attempt["exercises"] if e["type"] == "mcq")
    submitted = await client.post(
        f"{LEARN}/assessment-attempts/{attempt['attempt_id']}/submit",
        json={
            "answers": [
                {"exercise_id": mcq["id"], "answer": _good(mcq)},
                {
                    "exercise_id": s["ids"]["order"],
                    "answer": {"sequence": ["yesterday", "I", "went", "home"]},
                },
            ]
        },
    )
    assert submitted.status_code == 200, submitted.text
    result = submitted.json()
    assert (result["score"], result["passed"], result["lesson_status"]) == (
        50.0,
        False,
        "needs_reinforcement",
    )
    assert [n["front"] for n in result["failed_notions"]] == ["word order"]
    assert result["reinforcement_available"] is True and result["next_lesson_id"] is None
    assert (await client.get(f"{LEARN}/lessons/{second}")).status_code == 423
    again = await client.post(
        f"{LEARN}/assessment-attempts/{attempt['attempt_id']}/submit", json={"answers": []}
    )
    assert again.status_code == 409 and again.json()["code"] == "already_submitted"

    reinforcement = (await client.get(f"{LEARN}/lessons/{first}/reinforcement")).json()
    assert reinforcement["last_score"] == 50.0
    assert [n["front"] for n in reinforcement["failed_notions"]] == ["word order"]
    assert reinforcement["exercises"]  # practice items to train before retrying

    # Second attempt: 100 % → validated, the next lesson opens.
    retry = (await client.post(f"{LEARN}/lessons/{first}/assessment")).json()
    assert retry["attempt_id"] != attempt["attempt_id"]
    event = str(uuid.uuid4())
    payload = {
        "answers": [{"exercise_id": e["id"], "answer": _good(e)} for e in retry["exercises"]],
        "client_event_id": event,
    }
    passed = await client.post(
        f"{LEARN}/assessment-attempts/{retry['attempt_id']}/submit", json=payload
    )
    body = passed.json()
    assert (body["score"], body["passed"], body["lesson_status"]) == (100.0, True, "validated")
    assert body["next_lesson_id"] == second and body["best_score"] == 100.0
    # A retried submission (same event) returns the stored result.
    replay = await client.post(
        f"{LEARN}/assessment-attempts/{retry['attempt_id']}/submit", json=payload
    )
    assert replay.status_code == 200 and replay.json()["score"] == 100.0
    assert (await client.get(f"{LEARN}/lessons/{second}")).status_code == 200

    course = (await client.get(f"{LEARN}/courses/{s['course']}")).json()
    assert [(item["status"], item["best_score"]) for item in course["lessons"]] == [
        ("validated", 100.0),
        ("available", None),
    ]
    assert course["progress_pct"] == 50
    courses = (await client.get(f"{LEARN}/courses")).json()
    assert courses[0]["validated_count"] == 1 and courses[0]["progress_pct"] == 50


async def test_the_threshold_comes_from_the_platform_settings(
    client: AsyncClient, owner_db: AsyncSession
) -> None:
    s = await _setup(client, owner_db)
    setting = await owner_db.get(PlatformSetting, "lesson_pass_threshold")
    if setting is None:
        owner_db.add(PlatformSetting(key="lesson_pass_threshold", value=50))
    else:
        setting.value = 50
    await owner_db.commit()
    attempt = (await client.post(f"{LEARN}/lessons/{s['lessons'][0]}/assessment")).json()
    assert attempt["pass_threshold"] == 50
    mcq = next(e for e in attempt["exercises"] if e["type"] == "mcq")
    result = await client.post(
        f"{LEARN}/assessment-attempts/{attempt['attempt_id']}/submit",
        json={"answers": [{"exercise_id": mcq["id"], "answer": _good(mcq)}]},
    )
    assert result.json()["score"] == 50.0 and result.json()["passed"] is True


async def test_free_text_is_corrected_by_the_ai(
    client: AsyncClient, owner_db: AsyncSession
) -> None:
    s = await _setup(client, owner_db)
    url = f"{LEARN}/exercises/{s['ids']['free']}/answer"
    good = await client.post(
        url, json={"answer": {"text": "Last weekend i visited my grandmother and we cooked."}}
    )
    assert good.status_code == 200, good.text
    body = good.json()
    assert body["is_correct"] is True and body["score"] == 1.0
    assert [c["met"] for c in body["feedback"]["criteria"]] == [True, True]
    assert body["feedback"]["corrections"][0]["corrected"] == "I"
    short = (await client.post(url, json={"answer": {"text": "Fine."}})).json()
    assert short["is_correct"] is False and short["feedback"]["on_topic"] is False
    usage = await owner_db.scalar(
        text("SELECT count(*) FROM ai_usage WHERE user_id = :u AND feature = 'correction'"),
        {"u": s["learner"].id},
    )
    assert usage == 2
    # Bounds the model cannot override: a text far past max_words is capped at half marks.
    rambling = " ".join(["Last weekend I visited my grandmother."] * 25)
    capped = (await client.post(url, json={"answer": {"text": rambling}})).json()
    assert capped["score"] == 0.5 and capped["is_correct"] is False


async def test_without_marked_assessment_practice_hides_keys_until_validated(
    client: AsyncClient, owner_db: AsyncSession
) -> None:
    """No exercise marked `assessment`: every gradable one counts in the assessment, so its
    key is not revealed in practice before the lesson is validated."""
    s = await _setup(client, owner_db)
    await owner_db.execute(
        text("UPDATE exercises SET usage = 'practice' WHERE lesson_id = :l"),
        {"l": s["lessons"][0]},
    )
    await owner_db.commit()
    lesson = (await client.get(f"{LEARN}/lessons/{s['lessons'][0]}")).json()
    assert lesson["assessment"]["mode"] == "all"
    url = f"{LEARN}/exercises/{s['ids']['fill']}/answer"
    hidden = (await client.post(url, json={"answer": {"answers": ["walk"]}})).json()
    assert hidden["is_correct"] is False
    assert hidden["correct_answer"] is None and hidden["explanation"] is None
    await owner_db.execute(
        text("UPDATE lesson_progress SET status = 'validated' WHERE user_id = :u"),
        {"u": s["learner"].id},
    )
    await owner_db.commit()
    shown = (await client.post(url, json={"answer": {"answers": ["walk"]}})).json()
    assert shown["correct_answer"] == {"answers": ["walked"]}


async def test_free_text_when_the_ai_is_down(
    client: AsyncClient, owner_db: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.integrations.llm import gateway, mock

    s = await _setup(client, owner_db)
    monkeypatch.setattr(mock, "SCENARIO", "unavailable")
    monkeypatch.setattr(gateway, "RETRY_BACKOFF_SECONDS", 0)
    resp = await client.post(
        f"{LEARN}/exercises/{s['ids']['free']}/answer",
        json={"answer": {"text": "I went to the beach with my friends."}},
    )
    assert resp.status_code == 503 and resp.json()["code"] == "ai_unavailable"
    count = await owner_db.scalar(
        text("SELECT count(*) FROM exercise_attempts WHERE exercise_id = :e"),
        {"e": s["ids"]["free"]},
    )
    assert count == 0  # nothing recorded for an uncorrected answer


async def test_ai_practice_is_generated_for_the_learner_only(
    client: AsyncClient, owner_db: AsyncSession
) -> None:
    s = await _setup(client, owner_db)
    created = await client.post(f"{LEARN}/lessons/{s['lessons'][0]}/ai-practice", json={"count": 4})
    assert created.status_code == 201, created.text
    batch = created.json()
    assert 1 <= len(batch["exercises"]) <= 4
    assert "answer_key" not in str(batch)
    item = batch["exercises"][0]
    stored = await owner_db.scalar(
        text("SELECT answer_key FROM ai_practice_items WHERE id = :i"), {"i": item["id"]}
    )
    answer: dict[str, Any]
    if item["type"] == "mcq":
        answer = {"choice": stored["correct_index"]}
    elif item["type"] == "fill_blank":
        answer = {"answers": [a[0] for a in stored["answers"]]}
    elif item["type"] == "short_answer":
        answer = {"text": stored["accepted"][0]}
    else:
        answer = {"sequence": [item["prompt"]["items"][0]]}
    result = await client.post(f"{LEARN}/ai-practice/{item['id']}/answer", json={"answer": answer})
    assert result.status_code in (200, 422), result.text
    if item["type"] in ("mcq", "fill_blank", "short_answer"):
        assert result.json()["is_correct"] is True
    # AI practice never counts towards the lesson.
    progress = await owner_db.scalar(
        select(LessonProgress.status).where(LessonProgress.user_id == s["learner"].id)
    )
    assert progress is None

    # Another learner of the same class cannot answer it.
    other = await make_user(owner_db, UserRole.STUDENT, school=s["school"])
    await enroll(owner_db, s["class"], other)
    await login(client, other.email)
    stolen = await client.post(f"{LEARN}/ai-practice/{item['id']}/answer", json={"answer": answer})
    assert stolen.status_code == 404


async def test_a_lesson_without_exercises_is_completed_by_reading(
    client: AsyncClient, owner_db: AsyncSession
) -> None:
    s = await _setup(client, owner_db)
    course_id = uuid.UUID(s["course"])
    lesson = Lesson(
        id=uuid7(),
        course_id=course_id,
        school_id=s["school"].id,
        position=0,
        title="Introduction",
        objective="Read",
        status=PublicationStatus.PUBLISHED,
    )
    owner_db.add(lesson)
    await owner_db.flush()
    owner_db.add(
        LessonBlock(
            lesson_id=lesson.id,
            school_id=s["school"].id,
            position=0,
            kind=BlockKind.TEXT,
            body={"text": "Welcome"},
        )
    )
    await owner_db.execute(
        text("UPDATE lessons SET position = position + 1 WHERE course_id = :c AND id <> :l"),
        {"c": course_id, "l": lesson.id},
    )
    await owner_db.commit()
    read = (await client.get(f"{LEARN}/lessons/{lesson.id}")).json()
    assert read["assessment"] == {"mode": "none", "exercise_count": 0, "pass_threshold": 70.0}
    refused = await client.post(f"{LEARN}/lessons/{lesson.id}/assessment")
    assert refused.status_code == 409 and refused.json()["code"] == "no_assessment"
    done = await client.post(f"{LEARN}/lessons/{lesson.id}/complete")
    assert done.json() == {"lesson_status": "validated", "next_lesson_id": s["lessons"][0]}
    assert (await client.post(f"{LEARN}/lessons/{s['lessons'][0]}/complete")).status_code == 409


async def test_attempts_are_private_to_their_learner(
    client: AsyncClient, other_client: AsyncClient, owner_db: AsyncSession, app_engine: Any
) -> None:
    s = await _setup(client, owner_db)
    attempt = (await client.post(f"{LEARN}/lessons/{s['lessons'][0]}/assessment")).json()

    # A learner of another school, and a classmate: the attempt does not exist for them.
    school_b = await _school(owner_db, "École B")
    outsider = await make_user(owner_db, UserRole.STUDENT, school=school_b)
    classmate = await make_user(owner_db, UserRole.STUDENT, school=s["school"])
    await enroll(owner_db, s["class"], classmate)
    for user in (outsider, classmate):
        await login(other_client, user.email)
        submit = await other_client.post(
            f"{LEARN}/assessment-attempts/{attempt['attempt_id']}/submit", json={"answers": []}
        )
        assert submit.status_code == 404
    await login(other_client, outsider.email)
    for method, url in (
        ("POST", f"{LEARN}/lessons/{s['lessons'][0]}/assessment"),
        ("GET", f"{LEARN}/lessons/{s['lessons'][0]}/reinforcement"),
        ("POST", f"{LEARN}/lessons/{s['lessons'][0]}/ai-practice"),
        ("POST", f"{LEARN}/exercises/{s['ids']['fill']}/answer"),
    ):
        resp = await other_client.request(
            method, url, json={"answer": {"answers": ["x"]}} if "answer" in url else {}
        )
        assert resp.status_code == 404, (url, resp.text)

    # RLS alone: as the classmate, the database shows none of the learner's rows.
    from app.core.rls import set_rls_context

    async with AsyncSession(app_engine) as session, session.begin():
        await set_rls_context(
            session, role="student", user_id=classmate.id, student_school_ids=[s["school"].id]
        )
        for table in ("assessment_attempts", "lesson_progress", "exercise_attempts"):
            assert await session.scalar(text(f"SELECT count(*) FROM {table}")) == 0  # noqa: S608

    # Leaving the class removes access to the attempt as well (DEC-008).
    await owner_db.execute(
        text("UPDATE class_enrollments SET status = 'left' WHERE user_id = :u"),
        {"u": s["learner"].id},
    )
    await owner_db.commit()
    gone = await client.post(
        f"{LEARN}/assessment-attempts/{attempt['attempt_id']}/submit", json={"answers": []}
    )
    assert gone.status_code == 404
