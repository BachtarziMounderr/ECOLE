"""PDF checks and text extraction (REQ-CNT-012, 013, 019)."""

import pytest

from app.integrations.pdf import MAX_PAGES, PdfRejectedError, extract_text, inspect_pdf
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
