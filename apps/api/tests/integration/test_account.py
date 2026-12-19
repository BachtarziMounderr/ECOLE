"""Account self-service (Phase 14, REQ-AUTH-011, REQ-PRIV-004, DEC-053): profile, other devices
signed out, and deletion of a learner account (anonymised, P2 purged, P1 kept)."""

from datetime import date, timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.rls import set_rls_context
from app.modules.communication.models import Conversation, ConversationStatus
from app.modules.identity.models import User, UserRole, UserStatus
from app.modules.learning.models import ExerciseAttempt
from app.modules.notifications import service as notifications
from app.modules.notifications.models import NotificationKind
from tests.factories import DEFAULT_PASSWORD, make_user
from tests.helpers import login
from tests.integration.test_content import _school
from tests.integration.test_learning_practice import LEARN, _setup
from tests.integration.test_memory import _speaks

ME = "/api/v1/me"


@pytest.fixture(autouse=True)
def _no_queue(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake_enqueue(*_args: str) -> None:
        return None

    monkeypatch.setattr("app.modules.content.router.enqueue", fake_enqueue)


async def test_profile_rejects_unknown_time_zones(
    client: AsyncClient, owner_db: AsyncSession
) -> None:
    school = await _school(owner_db, "École A")
    user = await make_user(owner_db, UserRole.TEACHER, school=school)
    await login(client, user.email)
    ok = await client.patch(ME, json={"first_name": "Samia", "timezone": "Europe/Paris"})
    assert ok.status_code == 200 and ok.json()["timezone"] == "Europe/Paris"
    assert (await client.patch(ME, json={"timezone": "Mars/Olympus"})).status_code == 422


async def test_sign_out_the_other_devices(
    client: AsyncClient, other_client: AsyncClient, owner_db: AsyncSession
) -> None:
    school = await _school(owner_db, "École A")
    user = await make_user(owner_db, UserRole.STUDENT, school=school)
    await login(client, user.email)
    await login(other_client, user.email)
    assert (await client.post("/api/v1/auth/logout-others")).status_code == 204
    assert (await client.get(ME)).status_code == 200  # this device stays signed in
    assert (await other_client.get(ME)).status_code == 401  # the other one is out at once


async def test_a_learner_deletes_their_account(
    client: AsyncClient, other_client: AsyncClient, owner_db: AsyncSession
) -> None:
    s = await _setup(client, owner_db)
    learner: User = s["learner"]
    await _speaks(owner_db, learner)
    fill = f"{LEARN}/exercises/{s['ids']['fill']}/answer"
    assert (await client.post(fill, json={"answer": {"answers": ["walked"]}})).status_code == 200
    owner_db.add(
        Conversation(
            user_id=learner.id,
            language_code="en",
            level_snapshot="B1",
            status=ConversationStatus.COMPLETED,
            prompt_version="v1",
            purge_after=date.today() + timedelta(days=365),
        )
    )
    await owner_db.commit()
    await set_rls_context(owner_db, role="system")
    await notifications.notify(owner_db, learner.id, NotificationKind.SYSTEM, "Hi", "Body")
    await owner_db.commit()
    await login(other_client, learner.email)

    wrong = await client.post(f"{ME}/delete-account", json={"password": "not-the-password"})
    assert wrong.status_code == 401
    done = await client.post(f"{ME}/delete-account", json={"password": DEFAULT_PASSWORD})
    assert done.status_code == 204, done.text

    row = await owner_db.scalar(
        select(User).where(User.id == learner.id).execution_options(populate_existing=True)
    )
    assert row is not None and row.status == UserStatus.DELETED and row.deleted_at is not None
    assert row.email == f"deleted+{learner.id}@invalid" and row.password_hash is None
    assert (row.first_name, row.last_name) == ("Compte", "supprimé")
    # Parcours 2 and notices are gone, the school's Parcours 1 results stay.
    for table in ("conversations", "notifications"):
        n = await owner_db.scalar(
            text(f"SELECT count(*) FROM {table} WHERE user_id = :u"),  # noqa: S608
            {"u": learner.id},
        )
        assert n == 0, table
    attempts = await owner_db.scalar(
        select(text("count(*)"))
        .select_from(ExerciseAttempt)
        .where(ExerciseAttempt.user_id == learner.id)
    )
    assert attempts == 1
    # Every session is over and the account cannot sign in again.
    assert (await client.get(ME)).status_code == 401
    assert (await other_client.get(ME)).status_code == 401
    again = await client.post(
        "/api/v1/auth/login", json={"login": learner.email, "password": DEFAULT_PASSWORD}
    )
    assert again.status_code == 401


async def test_only_learners_delete_their_own_account(
    client: AsyncClient, owner_db: AsyncSession
) -> None:
    school = await _school(owner_db, "École A")
    teacher = await make_user(owner_db, UserRole.TEACHER, school=school)
    await login(client, teacher.email)
    response = await client.post(f"{ME}/delete-account", json={"password": DEFAULT_PASSWORD})
    assert response.status_code == 403  # staff accounts are closed by their school (RBAC)
