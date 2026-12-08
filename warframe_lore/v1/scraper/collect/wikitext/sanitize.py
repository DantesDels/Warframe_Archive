"""Deterministic multi-line wikitext sanitizer for indexing, archives and prose."""

from __future__ import annotations

import re

from .template_clean import replace_template

_HTML_COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)
_BLOCK_TAG_RE = re.compile(
    r"<(gallery|tabber|noinclude|imagemap|timeline|ref)\b[^>]*>.*?</\1>",
    re.DOTALL | re.IGNORECASE,
)
_VOID_TAG_RE = re.compile(
    r"</?(?:section|nowiki|onlyinclude|includeonly|ref|tabber|gallery|br|hr)\b[^>]*/?>",
    re.IGNORECASE,
)
_MAGIC_WORD_RE = re.compile(r"__[A-Z_]{3,}__")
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


def sanitize_wikitext(text: str, *, preserve_wikilinks: bool = False) -> str:
    """Strip raw MediaWiki templates, section/gallery tags and interwiki noise."""
    if not text:
        return ""
    cleaned = _HTML_COMMENT_RE.sub("", text)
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
    cleaned = _EXT_LINK_RE.sub(lambda m: (m.group(2) or "").strip(), cleaned)
    cleaned = cleaned.replace("'''", "").replace("''", "")
    lines = [ln.rstrip() for ln in cleaned.splitlines()]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()
