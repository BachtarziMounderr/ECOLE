"""Notifications (Phase 13, §33, DEC-039/076): centre, preferences, Web Push subscriptions,
daily reminders at the learner's local time (one a day), push delivery and isolation."""

import json
import uuid
from datetime import UTC, datetime, time, timedelta
from typing import Any

import httpx
import pytest
from httpx import AsyncClient
from sqlalchemy import select, text, update
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from app.core.rls import set_rls_context
from app.integrations import webpush
from app.modules.identity.models import UserRole
from app.modules.notifications import jobs, service
from app.modules.notifications.models import (
    Notification,
    NotificationKind,
    NotificationPreference,
    PushSubscription,
)
from tests.factories import make_user
from tests.helpers import login
from tests.integration.test_content import _school
from tests.integration.test_learning_practice import LEARN, _setup
from tests.integration.test_memory import _make_due, _row, _speaks
from tests.unit.test_webpush import _browser, _decrypt

API = "/api/v1/notifications"
FCM = "https://fcm.googleapis.com/fcm/send/"


@pytest.fixture(autouse=True)
def _no_queue(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake_enqueue(*_args: str) -> None:
        return None

    monkeypatch.setattr("app.modules.content.router.enqueue", fake_enqueue)


@pytest.fixture
def vapid(monkeypatch: pytest.MonkeyPatch) -> webpush.VapidKeys:
    private, _ = webpush.generate()
    monkeypatch.setattr(service, "_vapid", lambda: (private, "mailto:admin@lingua.local"))
    keys = webpush.VapidKeys.from_settings(private, "mailto:admin@lingua.local")
    assert keys is not None
    return keys


def _subscription(endpoint: str) -> dict[str, Any]:
    _, p256dh, _, auth = _browser()
    return {"endpoint": endpoint, "keys": {"p256dh": p256dh, "auth": auth}}


async def _notify(db: AsyncSession, user_id: uuid.UUID, title: str = "Bonjour") -> uuid.UUID:
    await set_rls_context(db, role="system")
    made = await service.notify(db, user_id, NotificationKind.SYSTEM, title, "Corps", url="/app")
    await db.commit()
    assert made is not None
    return made


async def test_centre_lists_reads_and_isolates(
    client: AsyncClient, other_client: AsyncClient, owner_db: AsyncSession
) -> None:
    school = await _school(owner_db, "École A")
    learner = await make_user(owner_db, UserRole.STUDENT, school=school)
    teacher = await make_user(owner_db, UserRole.TEACHER, school=school)
    first = await _notify(owner_db, learner.id, "Premier")
    second = await _notify(owner_db, learner.id, "Second")
    theirs = await _notify(owner_db, teacher.id, "Pour le professeur")

    await login(client, learner.email)
    page = (await client.get(API, params={"limit": 1})).json()
    assert [n["title"] for n in page["items"]] == ["Second"] and page["next_cursor"]
    rest = (await client.get(API, params={"cursor": page["next_cursor"]})).json()
    assert [n["title"] for n in rest["items"]] == ["Premier"]
    assert rest["items"][0]["url"] == "/app"
    assert (await client.get(f"{API}/unread-count")).json() == {"unread": 2}
    assert (await client.post(f"{API}/{first}/read")).status_code == 204
    unread = (await client.get(API, params={"unread": True})).json()["items"]
    assert [n["id"] for n in unread] == [str(second)]
    # Another user's notification looks missing (IDOR).
    assert (await client.post(f"{API}/{theirs}/read")).status_code == 404
    assert (await client.post(f"{API}/read-all")).status_code == 204
    assert (await client.get(f"{API}/unread-count")).json() == {"unread": 0}

    # Every role has a centre; the teacher's own notification stays unread.
    await login(other_client, teacher.email)
    items = (await other_client.get(API)).json()["items"]
    assert [(n["title"], n["read_at"]) for n in items] == [("Pour le professeur", None)]


async def test_preferences(client: AsyncClient, owner_db: AsyncSession) -> None:
    school = await _school(owner_db, "École A")
    learner = await make_user(owner_db, UserRole.STUDENT, school=school)
    await login(client, learner.email)
    defaults = (await client.get(f"{API}/preferences")).json()
    assert defaults == {
        "daily_reminder_enabled": True,
        "reminder_local_time": "18:00",
        "timezone": "Africa/Algiers",
        "push_enabled": True,
        "push_devices": 0,
    }
    body = {"daily_reminder_enabled": False, "reminder_local_time": "07:30", "push_enabled": False}
    saved = await client.put(f"{API}/preferences", json=body)
    assert saved.status_code == 200 and saved.json()["reminder_local_time"] == "07:30"
    assert (await client.get(f"{API}/preferences")).json()["daily_reminder_enabled"] is False
    for bad in ("07:31", "24:00", "7:30"):
        response = await client.put(f"{API}/preferences", json={**body, "reminder_local_time": bad})
        assert response.status_code == 422, bad


async def test_push_subscriptions(
    client: AsyncClient,
    other_client: AsyncClient,
    owner_db: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    school = await _school(owner_db, "École A")
    amel = await make_user(owner_db, UserRole.STUDENT, school=school)
    yanis = await make_user(owner_db, UserRole.STUDENT, school=school)
    await login(client, amel.email)
    # Not configured on this server: said so, nothing stored.
    monkeypatch.setattr(service, "_vapid", lambda: ("", "mailto:x@y.z"))
    assert (await client.get(f"{API}/vapid-public-key")).json() == {"public_key": None}
    endpoint = FCM + "abc"
    assert (
        await client.post(f"{API}/push-subscriptions", json=_subscription(endpoint))
    ).status_code == 503

    private, public = webpush.generate()
    monkeypatch.setattr(service, "_vapid", lambda: (private, "mailto:admin@lingua.local"))
    assert (await client.get(f"{API}/vapid-public-key")).json() == {"public_key": public}
    # Only the browsers' push services: never an arbitrary URL (SSRF).
    for bad in (
        "https://evil.example.com/push",
        "http://fcm.googleapis.com/x",
        "https://fcm.googleapis.com:8443/x",
    ):
        response = await client.post(f"{API}/push-subscriptions", json=_subscription(bad))
        assert response.status_code == 422, bad
    assert (
        await client.post(f"{API}/push-subscriptions", json=_subscription(endpoint))
    ).status_code == 204
    assert (
        await client.post(f"{API}/push-subscriptions", json=_subscription(endpoint))
    ).status_code == 204
    assert (await client.get(f"{API}/preferences")).json()["push_devices"] == 1

    # Same browser, another account: the endpoint moves to the account that subscribed last.
    await login(other_client, yanis.email)
    assert (
        await other_client.post(f"{API}/push-subscriptions", json=_subscription(endpoint))
    ).status_code == 204
    owners = (await owner_db.scalars(select(PushSubscription.user_id))).all()
    assert owners == [yanis.id]
    assert (await client.get(f"{API}/preferences")).json()["push_devices"] == 0
    # Removing someone else's endpoint does nothing; removing one's own deletes it.
    assert (
        await client.post(f"{API}/push-subscriptions/remove", json={"endpoint": endpoint})
    ).status_code == 204
    assert (await owner_db.scalar(select(text("count(*)")).select_from(PushSubscription))) == 1
    assert (
        await other_client.post(f"{API}/push-subscriptions/remove", json={"endpoint": endpoint})
    ).status_code == 204
    assert (await owner_db.scalar(select(text("count(*)")).select_from(PushSubscription))) == 0


async def _reminder_setup(client: AsyncClient, owner_db: AsyncSession) -> dict[str, Any]:
    s = await _setup(client, owner_db)
    await _speaks(owner_db, s["learner"])
    fill = f"{LEARN}/exercises/{s['ids']['fill']}/answer"
    assert (await client.post(fill, json={"answer": {"answers": ["walk"]}})).status_code == 200
    row = await _row(owner_db, s["learner"], "go / went")
    await _make_due(owner_db, row.id)
    return s


def _algiers(hour: int, minute: int = 0) -> datetime:
    today = datetime.now(UTC).date()
    # Africa/Algiers is UTC+1 all year.
    return datetime.combine(today, time(hour, minute), tzinfo=UTC) - timedelta(hours=1)


async def test_daily_reminder_once_at_local_time(
    client: AsyncClient, owner_db: AsyncSession
) -> None:
    s = await _reminder_setup(client, owner_db)
    await set_rls_context(owner_db, role="system")
    assert await jobs.remind(owner_db, _algiers(17, 45)) == 0  # before 18:00 local
    assert await jobs.remind(owner_db, _algiers(18, 0)) == 1
    assert await jobs.remind(owner_db, _algiers(18, 15)) == 0  # one a day
    await owner_db.commit()
    rows = (await owner_db.scalars(select(Notification))).all()
    assert [(r.user_id, r.kind, r.body, r.data) for r in rows] == [
        (
            s["learner"].id,
            NotificationKind.DAILY_REVIEWS,
            "1 notion vous attend aujourd'hui.",
            {"url": "/app/review"},
        )
    ]
    assert rows[0].push_pending is False  # no subscribed browser

    # Teachers get no reminder; a learner who turned reminders off neither; after 2 hours the
    # missed slot is not caught up.
    owner_db.add(
        NotificationPreference(
            user_id=s["learner"].id,
            daily_reminder_enabled=False,
            reminder_local_time=time(18, 0),
            push_enabled=True,
            updated_at=datetime.now(UTC),
        )
    )
    await owner_db.execute(text("DELETE FROM notifications"))
    await owner_db.commit()
    await set_rls_context(owner_db, role="system")
    assert await jobs.remind(owner_db, _algiers(18, 0)) == 0
    assert not jobs.reminder_due(_algiers(20, 0), jobs._zone("Africa/Algiers"), time(18, 0))
    assert jobs.reminder_due(_algiers(19, 59), jobs._zone("Africa/Algiers"), time(18, 0))


async def test_push_delivery(
    client: AsyncClient, owner_db: AsyncSession, vapid: webpush.VapidKeys
) -> None:
    s = await _reminder_setup(client, owner_db)
    learner = s["learner"]
    browser_key, p256dh, auth_bytes, auth = _browser()
    for name in ("ok", "gone", "flaky"):
        owner_db.add(
            PushSubscription(
                user_id=learner.id,
                endpoint=FCM + name,
                p256dh=p256dh,
                auth=auth,
                created_at=datetime.now(UTC),
                failure_count=4 if name == "flaky" else 0,
            )
        )
    await owner_db.commit()
    await set_rls_context(owner_db, role="system")
    assert await jobs.remind(owner_db, _algiers(18, 5)) == 1
    await owner_db.commit()

    received: list[dict[str, str]] = []

    def push_service(request: httpx.Request) -> httpx.Response:
        assert request.headers["Authorization"].startswith("vapid t=")
        name = request.url.path.rsplit("/", 1)[-1]
        if name == "ok":
            received.append(json.loads(_decrypt(request.content, browser_key, auth_bytes)))
            return httpx.Response(201)
        return httpx.Response(410 if name == "gone" else 500)

    async with httpx.AsyncClient(transport=httpx.MockTransport(push_service)) as http:
        await set_rls_context(owner_db, role="system")
        assert await jobs.deliver(owner_db, http, vapid, datetime.now(UTC)) == 1
        await owner_db.commit()
        await set_rls_context(owner_db, role="system")
        assert await jobs.deliver(owner_db, http, vapid, datetime.now(UTC)) == 0  # sent once
    assert received == [
        {
            "title": "Vos révisions du jour sont disponibles",
            "body": "1 notion vous attend aujourd'hui.",
            "tag": "daily_reviews",
            "url": "/app/review",
        }
    ]
    left = (await owner_db.scalars(select(PushSubscription.endpoint))).all()
    assert left == [FCM + "ok"]  # 410 deleted at once; the 5th consecutive failure too
    sent = await owner_db.scalar(select(Notification))
    assert sent is not None and sent.sent_push_at is not None and sent.push_pending is False


async def test_rls_keeps_notifications_personal(
    app_engine: AsyncEngine, owner_db: AsyncSession
) -> None:
    """Even an unfiltered query by the runtime role only reaches the user's own rows."""
    school = await _school(owner_db, "École A")
    amel = await make_user(owner_db, UserRole.STUDENT, school=school)
    yanis = await make_user(owner_db, UserRole.STUDENT, school=school)
    await _notify(owner_db, yanis.id)
    _, p256dh, _, auth = _browser()
    owner_db.add(
        PushSubscription(
            user_id=yanis.id,
            endpoint=FCM + "yanis",
            p256dh=p256dh,
            auth=auth,
            created_at=datetime.now(UTC),
            failure_count=0,
        )
    )
    await owner_db.commit()
    async with AsyncSession(app_engine) as s, s.begin():
        await set_rls_context(s, role="student", user_id=amel.id, student_school_ids=[school.id])
        assert (await s.scalars(select(Notification))).all() == []
        assert (await s.scalars(select(PushSubscription))).all() == []
        moved = await s.execute(
            update(Notification).values(read_at=datetime.now(UTC)).returning(Notification.id)
        )
        assert moved.all() == []
        with pytest.raises(DBAPIError):
            async with s.begin_nested():
                s.add(
                    NotificationPreference(
                        user_id=yanis.id,
                        daily_reminder_enabled=False,
                        reminder_local_time=time(6, 0),
                        push_enabled=False,
                        updated_at=datetime.now(UTC),
                    )
                )
                await s.flush()
