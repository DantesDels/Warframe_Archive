"""Stable document identity and generic-title disambiguation from URL slugs."""

from __future__ import annotations

import hashlib
import re
from urllib.parse import unquote, urlparse

from ..scraper.semantic.models import canonical_key
from ..scraper.slugs import slugify

_GENERIC_PAGE_TITLES = frozenset({
    "home", "index", "wiki", "overview", "quests", "quest", "lore", "story",
    "history", "news", "media", "codex", "archive", "archives", "universe",
    "game", "characters", "factions", "world", "welcome",
})
_IGNORED_URL_SEGMENTS = frozenset({
    "en", "fr", "de", "es", "it", "pt", "ru", "ja", "ko", "zh", "pl", "nl",
    "wiki", "w", "pages", "page", "articles", "article", "posts", "post",
    "index", "index.html", "index.php", "home",
})


def stable_document_id(
    source_id: str, url: str, title: str = "", section: str = ""
) -> str:
    """Build a deterministic collision-free document identifier."""
    src_slug = (slugify(source_id) or "src")[:20]
    basis = f"{source_id.strip()}|{url.strip()}|{title.strip()}|{section.strip()}"
    digest = hashlib.sha1(basis.encode("utf-8")).hexdigest()[:12]
    return f"doc-{src_slug}-{digest}"


def unique_document_id(
    seen_ids: set[str], raw_id: str, src_id: str, url: str, title: str
) -> str:
    """Register and return a collision-free document ID within ``seen_ids``."""
    eid = raw_id.strip() or stable_document_id(src_id, url, title)
    if eid in seen_ids:
        eid = stable_document_id(src_id or eid, url, title)
        suffix = 2
        while eid in seen_ids:
            eid = f"{eid}-{suffix}"
            suffix += 1
    seen_ids.add(eid)
    return eid


def disambiguate_generic_title(
    title: str, url: str, universe_name: str = ""
) -> str:
    """Append URL leaf slug when ``title`` is empty or a generic root/universe name."""
    clean_title = " ".join(str(title or "").split()).strip()
    leaf = _meaningful_url_leaf(url)
    if not clean_title:
        return leaf or url or "Document"
    if not leaf:
        return clean_title
    t_key = canonical_key(clean_title)
    u_key = canonical_key(universe_name) if universe_name else ""
    host_key = _host_brand_key(url)
    leaf_key = canonical_key(leaf)
    if not leaf_key or leaf_key == t_key or leaf_key in t_key:
        return clean_title
    is_generic = (
        t_key in _GENERIC_PAGE_TITLES
        or (u_key and t_key == u_key)
        or (host_key and t_key == host_key)
    )
    if is_generic:
        return f"{clean_title} — {leaf}"
    return clean_title


def _host_brand_key(url: str) -> str:
    host = (urlparse(str(url or "")).hostname or "").lower()
    for prefix in ("www.", "wiki.", "en.", "fr."):
        if host.startswith(prefix):
            host = host[len(prefix) :]
    stem = host.split(".", 1)[0]
    return canonical_key(stem) if len(stem) >= 3 else ""


def _meaningful_url_leaf(url: str) -> str:
    raw = unquote(str(url or "")).strip()
    if not raw:
        return ""
    parsed = urlparse(raw)
    segments = [
        re.sub(r"\.(?:html?|php|aspx?|md|json|txt)$", "", seg, flags=re.IGNORECASE)
        for seg in parsed.path.strip("/").split("/")
        if seg and seg.lower() not in _IGNORED_URL_SEGMENTS
    ]
    if not segments:
        return ""
    leaf = segments[-1].replace("_", " ").replace("-", " ").strip()
    if not leaf or leaf.isdigit() or len(leaf) < 2:
        return ""
    return leaf.title() if leaf.islower() else leaf
