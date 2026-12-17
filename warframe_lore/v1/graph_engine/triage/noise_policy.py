"""Declarative noise policy: generic non-encyclopedic filters and blueprint merge."""

from __future__ import annotations

import re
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
    "/login",
    "/signin",
    "/sign-in",
    "/signup",
    "/sign-up",
    "/register",
    "/convention",
    "/conventions",
    "/autograph",
    "/catering",
    "/calendar",
    "/mustache",
    "/moustache",
    "/fundraiser",
    "/music-policy",
    "/content-policy",
    "/creator-policy",
    "/fan-kit",
    "/press-kit",
    "/2fa",
    "/two-factor",
    "/account",
    "/matchmaking",
    "/multiplayer",
    "/quick-start",
    "/quickstart",
    "/getting-started",
    "/trading",
    "/keybindings",
    "/controls",
    "/soundtrack",
    "/ost",
    "github.com/search",
    "/.github/",
    "/.idea/",
    "/node_modules/",
    "settings.json",
    "launch.json",
    "license.md",
    "readme.md",
    "contributing.md",
    "changelog.md",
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
    "sign in",
    "log in",
    "create an account",
    "start playing today",
    "play for free",
    "player stats",
    "weapon stats",
    "usage stats",
    "farming guide",
    "build guide",
    "leveling guide",
    "tier list",
    "quick start",
    "getting started",
    "multiplayer guide",
    "beginner guide",
    "player guide",
    "how to play",
    "account link",
    "account management",
    "account security",
    "two-factor",
    "two factor",
    "matchmaking",
    "keybindings",
    "controls guide",
    "trading guide",
    "trade system",
    "cosplay contest",
    "community calendar",
    "charity campaign",
    "charity stream",
    "mustache",
    "moustache",
    "music policy",
    "content policy",
    "streaming policy",
    "autograph",
    "catering",
    "panel schedule",
    "event shop",
    "official soundtrack",
    "original soundtrack",
    "tracklist",
    "track list",
    "play style",
    "package.json",
    "tsconfig.json",
    "docker-compose",
    "requirements.txt",
    "settings.json",
    "launch.json",
    "readme.md",
    "contributing.md",
    "dépôts git:",
    "github search",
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
    "login",
    "signin",
    "signup",
    "eula",
    "volunteers",
    "cosplay",
    "contest",
    "contests",
    "bundles",
    "giveaway",
    "giveaways",
    "dockerfile",
    "2fa",
    "matchmaking",
    "keybindings",
    "soundtrack",
    "ost",
    "tracklist",
    "autographs",
    "catering",
    "fundraiser",
    "moustache",
    "mustache",
)
EXACT_NOISE_TITLES = (
    "stats",
    "statistics",
    "login",
    "sign in",
    "log in",
    "readme",
    "license",
    "changelog",
    "settings",
    "volunteers",
    "cosplay",
    "merch",
    "bundles",
    "giveaway",
    "guide",
    "guides",
    "account",
    "navigation",
    "matchmaking",
    "multiplayer",
    "controls",
    "trading",
    "drops",
    "abilities",
    "soundtrack",
    "music",
    "credits",
    "staff",
    "creators",
    "partners",
)
REPO_SKIP_DIRS = (
    ".git",
    ".github",
    ".vscode",
    ".idea",
    ".devcontainer",
    ".husky",
    "node_modules",
    "dist",
    "build",
    "vendor",
    "__pycache__",
    "coverage",
)
REPO_SKIP_FILES = (
    "license",
    "license.md",
    "license.txt",
    "readme",
    "readme.md",
    "contributing.md",
    "code_of_conduct.md",
    "security.md",
    "changelog.md",
    "package.json",
    "package-lock.json",
    "yarn.lock",
    "pnpm-lock.yaml",
    "tsconfig.json",
    "jsconfig.json",
    "settings.json",
    "launch.json",
    "tasks.json",
    "extensions.json",
    "docker-compose.yml",
    "docker-compose.yaml",
    "dockerfile",
    "requirements.txt",
    "constraints.txt",
    "pyproject.toml",
    "setup.cfg",
    "cargo.toml",
    "cargo.lock",
    "go.mod",
    "go.sum",
    "makefile",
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
    "play style",
    "playstyle",
    "abilities",
    "tips",
    "tracklist",
    "track listing",
    "soundtrack",
    "controls",
    "trading",
    "matchmaking",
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
    "play style",
    "playstyle",
    "tracklist",
    "composed by",
    "two-factor authentication",
    "account security",
    "port forwarding",
    "trading tax",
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
    exact_titles: tuple[str, ...] = EXACT_NOISE_TITLES
    promotional_categories: tuple[str, ...] = (
        "patch notes", "hotfixes", "promotional", "merchandise", "store",
        "sales", "cosplay", "contests", "legal", "builds", "farming",
        "conventions", "real-world", "charity", "soundtrack", "soundtracks",
        "music", "user interface", "account", "networking", "matchmaking",
        "trading", "tutorials", "how-to", "crossover", "collaborations",
    )
    stat_markers: tuple[str, ...] = STAT_MARKERS
    repo_skip_dirs: tuple[str, ...] = REPO_SKIP_DIRS
    repo_skip_files: tuple[str, ...] = REPO_SKIP_FILES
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
        exact_titles=_merged(EXACT_NOISE_TITLES, extra.get("exact_titles", ())),
        promotional_categories=_merged(
            DEFAULT_NOISE_POLICY.promotional_categories,
            extra.get("promotional_categories", ()),
        ),
        stat_markers=_merged(STAT_MARKERS, extra.get("stat_markers", ())),
        repo_skip_dirs=_merged(REPO_SKIP_DIRS, extra.get("repo_skip_dirs", ())),
        repo_skip_files=_merged(REPO_SKIP_FILES, extra.get("repo_skip_files", ())),
    )


