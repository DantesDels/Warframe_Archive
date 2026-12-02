"""Normalize documents into generic structured RAG page records."""

from __future__ import annotations

import re
from typing import Any

from ...collect.wikitext import normalize_sections

_UNSAFE = re.compile(r"[^A-Za-z0-9À-ÿ_-]+")
_NOISE_CATS = (
    "births", "deaths", "articles with", "articles using", "all article",
    "short description", "disambiguation", "use mdy", "use dmy",
    "use american", "living people", "stubs", "pages using", "cs1",
    "wikidata", "infobox", "official website", "male actors", "voice actors",
    "emigrants", "award winners", "musical groups", "video games",
    "windows games", "playstation", "deprecated", "template", "updateme",
)
_GEAR_TOKENS = ("weapons", "helmet", "components", "mods", "skins", "items", "armor")


def slug(value: str, fallback: str = "General") -> str:
    """Return a filesystem-safe, readable bucket or universe label."""
    cleaned = _UNSAFE.sub("_", str(value).strip())
    return cleaned.strip("_") or fallback


def bucket_title(doc: dict[str, Any]) -> str:
    """Choose a generic semantic lore bucket from category, title, URL and docType."""
    raw_cat = str(doc.get("category") or "").strip()
    title = str(doc.get("page_title") or doc.get("title") or "").strip()
    url = str(doc.get("page_url") or doc.get("url") or "").lower()
    t_low = title.lower()
    cats = [
        c.strip() for c in raw_cat.split(",")
        if c.strip() and not any(n in c.lower() for n in _NOISE_CATS)
    ]
    c_low = " | ".join(c.lower() for c in cats)
    if cats and len(cats) == 1 and not _matches_generic_domain(t_low, c_low, url):
        return cats[0]
    if "/transcript" in t_low or "transcript" in c_low:
        return "Lore_Dialogues_Quetes"
    if "/quotes" in t_low or "/citations" in t_low or "dialogue" in c_low:
        return "Lore_Dialogues_Quotes"
    if "fragment" in t_low or "fragment" in c_low:
        return "Lore_Fragments"
    is_gear = any(k in c_low for k in _GEAR_TOKENS)
    if (
        "/quest-guide/" in url
        or "(quest)" in t_low
        or (("quest" in c_low or "quêtes" in c_low) and not is_gear)
    ):
        return "Lore_Quetes"
    if "character" in c_low or "personnages" in c_low:
        return "Lore_Characters"
    if any(k in c_low for k in ("faction", "organization", "organisation")):
        return "Lore_Cosmologie_Factions"
    if cats:
        return cats[0]
    if any(k in c_low for k in ("lore", "story", "history", "histoire")):
        return "Lore_Univers_Histoire"
    return str(doc.get("docType") or "General").strip() or "General"


def _matches_generic_domain(t_low: str, c_low: str, url: str) -> bool:
    tokens = (
        "/transcript", "/quotes", "/citations", "quest", "quêtes",
        "character", "personnages", "faction", "fragment",
    )
    return "/quest-guide/" in url or any(tok in t_low or tok in c_low for tok in tokens)


def page_record(doc: dict[str, Any]) -> dict[str, Any]:
    """Build the metadata + content record used by every structured export."""
    markdown = str(doc.get("content_markdown") or doc.get("content") or "")
    return {
        "page_title": str(doc.get("page_title") or doc.get("title") or ""),
        "category": bucket_title(doc),
        "last_updated": str(doc.get("last_updated") or ""),
        "language": str(doc.get("language") or "en"),
        "canon_status": str(doc.get("canon_status") or "canon"),
        "content_markdown": markdown,
        "sections": _sections(doc.get("sections")),
        "_source": str(doc.get("source_api") or doc.get("sourceId") or ""),
        "page_url": str(doc.get("page_url") or doc.get("url") or ""),
    }


def _sections(value: Any) -> list[dict[str, str]]:
    return normalize_sections(value)
