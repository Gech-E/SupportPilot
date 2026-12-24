"""Request and document size limits shared by routes and middleware."""

from typing import Final

MAX_DOCUMENT_BYTES: Final[int] = 10 * 1024 * 1024
UPLOAD_REQUEST_OVERHEAD_BYTES: Final[int] = 64 * 1024
MAX_DOCUMENT_REQUEST_BYTES: Final[int] = MAX_DOCUMENT_BYTES + UPLOAD_REQUEST_OVERHEAD_BYTES
MAX_ANSWER_REQUEST_BYTES: Final[int] = 16 * 1024
