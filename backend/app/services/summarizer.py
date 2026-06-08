"""
Summarization service.

Model: sshleifer/distilbart-cnn-12-6
  - 6x smaller than facebook/bart-large-cnn (~300 MB vs 1.6 GB)
  - 3-4x faster on CPU (~2-5s per chunk vs 8-30s)
  - Comparable quality for document/news summarization
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass

from app.db.models.summary import SummaryType
from app.core.config import get_settings

logger = logging.getLogger(__name__)

# Swap here to go back to full model: "facebook/bart-large-cnn"
MODEL_NAME = "sshleifer/distilbart-cnn-12-6"

_model = None
_tokenizer = None

# distilbart max input is 1024 tokens (~700 words safe limit)
_CHUNK_WORD_LIMIT = 500
_CHUNK_OVERLAP_WORDS = 30

_TOKEN_CONFIG: dict[SummaryType, dict[str, int]] = {
    SummaryType.SHORT:    {"min_length": 30,  "max_length": 80},
    SummaryType.MEDIUM:   {"min_length": 60,  "max_length": 160},
    SummaryType.DETAILED: {"min_length": 120, "max_length": 300},
}


# ---------------------------------------------------------------------------
# Lifecycle
# ---------------------------------------------------------------------------

def load_model() -> None:
    global _model, _tokenizer
    settings = get_settings()

    if settings.summarizer_provider == "gemini":
        if settings.gemini_api_key:
            logger.info("Summarization configured to use Gemini API: %s", settings.gemini_model)
            return
        else:
            logger.warning("summarizer_provider set to 'gemini' but GEMINI_API_KEY is not set. Falling back to local model.")

    if _model is not None:
        return

    logger.info("Loading local summarization model: %s", MODEL_NAME)
    from transformers import AutoModelForSeq2SeqLM, AutoTokenizer

    _tokenizer = AutoTokenizer.from_pretrained(MODEL_NAME)
    _model = AutoModelForSeq2SeqLM.from_pretrained(MODEL_NAME)
    logger.info("Local summarization model loaded successfully")


def _get_model_and_tokenizer():
    if _model is None or _tokenizer is None:
        raise RuntimeError("Local summarization model not loaded. Call load_model() at startup.")
    return _model, _tokenizer


# ---------------------------------------------------------------------------
# Result dataclass
# ---------------------------------------------------------------------------

@dataclass
class SummaryResult:
    summary_text: str
    summary_type: SummaryType
    model_used: str
    chunk_count: int
    processing_time_ms: int


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def summarize(text: str, summary_type: SummaryType) -> SummaryResult:
    if not text or not text.strip():
        raise ValueError("Cannot summarise empty text")

    settings = get_settings()
    use_gemini = settings.summarizer_provider == "gemini" and settings.gemini_api_key

    if use_gemini:
        return _summarize_with_gemini(text, summary_type, settings)
    
    # Otherwise fall back to local model
    token_cfg = _TOKEN_CONFIG[summary_type]
    t0 = time.perf_counter()

    chunks = _split_into_chunks(text, _CHUNK_WORD_LIMIT, _CHUNK_OVERLAP_WORDS)
    logger.debug("Summarising locally %d chunk(s) for type=%s", len(chunks), summary_type)

    if len(chunks) == 1:
        summary_text = _summarise_chunk(chunks[0], token_cfg)
    else:
        chunk_summaries = [_summarise_chunk(chunk, token_cfg) for chunk in chunks]
        merged = " ".join(chunk_summaries)
        summary_text = _summarise_chunk(merged, token_cfg)

    elapsed_ms = int((time.perf_counter() - t0) * 1000)
    logger.info("Local summary done — type=%s chunks=%d time=%dms", summary_type, len(chunks), elapsed_ms)

    return SummaryResult(
        summary_text=summary_text,
        summary_type=summary_type,
        model_used=MODEL_NAME,
        chunk_count=len(chunks),
        processing_time_ms=elapsed_ms,
    )


def _summarize_with_gemini(text: str, summary_type: SummaryType, settings) -> SummaryResult:
    from google import genai
    from google.genai import types

    t0 = time.perf_counter()

    prompt_guideline = ""
    if summary_type == SummaryType.SHORT:
        prompt_guideline = "Write a short summary (around 30-80 words) of the document below. Keep it very concise."
    elif summary_type == SummaryType.MEDIUM:
        prompt_guideline = "Write a medium summary (around 60-160 words) of the document below. Provide standard details."
    elif summary_type == SummaryType.DETAILED:
        prompt_guideline = "Write a detailed summary (around 120-300 words) of the document below. Retain key arguments, details, and structure."

    prompt = f"{prompt_guideline}\n\nDOCUMENT:\n{text}"

    try:
        client = genai.Client(api_key=settings.gemini_api_key)
        response = client.models.generate_content(
            model=settings.gemini_model,
            contents=prompt,
            config=types.GenerateContentConfig(
                system_instruction=(
                    "You are an expert document summarizer. Summarize the provided document accurately, "
                    "sticking strictly to the information in the source text. Do not add introductory "
                    "comments like 'Here is a summary...' or 'This document is about...', just output the summary text directly."
                ),
                temperature=0.2,
            )
        )
        summary_text = response.text.strip()
    except Exception as exc:
        logger.error("Gemini API call failed: %s", exc)
        raise RuntimeError(f"Gemini summarization failed: {exc}") from exc

    elapsed_ms = int((time.perf_counter() - t0) * 1000)
    logger.info("Gemini summary done — type=%s time=%dms", summary_type, elapsed_ms)

    return SummaryResult(
        summary_text=summary_text,
        summary_type=summary_type,
        model_used=settings.gemini_model,
        chunk_count=1,
        processing_time_ms=elapsed_ms,
    )


# ---------------------------------------------------------------------------
# Private helpers
# ---------------------------------------------------------------------------

def _summarise_chunk(text: str, token_cfg: dict[str, int]) -> str:
    import torch
    model, tokenizer = _get_model_and_tokenizer()
    try:
        inputs = tokenizer(
            text,
            return_tensors="pt",
            max_length=1024,
            truncation=True,
        )
        with torch.no_grad():
            ids = model.generate(
                inputs["input_ids"],
                min_length=token_cfg["min_length"],
                max_length=token_cfg["max_length"],
                num_beams=1,          # greedy — 4x faster on CPU vs beam search
                do_sample=False,
                no_repeat_ngram_size=3,
                early_stopping=False, # not valid with greedy, silences warning
            )
        return tokenizer.decode(ids[0], skip_special_tokens=True).strip()
    except Exception as exc:
        raise RuntimeError(f"Inference failed: {exc}") from exc


def _split_into_chunks(text: str, chunk_words: int, overlap_words: int) -> list[str]:
    words = text.split()
    if not words:
        return []
    if len(words) <= chunk_words:
        return [text]

    chunks: list[str] = []
    step = chunk_words - overlap_words
    for start in range(0, len(words), step):
        end = start + chunk_words
        chunks.append(" ".join(words[start:end]))
        if end >= len(words):
            break
    return chunks
