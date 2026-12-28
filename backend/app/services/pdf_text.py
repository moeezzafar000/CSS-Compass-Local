"""M02: read the text layer of an uploaded PDF so search and the assistant can use it.

This reads text that is already in the file. It never runs OCR, so a scanned PDF (pictures of
pages) gives no text, and that is reported as "no text found" instead of an empty guess. A file
that cannot be parsed is treated the same way: the upload itself still succeeds.
"""

import logging
import re
from pathlib import Path

from pypdf import PdfReader
from pypdf.errors import PyPdfError

logger = logging.getLogger(__name__)

MAX_PAGES = 400  # an upload is at most 10 MiB; beyond this the rest is left unread
MAX_CHARS = 500_000  # about 80,000 words, far more than one resource needs
MIN_USEFUL_CHARS = 40  # fewer letters than this is a cover page or a scan, not a note

_SPACES = re.compile(r"[ \t\u00a0]+")
_BLANK_LINES = re.compile(r"\n{3,}")


def clean(text: str) -> str:
    """Single spaces, no trailing blanks, at most one blank line between paragraphs."""
    lines = [_SPACES.sub(" ", line).strip() for line in text.replace("\r", "\n").split("\n")]
    return _BLANK_LINES.sub("\n\n", "\n".join(lines)).strip()


def extract_text(path: Path) -> str:
    """The cleaned text of the PDF at `path`, or "" when it has none or cannot be read."""
    try:
        reader = PdfReader(path, strict=False)
        if reader.is_encrypted:
            return ""
        parts: list[str] = []
        total = 0
        for page in reader.pages[:MAX_PAGES]:
            piece = clean(page.extract_text() or "")
            if piece:
                parts.append(piece)
                total += len(piece)
            if total >= MAX_CHARS:
                break
    except (PyPdfError, ValueError, KeyError, RecursionError, OSError) as exc:
        logger.warning("PDF text could not be read: %s", type(exc).__name__)
        return ""
    text = "\n\n".join(parts)[:MAX_CHARS]
    return text if len(re.findall(r"[^\W\d_]", text)) >= MIN_USEFUL_CHARS else ""
