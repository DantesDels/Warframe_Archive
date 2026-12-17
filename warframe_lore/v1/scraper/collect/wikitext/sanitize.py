"""Deterministic multi-line wikitext sanitizer for indexing, archives and prose."""

from __future__ import annotations

import re

from ...slugs import repair_mojibake
from .template_clean import replace_template

_HTML_COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)
_BLOCK_TAG_RE = re.compile(
    r"<(gallery|tabber|noinclude|imagemap|timeline|ref|templatestyles|style|script|svg)"
    r"\b[^>]*>.*?</\1>",
    re.DOTALL | re.IGNORECASE,
)
_VOID_TAG_RE = re.compile(
    r"</?(?:section|nowiki|onlyinclude|includeonly|ref|tabber|gallery|templatestyles"
    r"|div|span|u|b|i|em|strong|small|big|center|font|sup|sub|p|br|hr"
    r"|table|tr|td|th|thead|tbody)\b[^>]*/?>",
    re.IGNORECASE,
)
_DATA_URI_RE = re.compile(r"data:image/[^\s\"')>]+", re.IGNORECASE)
_MAGIC_WORD_RE = re.compile(r"__[A-Z_]{3,}__", re.IGNORECASE)
_FILE_CAT_RE = re.compile(
    r"\[\[(?:File|Fichier|Image|Media|Category|Catégorie|Categorie):"
    r"(?:[^\[\]]|\[\[[^\]]*\]\])*\]\]",
    re.IGNORECASE,
)
_INTERWIKI_LINK_RE = re.compile(
    r"\[\[(?:af|ar|bg|ca|cs|da|de|el|en|es|et|fa|fi|fr|he|hi|hr|hu|id|it|ja|ko|"
    r"lt|lv|ms|nl|no|pl|pt|ro|ru|sk|sl|sr|sv|th|tr|uk|vi|zh)(?:-[a-z]{2,4})?:"
    r"[^\]\n]+\]\]",
    re.IGNORECASE,
)
_INTERWIKI_LINE_RE = re.compile(
    r"^\s*(?:af|ar|bg|ca|cs|da|de|el|en|es|et|fa|fi|fr|he|hi|hr|hu|id|it|ja|ko|"
    r"lt|lv|ms|nl|no|pl|pt|ro|ru|sk|sl|sr|sv|th|tr|uk|vi|zh)(?:-[a-z]{2,4})?:"
    r"[^\s\]\n][^\n]{0,120}$",
    re.IGNORECASE | re.MULTILINE,
)
_INNER_TPL_RE = re.compile(r"\{\{([^{}]*)\}\}", re.DOTALL)
_UNCLOSED_TPL_RE = re.compile(r"\{\{[^{}]*$", re.DOTALL)
_UNOPENED_TPL_RE = re.compile(r"^[^{}]*\}\}", re.DOTALL)
_TABLE_MARKUP_RE = re.compile(r"^\s*(?:\{\||\|\}|\|-|!).*$", re.MULTILINE)
_RAW_PIPE_KV_RE = re.compile(r"^\s*\|\s*[A-Za-z0-9_ -]{1,36}\s*=.*$", re.MULTILINE)
_WIKI_LINK_RE = re.compile(r"\[\[([^\]|#\n]+)(?:#[^\]|\n]*)?(?:\|([^\]\n]+))?\]\]")
_EXT_LINK_RE = re.compile(r"\[(https?://[^\s\]]+)(?:\s+([^\]]+))?\]")
_BROKEN_LINK_TAIL_RE = re.compile(
    r"(?:^|(?<=[\s(]))"
    r"(?:[A-Z0-9/][^\s\[\]|]{0,60}(?:\s+[A-Z0-9][^\s\[\]|]{0,30}){0,2}|[^\s\[\]|]{1,60})"
    r"\|([^\[\]\n|]{1,80})\]\]"
)
_NON_NARRATIVE_SECTION_RE = re.compile(
    r"(?im)^(?:#{2,4}\s+|={2,4}\s*)"
    r"(?:patch\s+history|update\s+history|release\s+history|bugs|known\s+bugs"
    r"|known\s+issues|offerings|vendor\s+offerings|acquisition|drop\s+locations?"
    r"|drop\s+tables?|manufacturing|crafting|build\s+requirements|gallery|media"
    r"|videos|see\s+also|external\s+links|references|stats|statistics"
    r"|characteristics|cosmetics|skins|trivia|play\s*style|abilities|tips?"
    r"|track\s*list(?:ing)?|soundtrack|controls|trading|matchmaking)\s*=*\s*$"
)
_ANY_SECTION_RE = re.compile(r"(?m)^(?:#{2,4}\s+|={2,4}\s*)\S")


