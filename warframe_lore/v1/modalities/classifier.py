"""Universal document modality classification at ingestion (Scraper v1)."""

from __future__ import annotations

from typing import Any, Literal

DocumentModality = Literal[
    "narrative_article",
    "primary_archive",
    "dialogue_graph",
    "media_feed",
]

VALID_MODALITIES: frozenset[str] = frozenset(
    {
        "narrative_article",
        "primary_archive",
        "dialogue_graph",
        "media_feed",
    }
)

_PRIMARY_ARCHIVE_TOKENS = (
    "codex",
    "fragment",
    "fragments",
    "journal",
    "diary",
    "letter",
    "letters",
    "log",
    "logs",
    "audio_log",
    "inscription",
    "tablet",
    "/quotes",
    "/transcript",
    "messenger",
)
_MEDIA_FEED_TOKENS = (
    "/news/",
    "/media/",
    "comic",
    "comics",
    "webcomic",
    "trailer",
    "cinematic",
    "dossier",
    "/patch-notes/",
    ".pdf",
)
_DIALOGUE_GRAPH_TOKENS = (
    ".dialogue.json",
    "dialogue_rom",
    "startdialoguenode",
    "playerchoicedialoguenode",
    "checkbooleandialoguenode",
    "chemistrydialoguenode",
    "/dialoguenode",
    '"loctag"',
    '"truenodes"',
    '"falsenodes"',
)


def classify_document_modality(
    doc: dict[str, Any],
    *,
    source_modalities: list[str] | tuple[str, ...] | None = None,
) -> DocumentModality:
    """Assign a universal modality to a scraped document without universe rules."""
    explicit = str(doc.get("modality") or "").strip().lower()
    if explicit in VALID_MODALITIES:
        return explicit  # type: ignore[return-value]

    allowed = [m for m in (source_modalities or ()) if m in VALID_MODALITIES]
    if len(allowed) == 1:
        return allowed[0]  # type: ignore[return-value]

    url = str(doc.get("url") or doc.get("page_url") or "").lower()
    title = str(doc.get("title") or doc.get("page_title") or "").lower()
    cat = str(doc.get("category") or "").lower()
    body_head = str(doc.get("content_markdown") or doc.get("content") or "")[
        :8_000
    ].lower()
    combined = f"{url} {title} {cat}"

    if isinstance(doc.get("dialogue_graph"), (dict, list)) or any(
        tok in url or tok in title or tok in body_head for tok in _DIALOGUE_GRAPH_TOKENS
    ):
        return "dialogue_graph"
    if any(tok in combined for tok in _PRIMARY_ARCHIVE_TOKENS):
        if not allowed or "primary_archive" in allowed:
            return "primary_archive"
    if any(tok in combined for tok in _MEDIA_FEED_TOKENS):
        if not allowed or "media_feed" in allowed:
            return "media_feed"
    if allowed and "narrative_article" not in allowed:
        return allowed[0]  # type: ignore[return-value]
    return "narrative_article"
