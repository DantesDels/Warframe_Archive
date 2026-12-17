"""Loader turning parsed YAML/JSON dicts into validated Blueprint instances."""

from __future__ import annotations

import logging
import sys
from pathlib import Path
from typing import Any

from .blueprint import Blueprint
from .blueprint_blocks import (
    parse_content_filters,
    parse_entity_types,
    parse_layout,
    parse_promotion,
    parse_relation_types,
    parse_sections,
    parse_type_guards,
    str_tuple,
)
from .scraper.json_collection.config_loader import parse_config_text

_logger = logging.getLogger(__name__)


def config_roots() -> tuple[Path, ...]:
    """Return every ``configs`` directory, frozen ``_MEIPASS`` first."""
    local = Path(__file__).resolve().parent / "configs"
    meipass = getattr(sys, "_MEIPASS", "")
    frozen = Path(meipass) / "warframe_lore" / "v1" / "configs" if meipass else None
    return tuple(root for root in (frozen, local) if root is not None)


def load_blueprint_file(path: Path | str) -> Blueprint:
    """Load a blueprint YAML/JSON file from disk and log its resolved path."""
    resolved = Path(path)
    raw = parse_config_text(resolved.read_text(encoding="utf-8"))
    blueprint = blueprint_from_dict(raw)
    _logger.info(
        "Blueprint loaded from %s (%d entity types, %d relation types)",
        resolved, len(blueprint.entity_types), len(blueprint.relation_types),
    )
    return blueprint


def load_default_blueprint_file(custom_path: Path | str | None = None) -> Blueprint:
    """Load a custom blueprint, ``configs/blueprint.default.yaml``, or fallback."""
    roots = config_roots()
    probes: list[Path] = []
    if custom_path is not None:
        candidate = Path(custom_path)
        probes = [candidate, *(root / candidate for root in roots)]
    probes += [root / "blueprint.default.yaml" for root in roots]
    for probe in probes:
        if probe.is_file():
            return load_blueprint_file(probe)
    _logger.warning(
        "No blueprint YAML found in %s; using built-in default_blueprint.py",
        ", ".join(str(root) for root in roots),
    )
    from .default_blueprint import DEFAULT_BLUEPRINT_RAW

    return blueprint_from_dict(DEFAULT_BLUEPRINT_RAW)


def _stopword_source(raw: dict[str, Any], styles: dict[str, Any]) -> tuple[Any, Any]:
    raw_sw = raw.get("linker_stopwords") or styles.get("linker_stopwords") or ()
    case_len = (
        raw.get("linker_case_sensitive_max_len")
        or styles.get("linker_case_sensitive_max_len")
        or 4
    )
    return raw_sw, case_len


def _guard_block(raw: dict[str, Any]) -> dict[str, Any]:
    guard = raw.get("alias_guard")
    return guard if isinstance(guard, dict) else {}


def blueprint_from_dict(raw: dict[str, Any]) -> Blueprint:
    """Build a typed Blueprint, rejecting any incomplete declaration."""
    styles, vault = parse_layout(raw)
    raw_sw, case_len = _stopword_source(raw, styles)
    norm = raw.get("name_normalization")
    norm = norm if isinstance(norm, dict) else {}
    guard = _guard_block(raw)
    return Blueprint(
        name=str(raw.get("name") or "blueprint"),
        entity_types=parse_entity_types(raw),
        relation_types=parse_relation_types(raw),
        sections=parse_sections(raw),
        styles=styles,
        vault=vault,
        linker_stopwords=frozenset(str_tuple(raw_sw)),
        linker_case_sensitive_max_len=max(0, int(case_len)),
        alias_stopwords=frozenset(str_tuple(raw.get("alias_stopwords"))),
        alias_reject_patterns=str_tuple(
            guard.get("reject_patterns"), lower=False
        ),
        alias_doc_freq_factor=max(
            1, int(guard.get("doc_frequency_factor") or 3)
        ),
        alias_doc_freq_floor=max(
            1, int(guard.get("doc_frequency_floor") or 3)
        ),
        alias_max_entity_owners=max(
            1, int(guard.get("max_entity_owners") or 1)
        ),
        name_articles=str_tuple(norm.get("articles")),
        name_titles=str_tuple(norm.get("title_prefixes")),
        name_variant_suffixes=str_tuple(norm.get("variant_suffixes")),
        invalid_roles=frozenset(str_tuple(raw.get("invalid_roles"))),
        entity_type_priority=str_tuple(raw.get("entity_type_priority")),
        type_guards=parse_type_guards(raw),
        content_filters=parse_content_filters(raw),
        domain_promotion=parse_promotion(raw),
    )
