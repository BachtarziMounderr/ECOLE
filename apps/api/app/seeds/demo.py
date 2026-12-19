"""Demo data for local development and E2E tests (never for production).

    uv run python -m app.seeds.demo            # seed if the database has no school yet
    uv run python -m app.seeds.demo --reset    # wipe tenant data (dev/test only) and reseed

Two schools, their staff, classes in English and German, students (one shared by both
schools), autonomous learners, and a few published courses in the platform library (DEC-003,
DEC-009). All demo accounts share DEMO_PASSWORD (documented in README).
The super-admin `superadmin` has no MFA yet (first login walks through the mandatory TOTP
setup); `ops` is a super-admin with TOTP already enrolled on DEMO_TOTP_SECRET.
"""

import argparse
import asyncio
import sys
from dataclasses import dataclass, field
from datetime import timedelta

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.clock import utcnow
from app.core.config import get_settings
from app.core.ids import uuid7
from app.core.security import crypto
from app.core.security.passwords import hash_password
from app.modules import models_registry  # noqa: F401  (registers every mapper)
from app.modules.identity.models import User, UserRole, UserStatus
from app.modules.learning.models import LearnerLanguage, LevelSource
from app.modules.notifications.models import NotificationKind
from app.modules.notifications.service import notify
from app.modules.organization.models import (
    ClassEnrollment,
    ClassTeacher,
    InvitationCode,
    JoinedVia,
    MembershipStatus,
    SchoolClass,
    SchoolMembership,
    TeacherPermission,
    TeacherPermissionGrant,
)
from app.modules.schools.models import School, SchoolLanguage
from app.seeds.follow import seed_follow
from app.seeds.library import seed_library
from app.seeds.memory import seed_memory
from app.seeds.progress import seed_level_proposal
from app.seeds.situations import ensure_situations

DEMO_PASSWORD = "Lingua-Demo-2026"  # noqa: S105 — public demo credential, refused in production
DOMAIN = "demo.example.com"
# TOTP secret of the pre-enrolled demo super-admin `ops` (dev/E2E only, documented in README).
DEMO_TOTP_SECRET = "LINGUADEMOTOTPSECRETQ2W3E4R5T6Y7"  # noqa: S105
REFERENCE_TABLES = {"languages", "cefr_levels", "platform_settings", "alembic_version"}


@dataclass
class Seeded:
    schools: dict[str, School] = field(default_factory=dict)
    users: dict[str, User] = field(default_factory=dict)
    classes: dict[str, SchoolClass] = field(default_factory=dict)


def _user(
    key: str,
    role: UserRole,
    first: str,
    last: str,
    school: School | None = None,
    birth_year: int | None = None,
) -> User:
    now = utcnow()
    return User(
        id=uuid7(),
        role=role,
        school_id=school.id if school is not None and role != UserRole.STUDENT else None,
        email=f"{key}@{DOMAIN}",
        password_hash=hash_password(DEMO_PASSWORD),
        status=UserStatus.ACTIVE,
        first_name=first,
        last_name=last,
        email_verified_at=now,
        birth_date=now.date().replace(year=birth_year) if birth_year else None,
    )


