"""PDF checks and text extraction with pypdf (BSD licence, pure Python; DEC-064).

Uploaded files are untrusted: the type is checked by signature, never by extension or the
client's Content-Type; parsing runs off the event loop and its output is capped."""

import asyncio
import contextlib
import io
import json
import logging
import re
import sys
from pathlib import Path

from pypdf import PdfReader, overwrite_configuration
from pypdf.errors import PdfReadError

MAX_BYTES = 20 * 1024 * 1024  # REQ-CNT-012
MAX_PAGES = 100
MAX_TEXT_CHARS = 400_000  # ~100 dense pages; enough for AI generation, bounded in the DB
SIGNATURE = b"%PDF-"

_BLANK_LINES = re.compile(r"\n{3,}")
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")

# pypdf logs every malformed object it repairs; untrusted files would flood the logs.
logging.getLogger("pypdf").setLevel(logging.ERROR)

# Decompression limits well below pypdf's defaults (75 MB): a 20 MB course never needs more,
# and a decompression bomb stops early.
DECOMPRESSED_LIMIT = 50_000_000
overwrite_configuration(
    maximum_declared_stream_length=DECOMPRESSED_LIMIT,
    array_based_stream_maximum_output_length=DECOMPRESSED_LIMIT,
    jbig2_maximum_output_length=DECOMPRESSED_LIMIT,
    lzw_maximum_output_length=DECOMPRESSED_LIMIT,
    run_length_maximum_output_length=DECOMPRESSED_LIMIT,
    zlib_maximum_output_length=DECOMPRESSED_LIMIT,
)
API_DIR = Path(__file__).resolve().parents[2]


class PdfRejectedError(Exception):
    def __init__(self, code: str, detail: str) -> None:
        super().__init__(code)
        self.code = code
        self.detail = detail


def _reader(data: bytes) -> PdfReader:
    # Real PDFs may carry a few bytes before the header; tolerate up to 1 KiB like readers do.
    if SIGNATURE not in data[:1024]:
        raise PdfRejectedError("not_a_pdf", "Le fichier n'est pas un PDF.")
    try:
        reader = PdfReader(io.BytesIO(data), strict=False)
        if reader.is_encrypted and not reader.decrypt(""):
            raise PdfRejectedError("pdf_encrypted", "Ce PDF est protégé par un mot de passe.")
        _ = len(reader.pages)
    except PdfRejectedError:
        raise
    except (PdfReadError, ValueError, KeyError, TypeError, AttributeError, IndexError) as exc:
        raise PdfRejectedError("invalid_pdf", "Ce PDF est illisible ou endommagé.") from exc
    except Exception as exc:  # pypdf raises assorted errors on hostile input
        raise PdfRejectedError("invalid_pdf", "Ce PDF est illisible ou endommagé.") from exc
    return reader


def inspect_pdf(data: bytes) -> int:
    """Check an upload; returns its page count. Raises PdfRejectedError."""
    if len(data) > MAX_BYTES:
        raise PdfRejectedError("file_too_large", "Le fichier dépasse 20 Mo.")
    reader = _reader(data)
    pages = len(reader.pages)
    if pages == 0:
        raise PdfRejectedError("invalid_pdf", "Ce PDF ne contient aucune page.")
    if pages > MAX_PAGES:
        raise PdfRejectedError("too_many_pages", f"Le PDF dépasse {MAX_PAGES} pages.")
    return pages


def extract_text(data: bytes, *, max_chars: int = MAX_TEXT_CHARS) -> str:
    """Text of every page, separated by blank lines; '' for a scanned document."""
    reader = _reader(data)
    parts: list[str] = []
    total = 0
    for page in reader.pages[:MAX_PAGES]:
        try:
            text = page.extract_text() or ""
        except Exception:  # one unreadable page must not lose the others
            text = ""
        text = _CONTROL.sub("", text).strip()
        if not text:
            continue
        parts.append(text)
        total += len(text) + 2
        if total >= max_chars:
            break
    return _BLANK_LINES.sub("\n\n", "\n\n".join(parts))[:max_chars]


async def run_isolated(mode: str, data: bytes, *, time_limit: float) -> dict[str, object]:
    """Parse in a child process (app.integrations.pdf_worker) killed after `time_limit` seconds,
    so a hostile file cannot keep the API or the worker busy. Raises PdfRejectedError."""
    process = await asyncio.create_subprocess_exec(
        sys.executable,
        "-m",
        "app.integrations.pdf_worker",
        mode,
        str(int(time_limit) + 1),
        cwd=API_DIR,
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
    )
    try:
        stdout, _ = await asyncio.wait_for(process.communicate(data), timeout=time_limit)
    except TimeoutError:
        with contextlib.suppress(ProcessLookupError):
            process.kill()
        await process.wait()
        raise PdfRejectedError("invalid_pdf", "Ce PDF est trop complexe à analyser.") from None
    try:
        result = json.loads(stdout or b"{}")
    except json.JSONDecodeError:
        result = {}
    if not isinstance(result, dict) or "ok" not in result:  # crashed or killed by a limit
        raise PdfRejectedError("invalid_pdf", "Ce PDF est illisible ou trop lourd à analyser.")
    if not result["ok"]:
        raise PdfRejectedError(str(result.get("code")), str(result.get("detail")))
    return result


async def inspect_isolated(data: bytes, *, time_limit: float) -> int:
    if len(data) > MAX_BYTES:  # checked here too: never spawn for an oversized file
        raise PdfRejectedError("file_too_large", "Le fichier dépasse 20 Mo.")
    if SIGNATURE not in data[:1024]:
        raise PdfRejectedError("not_a_pdf", "Le fichier n'est pas un PDF.")
    return int(str((await run_isolated("inspect", data, time_limit=time_limit))["pages"]))


async def extract_isolated(data: bytes, *, time_limit: float) -> str:
    return str((await run_isolated("extract", data, time_limit=time_limit))["text"])
