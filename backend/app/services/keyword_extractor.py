"""
Keyword extraction service using spaCy.

Three extraction strategies — all run in a single nlp() pass:

1. KEYWORDS  — noun chunks scored by TF-IDF-style term frequency,
               filtered by part-of-speech (NOUN, PROPN, ADJ+NOUN).
               These are the statistically prominent content terms.

2. ENTITIES  — spaCy NER (named entity recognition).
               Returns PERSON, ORG, GPE, PRODUCT, EVENT, LAW, WORK_OF_ART,
               NORP, FAC, LOC labels with their canonical text.

3. TOPICS    — coarse thematic labels derived from the distribution of
               entity types + dominant noun-chunk lemmas.
               Lightweight alternative to full topic modelling (LDA) that
               requires no extra model or training data.

Usage:
    from app.services.keyword_extractor import KeywordExtractor, ExtractionOutput
    from app.core.config import get_settings

    KeywordExtractor.load(get_settings().spacy_model)
    result: ExtractionOutput = KeywordExtractor.extract(text, top_n=15)
"""

from __future__ import annotations

import logging
import math
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import spacy as _spacy_type
    from spacy.language import Language

logger = logging.getLogger(__name__)

# spaCy NER labels we care about
_ENTITY_LABELS = {
    "PERSON", "ORG", "GPE", "PRODUCT", "EVENT",
    "LAW", "WORK_OF_ART", "NORP", "FAC", "LOC",
}

# POS tags allowed for noun-chunk head words (keywords + topics)
_CONTENT_POS = {"NOUN", "PROPN"}

# Stopwords that slip through POS filtering
_EXTRA_STOPS = {
    "thing", "way", "time", "year", "day", "people", "man", "woman",
    "place", "part", "use", "number", "lot", "end", "example",
}

# Map entity label distributions to human-readable topic names
_ENTITY_TOPIC_MAP: dict[str, str] = {
    "PERSON":     "People & Individuals",
    "ORG":        "Organizations & Companies",
    "GPE":        "Geography & Locations",
    "LOC":        "Geography & Locations",
    "FAC":        "Geography & Locations",
    "PRODUCT":    "Products & Technology",
    "EVENT":      "Events",
    "LAW":        "Law & Policy",
    "WORK_OF_ART": "Arts & Culture",
    "NORP":       "Groups & Nationalities",
}

# Singleton
_nlp: "Language | None" = None
_model_name: str = ""


# ---------------------------------------------------------------------------
# Lifecycle
# ---------------------------------------------------------------------------

def load_nlp(model_name: str = "en_core_web_sm") -> None:
    """
    Load the spaCy model once at application startup.
    Safe to call multiple times — skips if already loaded.
    """
    global _nlp, _model_name
    if _nlp is not None:
        return
    import spacy
    logger.info("Loading spaCy model: %s", model_name)
    _nlp = spacy.load(model_name)
    _model_name = model_name
    logger.info("spaCy model loaded: %s", model_name)


def get_nlp() -> "Language":
    if _nlp is None:
        raise RuntimeError("spaCy model not loaded. Call load_nlp() at startup.")
    return _nlp


# ---------------------------------------------------------------------------
# Result dataclasses
# ---------------------------------------------------------------------------

@dataclass
class KeywordItem:
    text: str
    score: float
    source: str        # "keyword" | "entity" | "topic"
    ner_label: str | None = None


@dataclass
class ExtractionOutput:
    keywords: list[KeywordItem]    # TF-IDF noun-chunk keywords
    entities: list[KeywordItem]    # NER named entities
    topics: list[KeywordItem]      # inferred thematic topics
    model_used: str = ""

    @property
    def all_items(self) -> list[KeywordItem]:
        return self.keywords + self.entities + self.topics


# ---------------------------------------------------------------------------
# Main extractor
# ---------------------------------------------------------------------------

