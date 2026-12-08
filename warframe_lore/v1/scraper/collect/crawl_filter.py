"""Generic URL path filtering and feed/sitemap hint extraction for HTML crawls."""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import unquote, urljoin, urlparse

from .language import detect_url_locale, is_url_language_allowed

_LOCALE_SEGMENTS = frozenset(
    {
        "en",
        "fr",
        "de",
        "es",
        "it",
        "pt",
        "ru",
        "ja",
        "ko",
        "zh",
        "pl",
        "nl",
    }
)
_CDN_ASSET_HOSTS = (
    "nocookie.net",
    "images.wikia.com",
    "static.wikia.com",
    "cdn.",
    "assets.",
)
GENERALIST_DOMAINS = (
    "wikipedia.org",
    "wikimedia.org",
    "wikidata.org",
    "wiktionary.org",
    "youtube.com",
    "youtu.be",
    "reddit.com",
    "github.com",
    "gitlab.com",
    "archive.org",
    "steamcommunity.com",
    "steampowered.com",
    "twitter.com",
    "x.com",
    "facebook.com",
    "instagram.com",
    "twitch.tv",
    "discord.com",
    "discord.gg",
    "apple.com",
    "deezer.com",
    "spotify.com",
    "microsoft.com",
    "playstation.com",
    "nintendo.com",
    "google.com",
    "developpez.com",
    "radiofrance.fr",
    "europa.eu",
    "froala.com",
)
_WIKI_META_TOKENS = (
    "/wiki/special:",
    "/wiki/spécial:",
    "/wiki/sp%c3%a9cial:",
    "/wiki/talk:",
    "/wiki/discussion:",
    "/wiki/discussion_",
    "/wiki/portal:",
    "/wiki/portail:",
    "/wiki/projet:",
    "/wiki/project:",
    "/wiki/category:",
    "/wiki/catégorie:",
    "/wiki/cat%c3%a9gorie:",
    "/wiki/file:",
    "/wiki/fichier:",
    "/wiki/help:",
    "/wiki/aide:",
    "/wiki/wikipedia:",
    "/wiki/wikipédia:",
    "/wiki/template:",
    "/wiki/modèle:",
    "/pulls",
    "/issues",
    "/forks",
    "/security",
    "/insights",
    "/pulse",
    "/projects",
    "/actions",
    "/activity",
    "/branches",
    "/tags",
    "/commits/",
    "/custom-properties",
    "/contact/report-content",
    "/tree/master/.",
    "/tree/main/.",
    "/blob/master/.",
    "/blob/main/.",
    "/dockerfile",
    "/docker-compose",
    "/requirements.txt",
    "/eslint.config",
    "/nyc.config",
    "/license",
    "/contributing.md",
    ".bat",
    ".py",
    ".ts",
    ".mjs",
)
NOISE_PATH_SEGMENTS = (
    "/login",
    "/signin",
    "/sign-in",
    "/signup",
    "/sign-up",
    "/register",
    "/logout",
    "/cart",
    "/checkout",
    "/shop",
    "/store",
    "/account",
    "/promocode",
    "/promo-code",
    "/download",
    "/privacy",
    "/terms",
    "/cookies",
    "/cookie",
    "/oauth",
    "/auth",
    "/pricing",
    "/billing",
    "/password",
    "/resetpassword",
    "/subscribe",
    "/unsubscribe",
    "/products/",
    "/collections/",
    "/pages/sizing",
    "/pages/shipping",
    "/pages/policies",
    "/pages/contact",
    "/.well-known/",
    "/change_language/",
    "/theming_assets/",
    "/related/click",
    "/requests/new",
    "/subscription.html",
    "/attachment.php",
    "/twitch/link_action",
    "/user/",
    "/users/",
    "/zendesk",
    "/supporter-packs",
    "/patch-notes",
    "/patch_notes",
    "/hotfix",
    "/changelog",
    "/release-notes",
    "/merch",
    "/giveaway",
    "/twitch-drops",
    "/access",
    "/season-pass",
    "/steamworkshop",
    "/crossprogression",
    "/mobile",
    "/android",
    "/ios",
    "$",
    "action=edit",
    ".oembed",
    ".atom",
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".webp",
)
CORE_LORE_PATH_TOKENS = (
    "/lore",
    "/story",
    "/quest",
    "/quests",
    "/history",
    "/timeline",
    "/chronology",
    "/character",
    "/characters",
    "/faction",
    "/factions",
    "/politic",
    "/empire",
    "/world",
    "/universe",
    "/codex",
    "/archive",
    "/glossary",
    "/lexicon",
    "/concept",
)
SATELLITE_PATH_TOKENS = (
    "/news",
    "/media",
    "/community",
    "/guide",
    "/faq",
    "/forum",
    "/video",
    "/gallery",
    "/trivia",
    "/quotes",
    "/events/",
)
_LINK_TAG_RE = re.compile(r"<link\b[^>]*>", re.IGNORECASE)
_REL_ALT_RE = re.compile(r"""rel\s*=\s*["'][^"']*alternate[^"']*["']""", re.IGNORECASE)
_HREF_ATTR_RE = re.compile(r"""href\s*=\s*["']([^"']+)["']""", re.IGNORECASE)


