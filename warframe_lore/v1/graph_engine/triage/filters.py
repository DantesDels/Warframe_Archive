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
    "/patch-notes/",
    "/patch_notes/",
    "/hotfix",
    "/changelog",
    "/release-notes",
    "/update-notes",
    "/supporter-pack",
    "/merch",
    "/store/",
    "/shop/",
    "/promocode",
    "/twitch-drops",
    "/giveaway",
    "game-awards",
    "returning-player",
    "new-player-guide",
    "beginners-guide",
    "-access",
    "/access-",
)
_SKIP_TITLE_TOKENS = (
    "end user license",
    "privacy policy",
    "terms of service",
    "terms of use",
    "cookie policy",
    "hotfix",
    "patch notes",
    "release notes",
    "update notes",
    "changelog",
    "pc drops",
    "drop table",
    "animation set",
    "package-lock",
    "license.md",
    "community art pack",
    "new player guide",
    "returning player",
    "beginner's guide",
    "beginners guide",
    "creator program",
    "buff & debuff",
    "maneuvers",
    "keybindings",
    "mastery rank",
    "game awards",
    "twitch drops",
    "supporter pack",
    "starter pack",
    "founder pack",
    "season pass",
    "battle pass",
    "access pack",
    "instant access",
    "giveaway",
    "sweepstakes",
    "devstream",
    "community stream",
    "merch",
    "patch history",
    "weapon comparison",
)
_SKIP_TITLE_WORDS = (
    "skin",
    "bundle",
    "collection",
    "accessories",
    "cosmetic",
    "deluxe",
    "heirloom",
    "mission summary",
    "survival mission",
    "hud",
    "mechanics",
    "drop table",
)
_SKIP_TITLE_WORD_RE = re.compile(
    r"\b(?:" + "|".join(re.escape(w) for w in _SKIP_TITLE_WORDS) + r")\b",
    re.IGNORECASE,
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
    "characteristics",
    "arsenal",
    "cosmetics",
    "skins",
    "trivia",
    "mission summary",
    "survival mission",
    "hud",
    "mechanics",
    "drop table",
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
_STAT_MARKERS = (
    "critical chance",
    "crit chance",
    "crit multiplier",
    "status chance",
    "fire rate",
    "reload time",
    "reload speed",
    "magazine size",
    "ammo max",
    "attack speed",
    "damage falloff",
    "projectile speed",
    "crafting cost",
    "blueprint cost",
    "drop chance",
    "sell price",
    "exclusive cosmetics",
    "get instant access",
    "limited-time bundle",
)
_SENTENCE_END_RE = re.compile(r"[.!?](?:\s|$)")
_DROP_LINE_RE = re.compile(r"\b\d+(?:\.\d+)?\s*%|\{\s*\"[a-zA-Z0-9_]+\"\s*:")
_PROPER_NOUN_RE = re.compile(r"\b[A-ZÀ-ÖØ-Þ][a-zà-öø-ÿ]{2,}")
_PATCH_BULLET_RE = re.compile(
    r"(?:^|\n)\s*(?:[-*•]\s*)?(?:fixed|changed|added|adjusted|optimized)\s+",
    re.IGNORECASE,
)


def is_noise_document(title: str, url: str, text: str, category: str = "") -> bool:
    """Return True when a whole document is patch/marketing/stat/boilerplate noise."""
    url_low, title_low, cat_low = url.lower(), title.lower(), category.lower()
    if any(tok in url_low for tok in _SKIP_URL_TOKENS):
        return True
    if any(tok in title_low for tok in _SKIP_TITLE_TOKENS):
        return True
    if _SKIP_TITLE_WORD_RE.search(title_low):
        return True
    if any(tok in cat_low for tok in ("patch notes", "hotfixes", "promotional")):
        return True
    return _is_stat_or_patch_sheet(text)


def is_noise_chunk(
    chunk: SourceChunk, doc_title: str = "", *, strict: bool = True
) -> bool:
    """Return True when a chunk is non-encyclopedic technical or tabular noise."""
    sec_low = chunk.section.lower().strip()
    if sec_low and any(tok in sec_low for tok in _SKIP_SECTIONS):
        return True
    text = chunk.text.strip()
    if is_noise_document(doc_title, chunk.url, text):
        return True
    if strict and len(text) < 140 and not _SENTENCE_END_RE.search(text):
        return True
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if len(lines) >= 5:
        noisy = sum(
            1 for ln in lines if _DROP_LINE_RE.search(ln) or _digit_ratio(ln) > 0.32
        )
        if noisy / len(lines) >= 0.42:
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


def _is_stat_or_patch_sheet(text: str) -> bool:
    low = text.lower()
    if len(_PATCH_BULLET_RE.findall(text)) >= 3:
        return True
    stat_hits = sum(1 for m in _STAT_MARKERS if m in low)
    if stat_hits >= 3 and len(_SENTENCE_END_RE.findall(text)) < 4:
        return True
    return False