async def seed(session: AsyncSession) -> Seeded:
    out = Seeded()
    horizon = School(id=uuid7(), name="École Horizon", slug="ecole-horizon", contact_email=None)
    tassili = School(id=uuid7(), name="Institut Tassili", slug="institut-tassili")
    out.schools = {"horizon": horizon, "tassili": tassili}
    session.add_all([horizon, tassili])
    await session.flush()
    session.add_all(
        [
            SchoolLanguage(school_id=horizon.id, language_code="en"),
            SchoolLanguage(school_id=horizon.id, language_code="de"),
            SchoolLanguage(school_id=tassili.id, language_code="en"),
        ]
    )

    people = [
        ("superadmin", UserRole.SUPER_ADMIN, "Nadia", "Benali", None, None),
        ("ops", UserRole.SUPER_ADMIN, "Omar", "Saidi", None, None),  # TOTP already enrolled
        ("admin.horizon", UserRole.SCHOOL_ADMIN, "Karim", "Haddad", horizon, None),
        ("admin.tassili", UserRole.SCHOOL_ADMIN, "Lydia", "Meziane", tassili, None),
        ("prof.anglais", UserRole.TEACHER, "Samir", "Ouali", horizon, None),
        ("prof.allemand", UserRole.TEACHER, "Hanna", "Keller", horizon, None),
        ("prof.tassili", UserRole.TEACHER, "Yacine", "Rahmani", tassili, None),
        ("amel", UserRole.STUDENT, "Amel", "Bouzid", None, 2008),
        ("yanis", UserRole.STUDENT, "Yanis", "Cherif", None, 2010),
        ("ines", UserRole.STUDENT, "Inès", "Saadi", None, 2006),  # in both schools
        ("rania", UserRole.STUDENT, "Rania", "Ferhat", None, 2009),
        ("sofiane", UserRole.STUDENT, "Sofiane", "Amrani", None, 1998),  # autonomous
        ("lea", UserRole.STUDENT, "Léa", "Mansouri", None, 2001),  # autonomous
        # Phase 11: Nadia (bridge P1 -> P2 scenario) and Mehdi (pending level proposal).
        ("nadia", UserRole.STUDENT, "Nadia", "Belkacem", None, 2000),  # autonomous
        ("mehdi", UserRole.STUDENT, "Mehdi", "Larbi", None, 1999),  # autonomous
    ]
    for key, role, first, last, school, year in people:
        out.users[key] = _user(key, role, first, last, school, year)
    ops = out.users["ops"]
    ops.mfa_totp_secret_enc = crypto.encrypt(DEMO_TOTP_SECRET)
    ops.mfa_enabled_at = utcnow()
    session.add_all(out.users.values())
    await session.flush()
    u = out.users

    classes = [
        ("en-b1", horizon, "Anglais B1 — Terminale", "en", "B1", "prof.anglais"),
        ("en-a2", horizon, "Anglais A2 — Seconde", "en", "A2", "prof.anglais"),
        ("de-a1", horizon, "Allemand A1 — Débutants", "de", "A1", "prof.allemand"),
        ("tassili-en-b2", tassili, "English B2 — Business", "en", "B2", "prof.tassili"),
    ]
    for key, school, name, lang, level, teacher in classes:
        cls = SchoolClass(
            id=uuid7(),
            school_id=school.id,
            name=name,
            language_code=lang,
            cefr_level=level,
            academic_year="2026-2027",
            created_by=u[f"admin.{school.slug.split('-')[-1]}"].id,
        )
        out.classes[key] = cls
        session.add(cls)
        await session.flush()
        session.add(ClassTeacher(school_id=school.id, class_id=cls.id, teacher_id=u[teacher].id))

    for permission in (TeacherPermission.STUDENTS_CREATE, TeacherPermission.STUDENTS_INVITE):
        session.add(
            TeacherPermissionGrant(
                school_id=horizon.id,
                teacher_id=u["prof.anglais"].id,
                permission=permission,
                granted_by=u["admin.horizon"].id,
            )
        )

    enrollments = [
        ("amel", "en-b1"),
        ("yanis", "en-a2"),
        ("yanis", "de-a1"),
        ("ines", "en-b1"),
        ("ines", "tassili-en-b2"),
        ("rania", "tassili-en-b2"),
    ]
    memberships: set[tuple[str, str]] = set()
    languages: dict[tuple[str, str], str] = {}
    for student, class_key in enrollments:
        cls = out.classes[class_key]
        if (student, str(cls.school_id)) not in memberships:
            memberships.add((student, str(cls.school_id)))
            session.add(
                SchoolMembership(
                    id=uuid7(),
                    school_id=cls.school_id,
                    user_id=u[student].id,
                    status=MembershipStatus.ACTIVE,
                    joined_via=JoinedVia.ADMIN_CREATED,
                    created_by=None,
                )
            )
        session.add(
            ClassEnrollment(
                id=uuid7(),
                school_id=cls.school_id,
                class_id=cls.id,
                user_id=u[student].id,
                enrolled_via=JoinedVia.ADMIN_CREATED,
            )
        )
        if (student, cls.language_code) not in languages:
            languages[(student, cls.language_code)] = cls.cefr_level
    # Autonomous learners placed by the placement test (§22); school learners start at the
    # level of their first class (§23).
    for (student, code), level in languages.items():
        session.add(
            LearnerLanguage(
                id=uuid7(),
                user_id=u[student].id,
                language_code=code,
                level=level,
                level_source=LevelSource.SCHOOL,
            )
        )
    for student, code, level in (
        ("sofiane", "en", "B1"),
        ("lea", "de", "A2"),
        ("nadia", "en", "B1"),
        ("mehdi", "en", "A2"),
    ):
        session.add(
            LearnerLanguage(
                id=uuid7(),
                user_id=u[student].id,
                language_code=code,
                level=level,
                level_source=LevelSource.PLACEMENT,
            )
        )
    session.add(
        InvitationCode(
            id=uuid7(),
            school_id=horizon.id,
            class_id=out.classes["en-b1"].id,
            code="HORIZON-B1-2026",
            expires_at=utcnow() + timedelta(days=90),
            max_uses=40,
            created_by=u["prof.anglais"].id,
        )
    )
    await seed_library(session, u["superadmin"])
    await session.flush()
    await seed_memory(session, u["sofiane"], "en", "B1")
    await seed_memory(session, u["nadia"], "en", "B1")
    # Phase 12: Parcours 1 results of the Horizon English classes (teacher / school follow-up).
    await seed_follow(session, out.classes, u)
    await seed_memory(session, u["amel"], "en", "B1")
    await seed_memory(session, u["ines"], "en", "B1")
    await ensure_situations(session)
    await session.flush()
    await seed_level_proposal(session, u["mehdi"], "en")
    # Phase 13: the notification centre is not empty on first visit.
    await notify(
        session,
        u["mehdi"].id,
        NotificationKind.LEVEL_PROPOSAL,
        "Un ajustement de niveau vous est proposé",
        "Vos derniers résultats suggèrent un changement de niveau : à vous de décider.",
        url="/app/progress?lang=en",
    )
    for key in ("amel", "yanis", "ines", "rania", "sofiane", "lea", "nadia", "mehdi"):
        await notify(
            session,
            u[key].id,
            NotificationKind.SYSTEM,
            "Révisez aussi sans connexion",
            "Téléchargez vos révisions et exercices dans « Hors ligne » pour travailler partout.",
            url="/app/offline",
        )
    await session.commit()
    return out


