"""CSV student imports (§25, API_SPEC §3.8).

Upload → parse and validate every row (nothing is created) → the uploader reviews the
report → confirm → the worker creates or links the accounts, one savepoint per row.
Only parsed rows are stored, never the raw file."""

import contextlib
import csv
import io
import uuid
from collections import Counter
from typing import Any

import structlog
from email_validator import EmailNotValidError, validate_email
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.authz import Principal, elevated
from app.core.clock import utcnow
from app.core.db import get_session_factory
from app.core.errors import AppError, not_found
from app.core.ids import uuid7
from app.core.pagination import Page, decode_cursor, page_of
from app.core.rate_limit import hit
from app.core.rls import set_rls_context
from app.modules.identity.models import User, UserRole, UserStatus
from app.modules.organization.models import (
    ClassGroup,
    ClassStatus,
    ClassTeacher,
    JoinedVia,
    SchoolClass,
    TeacherPermission,
    TeacherPermissionGrant,
)
from app.modules.platform.models import AuditLog
from app.modules.school import scope
from app.modules.school.enrollment import LinkOutcome, NewStudent, create_or_link_student
from app.modules.school.models import CsvImport, ImportStatus
from app.modules.school.schemas import ImportOut, ImportRowOut, ImportSummary
from app.modules.schools.models import School

# E-mail existence checks per staff member and hour, CSV rows and manual creations combined.
EMAIL_LOOKUPS_PER_HOUR = 4000

log = structlog.get_logger()

COLUMNS = (
    "email",
    "first_name",
    "last_name",
    "class",
    "group",
    "language",
    "level",
    "student_number",
)
REQUIRED = ("email", "first_name", "last_name", "class")
LEVELS = frozenset({"A1", "A2", "B1", "B2", "C1", "C2"})
MAX_BYTES = 2 * 1024 * 1024
MAX_ROWS = 2000
MAX_CELL = {"first_name": 100, "last_name": 100, "student_number": 50}

TEMPLATE = (
    "email,first_name,last_name,class,group,language,level,student_number\r\n"
    "amina.belkacem@example.com,Amina,Belkacem,Anglais B1 — groupe du soir,,en,B1,2026-001\r\n"
)


