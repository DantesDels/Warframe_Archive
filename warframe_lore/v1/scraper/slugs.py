"""Slug and Unicode confusable-folding helpers shared across v1."""

from __future__ import annotations

import re
import unicodedata

SLUG_PATTERN = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
_SEPARATOR_PATTERN = re.compile(r"[^a-z0-9]+")
_LATIN_CHAR_RE = re.compile(r"[A-Za-zÀ-ÖØ-öø-ÿ]")
_CONFUSABLE_CHAR_RE = re.compile(r"[\u0400-\u052f\u0370-\u03ff]")
_CONFUSABLES_RAW: dict[str, str] = {
    "А": "A", "а": "a", "Ӑ": "A", "ӑ": "a", "Ӓ": "Ä", "ӓ": "ä", "Ә": "A", "ә": "a",
    "В": "B", "в": "b", "С": "C", "с": "c", "Е": "E", "е": "e", "Ё": "Ë", "ё": "ë",
    "Ӗ": "E", "ӗ": "e", "Н": "H", "н": "h", "І": "I", "і": "i", "Ї": "Ï", "ї": "ï",
    "Ӥ": "I", "ӥ": "i", "Ј": "J", "ј": "j", "К": "K", "к": "k", "М": "M", "м": "m",
    "О": "O", "о": "o", "Ӧ": "Ö", "ӧ": "ö", "Ө": "O", "ө": "o", "Ӵ": "Ö", "ӵ": "ö",
    "Р": "P", "р": "p", "Ԛ": "Q", "ԛ": "q", "Ѕ": "S", "ѕ": "s", "Т": "T", "т": "t",
    "Ү": "Y", "ү": "y", "У": "Y", "у": "y", "Ӱ": "Ü", "ӱ": "ü", "Ԝ": "W", "ԝ": "w",
    "Х": "X", "х": "x", "Α": "A", "α": "a", "Β": "B", "Ε": "E", "Ζ": "Z", "Η": "H",
    "Ι": "I", "Κ": "K", "Μ": "M", "Ν": "N", "Ο": "O", "ο": "o", "Ρ": "P", "Τ": "T",
    "Υ": "Y", "Χ": "X",
}
_CONFUSABLES_MAP = str.maketrans(_CONFUSABLES_RAW)
_MOJIBAKE_PAIRS: tuple[tuple[str, str], ...] = (
    ("â€™", "’"),
    ("â€˜", "‘"),
    ("â€œ", "“"),
    ("â€\x9d", "”"),
    ("â€“", "–"),
    ("â€”", "—"),
    ("â€¦", "…"),
    ("â€¢", "•"),
    ("Ã©", "é"),
    ("Ã¨", "è"),
    ("Ãª", "ê"),
    ("Ã«", "ë"),
    ("Ã ", "à"),
    ("Ã¢", "â"),
    ("Ã¤", "ä"),
    ("Ã®", "î"),
    ("Ã¯", "ï"),
    ("Ã´", "ô"),
    ("Ã¶", "ö"),
    ("Ã¹", "ù"),
    ("Ã»", "û"),
    ("Ã¼", "ü"),
    ("Ã§", "ç"),
    ("Ã‰", "É"),
    ("Ãˆ", "È"),
    ("Ã€", "À"),
    ("Ã‡", "Ç"),
    ("Å“", "œ"),
    ("Å’", "Œ"),
    ("Â«", "«"),
    ("Â»", "»"),
    ("Â ", " "),
)
_MOJIBAKE_HINT_RE = re.compile(r"â€|Ã[©¨ª« ¢¤®¯´¶¹»¼§‰ˆ€‡]|Å[“’]|Â[«» ]")


def repair_mojibake(text: str) -> str:
    """Repair common UTF-8 sequences misdecoded through CP1252 or Latin-1."""
    if not text or not _MOJIBAKE_HINT_RE.search(text):
        return text
    repaired = text
    for bad, good in _MOJIBAKE_PAIRS:
        if bad in repaired:
            repaired = repaired.replace(bad, good)
    return re.sub(r"â€(?=[A-Za-zÀ-ÿ\s.,;!?])", "”", repaired)


def fold_confusables(text: str) -> str:
    """Apply NFKC normalization and fold Cyrillic/Greek homoglyphs to Latin."""
    clean = repair_mojibake(text).strip()
    return unicodedata.normalize("NFKC", clean).translate(_CONFUSABLES_MAP)


def normalize_mixed_script(text: str) -> str:
    """Repair mojibake and words mixing Latin with Cyrillic/Greek homoglyphs."""
    nfkc = unicodedata.normalize("NFKC", repair_mojibake(text).strip())
    if not _CONFUSABLE_CHAR_RE.search(nfkc):
        return nfkc
    return "".join(
        tok.translate(_CONFUSABLES_MAP)
        if _LATIN_CHAR_RE.search(tok) and _CONFUSABLE_CHAR_RE.search(tok)
        else tok
        for tok in re.split(r"(\s+)", nfkc)
    )


def slugify(name: str) -> str:
    """Turn a human name into a stable lowercase slug with confusable folding."""
    ascii_name = (
        unicodedata.normalize("NFKD", fold_confusables(name))
        .encode("ascii", "ignore")
        .decode("ascii")
    )
    return _SEPARATOR_PATTERN.sub("-", ascii_name.lower()).strip("-")


def validate_slug(slug: str) -> str:
    """Return a trimmed slug or raise when it is unsafe as a directory name."""
    candidate = slug.strip()
    if not SLUG_PATTERN.fullmatch(candidate):
        raise ValueError(f"invalid slug: {slug!r}")
    return candidate
