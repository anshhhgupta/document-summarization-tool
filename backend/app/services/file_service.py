"""
Handles all file I/O concerns:
  - Validation (type, size, magic bytes)
  - Secure storage (uuid-prefixed filenames)
  - Text extraction (delegated to document_processor)
  - Cleanup of orphaned files
"""
import logging
import os
import re
import unicodedata
import uuid

from fastapi import UploadFile

from app.core.config import get_settings
from app.core.exceptions import FileTooLargeError, UnsupportedFileTypeError
from app.services.document_processor import DocumentProcessor, ExtractionResult

logger = logging.getLogger(__name__)
settings = get_settings()

# Magic-byte signatures for allowed types
_MAGIC: dict[str, list[bytes]] = {
    "pdf":  [b"%PDF"],
    "docx": [b"PK\x03\x04"],   # ZIP-based (OOXML)
    "txt":  [],                  # no reliable magic bytes — fall back to extension
}


# ---------------------------------------------------------------------------
# Public helpers
# ---------------------------------------------------------------------------

def validate_and_read(file: UploadFile) -> tuple[str, bytes]:
    """
    Reads the file into memory, checks size and type.
    Returns (file_extension, raw_bytes).
    Raises FileTooLargeError or UnsupportedFileTypeError on failure.
    """
    raw = file.file.read()
    file.file.seek(0)  # reset for any downstream reader

    # Size check
    if len(raw) > settings.max_file_size_bytes:
        raise FileTooLargeError(settings.max_file_size_mb)

    # Extension check
    ext = _extension(file.filename or "")
    if ext not in settings.allowed_extensions_list:
        raise UnsupportedFileTypeError(settings.allowed_extensions_list)

    # Magic-byte check (skip for txt — no reliable signature)
    if ext != "txt":
        expected = _MAGIC[ext]
        if not any(raw.startswith(sig) for sig in expected):
            raise UnsupportedFileTypeError(settings.allowed_extensions_list)

    return ext, raw


def save_file(raw: bytes, original_name: str, ext: str) -> tuple[str, str]:
    """
    Writes bytes to uploads/<uuid>_<safe_name>.
    Returns (stored_filename, full_path).
    """
    os.makedirs(settings.upload_dir, exist_ok=True)
    safe_name = _secure_filename(original_name)
    stored_name = f"{uuid.uuid4().hex}_{safe_name}"
    path = os.path.join(settings.upload_dir, stored_name)

    with open(path, "wb") as f:
        f.write(raw)

    logger.debug("Saved upload: %s (%d bytes)", path, len(raw))
    return stored_name, path


def extract_text(raw: bytes, ext: str) -> ExtractionResult:
    """
    Delegates to DocumentProcessor and returns a structured ExtractionResult.
    Raises RuntimeError on extraction failure (caller decides how to handle).
    """
    return DocumentProcessor.process(raw, ext)


def delete_file(file_path: str) -> None:
    """Silently removes a file from disk if it exists."""
    try:
        if os.path.exists(file_path):
            os.remove(file_path)
            logger.debug("Deleted file: %s", file_path)
    except OSError as exc:
        logger.warning("Could not delete %s: %s", file_path, exc)


def word_count(text: str) -> int:
    return len(text.split())


# ---------------------------------------------------------------------------
# Private helpers
# ---------------------------------------------------------------------------

def _extension(filename: str) -> str:
    """Returns lowercase extension without the dot, e.g. 'pdf'."""
    return os.path.splitext(filename)[-1].lstrip(".").lower()


def _secure_filename(filename: str) -> str:
    """
    Strips path separators and non-ASCII chars, collapses whitespace to
    underscores — similar to Werkzeug's secure_filename.
    """
    filename = unicodedata.normalize("NFKD", filename)
    filename = filename.encode("ascii", "ignore").decode("ascii")
    filename = re.sub(r"[^\w.\-]", "_", filename)
    filename = re.sub(r"_+", "_", filename).strip("_.")
    return filename or "upload"
