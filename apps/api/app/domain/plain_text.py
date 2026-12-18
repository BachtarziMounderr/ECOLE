"""Plain-text normalization for authored content (REQ-CNT-019).

Content is stored and rendered as text, never as HTML: the web client renders it with its own
markdown-lite component. Markup is still removed at the door so no stored field can carry a
script, even if a future renderer were careless."""

import re

_DANGEROUS_ELEMENTS = re.compile(
    r"<\s*(script|style|iframe|object|embed|template|noscript)\b[^>]*>.*?<\s*/\s*\1\s*>",
    re.IGNORECASE | re.DOTALL,
)
# Only sequences that look like tags, comments or doctypes: "2 < 3 and 5 > 4" is kept.
_TAG = re.compile(r"<\s*/?\s*[A-Za-z!][^<>]*>")
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def plain_text(value: str) -> str:
    text = value.replace("\r\n", "\n").replace("\r", "\n")
    text = _DANGEROUS_ELEMENTS.sub("", text)
    text = _TAG.sub("", text)
    text = _CONTROL.sub("", text)
    return text.strip()