async def _reset(session: AsyncSession) -> None:
    rows = await session.execute(
        text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
    )
    tables = [r[0] for r in rows if r[0] not in REFERENCE_TABLES]
    await session.execute(text(f"TRUNCATE {', '.join(tables)} RESTART IDENTITY CASCADE"))
    await session.commit()


async def main(reset: bool) -> int:
    settings = get_settings()
    if settings.is_production:
        print("Refusé : les données de démonstration sont interdites en production.")
        return 2
    # Owner connection: seeding is an administrative operation outside RLS.
    engine = create_async_engine(settings.migration_database_url)
    try:
        async with async_sessionmaker(engine, expire_on_commit=False)() as session:
            if reset:
                await _reset(session)
            elif (await session.scalar(select(func.count()).select_from(School))) or 0:
                print("Des écoles existent déjà : rien à faire (utilisez --reset).")
                return 0
            seeded = await seed(session)
    finally:
        await engine.dispose()
    print(f"Démo prête : {len(seeded.schools)} écoles, {len(seeded.users)} comptes.")
    print(f"Mot de passe commun : {DEMO_PASSWORD} — comptes <clé>@{DOMAIN} :")
    for key, user in seeded.users.items():
        print(f"  {user.role.value:<13} {key}@{DOMAIN}")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--reset", action="store_true", help="wipe tenant data first (dev only)")
    sys.exit(asyncio.run(main(parser.parse_args().reset)))