def neutralize(value: str) -> str:
    """CSV/formula injection (OWASP): a cell opened in a spreadsheet must not execute."""
    if value and value[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + value
    return value


def _key(text: str) -> str:
    return " ".join(text.split()).casefold()


def _decode(raw: bytes) -> str:
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise AppError(
            422,
            "invalid_encoding",
            "Le fichier doit être enregistré en UTF-8 (« CSV UTF-8 » dans votre tableur).",
        ) from exc


def _parse(text: str) -> list[tuple[int, dict[str, str]]]:
    first_line = text.split("\n", 1)[0]
    delimiter = ";" if first_line.count(";") > first_line.count(",") else ","
    reader = csv.reader(io.StringIO(text, newline=""), delimiter=delimiter)
    try:
        header = next(reader)
    except StopIteration as exc:
        raise AppError(422, "empty_file", "Le fichier est vide.") from exc
    names = [_key(h).replace(" ", "_") for h in header]
    missing = [c for c in REQUIRED if c not in names]
    if missing:
        raise AppError(
            422,
            "missing_columns",
            "Colonnes obligatoires absentes : " + ", ".join(missing) + ".",
            errors=[{"field": c, "code": "missing_column", "message": ""} for c in missing],
        )
    rows: list[tuple[int, dict[str, str]]] = []
    try:
        for record in reader:
            if not any(cell.strip() for cell in record):
                continue
            if len(rows) >= MAX_ROWS:
                raise AppError(
                    422, "too_many_rows", f"Le fichier dépasse {MAX_ROWS} lignes d'élèves."
                )
            data = {
                name: record[i].strip() if i < len(record) else ""
                for i, name in enumerate(names)
                if name in COLUMNS
            }
            rows.append((reader.line_num, {c: data.get(c, "") for c in COLUMNS}))
    except csv.Error as exc:
        raise AppError(422, "invalid_csv", "Le fichier CSV est mal formé.") from exc
    if not rows:
        raise AppError(422, "empty_file", "Le fichier ne contient aucune ligne d'élève.")
    return rows


async def _validate_rows(
    session: AsyncSession,
    principal: Principal,
    parsed: list[tuple[int, dict[str, str]]],
) -> list[dict[str, Any]]:
    school_id = scope.school_id_of(principal)
    class_query = select(SchoolClass).where(
        SchoolClass.school_id == school_id, SchoolClass.status == ClassStatus.ACTIVE
    )
    if principal.role == UserRole.TEACHER:
        class_query = class_query.where(
            SchoolClass.id.in_(await scope.teacher_class_ids(session, principal))
        )
    classes = list((await session.execute(class_query)).scalars().all())
    by_name: dict[str, list[SchoolClass]] = {}
    for item in classes:
        by_name.setdefault(_key(item.name), []).append(item)
    groups: dict[tuple[uuid.UUID, str], uuid.UUID] = {}
    if classes:
        for group in (
            await session.execute(
                select(ClassGroup).where(ClassGroup.class_id.in_([c.id for c in classes]))
            )
        ).scalars():
            groups[(group.class_id, _key(group.name))] = group.id

    emails: dict[int, str] = {}
    for line, data in parsed:
        with contextlib.suppress(EmailNotValidError):
            emails[line] = validate_email(
                data["email"], check_deliverability=False
            ).normalized.lower()
    counts = Counter(emails.values())
    # Accounts are global: look them up in an elevated context, keep only role/existence.
    existing: dict[str, UserRole] = {}
    if emails:
        async with elevated(session, principal):
            for email, role in (
                await session.execute(
                    select(func.lower(User.email), User.role).where(
                        func.lower(User.email).in_(set(emails.values()))
                    )
                )
            ).all():
                existing[email] = role

    rows: list[dict[str, Any]] = []
    for line, data in parsed:
        errors: list[dict[str, str]] = []
        for column in REQUIRED:
            if not data[column]:
                errors.append({"column": column, "code": "required"})
        for column, size in MAX_CELL.items():
            if len(data[column]) > size:
                errors.append({"column": column, "code": "too_long"})
        email = emails.get(line)
        if data["email"] and email is None:
            errors.append({"column": "email", "code": "invalid_email"})
        cls: SchoolClass | None = None
        if data["class"]:
            matches = by_name.get(_key(data["class"]), [])
            if not matches:
                errors.append({"column": "class", "code": "class_not_found"})
            elif len(matches) > 1:
                errors.append({"column": "class", "code": "class_ambiguous"})
            else:
                cls = matches[0]
        group_id: uuid.UUID | None = None
        if cls is not None and data["group"]:
            group_id = groups.get((cls.id, _key(data["group"])))
            if group_id is None:
                errors.append({"column": "group", "code": "group_not_found"})
        if cls is not None and data["language"] and data["language"].lower() != cls.language_code:
            errors.append({"column": "language", "code": "language_mismatch"})
        level = data["level"].upper()
        if level and level not in LEVELS:
            errors.append({"column": "level", "code": "invalid_level"})
        status = "valid"
        if email is not None and counts[email] > 1:
            status = "duplicate_in_file"
            errors.append({"column": "email", "code": "duplicate_in_file"})
        elif email is not None and email in existing:
            if existing[email] != UserRole.STUDENT:
                errors.append({"column": "email", "code": "email_unavailable"})
            else:
                status = "existing_account_will_link"
        if errors and status != "duplicate_in_file":
            status = "error"
        rows.append(
            {
                "line": line,
                "data": data,
                "status": status,
                "errors": errors,
                "class_id": str(cls.id) if cls else None,
                "group_id": str(group_id) if group_id else None,
                "email": email,
                "level": level or None,
            }
        )
    return rows


def _row_ok(row: dict[str, Any]) -> bool:
    return row["status"] in ("valid", "existing_account_will_link")


def _out(item: CsvImport) -> ImportOut:
    return ImportOut(
        id=item.id,
        filename=item.filename,
        status=item.status.value,
        total_rows=item.total_rows,
        valid_rows=item.valid_rows,
        error_rows=item.error_rows,
        rows=[ImportRowOut.model_validate(r) for r in item.rows],
        result={k: int(v) for k, v in item.result.items()},
        created_at=item.created_at,
    )


async def upload(
    session: AsyncSession, principal: Principal, filename: str, raw: bytes
) -> ImportOut:
    scope.require(principal, TeacherPermission.STUDENTS_IMPORT_CSV)
    if len(raw) > MAX_BYTES:
        raise AppError(413, "file_too_large", "Le fichier dépasse 2 Mo.")
    if not filename.lower().endswith(".csv"):
        raise AppError(415, "unsupported_file", "Seuls les fichiers .csv sont acceptés.")
    parsed = _parse(_decode(raw))
    # Each row tells whether an e-mail has an account: charge the shared per-person budget per
    # e-mail checked, not per file (DEC-061).
    await hit(
        "school_email_lookup",
        str(principal.user_id),
        limit=EMAIL_LOOKUPS_PER_HOUR,
        window_seconds=3600,
        cost=max(len(parsed), 1),
    )
    rows = await _validate_rows(session, principal, parsed)
    valid = sum(1 for r in rows if _row_ok(r))
    item = CsvImport(
        id=uuid7(),
        school_id=scope.school_id_of(principal),
        uploaded_by=principal.user_id,
        filename=filename[-200:],
        status=ImportStatus.VALIDATED if valid == len(rows) else ImportStatus.HAS_ERRORS,
        total_rows=len(rows),
        valid_rows=valid,
        error_rows=len(rows) - valid,
        rows=rows,
        result={},
        created_at=utcnow(),
    )
    session.add(item)
    await session.flush()
    await scope.audit_school(
        session,
        principal,
        "school.csv_import_uploaded",
        target_type="csv_import",
        target_id=item.id,
        metadata={"rows": len(rows), "errors": item.error_rows},
    )
    return _out(item)


async def _import_in_scope(
    session: AsyncSession, principal: Principal, import_id: uuid.UUID, *, lock: bool = False
) -> CsvImport:
    scope.require(principal, TeacherPermission.STUDENTS_IMPORT_CSV)
    stmt = select(CsvImport).where(
        CsvImport.id == import_id, CsvImport.school_id == scope.school_id_of(principal)
    )
    if lock:
        stmt = stmt.with_for_update()
    item = (await session.execute(stmt)).scalar_one_or_none()
    # Teachers see their own imports only; the school admin sees all of the school's.
    if item is None or (
        principal.role == UserRole.TEACHER and item.uploaded_by != principal.user_id
    ):
        raise not_found()
    return item


async def get_import(
    session: AsyncSession, principal: Principal, import_id: uuid.UUID
) -> ImportOut:
    return _out(await _import_in_scope(session, principal, import_id))


async def list_imports(
    session: AsyncSession, principal: Principal, *, limit: int, cursor: str | None
) -> Page[ImportSummary]:
    scope.require(principal, TeacherPermission.STUDENTS_IMPORT_CSV)
    stmt = (
        select(CsvImport)
        .where(CsvImport.school_id == scope.school_id_of(principal))
        .order_by(CsvImport.id.desc())
        .limit(limit + 1)
    )
    if principal.role == UserRole.TEACHER:
        stmt = stmt.where(CsvImport.uploaded_by == principal.user_id)
    after = decode_cursor(cursor)
    if after is not None:
        stmt = stmt.where(CsvImport.id < after)
    items = list((await session.execute(stmt)).scalars().all())
    out = [
        ImportSummary(
            id=i.id,
            filename=i.filename,
            status=i.status.value,
            total_rows=i.total_rows,
            valid_rows=i.valid_rows,
            error_rows=i.error_rows,
            created_at=i.created_at,
        )
        for i in items
    ]
    return page_of(out, limit, items[limit - 1].id if len(items) > limit else None)


async def confirm(
    session: AsyncSession,
    principal: Principal,
    import_id: uuid.UUID,
    *,
    skip_error_rows: bool,
    guardian_consent_attested: bool,
) -> ImportOut:
    item = await _import_in_scope(session, principal, import_id, lock=True)
    if item.status not in (ImportStatus.VALIDATED, ImportStatus.HAS_ERRORS):
        raise AppError(409, "already_confirmed", "Cet import a déjà été confirmé.")
    if item.status == ImportStatus.HAS_ERRORS and not skip_error_rows:
        raise AppError(
            409,
            "has_errors",
            "Le fichier contient des erreurs : corrigez-le ou confirmez en ignorant ces lignes.",
        )
    if item.valid_rows == 0:
        raise AppError(409, "has_errors", "Aucune ligne valide à importer.")
    if not guardian_consent_attested:
        # DEC-040 / REQ-CSV-014: the school attests parental consent for its minor learners.
        raise AppError(
            422,
            "consent_required",
            "Attestez que le consentement des représentants légaux des élèves mineurs a été "
            "recueilli.",
        )
    if principal.role == UserRole.TEACHER:
        # The teacher's classes may have changed since the upload.
        allowed = await scope.teacher_class_ids(session, principal)
        if any(_row_ok(r) and uuid.UUID(r["class_id"]) not in allowed for r in item.rows):
            raise AppError(
                409,
                "class_unavailable",
                "Une des classes du fichier ne vous est plus attribuée : importez-le de nouveau.",
            )
    item.status = ImportStatus.PROCESSING
    item.confirmed_by = principal.user_id
    item.confirmed_at = utcnow()
    await session.flush()
    await scope.audit_school(
        session,
        principal,
        "school.csv_import_confirmed",
        target_type="csv_import",
        target_id=item.id,
        metadata={"rows": item.valid_rows},
    )
    return _out(item)


def report_csv(item: CsvImport) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\r\n")
    writer.writerow(["line", "status", "errors", *COLUMNS])
    for row in item.rows:
        errors = " ".join(f"{e['column']}:{e['code']}" for e in row["errors"])
        writer.writerow(
            [
                row["line"],
                row["status"],
                errors,
                *(neutralize(str(row["data"].get(c, ""))) for c in COLUMNS),
            ]
        )
    return "\ufeff" + buffer.getvalue()


async def report(session: AsyncSession, principal: Principal, import_id: uuid.UUID) -> str:
    return report_csv(await _import_in_scope(session, principal, import_id))


# --- worker job -------------------------------------------------------------------------------


async def _actor_class_ids(session: AsyncSession, actor: User) -> set[uuid.UUID] | None:
    """Classes the actor may still import into: None = all (school admin), else the active
    classes of a teacher who still holds `students.import_csv`."""
    if actor.role == UserRole.SCHOOL_ADMIN:
        return None
    granted = await session.scalar(
        select(func.count())
        .select_from(TeacherPermissionGrant)
        .where(
            TeacherPermissionGrant.teacher_id == actor.id,
            TeacherPermissionGrant.permission == TeacherPermission.STUDENTS_IMPORT_CSV,
        )
    )
    if not granted:
        return set()
    rows = await session.execute(
        select(ClassTeacher.class_id)
        .join(SchoolClass, SchoolClass.id == ClassTeacher.class_id)
        .where(ClassTeacher.teacher_id == actor.id, SchoolClass.status == ClassStatus.ACTIVE)
    )
    return set(rows.scalars().all())


async def process_csv_import(_ctx: dict[str, Any], import_id: str) -> dict[str, int]:
    """arq job: create or link the valid rows of a confirmed import (one savepoint per row:
    a failing row never undoes the others). Re-checks the class (it may have changed)."""
    factory = get_session_factory()
    async with factory() as session, session.begin():
        await set_rls_context(session, role="system")
        item = (
            await session.execute(
                select(CsvImport).where(CsvImport.id == uuid.UUID(import_id)).with_for_update()
            )
        ).scalar_one_or_none()
        if item is None or item.status != ImportStatus.PROCESSING:
            return {}
        school = await session.get(School, item.school_id)
        # The person who confirmed (and attested consent) acts; their rights are re-checked now.
        actor = await session.get(User, item.confirmed_by or item.uploaded_by)
        if (
            school is None
            or actor is None
            or actor.status != UserStatus.ACTIVE
            or actor.school_id != school.id
            or actor.role not in (UserRole.SCHOOL_ADMIN, UserRole.TEACHER)
        ):
            item.status = ImportStatus.FAILED
            item.completed_at = utcnow()
            return {}
        allowed = await _actor_class_ids(session, actor)
        counts: Counter[str] = Counter()
        rows = []
        for row in item.rows:
            row = dict(row)
            if not _row_ok(row):
                counts["skipped"] += 1
                rows.append(row)
                continue
            try:
                async with session.begin_nested():
                    cls = await session.get(SchoolClass, uuid.UUID(row["class_id"]))
                    if (
                        cls is None
                        or cls.school_id != school.id
                        or cls.status != ClassStatus.ACTIVE
                        or (allowed is not None and cls.id not in allowed)
                    ):
                        raise AppError(409, "class_unavailable")
                    group = None
                    if row.get("group_id"):
                        group = await session.get(ClassGroup, uuid.UUID(row["group_id"]))
                        if group is None or group.class_id != cls.id:
                            raise AppError(409, "group_unavailable")
                    outcome, _user = await create_or_link_student(
                        session,
                        school=school,
                        cls=cls,
                        group=group,
                        data=NewStudent(
                            email=row["email"],
                            first_name=row["data"]["first_name"],
                            last_name=row["data"]["last_name"],
                            start_level=row.get("level"),
                            student_number=row["data"].get("student_number") or None,
                            guardian_consent_attested=True,  # attested at confirmation
                        ),
                        via=JoinedVia.CSV_IMPORT,
                        actor_id=actor.id,
                        by_admin=actor.role == UserRole.SCHOOL_ADMIN,
                    )
                row["outcome"] = outcome.value
                counts[outcome.value] += 1
            except AppError as exc:
                row["outcome"] = "failed"
                row["errors"] = [*row["errors"], {"column": "email", "code": exc.code}]
                counts["failed"] += 1
            except Exception:  # one bad row must not stop the import
                log.exception("csv_import_row_failed", import_id=import_id, line=row["line"])
                row["outcome"] = "failed"
                row["errors"] = [*row["errors"], {"column": "", "code": "internal_error"}]
                counts["failed"] += 1
            rows.append(row)
        item.rows = rows
        item.result = {
            "created": counts[LinkOutcome.CREATED.value],
            "linked": counts[LinkOutcome.LINKED.value],
            "already_enrolled": counts[LinkOutcome.ALREADY_ENROLLED.value],
            "failed": counts["failed"],
            "skipped": counts["skipped"],
        }
        item.status = ImportStatus.COMPLETED
        item.completed_at = utcnow()
        session.add(
            AuditLog(
                id=uuid7(),
                actor_id=actor.id,
                actor_role=actor.role.value,
                school_id=school.id,
                action="school.csv_import_completed",
                target_type="csv_import",
                target_id=item.id,
                metadata_=dict(item.result),
            )
        )
        return dict(item.result)
