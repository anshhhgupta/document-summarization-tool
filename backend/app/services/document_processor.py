"""
Document processing service.

Responsibilities:
  - Extract text from PDF (pdfplumber), DOCX (python-docx), TXT
  - Clean and normalise extracted text
  - Handle large files via page/chunk streaming (never loads all text into
    one giant string until the final join)
  - Return a structured ExtractionResult dataclass

Usage:
    from app.services.document_processor import DocumentProcessor, ExtractionResult

    result: ExtractionResult = DocumentProcessor.process(raw_bytes, "pdf")
    print(result.text, result.word_count, result.page_count)
"""

from __future__ import annotations

import io
import logging
import re
from dataclasses import dataclass, field

import pdfplumber
from docx import Document as DocxDocument

logger = logging.getLogger(__name__)

# Characters that should never appear in clean prose
_CONTROL_CHAR_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
# Three or more blank lines → two blank lines
_EXCESS_BLANK_LINES_RE = re.compile(r"\n{3,}")
# Trailing whitespace on each line
_TRAILING_SPACE_RE = re.compile(r"[ \t]+$", re.MULTILINE)
# Multiple spaces / tabs within a line → single space
_MULTI_SPACE_RE = re.compile(r"[ \t]{2,}")

# pdfplumber extraction settings — tuned for dense text documents
_PDF_EXTRACT_SETTINGS = {
    "x_tolerance": 3,
    "y_tolerance": 3,
}


# ---------------------------------------------------------------------------
# Result dataclass
# ---------------------------------------------------------------------------

@dataclass
class PageResult:
    """Structured data for a single page / section."""
    page_number: int          # 1-based
    raw_text: str             # text before cleaning
    cleaned_text: str         # text after cleaning
    char_count: int
    word_count: int


