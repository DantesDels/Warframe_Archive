"""Surgical deterministic post-generation wikilinking of entity mentions.

Pure Python pass: mentions of entity names and aliases become
``[[Official Name|Alias]]`` links while strictly protecting YAML frontmatter,
Markdown headings, fenced code/Mermaid blocks, inline code, existing wikilinks,
Markdown link URLs, raw URLs, technical slash-paths, and generic stopwords.
"""

from __future__ import annotations

import re
from collections.abc import Iterable

from ..graph_engine.models import Entity

_GENERIC_STOPWORDS: frozenset[str] = frozenset({
    "act",
    "age",
    "agent",
    "agents",
    "ages",
    "allies",
    "ally",
    "archive",
    "archives",
    "armor",
    "boss",
    "bosses",
    "chapter",
    "character",
    "characters",
    "class",
    "concept",
    "concepts",
    "data",
    "enemies",
    "enemy",
    "era",
    "eras",
    "event",
    "events",
    "faction",
    "factions",
    "group",
    "groups",
    "history",
    "index",
    "item",
    "items",
    "leader",
    "leaders",
    "location",
    "locations",
    "lore",
    "member",
    "members",
    "mission",
    "missions",
    "mode",
    "origin",
    "part",
    "quest",
    "quests",
    "rank",
    "source",
    "sources",
    "syndicate",
    "syndicates",
    "system",
    "systems",
    "target",
    "targets",
    "type",
    "unit",
    "units",
    "unknown",
    "update",
    "updates",
    "war",
    "wars",
    "weapon",
    "weapons",
    "world",
    "worlds",
})

_PROTECTED_RE = re.compile(
    r"("
    r"`[^`\n]*`"
    r"|\[\[[^\]\n]*\]\]"
    r"|\[[^\]\n]+\]\([^)\n]+\)"
    r"|https?://[^\s)\]>]+"
    r"|(?:[A-Za-z0-9_.-]+)?(?:/[A-Za-z0-9_.+-]+){2,}"
    r"|(?:[A-Za-z]:)?(?:\\[A-Za-z0-9_.+-]+){2,}"
    r")"
)


def _is_linkable_surface(surface: str) -> bool:
    clean = surface.strip()
    if len(clean) < 3 or "/" in clean or clean.startswith("<"):
        return False
    return clean.casefold() not in _GENERIC_STOPWORDS


def _surface_map(entities: Iterable[Entity], self_name: str) -> dict[str, str]:
    surfaces: dict[str, str] = {}
    self_low = self_name.casefold()
    for entity in entities:
        if entity.name.casefold() == self_low:
            continue
        for surface in [entity.name, *entity.aliases]:
            if not _is_linkable_surface(surface):
                continue
            low = surface.casefold()
            if low != self_low and low not in surfaces:
                surfaces[low] = entity.name
    return surfaces


def _link_line(line: str, pattern: re.Pattern[str], surfaces: dict[str, str]) -> str:
    def replace(match: re.Match[str]) -> str:
        matched = match.group(0)
        official = surfaces[matched.casefold()]
        if matched.casefold() == official.casefold():
            return f"[[{official}]]"
        return f"[[{official}|{matched}]]"

    parts = _PROTECTED_RE.split(line)
    for index in range(0, len(parts), 2):
        parts[index] = pattern.sub(replace, parts[index])
    return "".join(parts)


def autolink(text: str, entities: Iterable[Entity], self_name: str = "") -> str:
    """Link known entity mentions outside protected zones and technical paths."""
    surfaces = _surface_map(entities, self_name)
    if not surfaces:
        return text
    ordered = sorted(surfaces, key=lambda surface: (-len(surface), surface))
    pattern = re.compile(
        r"\b(" + "|".join(re.escape(surface) for surface in ordered) + r")\b",
        re.IGNORECASE,
    )
    lines = text.splitlines(keepends=True)
    in_frontmatter = bool(lines and lines[0].strip() == "---")
    in_code_fence = False
    for index, line in enumerate(lines):
        stripped = line.strip()
        if in_frontmatter:
            if index > 0 and stripped == "---":
                in_frontmatter = False
            continue
        if stripped.startswith(("```", "~~~")):
            in_code_fence = not in_code_fence
            continue
        if in_code_fence or stripped.startswith("#"):
            continue
        lines[index] = _link_line(line, pattern, surfaces)
    return "".join(lines)
