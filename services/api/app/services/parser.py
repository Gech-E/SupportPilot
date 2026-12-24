"""Document parsing service: extracts clean text from supported document types.

Supported formats:
- Plain text (text/plain)
- Markdown (text/markdown, text/x-markdown)
- PDF (application/pdf)

Security constraints:
- Max document size limit: 10MB
- Null byte and control character sanitization
- Robust decoding (UTF-8 with fallbacks)
"""

import io
import re
from typing import Final

from pypdf import PdfReader
from pypdf.errors import PyPdfError

from app.core.errors import BadRequestError

MAX_DOCUMENT_BYTES: Final[int] = 10 * 1024 * 1024  # 10 MB
MAX_PDF_PAGES: Final[int] = 200
MAX_EXTRACTED_CHARACTERS: Final[int] = 2_000_000

SUPPORTED_MIME_TYPES: Final[set[str]] = {
    "text/plain",
    "text/markdown",
    "text/x-markdown",
    "application/pdf",
}

_NULL_OR_CONTROL_RE = re.compile(r"[\x00-\x08\x0B\x0C\x0E-\x1F\x7F]")


def sanitize_text(text: str) -> str:
    """Strip null bytes, non-printable control characters, and normalize whitespace."""
    cleaned = _NULL_OR_CONTROL_RE.sub(" ", text)
    # Normalize excessive blank lines to max 2
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned.strip()


def normalize_content_type(content_type: str, filename: str) -> str:
    """Resolve an allowed MIME type, using a filename only for generic browser MIME types."""
    normalized_type = content_type.lower().split(";")[0].strip()
    if normalized_type in SUPPORTED_MIME_TYPES:
        return normalized_type

    if normalized_type not in {"", "application/octet-stream"}:
        raise BadRequestError("Unsupported document type. Upload plain text, Markdown, or PDF.")

    lower_name = filename.lower()
    if lower_name.endswith((".txt", ".text")):
        return "text/plain"
    if lower_name.endswith((".md", ".markdown")):
        return "text/markdown"
    if lower_name.endswith(".pdf"):
        return "application/pdf"
    raise BadRequestError("Unsupported document type. Upload plain text, Markdown, or PDF.")


def parse_document(content: bytes, content_type: str, filename: str) -> str:
    """Extract plain text from document content bytes.

    Raises BadRequestError on invalid formats, oversized content, or unextractable text.
    """
    if len(content) == 0:
        raise BadRequestError("Document is empty.")

    if len(content) > MAX_DOCUMENT_BYTES:
        raise BadRequestError("Document exceeds maximum size of 10MB.")

    normalized_type = normalize_content_type(content_type, filename)
    if normalized_type == "application/pdf" and not content.startswith(b"%PDF-"):
        raise BadRequestError("The uploaded file is not a valid PDF document.")
    if (
        normalized_type in {"text/plain", "text/markdown", "text/x-markdown"}
        and b"\x00" in content
    ):
        raise BadRequestError("Text documents may not contain binary data.")

    if normalized_type in ("text/plain", "text/markdown", "text/x-markdown"):
        try:
            raw_text = content.decode("utf-8")
        except UnicodeDecodeError:
            try:
                raw_text = content.decode("latin-1")
            except Exception as exc:
                raise BadRequestError("Unable to decode text document encoding.") from exc
    elif normalized_type == "application/pdf":
        raw_text = _extract_pdf_text(content)
    else:
        raise BadRequestError("Unsupported document type. Upload plain text, Markdown, or PDF.")

    sanitized = sanitize_text(raw_text)
    if not sanitized:
        raise BadRequestError("Document contains no extractable text.")

    return sanitized


def _extract_pdf_text(content: bytes) -> str:
    try:
        reader = PdfReader(io.BytesIO(content))
        if reader.is_encrypted:
            if not reader.decrypt(""):
                raise BadRequestError("Password-protected PDF documents are not supported.")

        if len(reader.pages) > MAX_PDF_PAGES:
            raise BadRequestError("PDF documents may not contain more than 200 pages.")

        pages_text: list[str] = []
        extracted_characters = 0
        for page in reader.pages:
            page_text = page.extract_text() or ""
            if page_text.strip():
                extracted_characters += len(page_text)
                if extracted_characters > MAX_EXTRACTED_CHARACTERS:
                    raise BadRequestError("Document contains too much extractable text.")
                pages_text.append(page_text.strip())

        return "\n\n".join(pages_text)
    except BadRequestError:
        raise
    except PyPdfError as exc:
        raise BadRequestError("Malformed or corrupt PDF document.") from exc
    except Exception as exc:
        raise BadRequestError("Failed to parse PDF document.") from exc