@dataclass
class ExtractionResult:
    """Structured output returned by DocumentProcessor.process()."""
    file_type: str                       # "pdf" | "docx" | "txt"
    text: str                            # full cleaned text (all pages joined)
    pages: list[PageResult] = field(default_factory=list)
    page_count: int = 0
    word_count: int = 0
    char_count: int = 0
    # Metadata extracted where available
    title: str | None = None
    author: str | None = None
    # Any non-fatal warnings encountered during extraction
    warnings: list[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Main processor
# ---------------------------------------------------------------------------

class DocumentProcessor:
    """
    Stateless processor — all methods are class-level.
    Call DocumentProcessor.process(raw, ext) as the single entry point.
    """

    @classmethod
    def process(cls, raw: bytes, ext: str) -> ExtractionResult:
        """
        Dispatch to the correct extractor based on file extension.

        Args:
            raw:  Raw file bytes (already read from disk or memory).
            ext:  Lowercase extension without dot: "pdf" | "docx" | "txt".

        Returns:
            ExtractionResult with cleaned text and structured metadata.

        Raises:
            ValueError: for unsupported extensions.
            RuntimeError: wraps extraction-level errors with context.
        """
        ext = ext.lower().lstrip(".")
        dispatch = {
            "pdf": cls._process_pdf,
            "docx": cls._process_docx,
            "txt": cls._process_txt,
        }
        if ext not in dispatch:
            raise ValueError(f"Unsupported file type: {ext!r}")

        try:
            result = dispatch[ext](raw)
        except (ValueError, RuntimeError):
            raise
        except Exception as exc:
            raise RuntimeError(f"Extraction failed for {ext!r}: {exc}") from exc

        logger.info(
            "Extracted %s — pages=%d words=%d chars=%d warnings=%d",
            ext, result.page_count, result.word_count,
            result.char_count, len(result.warnings),
        )
        return result

    # ------------------------------------------------------------------
    # PDF — pdfplumber
    # ------------------------------------------------------------------

    @classmethod
    def _process_pdf(cls, raw: bytes) -> ExtractionResult:
        pages: list[PageResult] = []
        warnings: list[str] = []
        title: str | None = None
        author: str | None = None

        with pdfplumber.open(io.BytesIO(raw)) as pdf:
            # Extract document metadata when available
            meta = pdf.metadata or {}
            title = _coerce_str(meta.get("Title"))
            author = _coerce_str(meta.get("Author"))

            for i, page in enumerate(pdf.pages, start=1):
                try:
                    raw_text = page.extract_text(**_PDF_EXTRACT_SETTINGS) or ""
                except Exception as exc:
                    warning = f"Page {i}: extraction error — {exc}"
                    logger.warning(warning)
                    warnings.append(warning)
                    raw_text = ""

                cleaned = clean_text(raw_text)
                pages.append(
                    PageResult(
                        page_number=i,
                        raw_text=raw_text,
                        cleaned_text=cleaned,
                        char_count=len(cleaned),
                        word_count=_count_words(cleaned),
                    )
                )

        full_text = "\n\n".join(p.cleaned_text for p in pages if p.cleaned_text)
        return ExtractionResult(
            file_type="pdf",
            text=full_text,
            pages=pages,
            page_count=len(pages),
            word_count=_count_words(full_text),
            char_count=len(full_text),
            title=title,
            author=author,
            warnings=warnings,
        )

    # ------------------------------------------------------------------
    # DOCX — python-docx
    # ------------------------------------------------------------------

    @classmethod
    def _process_docx(cls, raw: bytes) -> ExtractionResult:
        warnings: list[str] = []
        doc = DocxDocument(io.BytesIO(raw))

        # Core properties (may be absent)
        title: str | None = None
        author: str | None = None
        try:
            props = doc.core_properties
            title = props.title or None
            author = props.author or None
        except Exception:
            pass

        # Treat each paragraph as a "page unit" for structured output.
        # Group into logical sections of ~500 words to keep PageResult
        # counts meaningful for large documents.
        sections: list[PageResult] = []
        buffer: list[str] = []
        buffer_words = 0
        section_idx = 1
        SECTION_WORD_LIMIT = 500

        def _flush_buffer() -> None:
            nonlocal buffer, buffer_words, section_idx
            if not buffer:
                return
            raw_text = "\n".join(buffer)
            cleaned = clean_text(raw_text)
            sections.append(
                PageResult(
                    page_number=section_idx,
                    raw_text=raw_text,
                    cleaned_text=cleaned,
                    char_count=len(cleaned),
                    word_count=_count_words(cleaned),
                )
            )
            buffer = []
            buffer_words = 0
            section_idx += 1

        for para in doc.paragraphs:
            text = para.text.strip()
            if not text:
                continue
            wc = _count_words(text)
            buffer.append(text)
            buffer_words += wc
            if buffer_words >= SECTION_WORD_LIMIT:
                _flush_buffer()

        _flush_buffer()  # remainder

        full_text = "\n\n".join(s.cleaned_text for s in sections if s.cleaned_text)
        return ExtractionResult(
            file_type="docx",
            text=full_text,
            pages=sections,
            page_count=len(sections),
            word_count=_count_words(full_text),
            char_count=len(full_text),
            title=title,
            author=author,
            warnings=warnings,
        )

    # ------------------------------------------------------------------
    # TXT — plain text
    # ------------------------------------------------------------------

    @classmethod
    def _process_txt(cls, raw: bytes) -> ExtractionResult:
        warnings: list[str] = []

        # Encoding detection — UTF-8 → UTF-16 → latin-1 fallback
        text: str | None = None
        for encoding in ("utf-8-sig", "utf-16", "latin-1"):
            try:
                text = raw.decode(encoding)
                break
            except (UnicodeDecodeError, ValueError):
                continue

        if text is None:
            # Should never reach here (latin-1 decodes anything), but be safe
            text = raw.decode("latin-1", errors="replace")
            warnings.append("Encoding detection failed; used latin-1 with replacement chars")

        cleaned = clean_text(text)

        # Split into ~500-word chunks for consistent PageResult structure
        chunks = _chunk_text(cleaned, chunk_words=500)
        pages = [
            PageResult(
                page_number=i,
                raw_text=chunk,
                cleaned_text=chunk,
                char_count=len(chunk),
                word_count=_count_words(chunk),
            )
            for i, chunk in enumerate(chunks, start=1)
        ]

        return ExtractionResult(
            file_type="txt",
            text=cleaned,
            pages=pages,
            page_count=len(pages),
            word_count=_count_words(cleaned),
            char_count=len(cleaned),
            warnings=warnings,
        )


# ---------------------------------------------------------------------------
# Text cleaning utilities  (public — reusable by other services)
# ---------------------------------------------------------------------------

def clean_text(text: str) -> str:
    """
    Normalise extracted text:
      1. Strip control characters (nulls, form feeds, etc.)
      2. Collapse multiple spaces/tabs within a line to one space
      3. Strip trailing whitespace from each line
      4. Collapse 3+ consecutive blank lines to 2
      5. Strip leading/trailing whitespace from the whole string
    """
    if not text:
        return ""
    text = _CONTROL_CHAR_RE.sub("", text)
    text = _MULTI_SPACE_RE.sub(" ", text)
    text = _TRAILING_SPACE_RE.sub("", text)
    text = _EXCESS_BLANK_LINES_RE.sub("\n\n", text)
    return text.strip()


# ---------------------------------------------------------------------------
# Private helpers
# ---------------------------------------------------------------------------

def _count_words(text: str) -> int:
    """Fast word count — splits on any whitespace."""
    return len(text.split()) if text else 0


def _coerce_str(value: object) -> str | None:
    """Convert PDF metadata value to str, return None for empty/None."""
    if value is None:
        return None
    s = str(value).strip()
    return s if s else None


def _chunk_text(text: str, chunk_words: int = 500) -> list[str]:
    """
    Split text into chunks of approximately `chunk_words` words.
    Splits on word boundaries; never cuts in the middle of a word.
    Used to produce PageResult entries for flat TXT files.
    """
    words = text.split()
    if not words:
        return []
    chunks: list[str] = []
    for start in range(0, len(words), chunk_words):
        chunks.append(" ".join(words[start : start + chunk_words]))
    return chunks