def is_skipped_repo_path(
    path_or_url: str, policy: NoisePolicy | None = None
) -> bool:
    """Return True when a repository path or file URL is code/config boilerplate."""
    pol = policy or DEFAULT_NOISE_POLICY
    clean = path_or_url.split("?", 1)[0].split("#", 1)[0].replace("\\", "/").strip("/")
    if not clean:
        return False
    parts = [seg.lower() for seg in clean.split("/") if seg]
    if any(seg in pol.repo_skip_dirs for seg in parts[:-1] or parts):
        return True
    return parts[-1] in pol.repo_skip_files


_HEADING_RE = re.compile(r"(?:^|\n)\s*(?:#{1,4}\s+|={2,4}\s*)([^\n=#]+)")
_PATCH_BULLET_RE = re.compile(
    r"(?:^|\n)\s*(?:[-*•]\s*)?(?:fixed|changed|added|adjusted|optimized)\s+",
    re.IGNORECASE,
)
_STAT_KV_RE = re.compile(
    r"(?:^|\n|\|)\s*\*{0,2}(?:health|shields?|armor|energy|stamina|sprint\s+speed"
    r"|mastery\s+rank|polarity|critical\s+chance|status\s+chance|base\s+damage"
    r"|play\s*style|abilities|tips?|track\s*\d+)\*{0,2}\s*(?:[:|=]|\s+\d)",
    re.IGNORECASE,
)
_BASE64_DUMP_RE = re.compile(
    r"data:image/[a-z0-9.+-]+;base64,[A-Za-z0-9+/=]{80,}"
    r"|(?<![A-Za-z0-9])[A-Za-z0-9+/]{320,}={0,2}",
    re.IGNORECASE,
)


def has_narrative_section(text: str) -> bool:
    """Return True when a markdown/wiki heading announces a narrative section."""
    return any(
        any(hint in m.group(1).strip().lower() for hint in NARRATIVE_SECTION_HINTS)
        for m in _HEADING_RE.finditer(text)
    )


def is_stat_or_patch_sheet(text: str, policy: NoisePolicy | None = None) -> bool:
    """Return True for base64 dumps, patch bullet lists or pure stat tables."""
    pol = policy or DEFAULT_NOISE_POLICY
    if _BASE64_DUMP_RE.search(text) and len(text) < 4_000:
        return True
    if len(_PATCH_BULLET_RE.findall(text)) >= 3:
        return True
    if has_narrative_section(text):
        return False
    low = text.lower()
    if len(_STAT_KV_RE.findall(text)) >= pol.stat_hit_threshold:
        return True
    hits = sum(1 for marker in pol.stat_markers if marker in low)
    return hits >= pol.stat_hit_threshold