def infer_path_prefix(seed_url: str, configured: str = "") -> str:
    """Return an explicit prefix or infer a 2-letter locale prefix like /en."""
    if configured.strip():
        return "/" + configured.strip().strip("/").lower()
    path = urlparse(seed_url).path.strip("/")
    first = path.split("/", 1)[0].lower() if path else ""
    return f"/{first}" if first in _LOCALE_SEGMENTS and "/" not in path else ""


def keep_crawl_url(
    url: str, seed_url: str, *, prefix: str = "",
    extra_excludes: tuple[str, ...] = (), allowed_languages: Any = None,
) -> bool:
    """Return True when ``url`` is within prefix, allowed language and not noise."""
    parsed = urlparse(url)
    if any(cdn in parsed.netloc.lower() for cdn in _CDN_ASSET_HOSTS):
        return False
    sl = detect_url_locale(seed_url)
    def_langs = ("en", sl) if sl and sl != "en" else ("en",)
    langs: Any = allowed_languages if allowed_languages is not None else def_langs
    if not is_url_language_allowed(url, langs):
        return False
    path = parsed.path.lower().rstrip("/") or "/"
    target = f"{path}?{parsed.query.lower()}" if parsed.query else path
    seed_target = ""
    if seed_url and seed_url != url:
        sp = urlparse(seed_url)
        bp = sp.path.lower().rstrip("/") or "/"
        seed_target = f"{bp}?{sp.query.lower()}" if sp.query else bp
    pref = "/" + prefix.strip().strip("/").lower() if prefix.strip() else ""
    if pref and not (path == pref or path.startswith(f"{pref}/")):
        return False
    excludes = NOISE_PATH_SEGMENTS + tuple(e.lower() for e in extra_excludes if e)
    return not any(seg in target and seg not in seed_target for seg in excludes)


def extract_alternate_feeds(html: str, base_url: str) -> list[str]:
    """Return RSS/Atom feed URLs advertised by <link rel='alternate'> tags."""
    out: list[str] = []
    for match in _LINK_TAG_RE.finditer(html):
        tag = match.group(0)
        if not _REL_ALT_RE.search(tag) or not any(
            t in tag.lower() for t in ("rss", "atom", "xml")
        ):
            continue
        hm = _HREF_ATTR_RE.search(tag)
        href = urljoin(base_url, hm.group(1).strip()) if hm else ""
        if href.startswith(("http://", "https://")) and href not in out:
            out.append(href)
    return out


def is_generalist_domain(url_or_host: str) -> bool:
    """Return True for multi-topic platforms (Wikipedia, YouTube, GitHub, etc.)."""
    raw = str(url_or_host or "").strip().lower()
    host = (urlparse(raw).hostname or raw).lower().removeprefix("www.")
    if not host:
        return False
    if host in {"fandom.com", "wikia.com", "wiki.gg"}:
        return True
    return any(host == dom or host.endswith(f".{dom}") for dom in GENERALIST_DOMAINS)


def matches_universe_topic(
    url: str, title: str = "", keywords: list[str] | tuple[str, ...] = ()
) -> bool:
    """Return True when ``url`` or ``title`` explicitly matches universe keywords."""
    decoded = unquote(str(url or "")).lower()
    if any(tok in decoded for tok in _WIKI_META_TOKENS):
        return False
    needles = [str(k).strip().lower() for k in keywords if len(str(k).strip()) >= 3]
    if not needles:
        return True
    parsed = urlparse(decoded)
    hay = f"{parsed.path} {parsed.query} {unquote(str(title or '')).lower()}"
    hay_norm = re.sub(r"[_\-/+.,:;!?()\[\]]+", " ", hay)
    return any(n in hay or n in hay_norm for n in needles)


def matches_topic_tags(tags: list[str] | tuple[str, ...], *texts: str) -> bool:
    """Return True when no tags are set or any tag appears in ``texts``."""
    needles = [str(t).strip().lower() for t in tags if str(t).strip()]
    if not needles:
        return True
    haystack = " ".join(str(part or "") for part in texts).lower()
    return any(needle in haystack for needle in needles)


def crawl_url_priority(
    url: str, priority_tokens: list[str] | tuple[str, ...] = ()
) -> int:
    """Score a crawl candidate URL so core lore pages run before satellites."""
    low = unquote(str(url or "")).lower()
    score = 4 if any(t.lower() in low for t in priority_tokens if t) else 0
    score += 3 if any(tok in low for tok in CORE_LORE_PATH_TOKENS) else 0
    return score - (2 if any(tok in low for tok in SATELLITE_PATH_TOKENS) else 0)


def allow_child_crawl(
    url: str, seed_url: str, limits: dict[str, Any], *,
    prefix: str = "", extra_excludes: tuple[str, ...] = (), title: str = "",
) -> bool:
    """Enforce generalist-domain topic guard, language filter and path rules."""
    raw_kw = limits.get("universe_keywords") or limits.get("topic_tags") or []
    u_kw = [str(k).strip() for k in raw_kw if str(k).strip()]
    if (is_generalist_domain(seed_url) or is_generalist_domain(url)) and not (
        u_kw and matches_universe_topic(url, title, u_kw)
    ):
        return False
    langs = limits.get("allowed_languages")
    return keep_crawl_url(
        url, seed_url, prefix=prefix,
        extra_excludes=extra_excludes, allowed_languages=langs,
    )
