"""Compact pipe-delimited extraction parser (E| and R| records) for fast LLM decode."""

from __future__ import annotations

import re
from typing import Any

from ...scraper.semantic.models import normalize_mixed_script
from .record_validators import (
    RESERVED_ATTR_KEYS,
    clean_arc_or_era_label,
    clean_evolution_note,
    clean_fact_statement,
    looks_like_attr_pairs,
)

_CHUNK_REF_ONLY_RE = re.compile(r"^C\d+$", re.IGNORECASE)
_TAG_PREFIX_RE = re.compile(r"^<[^>]+>\s*")
_PLACEHOLDER_RE = re.compile(r"^<[^>]*>$")
_NULL_TOKENS = frozenset({
    "", "-", "--", "none", "null",
    "n/a", "unknown", "aliases", "era", "arc",
})


def has_pipe_records(text: str) -> bool:
    """Return True when ``text`` contains at least one ``E|`` or ``R|`` record line."""
    return any(
        ln.strip().lstrip("-* ").startswith(("E|", "R|")) for ln in text.splitlines()
    )


def parse_pipe_records(text: str) -> dict[str, Any]:
    """Convert ``E|...`` and ``R|...`` lines into the standard extraction dict."""
    entities: list[dict[str, Any]] = []
    relations: list[dict[str, Any]] = []
    for raw_line in text.splitlines():
        line = raw_line.strip().lstrip("-* ")
        if line.startswith("E|") and (ent := _parse_entity_line(line)) is not None:
            entities.append(ent)
        elif line.startswith("R|") and (rel := _parse_relation_line(line)) is not None:
            relations.append(rel)
    return {"entities": entities, "relations": relations}


def _clean_cell(val: str) -> str:
    s = val.strip()
    if _PLACEHOLDER_RE.match(s):
        return ""
    s = _TAG_PREFIX_RE.sub("", s).strip()
    if not s or s.lower() in _NULL_TOKENS or "<" in s:
        return ""
    return normalize_mixed_script(s)


def _first_ref(raw: str) -> str:
    for part in re.split(r"[,;/\s]+", _TAG_PREFIX_RE.sub("", raw.strip())):
        tok = part.strip("[]()<>")
        if tok and tok.lower() not in _NULL_TOKENS:
            return tok
    return ""


def _parse_attrs(raw: str) -> dict[str, str]:
    attrs: dict[str, str] = {}
    for pair in raw.split(";"):
        if "=" not in pair:
            continue
        k, v = pair.split("=", 1)
        key = _TAG_PREFIX_RE.sub("", k).strip().lower().replace(" ", "_")
        val = _clean_cell(v)
        if not key or not val or "<" in key or key in RESERVED_ATTR_KEYS:
            continue
        if key in {"era", "arc", "date"}:
            val = clean_arc_or_era_label(val)
        elif key in {"summary", "definition"}:
            val = clean_fact_statement(val)
        if val:
            attrs[key] = val
    return attrs


def _parse_entity_line(line: str) -> dict[str, Any] | None:
    parts = line.split("|")
    if len(parts) < 3:
        return None
    name, etype = _clean_cell(parts[1]), _clean_cell(parts[2])
    bad = not name or name.startswith(";") or bool(_CHUNK_REF_ONLY_RE.match(name))
    if bad or not etype or "wiki admin" in name.lower():
        return None
    aliases_raw = _clean_cell(parts[3]) if len(parts) > 3 else ""
    aliases = [
        c for a in re.split(r"[;,]", aliases_raw)
        if (c := _clean_cell(a)) and not c.startswith(";")
        and not _CHUNK_REF_ONLY_RE.match(c) and c.casefold() != name.casefold()
    ]
    arc = clean_arc_or_era_label(parts[4]) if len(parts) > 4 else ""
    ref = _first_ref(parts[5]) if len(parts) > 5 else ""
    col6 = parts[6].strip() if len(parts) > 6 else ""
    col7 = parts[7] if len(parts) > 7 else ""
    shifted = looks_like_attr_pairs(col6) and not col7.strip()
    stmt = "" if shifted else clean_fact_statement(_clean_cell(col6))
    attrs = _parse_attrs(col6 if shifted else col7)
    if not stmt and not attrs:
        return None
    if stmt and "summary" not in attrs:
        attrs["summary"] = stmt
    facts = [{"statement": stmt, "source_id": ref, "arc": arc}] if stmt else []
    return {
        "name": name, "type": etype, "aliases": aliases,
        "attributes": attrs, "facts": facts,
    }


def _parse_relation_line(line: str) -> dict[str, Any] | None:
    parts = line.split("|")
    if len(parts) < 4:
        return None
    src, rtype, tgt = (_clean_cell(parts[i]) for i in (1, 2, 3))
    bad_ref = _CHUNK_REF_ONLY_RE.match(src) or _CHUNK_REF_ONLY_RE.match(tgt)
    if not (src and rtype and tgt) or bad_ref:
        return None
    arc = clean_arc_or_era_label(parts[4]) if len(parts) > 4 else ""
    ref = _first_ref(parts[5]) if len(parts) > 5 else ""
    raw_ev = _clean_cell(parts[6]) if len(parts) > 6 else ""
    evol = clean_evolution_note(raw_ev)
    return {
        "source": src, "type": rtype, "target": tgt,
        "arc": arc, "source_id": ref, "evolution": evol,
    }
