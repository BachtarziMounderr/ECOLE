"""Cursor pagination (API_SPEC §1.4): opaque cursor = last id of the previous page.

Ids are UUID v7 (time-ordered), so `ORDER BY id DESC` is a stable "newest first" order."""

import base64
import binascii
import uuid
from typing import Annotated

from fastapi import Query
from pydantic import BaseModel

from app.core.errors import AppError

MAX_LIMIT = 100


class Page[T](BaseModel):
    items: list[T]
    next_cursor: str | None


def encode_cursor(last_id: uuid.UUID) -> str:
    return base64.urlsafe_b64encode(last_id.bytes).decode().rstrip("=")


def decode_cursor(cursor: str | None) -> uuid.UUID | None:
    if not cursor:
        return None
    try:
        return uuid.UUID(bytes=base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4)))
    except (ValueError, binascii.Error) as exc:
        raise AppError(422, "validation_error", "Curseur de pagination invalide.") from exc


Limit = Annotated[int, Query(ge=1, le=MAX_LIMIT)]
Cursor = Annotated[str | None, Query(max_length=40)]


def page_of[T](rows: list[T], limit: int, last_id: uuid.UUID | None) -> Page[T]:
    """`rows` was fetched with limit + 1 to know whether another page exists."""
    has_more = len(rows) > limit
    return Page[T](
        items=rows[:limit],
        next_cursor=encode_cursor(last_id) if has_more and last_id is not None else None,
    )
