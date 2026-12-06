"""Declarative FR/EN patterns for atomic factual claim extraction."""

from __future__ import annotations

import re

SENTENCE_RE = re.compile(r"(?<=[.!?])\s+|\n+")
NEGATION_RE = re.compile(
    r"\b(?:not|never|no longer|n'est pas|ne\s+\w+\s+pas|jamais|plus)\b",
    re.IGNORECASE,
)
CLAIM_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "release_year",
        re.compile(
            r"\b([A-ZÀ-ÖØ-Þ][A-Za-zÀ-ÖØ-öø-ÿ0-9' -]{2,36}?)\s+"
            r"(?:was\s+)?(?:released|launched|founded|created|published|"
            r"est\s+sorti[e]?|sorti[e]?|lancé[e]?|fondé[e]?|créé[e]?|paru[e]?)"
            r"\s+(?:in|on|en)\s+((?:19|20)\d{2})\b"
        ),
    ),
    (
        "created_by",
        re.compile(
            r"\b([A-ZÀ-ÖØ-Þ][A-Za-zÀ-ÖØ-öø-ÿ0-9' -]{2,36}?)\s+"
            r"(?:was\s+|were\s+|est\s+|sont\s+|a\s+été\s+)?(?:created|developed|built|forged|"
            r"founded|créé[e]?s?|développé[e]?s?|construit[e]?s?|fondé[e]?s?)\s+"
            r"(?:by|par)\s+(?:the\s+|le\s+|la\s+|l'|les\s+)?"
            r"([A-ZÀ-ÖØ-Þ][A-Za-zÀ-ÖØ-öø-ÿ0-9' -]{2,36})"
        ),
    ),
    (
        "located_in",
        re.compile(
            r"\b([A-ZÀ-ÖØ-Þ][A-Za-zÀ-ÖØ-öø-ÿ0-9' -]{2,36}?)\s+"
            r"(?:is\s+|are\s+|est\s+|sont\s+)?(?:located|situated|based|situé[e]?s?|basé[e]?s?)\s+"
            r"(?:in|on|dans|sur|à)\s+(?:the\s+|le\s+|la\s+|l'|les\s+)?"
            r"([A-ZÀ-ÖØ-Þ][A-Za-zÀ-ÖØ-öø-ÿ0-9' -]{2,36})"
        ),
    ),
    (
        "led_by",
        re.compile(
            r"\b([A-ZÀ-ÖØ-Þ][A-Za-zÀ-ÖØ-öø-ÿ0-9' -]{2,36}?)\s+"
            r"(?:is\s+|are\s+|was\s+|were\s+|est\s+|était\s+)?(?:led|ruled|commanded|governed|"
            r"dirigé[e]?s?|gouverné[e]?s?|commandé[e]?s?)\s+"
            r"(?:by|par)\s+(?:the\s+|le\s+|la\s+|l'|les\s+)?"
            r"([A-ZÀ-ÖØ-Þ][A-Za-zÀ-ÖØ-öø-ÿ0-9' -]{2,36})"
        ),
    ),
)

INFOBOX_KV_RE = re.compile(
    r"^(?:[-*]\s*)?\*{0,2}([A-Za-zÀ-ÖØ-öø-ÿ][A-Za-zÀ-ÖØ-öø-ÿ0-9 '/-]{1,28})\*{0,2}"
    r"\s*:\s*([A-ZÀ-ÖØ-Þ0-9][A-Za-zÀ-ÖØ-öø-ÿ0-9' -]{1,40})$"
)
INFOBOX_KEY_MAP: dict[str, str] = {
    "creator": "created_by",
    "created by": "created_by",
    "créateur": "created_by",
    "founder": "created_by",
    "fondateur": "created_by",
    "developer": "created_by",
    "leader": "led_by",
    "ruler": "led_by",
    "dirigeant": "led_by",
    "chef": "led_by",
    "homeworld": "located_in",
    "capital": "located_in",
    "capitale": "located_in",
    "release year": "release_year",
    "released": "release_year",
    "année de sortie": "release_year",
}
GENERIC_SUBJECT_STOPWORDS = frozenset({
    "ability",
    "ability 1",
    "ability 2",
    "ability 3",
    "ability 4",
    "passive",
    "image description",
    "hotfix",
    "update",
    "patch",
    "version",
    "category",
    "categories",
    "type",
    "class",
    "faction",
    "character",
    "weapon",
    "item",
    "quest",
    "mission",
    "location",
    "planet",
    "region",
    "source",
    "author",
    "player",
    "players",
    "overview",
    "history",
    "lore",
    "trivia",
    "gallery",
    "notes",
    "bugs",
    "fixes",
    "changes",
    "this",
    "that",
    "they",
    "there",
    "it",
    "he",
    "she",
})
