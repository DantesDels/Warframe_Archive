"""Declarative noise policy: generic non-encyclopedic filters and blueprint merge."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ...blueprint import Blueprint

SKIP_URL_TOKENS = (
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
    "/charity",
    "/product/",
    "game-awards",
    "returning-player",
    "new-player-guide",
    "beginners-guide",
    "-access",
    "/access-",
)
SKIP_TITLE_TOKENS = (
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
    "t-shirt",
    "product page",
    "store page",
    "patch history",
    "weapon comparison",
    "offerings",
    "vendor offerings",
    "known bugs",
)
SKIP_TITLE_WORDS = (
    "skin",
    "bundle",
    "collection",
    "accessories",
    "cosmetic",
    "deluxe",
    "heirloom",
    "shirt",
    "apparel",
    "charity",
    "mission summary",
    "survival mission",
    "hud",
    "mechanics",
    "drop table",
)
SKIP_SECTIONS = (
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
    "build requirements",
    "offerings",
    "vendor offerings",
    "bugs",
    "known bugs",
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
STAT_MARKERS = (
    "critical chance",
    "crit chance",
    "crit multiplier",
    "status chance",
    "base damage",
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
    "drop table",
    "polarity",
    "patch history",
    "offerings",
    "vendor offerings",
    "known bugs",
    "build requirements",
    "sell price",
    "exclusive cosmetics",
    "get instant access",
    "limited-time bundle",
)
NARRATIVE_SECTION_HINTS = (
    "lore",
    "history",
    "story",
    "biography",
    "background",
    "origins",
    "synopsis",
    "plot",
    "codex",
    "chronology",
)


@dataclass(frozen=True, slots=True)
class NoisePolicy:
    """Declarative non-encyclopedic content filter, extensible from the blueprint."""

    url_tokens: tuple[str, ...] = SKIP_URL_TOKENS
    title_tokens: tuple[str, ...] = SKIP_TITLE_TOKENS
    title_words: tuple[str, ...] = SKIP_TITLE_WORDS
    promotional_categories: tuple[str, ...] = (
        "patch notes", "hotfixes", "promotional",
    )
    stat_markers: tuple[str, ...] = STAT_MARKERS
    bulk_line_ratio: float = 0.42
    bulk_min_lines: int = 5
    stat_hit_threshold: int = 3


DEFAULT_NOISE_POLICY = NoisePolicy()


def _merged(base: tuple[str, ...], extra: tuple[str, ...]) -> tuple[str, ...]:
    return tuple(dict.fromkeys((*base, *extra)))


def noise_policy_from_blueprint(blueprint: Blueprint | None = None) -> NoisePolicy:
    """Merge declarative ``content_filters`` tokens on top of the generic defaults."""
    if blueprint is None or not blueprint.content_filters:
        return DEFAULT_NOISE_POLICY
    extra = {
        key: tuple(str(item).lower() for item in values)
        for key, values in blueprint.content_filters.items()
    }
    return NoisePolicy(
        url_tokens=_merged(SKIP_URL_TOKENS, extra.get("url_tokens", ())),
        title_tokens=_merged(SKIP_TITLE_TOKENS, extra.get("title_tokens", ())),
        title_words=_merged(SKIP_TITLE_WORDS, extra.get("title_words", ())),
        promotional_categories=_merged(
            DEFAULT_NOISE_POLICY.promotional_categories,
            extra.get("promotional_categories", ()),
        ),
        stat_markers=_merged(STAT_MARKERS, extra.get("stat_markers", ())),
    )
