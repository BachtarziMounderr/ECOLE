"""CSV student imports (§25)."""

import enum
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import ForeignKey, String, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.model_base import Base, UUIDPk, pg_enum


class ImportStatus(enum.StrEnum):
    VALIDATED = "validated"  # every row valid, waiting for confirmation
    HAS_ERRORS = "has_errors"  # waiting for a fix or a confirmation skipping error rows
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


class CsvImport(UUIDPk, Base):
    """The parsed rows live in `rows` (never the raw file): nothing else to purge later."""

    __tablename__ = "csv_imports"

    school_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("schools.id", ondelete="CASCADE"), index=True
    )
    uploaded_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    filename: Mapped[str] = mapped_column(String(200))
    status: Mapped[ImportStatus] = mapped_column(pg_enum(ImportStatus, "import_status"))
    total_rows: Mapped[int]
    valid_rows: Mapped[int]
    error_rows: Mapped[int]
    rows: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    result: Mapped[dict[str, Any]] = mapped_column(
        JSONB, default=dict, server_default=text("'{}'::jsonb")
    )
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    confirmed_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    confirmed_at: Mapped[datetime | None]
    completed_at: Mapped[datetime | None]
