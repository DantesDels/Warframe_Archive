"""Universal structural filters and encyclopedic prose scoring (zero universe rules)."""

from __future__ import annotations

import re
from functools import lru_cache

from ..documents import SourceChunk
from .noise_policy import (
    DEFAULT_NOISE_POLICY,
    NARRATIVE_SECTION_HINTS,
    SKIP_SECTIONS,
    NoisePolicy,
    noise_policy_from_blueprint,
)

__all__ = [
    "DEFAULT_NOISE_POLICY",
    "NoisePolicy",
    "is_noise_chunk",
    "is_noise_document",
    "noise_policy_from_blueprint",
    "score_chunk",
]

_HIGH_VALUE_SECTIONS = (
    "lore", "history", "story", "synopsis", "plot", "biography", "background",
    "origins", "personality", "psychology", "ideology", "philosophy",
    "politics", "chronology", "timeline", "summary", "lead",
)
_SENTENCE_END_RE = re.compile(r"[.!?](?:\s|$)")
_DROP_LINE_RE = re.compile(r"\b\d+(?:\.\d+)?\s*%|\{\s*\"[a-zA-Z0-9_]+\"\s*:")
_PROPER_NOUN_RE = re.compile(r"\b[A-ZÀ-ÖØ-Þ][a-zà-öø-ÿ]{2,}")
_PATCH_BULLET_RE = re.compile(
    r"(?:^|\n)\s*(?:[-*•]\s*)?(?:fixed|changed|added|adjusted|optimized)\s+",
    re.IGNORECASE,
)
_HEADING_RE = re.compile(r"(?:^|\n)\s*(?:#{1,4}\s+|={2,4}\s*)([^\n=#]+)")


@lru_cache(maxsize=8)
def _title_word_pattern(words: tuple[str, ...]) -> re.Pattern[str]:
    return re.compile(
        r"\b(?:" + "|".join(re.escape(w) for w in words) + r")\b",
        re.IGNORECASE,
    )


def _has_narrative_section(text: str) -> bool:
    for match in _HEADING_RE.finditer(text):
        heading = match.group(1).strip().lower()
        if any(hint in heading for hint in NARRATIVE_SECTION_HINTS):
            return True
    return False


def is_noise_document(
    title: str, url: str, text: str, category: str = "",
    *, policy: NoisePolicy | None = None,
) -> bool:
    """Return True when a whole document is patch/marketing/stat/boilerplate noise."""
    pol = policy or DEFAULT_NOISE_POLICY
    url_low, title_low, cat_low = url.lower(), title.lower(), category.lower()
    if any(tok in url_low for tok in pol.url_tokens):
        return True
    if any(tok in title_low for tok in pol.title_tokens):
        return True
    if _title_word_pattern(pol.title_words).search(title_low):
        return True
    if any(tok in cat_low for tok in pol.promotional_categories):
        return True
    return _is_stat_or_patch_sheet(text, pol)


def is_noise_chunk(
    chunk: SourceChunk, doc_title: str = "", *, strict: bool = True,
    policy: NoisePolicy | None = None,
) -> bool:
    """Return True when a chunk is non-encyclopedic technical or tabular noise."""
    pol = policy or DEFAULT_NOISE_POLICY
    sec_low = chunk.section.lower().strip()
    if sec_low and any(tok in sec_low for tok in SKIP_SECTIONS):
        return True
    text = chunk.text.strip()
    if is_noise_document(doc_title, chunk.url, text, policy=pol):
        return True
    if strict and len(text) < 140 and not _SENTENCE_END_RE.search(text):
        return True
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if len(lines) >= pol.bulk_min_lines:
        noisy = sum(
            1 for ln in lines if _DROP_LINE_RE.search(ln) or _digit_ratio(ln) > 0.32
        )
        if noisy / len(lines) >= pol.bulk_line_ratio:
            return True
    return False


def score_chunk(chunk: SourceChunk, doc_title: str = "") -> float:
    """Assign an encyclopedic relevance score to rank chunks within a document."""
    text = chunk.text.strip()
    if not text:
        return 0.0
    score = 1.0
    url_low, sec_low = chunk.url.lower(), chunk.section.lower()
    if chunk.chunk_id.endswith(("::0", "::1")):
        score += 3.5
    if any(sec in sec_low for sec in _HIGH_VALUE_SECTIONS):
        score += 4.0
    if "wikipedia.org" in url_low:
        score += 3.5
    elif "wiki" in url_low or "fandom.com" in url_low:
        score += 2.2
    sentences = len(_SENTENCE_END_RE.findall(text))
    proper = len(_PROPER_NOUN_RE.findall(text))
    score += min(3.5, sentences * 0.35) + min(2.5, proper * 0.08)
    if "/game/" in url_low or "/store/" in url_low or "/media/" in url_low:
        score *= 0.30
    if "/quotes" in url_low or doc_title.lower().endswith("/quotes"):
        score *= 0.40
    if "/transcript" in url_low or "messenger" in url_low:
        score *= 0.65
    return score


def _digit_ratio(line: str) -> float:
    return sum(ch.isdigit() for ch in line) / max(1, len(line))


def _is_stat_or_patch_sheet(text: str, policy: NoisePolicy | None = None) -> bool:
    pol = policy or DEFAULT_NOISE_POLICY
    low = text.lower()
    if len(_PATCH_BULLET_RE.findall(text)) >= 3:
        return True
    stat_hits = sum(1 for m in pol.stat_markers if m in low)
    return stat_hits >= pol.stat_hit_threshold and not _has_narrative_section(text)
