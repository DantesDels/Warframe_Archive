"""Cover, TOC, heading shift and Wikilink-to-anchor transforms for GrimoireCompiler."""

from __future__ import annotations

import re
from datetime import UTC, datetime
from pathlib import Path

from ...scraper.slugs import slugify

_WIKILINK_RE = re.compile(r"(?<!!)\[\[([^\]|\n]+)(?:\|([^\]\n]+))?\]\]")
_CANVAS_EMBED_RE = re.compile(r"^!\[\[[^\]]+\.canvas\]\]\s*$", re.MULTILINE)


def chapter_sort_key(path: Path) -> tuple[int, str]:
    """Order overview notes first, indexes second, and chapters alphabetically."""
    name = path.name
    if name.startswith("00_"):
        return (0, name)
    if name == "_Index.md":
        return (1, name)
    return (2, name.casefold())


def extract_h1(body: str) -> str:
    """Extract the top-level Markdown H1 title from a Vault note body."""
    for line in body.splitlines():
        if line.startswith("# "):
            return line[2:].strip()
    return ""


def render_cover(
    universe: str, persona: str, book_count: int, chapter_count: int
) -> str:
    """Render the Grimoire cover block with universe metadata and narrator persona."""
    stamp = datetime.now(UTC).strftime("%Y-%m-%d")
    epigraph = f"\n> *Voix narrative : {persona.strip()}*\n" if persona.strip() else ""
    return "\n".join(
        [
            f"# {universe.upper()} — GRIMOIRE ENCYCLOPÉDIQUE INTÉGRAL",
            "",
            "**Atlas Historique, Politique, Biographique et Lexicographique**",
            epigraph,
            f"- **Univers** : {universe}",
            f"- **Structure** : {book_count} Livres · {chapter_count} Chapitres",
            f"- **Édition générée le** : {stamp}",
            "",
            "---",
        ]
    )


def render_toc(
    books: list[tuple[str, str, str, list[tuple[str, str, str]]]],
) -> str:
    """Render the multi-level anchored Table of Contents across all books."""
    lines = ["## Sommaire Général", ""]
    for roman, title, b_anchor, chapters in books:
        lines.append(
            f"- **[{roman} — {title}](#{b_anchor})** ({len(chapters)} entrées)"
        )
        for c_title, c_anchor, _body in chapters:
            lines.append(f"  - [{c_title}](#{c_anchor})")
    lines.append("\n---")
    return "\n".join(lines)


def transform_chapter(body: str, chap_anchor: str, anchor_map: dict[str, str]) -> str:
    """Shift chapter headings under H2 and rewrite Wikilinks to internal anchors."""
    cleaned = _CANVAS_EMBED_RE.sub("", body).strip()
    out_lines = [f'<a id="{chap_anchor}"></a>']
    in_fence = False
    first_h1_seen = False

    def _replace_wl(match: re.Match[str]) -> str:
        target = match.group(1).strip().rsplit("/", 1)[-1]
        label = (match.group(2) or target).strip()
        anc = anchor_map.get(target.casefold()) or anchor_map.get(slugify(target))
        return f"[{label}](#{anc})" if anc else f"**{label}**"

    for line in cleaned.splitlines():
        if line.strip().startswith(("```", "~~~")):
            in_fence = not in_fence
            out_lines.append(line)
        elif in_fence:
            out_lines.append(line)
        elif line.startswith("# ") and not first_h1_seen:
            first_h1_seen = True
            out_lines.append(f"### {line[2:].strip()}")
        elif line.startswith("#"):
            hashes = len(line) - len(line.lstrip("#"))
            out_lines.append("#" * min(6, hashes + 2) + " " + line[hashes:].strip())
        else:
            out_lines.append(_WIKILINK_RE.sub(_replace_wl, line))
    return "\n".join(out_lines)
