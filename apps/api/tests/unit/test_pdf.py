"""PDF checks and text extraction (REQ-CNT-012, 013, 019)."""

import time

import pytest

from app.integrations.pdf import (
    MAX_PAGES,
    PdfRejectedError,
    extract_isolated,
    extract_text,
    inspect_isolated,
    inspect_pdf,
)
from tests.pdfs import make_pdf


def test_a_valid_pdf_reports_its_page_count() -> None:
    assert inspect_pdf(make_pdf(["Hello", "World"])) == 2


@pytest.mark.parametrize(
    ("data", "code"),
    [
        (b"MZ\x90\x00 not a pdf at all", "not_a_pdf"),
        (b"<html><script>alert(1)</script></html>", "not_a_pdf"),
        (b"%PDF-1.4\n garbage without structure", "invalid_pdf"),
        (b"", "not_a_pdf"),
    ],
)
def test_files_that_are_not_pdfs_are_rejected(data: bytes, code: str) -> None:
    with pytest.raises(PdfRejectedError) as exc:
        inspect_pdf(data)
    assert exc.value.code == code


def test_too_many_pages_is_rejected() -> None:
    with pytest.raises(PdfRejectedError) as exc:
        inspect_pdf(make_pdf([""] * (MAX_PAGES + 1)))
    assert exc.value.code == "too_many_pages"


def test_text_is_extracted_page_by_page() -> None:
    text = extract_text(make_pdf(["The cat sleeps.", "Der Hund (bellt)."]))
    assert "The cat sleeps." in text
    assert "Der Hund (bellt)." in text


def test_a_scanned_pdf_has_no_text() -> None:
    assert extract_text(make_pdf(["", ""])).strip() == ""


def test_extracted_text_is_capped() -> None:
    text = extract_text(make_pdf(["word " * 30] * 10), max_chars=100)
    assert len(text) <= 100


async def test_isolated_parsing_matches_the_in_process_result() -> None:
    data = make_pdf(["The cat sleeps on the sofa every afternoon.", "Second page."])
    assert await inspect_isolated(data, time_limit=30) == 2
    assert "The cat sleeps" in await extract_isolated(data, time_limit=30)


async def test_isolated_parsing_is_killed_after_its_timeout() -> None:
    """A hostile file cannot keep a worker busy: the child process is killed (security review)."""
    started = time.monotonic()
    with pytest.raises(PdfRejectedError) as exc:
        await extract_isolated(make_pdf(["Hello"] * 50), time_limit=0.05)
    assert exc.value.code == "invalid_pdf"
    assert time.monotonic() - started < 5


async def test_isolated_rejections_keep_their_code() -> None:
    with pytest.raises(PdfRejectedError) as exc:
        await inspect_isolated(make_pdf([""] * (MAX_PAGES + 1)), time_limit=30)
    assert exc.value.code == "too_many_pages"