class KeywordExtractor:

    @classmethod
    def extract(
        cls,
        text: str,
        top_n: int = 15,
    ) -> ExtractionOutput:
        """
        Run all three extraction strategies on `text` in a single nlp() call.

        Args:
            text:   Cleaned document text.
            top_n:  Max number of keywords AND entities to return each.
                    Topics are always ≤ 5 regardless.

        Returns:
            ExtractionOutput with .keywords, .entities, .topics lists.
        """
        if not text or not text.strip():
            return ExtractionOutput(keywords=[], entities=[], topics=[], model_used=_model_name)

        nlp = get_nlp()

        # spaCy has a max doc length guard — process in chunks if needed
        doc = _safe_parse(nlp, text)

        keywords = cls._extract_keywords(doc, top_n)
        entities = cls._extract_entities(doc, top_n)
        topics = cls._infer_topics(doc, entities)

        logger.debug(
            "Extracted keywords=%d entities=%d topics=%d",
            len(keywords), len(entities), len(topics),
        )
        return ExtractionOutput(
            keywords=keywords,
            entities=entities,
            topics=topics,
            model_used=_model_name,
        )

    # ------------------------------------------------------------------
    # Strategy 1 — TF-IDF keyword scoring over noun chunks
    # ------------------------------------------------------------------

    @classmethod
    def _extract_keywords(cls, doc: "spacy.tokens.Doc", top_n: int) -> list[KeywordItem]:  # type: ignore[name-defined]
        """
        Score noun chunks by term frequency × inverse document frequency (TF).
        Since we have a single document, IDF is approximated by penalising
        very common short tokens with a log-length bonus instead.

        Score formula:
            score = TF(lemma) × log(1 + len(surface_form))
        """
        tf: Counter[str] = Counter()
        lemma_to_surface: dict[str, str] = {}

        for chunk in doc.noun_chunks:
            # Only keep chunks whose ROOT is a content POS
            if chunk.root.pos_ not in _CONTENT_POS:
                continue
            if chunk.root.is_stop:
                continue
            lemma = chunk.root.lemma_.lower().strip()
            if not lemma or lemma in _EXTRA_STOPS or len(lemma) < 3:
                continue

            tf[lemma] += 1
            # Prefer longer surface forms (more informative)
            existing = lemma_to_surface.get(lemma, "")
            if len(chunk.text) > len(existing):
                lemma_to_surface[lemma] = chunk.text.strip()

        if not tf:
            return []

        total = sum(tf.values())
        scored = [
            KeywordItem(
                text=lemma_to_surface[lemma],
                score=round((count / total) * math.log(1 + len(lemma_to_surface[lemma])), 6),
                source="keyword",
            )
            for lemma, count in tf.items()
        ]
        scored.sort(key=lambda x: x.score, reverse=True)
        return scored[:top_n]

    # ------------------------------------------------------------------
    # Strategy 2 — Named entity recognition
    # ------------------------------------------------------------------

    @classmethod
    def _extract_entities(cls, doc: "spacy.tokens.Doc", top_n: int) -> list[KeywordItem]:  # type: ignore[name-defined]
        """
        Deduplicate entities by (normalised text, label), score by frequency.
        """
        freq: Counter[tuple[str, str]] = Counter()
        for ent in doc.ents:
            if ent.label_ not in _ENTITY_LABELS:
                continue
            key = (ent.text.strip(), ent.label_)
            freq[key] += 1

        if not freq:
            return []

        total = sum(freq.values())
        seen_lower: dict[str, KeywordItem] = {}  # deduplicate by lowercase text

        for (text, label), count in freq.most_common(top_n * 2):
            lower = text.lower()
            score = round(count / total, 6)
            if lower not in seen_lower or seen_lower[lower].score < score:
                seen_lower[lower] = KeywordItem(
                    text=text,
                    score=score,
                    source="entity",
                    ner_label=label,
                )

        result = sorted(seen_lower.values(), key=lambda x: x.score, reverse=True)
        return result[:top_n]

    # ------------------------------------------------------------------
    # Strategy 3 — Topic inference from entity distribution + noun-chunks
    # ------------------------------------------------------------------

    @classmethod
    def _infer_topics(
        cls,
        doc: "spacy.tokens.Doc",  # type: ignore[name-defined]
        entities: list[KeywordItem],
    ) -> list[KeywordItem]:
        """
        Infer up to 5 coarse topics from:
          a) Entity label distribution → mapped to human-readable topic names
          b) Dominant noun-chunk lemma clusters not covered by entity topics
        """
        topic_scores: dict[str, float] = defaultdict(float)

        # a) Entity-driven topics
        for item in entities:
            if item.ner_label and item.ner_label in _ENTITY_TOPIC_MAP:
                topic_name = _ENTITY_TOPIC_MAP[item.ner_label]
                topic_scores[topic_name] += item.score

        # b) Noun-chunk frequency clusters (top lemmas by sentence position)
        sent_positions: Counter[str] = Counter()
        for sent_idx, sent in enumerate(doc.sents):
            for token in sent:
                if token.pos_ in _CONTENT_POS and not token.is_stop:
                    lemma = token.lemma_.lower()
                    if len(lemma) >= 4 and lemma not in _EXTRA_STOPS:
                        # Earlier sentences weighted higher (abstract/intro)
                        weight = 1.0 / (1 + sent_idx * 0.05)
                        sent_positions[lemma] += weight

        # Fold top content-lemma clusters into topics if not already covered
        covered_words = {
            w.lower()
            for topic in topic_scores
            for w in topic.split()
        }
        for lemma, weight in sent_positions.most_common(20):
            if lemma in covered_words:
                continue
            # Capitalise the lemma as a simple topic label
            topic_name = lemma.capitalize()
            topic_scores[topic_name] += round(weight / sum(sent_positions.values()), 6)

        if not topic_scores:
            return []

        total = sum(topic_scores.values())
        items = [
            KeywordItem(
                text=name,
                score=round(score / total, 6),
                source="topic",
            )
            for name, score in sorted(topic_scores.items(), key=lambda x: x[1], reverse=True)
        ]
        return items[:5]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _safe_parse(nlp: "Language", text: str) -> "spacy.tokens.Doc":  # type: ignore[name-defined]
    """
    Parse text respecting spaCy's nlp.max_length.
    For very large documents, truncate to the limit with a warning.
    spaCy processes the full character sequence — not chunked like BART —
    so truncation here only affects very large docs (>1M chars by default).
    """
    limit = nlp.max_length
    if len(text) > limit:
        logger.warning(
            "Text length %d exceeds spaCy limit %d — truncating for NLP pass",
            len(text), limit,
        )
        text = text[:limit]
    return nlp(text)
