"""Surgical deterministic post-generation wikilinking of entity mentions.

Mentions of entity names and aliases become ``[[Official Name|Alias]]`` links
while enforcing strict case-sensitivity on short tokens (<= 4 chars by default),
multilingual FR/EN stopwords, and protected Markdown/URL/path/code zones.
"""

from __future__ import annotations

import re
from collections.abc import Collection, Iterable

from ..graph_engine.models import Entity
from ..scraper.semantic.models import canonical_key

_GENERIC_STOPWORDS: frozenset[str] = frozenset(
    {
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
        "bleed",
        "boss",
        "bosses",
        "brother",
        "captain",
        "chapter",
        "character",
        "characters",
        "child",
        "children",
        "class",
        "cold",
        "commander",
        "concept",
        "concepts",
        "corrosive",
        "data",
        "dawn",
        "day",
        "dusk",
        "elle",
        "elles",
        "empire",
        "enemies",
        "enemy",
        "enfant",
        "enfants",
        "era",
        "eras",
        "eux",
        "event",
        "events",
        "faction",
        "factions",
        "father",
        "fille",
        "fils",
        "gas",
        "general",
        "général",
        "group",
        "groups",
        "heat",
        "history",
        "impact",
        "index",
        "item",
        "items",
        "joueur",
        "joueurs",
        "jour",
        "king",
        "leader",
        "leaders",
        "leur",
        "leurs",
        "lexicon",
        "light",
        "location",
        "locations",
        "lord",
        "lore",
        "lui",
        "magnetic",
        "master",
        "member",
        "members",
        "mere",
        "mère",
        "mission",
        "missions",
        "mode",
        "mon",
        "mother",
        "night",
        "nos",
        "nuit",
        "order",
        "origin",
        "part",
        "pere",
        "père",
        "player",
        "players",
        "puncture",
        "queen",
        "quest",
        "quests",
        "quete",
        "quête",
        "radiation",
        "rank",
        "relais",
        "relay",
        "relays",
        "rien",
        "sa",
        "ses",
        "shadow",
        "sister",
        "slash",
        "soi",
        "son",
        "source",
        "sources",
        "syndicate",
        "syndicates",
        "system",
        "systems",
        "target",
        "targets",
        "ton",
        "tous",
        "tout",
        "toxin",
        "type",
        "unit",
        "units",
        "unknown",
        "update",
        "updates",
        "viral",
        "void",
        "vos",
        "war",
        "wars",
        "weapon",
        "weapons",
        "world",
        "worlds",
    }
)

_PROTECTED_RE = re.compile(
    r"("
    r"`[^`\n]*`"
    r"|\[\[[^\]\n]*\]\]"
    r"|\[[^\]\n]+\]\([^)\n]+\)"
    r"|<[^>\n]+>"
    r"|https?://[^\s)\]>]+"
    r"|(?:(?<=^)|(?<=[\s(\[\"'`]))/[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.+-]*)*"
    r"|\b[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.+-]+)+"
    r"|(?:[A-Za-z]:)?(?:\\[A-Za-z0-9_.+-]+)+"
    r")"
)
_CALLOUT_HEAD_RE = re.compile(r"^>\s*\[![A-Za-z]+\]")


def _is_linkable_surface(surface: str, stopwords: frozenset[str]) -> bool:
    clean = surface.strip()
    if len(clean) < 3 or "/" in clean or "\\" in clean or clean.startswith("<"):
        return False
    low = clean.casefold()
    return low not in stopwords and canonical_key(clean) not in stopwords


def _surface_maps(
    entities: Iterable[Entity],
    self_name: str,
    stopwords: frozenset[str],
    cs_max_len: int,
) -> tuple[dict[str, str], dict[str, str]]:
    exact_map: dict[str, str] = {}
    ci_map: dict[str, str] = {}
    self_low = self_name.strip().casefold()
    for entity in entities:
        if entity.name.strip().casefold() == self_low:
            continue
        for raw_surface in [entity.name, *entity.aliases]:
            surface = raw_surface.strip()
            if not _is_linkable_surface(surface, stopwords):
                continue
            low = surface.casefold()
            if low == self_low:
                continue
            if len(surface) <= cs_max_len:
                if surface[0].isupper() and surface not in exact_map:
                    exact_map[surface] = entity.name
            elif low not in ci_map:
                ci_map[low] = entity.name
    return exact_map, ci_map


def _link_line(
    line: str,
    pattern: re.Pattern[str],
    exact_map: dict[str, str],
    ci_map: dict[str, str],
    cs_max_len: int,
) -> str:
    def replace(match: re.Match[str]) -> str:
        matched = match.group(0)
        if matched in exact_map:
            official = exact_map[matched]
        elif len(matched) > cs_max_len and matched.casefold() in ci_map:
            official = ci_map[matched.casefold()]
        else:
            return matched
        if matched.casefold() == official.casefold():
            return f"[[{official}]]"
        return f"[[{official}|{matched}]]"

    parts = _PROTECTED_RE.split(line)
    for index in range(0, len(parts), 2):
        parts[index] = pattern.sub(replace, parts[index])
    return "".join(parts)


def autolink(
    text: str,
    entities: Iterable[Entity],
    self_name: str = "",
    *,
    stopwords: Collection[str] = (),
    case_sensitive_max_len: int = 4,
) -> str:
    """Link known entity mentions outside protected zones and technical paths."""
    merged_sw = _GENERIC_STOPWORDS | frozenset(
        s.strip().casefold() for s in stopwords if s
    )
    cs_len = max(0, int(case_sensitive_max_len))
    exact_map, ci_map = _surface_maps(entities, self_name, merged_sw, cs_len)
    all_surfaces = {*exact_map.keys(), *ci_map.keys()}
    if not all_surfaces:
        return text
    ordered = sorted(all_surfaces, key=lambda s: (-len(s), s))
    pattern = re.compile(
        r"\b(" + "|".join(re.escape(s) for s in ordered) + r")\b",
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
        if (
            in_code_fence
            or stripped.startswith("#")
            or _CALLOUT_HEAD_RE.match(stripped)
        ):
            continue
        lines[index] = _link_line(line, pattern, exact_map, ci_map, cs_len)
    return "".join(lines)
