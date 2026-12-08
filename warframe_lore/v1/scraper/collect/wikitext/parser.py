"""Generic wikitext-to-Markdown cleaning and section splitting for RAG."""

from __future__ import annotations

import re
from typing import Any

from ..language import detect_language
from .inline import clean_inline, parse_infobox_row
from .sanitize import sanitize_wikitext

_HEADING = re.compile(r"^(={2,6})\s*(.+?)\s*\1\s*$")
_BULLET = re.compile(r"^(\*+)\s*(.+)$")
_CATEGORIES = re.compile(
    r"\[\[(?:Category|Catégorie|Categorie):([^\]|]+)(?:\|[^\]]*)?\]\]", re.I
)
_SPECULATION = (
    "fanon",
    "non-canon",
    "non canon",
    "speculation",
    "hors canon",
)


def wikitext_to_markdown(text: str) -> str:
    """Convert generic wiki markup to clean Markdown while keeping infobox facts."""
    presanitized = sanitize_wikitext(str(text))
    lines: list[str] = []
    for raw in presanitized.splitlines():
        line = raw.strip()
        if not line or line.startswith(("!", "{|", "|}", "|-")):
            continue
        if line.startswith("|"):
            if kv := parse_infobox_row(line):
                lines.append(kv)
            continue
        heading = _HEADING.match(line)
        if heading:
            lines.append(f"{'#' * len(heading.group(1))} {heading.group(2)}")
            continue
        line = clean_inline(line)
        if not line:
            continue
        bullet = _BULLET.match(line)
        if bullet:
            pad = "  " * (len(bullet.group(1)) - 1)
            lines.append(f"{pad}- {bullet.group(2).strip()}")
        else:
            lines.append(line)
    return "\n".join(lines).strip()


def split_sections(page_title: str, markdown: str) -> list[dict[str, str]]:
    """Split Markdown into RAG chunks keyed by level-two headings."""
    sections: list[dict[str, str]] = []
    current, buffer = "", []
    for line in markdown.splitlines():
        if line.startswith("## "):
            sections.append(_section(page_title, current, buffer))
            current, buffer = line[3:].strip(), []
        else:
            buffer.append(line)
    sections.append(_section(page_title, current, buffer))
    return [s for s in sections if s["contenu"] or s["section"]]


def normalize_sections(value: Any) -> list[dict[str, str]]:
    """Normalize legacy or malformed section lists into typed records."""
    if not isinstance(value, list):
        return []
    return [
        _section(
            str(r.get("titre_page", "") or ""),
            str(r.get("section", "") or ""),
            str(r.get("contenu", "") or "").splitlines(),
        )
        for item in value
        for r in (item if isinstance(item, dict) else {},)
    ]


def canon_status(title: str, categories: list[str], text: str) -> str:
    """Flag speculative pages generically, without universe-specific rules."""
    sample = " ".join([title, " ".join(categories), text[:1000]]).lower()
    return "speculation" if any(word in sample for word in _SPECULATION) else "canon"


def categories_from_wikitext(text: str) -> list[str]:
    """Collect inline category links from wikitext."""
    return [match.strip() for match in _CATEGORIES.findall(str(text))]


def page_metadata(
    title: str,
    url: str,
    api: str,
    categories: list[str],
    touched: str,
    revid: str,
    markdown: str,
    wikitext: str,
) -> dict[str, Any]:
    """Build the generic structured record consumed by exports and RAG."""
    labels = list(dict.fromkeys(list(categories) + categories_from_wikitext(wikitext)))
    return {
        "page_title": title,
        "category": ", ".join(labels),
        "categories": labels,
        "last_updated": touched,
        "language": detect_language(url, markdown),
        "canon_status": canon_status(title, labels, markdown),
        "content_markdown": markdown,
        "sections": split_sections(title, markdown),
        "page_url": url,
        "_source": api,
        "source_api": api,
        "touched": touched,
        "revid": revid,
    }


def _section(title: str, heading: str, lines: list[str]) -> dict[str, str]:
    body = "\n".join(lines).strip()
    return {"titre_page": str(title), "section": heading, "contenu": body}
