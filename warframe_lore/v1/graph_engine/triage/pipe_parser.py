"""Compact pipe-delimited extraction parser (E| and R| records) for fast LLM decode."""

from __future__ import annotations

import re
from typing import Any

_CHUNK_REF_ONLY_RE = re.compile(r"^C\d+$", re.IGNORECASE)
_TAG_PREFIX_RE = re.compile(r"^<[^>]+>\s*")
_PLACEHOLDER_RE = re.compile(r"^<[^>]*>$")
_NULL_TOKENS = frozenset(
    {
        "",
        "-",
        "--",
        "none",
        "null",
        "n/a",
        "unknown",
        "aliases",
        "era",
        "arc",
    }
)


def has_pipe_records(text: str) -> bool:
    """Return True when ``text`` contains at least one ``E|`` or ``R|`` record line."""
    return any(
        ln.strip().lstrip("-* ").startswith(("E|", "R|"))
        for ln in text.splitlines()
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
    stripped = val.strip()
    if _PLACEHOLDER_RE.match(stripped):
        return ""
    stripped = _TAG_PREFIX_RE.sub("", stripped).strip()
    if not stripped or stripped.lower() in _NULL_TOKENS or "<" in stripped:
        return ""
    return stripped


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
        if key and val and "<" not in key:
            attrs[key] = val
    return attrs


def _parse_entity_line(line: str) -> dict[str, Any] | None:
    parts = line.split("|")
    if len(parts) < 3:
        return None
    name, etype = _clean_cell(parts[1]), _clean_cell(parts[2])
    if not name or not etype or _CHUNK_REF_ONLY_RE.match(name):
        return None
    if "wiki admin" in name.lower():
        return None
    aliases_raw = _clean_cell(parts[3]) if len(parts) > 3 else ""
    aliases = [
        c for a in re.split(r"[;,]", aliases_raw)
        if (c := _clean_cell(a)) and c.casefold() != name.casefold()
    ]
    arc = _clean_cell(parts[4]) if len(parts) > 4 else ""
    ref = _first_ref(parts[5]) if len(parts) > 5 else ""
    stmt = _clean_cell(parts[6]) if len(parts) > 6 else ""
    attrs = _parse_attrs(parts[7]) if len(parts) > 7 else {}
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
    if not src or not rtype or not tgt:
        return None
    if _CHUNK_REF_ONLY_RE.match(src) or _CHUNK_REF_ONLY_RE.match(tgt):
        return None
    arc = _clean_cell(parts[4]) if len(parts) > 4 else ""
    ref = _first_ref(parts[5]) if len(parts) > 5 else ""
    evol = _clean_cell(parts[6]) if len(parts) > 6 else ""
    return {
        "source": src, "type": rtype, "target": tgt,
        "arc": arc, "source_id": ref, "evolution": evol,
    }
