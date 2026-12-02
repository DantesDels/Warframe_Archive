"""Inline wikitext markup and infobox attribute cleaning helpers."""

from __future__ import annotations

import re

_TEMPLATE = re.compile(r"\{\{([^{}]*)\}\}")
_FILE_OR_CAT = re.compile(
    r"\[\[(?:File|Fichier|Image|Media|Category|Catégorie|Categorie):[^\]]*\]\]",
    re.I,
)
_INTERNAL_LINK = re.compile(r"\[\[([^\]|#]+)(?:#[^\]|]*)?(?:\|([^\]]+))?\]\]")
_EXTERNAL_LINK = re.compile(r"\[(https?://[^\s\]]+)\s+([^\]]+)\]")
_REF = re.compile(r"<ref[^>]*>.*?</ref>|<ref[^>]*/?>", re.S | re.I)
_HTML_COMMENT = re.compile(r"<!--.*?-->", re.S)
_KV_ROW = re.compile(r"^\|\s*([A-Za-zÀ-ÿ0-9_ -]{2,32})\s*=\s*(.+)$")
_DROP_TEMPLATES = frozenset({
    "infobox", "navbox", "cite", "reflist", "references", "main", "see also",
    "gallery", "stub", "cleanup", "toc", "clear", "documentation", "module",
    "portal", "quotebox", "hatnote", "distinguish", "about", "redirect",
})
_INFOBOX_SKIP_KEYS = frozenset({
    "image", "imagesize", "caption", "width", "style", "align", "bg", "color",
    "header", "subheader", "above", "below", "icon", "logo", "alt", "map",
})


def clean_inline(line: str) -> str:
    """Strip inline wiki templates, refs, file links and formatting quotes."""
    line = _FILE_OR_CAT.sub("", _HTML_COMMENT.sub("", _REF.sub("", line)))
    for _ in range(5):
        nxt = _TEMPLATE.sub(_template_text, line)
        if nxt == line:
            break
        line = nxt
    line = _INTERNAL_LINK.sub(lambda m: (m.group(2) or m.group(1)).strip(), line)
    line = _EXTERNAL_LINK.sub(lambda m: f"{m.group(2)} ({m.group(1)})", line)
    return " ".join(line.replace("'''", "").replace("''", "").split()).strip()


def parse_infobox_row(line: str) -> str:
    """Convert ``| key = value`` infobox lines into Markdown bullet attributes."""
    match = _KV_ROW.match(line)
    if not match:
        return ""
    key = match.group(1).strip().replace("_", " ")
    if key.lower() in _INFOBOX_SKIP_KEYS:
        return ""
    val = clean_inline(match.group(2))
    if not val or val.startswith("{{"):
        return ""
    return f"- **{key}** : {val}"


def _template_text(match: re.Match[str]) -> str:
    parts = [p.strip() for p in match.group(1).split("|")]
    if not parts or not parts[0]:
        return ""
    name = parts[0].lower()
    if any(name.startswith(d) for d in _DROP_TEMPLATES) or any(
        "=" in p for p in parts[1:]
    ):
        return ""
    pos = [p for p in parts[1:] if p and not p.startswith("#")]
    if len(pos) == 1:
        return pos[0]
    return pos[1] if len(pos) == 2 and len(pos[1]) <= 60 else ""