def strip_non_narrative_sections(text: str) -> str:
    """Drop gameplay/stat/bugs/offerings/patch-history sections from archived text."""
    if not text:
        return ""
    lines = text.splitlines()
    out: list[str] = []
    skipping = False
    for line in lines:
        if _NON_NARRATIVE_SECTION_RE.match(line.strip()):
            skipping = True
            continue
        if skipping and _ANY_SECTION_RE.match(line.strip()):
            skipping = False
        if not skipping:
            out.append(line)
    return re.sub(r"\n{3,}", "\n\n", "\n".join(out)).strip()


def _clean_unbalanced_segment(segment: str) -> str:
    cleaned = _BROKEN_LINK_TAIL_RE.sub(r"\1", segment)
    return cleaned.replace("[[", "").replace("]]", "")


def _strip_orphan_brackets(text: str, *, preserve_wikilinks: bool) -> str:
    if not preserve_wikilinks:
        return _clean_unbalanced_segment(text)
    parts = re.split(r"(\[\[[^\[\]\n]+\]\])", text)
    return "".join(
        part if part.startswith("[[") and part.endswith("]]")
        else _clean_unbalanced_segment(part)
        for part in parts
    )


def sanitize_wikitext(text: str, *, preserve_wikilinks: bool = False) -> str:
    """Strip raw MediaWiki templates, section/gallery tags and interwiki noise."""
    if not text:
        return ""
    cleaned = _HTML_COMMENT_RE.sub("", repair_mojibake(text))
    cleaned = _DATA_URI_RE.sub("", cleaned)
    cleaned = _BLOCK_TAG_RE.sub("", cleaned)
    cleaned = _VOID_TAG_RE.sub("", cleaned)
    cleaned = _MAGIC_WORD_RE.sub("", cleaned)
    cleaned = _FILE_CAT_RE.sub("", cleaned)
    cleaned = _INTERWIKI_LINK_RE.sub("", cleaned)
    cleaned = _INTERWIKI_LINE_RE.sub("", cleaned)
    for _ in range(12):
        nxt = _INNER_TPL_RE.sub(replace_template, cleaned)
        if nxt == cleaned:
            break
        cleaned = nxt
    cleaned = _UNCLOSED_TPL_RE.sub("", cleaned)
    if "{{" not in cleaned and "}}" in cleaned:
        cleaned = _UNOPENED_TPL_RE.sub("", cleaned)
    cleaned = cleaned.replace("{{", "").replace("}}", "")
    cleaned = _TABLE_MARKUP_RE.sub("", cleaned)
    cleaned = _RAW_PIPE_KV_RE.sub("", cleaned)
    if not preserve_wikilinks:
        cleaned = _WIKI_LINK_RE.sub(
            lambda m: (m.group(2) or m.group(1)).strip(), cleaned
        )
    cleaned = _strip_orphan_brackets(cleaned, preserve_wikilinks=preserve_wikilinks)
    cleaned = _EXT_LINK_RE.sub(lambda m: (m.group(2) or "").strip(), cleaned)
    cleaned = cleaned.replace("'''", "").replace("''", "")
    lines = [ln.rstrip() for ln in cleaned.splitlines()]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()
