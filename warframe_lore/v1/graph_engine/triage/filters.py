"""Universal structural filters and encyclopedic prose scoring (zero universe rules)."""

from __future__ import annotations

import re

from ..documents import SourceChunk

_SKIP_URL_TOKENS = (
    "package-lock.json",
    "package.json",
    "yarn.lock",
    "pnpm-lock",
    "tsconfig",
    "docker-compose",
    "dockerfile",
    "requirements.txt",
    "pyproject.toml",
    "/.vscode/",
    "/i18n/",
    ".lzma",
    "publicexport/manifest/",
    "/eula",
    "privacy-policy",
    "terms-of-service",
    "terms-of-use",
    "cookie-policy",
    "code-of-conduct",
    "/dmca",
    "/gdpr",
    "droptable",
    "community-art-pack",
    "/community/creators",
    "creator-program",
)
_SKIP_TITLE_TOKENS = (
    "end user license",
    "privacy policy",
    "terms of service",
    "terms of use",
    "cookie policy",
    "hotfix ",
    "pc drops",
    "drop table",
    "animation set",
    "package-lock",
    "license.md",
    "community art pack",
    "new player guide",
    "returning player guide",
    "creator program",
    "buff & debuff",
    "maneuvers",
    "keybindings",
    "mastery rank",
)
_SKIP_SECTIONS = (
    "gallery",
    "media",
    "videos",
    "see also",
    "external links",
    "references",
    "navbox",
    "patch history",
    "update history",
    "release history",
    "acquisition",
    "drop locations",
    "manufacturing",
    "crafting",
    "bugs",
    "fixes",
    "bug fixes",
    "optimizations",
    "known issues",
    "stats",
    "statistics",
)
_HIGH_VALUE_SECTIONS = (
    "overview",
    "lore",
    "history",
    "story",
    "synopsis",
    "plot",
    "biography",
    "background",
    "origins",
    "personality",
    "psychology",
    "ideology",
    "philosophy",
    "politics",
    "chronology",
    "timeline",
    "summary",
    "lead",
)
_SENTENCE_END_RE = re.compile(r"[.!?](?:\s|$)")
_DROP_LINE_RE = re.compile(r"\b\d+(?:\.\d+)?\s*%|\{\s*\"[a-zA-Z0-9_]+\"\s*:")
_PROPER_NOUN_RE = re.compile(r"\b[A-ZÀ-ÖØ-Þ][a-zà-öø-ÿ]{2,}")


def is_noise_chunk(
    chunk: SourceChunk, doc_title: str = "", *, strict: bool = True
) -> bool:
    """Return True when a chunk is non-encyclopedic technical or tabular noise."""
    url_low = chunk.url.lower()
    title_low = doc_title.lower()
    sec_low = chunk.section.lower().strip()
    if any(tok in url_low for tok in _SKIP_URL_TOKENS):
        return True
    if any(tok in title_low for tok in _SKIP_TITLE_TOKENS):
        return True
    if sec_low and any(tok in sec_low for tok in _SKIP_SECTIONS):
        return True
    text = chunk.text.strip()
    if strict and len(text) < 140 and not _SENTENCE_END_RE.search(text):
        return True
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if len(lines) >= 5:
        noisy = sum(
            1 for ln in lines if _DROP_LINE_RE.search(ln) or _digit_ratio(ln) > 0.32
        )
        if noisy / len(lines) >= 0.42:
            return True
    if "/patch-notes/" in url_low and not _is_narrative_patch_intro(chunk, text):
        return True
    return False


def score_chunk(chunk: SourceChunk, doc_title: str = "") -> float:
    """Assign an encyclopedic relevance score to rank chunks within a document."""
    text = chunk.text.strip()
    if not text:
        return 0.0
    score = 1.0
    url_low = chunk.url.lower()
    sec_low = chunk.section.lower()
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


def _is_narrative_patch_intro(chunk: SourceChunk, text: str) -> bool:
    if not chunk.chunk_id.endswith(("::0", "::1")):
        return False
    low = text.lower()
    if low.count("fixed ") >= 3 or low.count("* fixed") >= 2:
        return False
    return len(_SENTENCE_END_RE.findall(text)) >= 3
