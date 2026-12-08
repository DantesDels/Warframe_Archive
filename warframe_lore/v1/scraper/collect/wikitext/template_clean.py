"""Template rendering helpers for deterministic wikitext sanitization."""

from __future__ import annotations

import re

_QUOTE_TPLS = ("quote", "blockquote", "cquote")
_STAT_INFOBOX_KINDS = (
    "weapon",
    "enemy",
    "item",
    "mod",
    "cosmetic",
    "skin",
    "armor",
    "ability",
    "drop",
)
_NARRATIVE_INFOBOX_KEYS = frozenset(
    {
        "affiliation",
        "allegiance",
        "faction",
        "factions",
        "genre",
        "creator",
        "author",
        "title",
        "role",
        "occupation",
        "leader",
        "leaders",
        "ruler",
        "government",
        "regime",
        "capital",
        "location",
        "region",
        "era",
        "date",
        "conflict",
        "belligerents",
        "outcome",
        "status",
        "species",
        "origin",
    }
)
_DROP_HEADS = frozenset(
    {
        "main",
        "see also",
        "further",
        "hatnote",
        "stub",
        "toc",
        "clear",
        "sic",
    }
)


def replace_template(match: re.Match[str]) -> str:
    """Render narrative quotes/infoboxes and strip layout or stat templates."""
    parts = [p.strip() for p in match.group(1).split("|")]
    if not parts or not parts[0]:
        return ""
    head = parts[0].splitlines()[0].strip().lower()
    args = parts[1:]
    if head.startswith(_QUOTE_TPLS):
        return _format_quote(args)
    if head.startswith("scrollbox"):
        body = " ".join(
            p.split("=", 1)[-1].strip() if "=" in p else p
            for p in args
            if not p.lower().startswith(("height", "width", "style", "title"))
        ).strip()
        return body if len(body) >= 20 else ""
    if head.startswith("infobox") and not any(k in head for k in _STAT_INFOBOX_KINDS):
        return _extract_narrative_infobox("\n".join(match.group(1).splitlines()[1:]))
    if any("=" in p for p in args) or "\n" in match.group(1) or head in _DROP_HEADS:
        return ""
    pos = [p for p in args if p and not p.startswith("#")]
    if len(pos) == 1 and len(pos[0]) <= 80:
        return pos[0]
    return pos[1] if len(pos) == 2 and len(pos[1]) <= 60 else ""


def _format_quote(args: list[str]) -> str:
    pos: list[str] = []
    named: dict[str, str] = {}
    for arg in args:
        if "=" in arg:
            k, v = arg.split("=", 1)
            named[k.strip().lower()] = v.strip()
        elif arg:
            pos.append(arg)
    raw_q = named.get("text") or named.get("quote") or named.get("1")
    quote = " ".join((raw_q or (pos[0] if pos else "")).split())
    if not quote:
        return ""
    raw_s = named.get("speaker") or named.get("author") or named.get("2")
    speaker = " ".join((raw_s or (pos[1] if len(pos) > 1 else "")).split())
    return f"« {quote} » — {speaker}" if speaker else f"« {quote} »"


def _extract_narrative_infobox(raw_rows: str) -> str:
    bullets: list[str] = []
    for line in raw_rows.splitlines():
        row = line.strip().lstrip("|").strip()
        if "=" not in row:
            continue
        key, val = row.split("=", 1)
        clean_key = key.strip().replace("_", " ")
        clean_val = " ".join(val.split()).strip()
        if clean_key.lower() in _NARRATIVE_INFOBOX_KEYS and clean_val:
            bullets.append(f"- **{clean_key}** : {clean_val}")
    return "\n".join(bullets)
