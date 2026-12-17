"""Declarative block parsers feeding the typed :class:`Blueprint` builder."""

from __future__ import annotations

from typing import Any

from .blueprint import (
    EntityTypeSpec,
    PromotionSpec,
    RelationTypeSpec,
    TypeGuard,
)


def require_mapping(raw: dict[str, Any], key: str) -> dict[str, Any]:
    """Return a mandatory non-empty mapping from the raw declaration."""
    value = raw.get(key)
    if not isinstance(value, dict) or not value:
        raise ValueError(f"blueprint.{key} must be a non-empty mapping")
    return value


def str_tuple(value: Any, *, lower: bool = True) -> tuple[str, ...]:
    """Normalise a YAML list of strings, dropping blanks."""
    if not isinstance(value, (list, tuple)):
        return ()
    return tuple(
        str(item).strip().lower() if lower else str(item).strip()
        for item in value
        if str(item).strip()
    )


def parse_entity_types(raw: dict[str, Any]) -> dict[str, EntityTypeSpec]:
    """Build one typed entity spec per declared type, rejecting bad folders."""
    specs: dict[str, EntityTypeSpec] = {}
    for type_id, spec in require_mapping(raw, "entity_types").items():
        if not (isinstance(spec, dict) and spec.get("folder") and spec.get("label")):
            raise ValueError(f"entity type {type_id!r} needs label and folder")
        specs[str(type_id)] = EntityTypeSpec(
            id=str(type_id),
            label=str(spec["label"]),
            folder=str(spec["folder"]),
            exclude_categories=str_tuple(spec.get("exclude_categories")),
            exclude_name_patterns=str_tuple(
                spec.get("exclude_name_patterns"), lower=False
            ),
            exclude_summary_patterns=str_tuple(
                spec.get("exclude_summary_patterns"), lower=False
            ),
            drop_categories=str_tuple(spec.get("drop_categories")),
            drop_summary_patterns=str_tuple(
                spec.get("drop_summary_patterns"), lower=False
            ),
            reclassify_excluded_to=str(spec.get("reclassify_excluded_to") or ""),
        )
    return specs


def parse_relation_types(raw: dict[str, Any]) -> dict[str, RelationTypeSpec]:
    """Build one typed relation spec per declared relation type."""
    specs: dict[str, RelationTypeSpec] = {}
    for type_id, spec in require_mapping(raw, "relation_types").items():
        label = spec.get("label") if isinstance(spec, dict) else None
        if not label:
            raise ValueError(f"relation type {type_id!r} needs a label")
        specs[str(type_id)] = RelationTypeSpec(str(type_id), str(label))
    return specs


def parse_sections(raw: dict[str, Any]) -> dict[str, dict[str, str]]:
    """Validate the level-to-role-to-title section declarations."""
    raw_sections = require_mapping(raw, "sections")
    sections = {
        str(level): {str(key): str(value) for key, value in titles.items()}
        for level, titles in raw_sections.items()
        if isinstance(titles, dict) and titles
    }
    if len(sections) != len(raw_sections):
        raise ValueError("sections entries must map roles to titles")
    return sections


def parse_layout(raw: dict[str, Any]) -> tuple[dict[str, Any], dict[str, str]]:
    """Validate the mandatory styles and vault layout mappings."""
    styles, vault = raw.get("styles"), raw.get("vault")
    if not isinstance(styles, dict) or not isinstance(vault, dict):
        raise ValueError("blueprint.styles and blueprint.vault must be mappings")
    for key in ("arcs_folder", "macro_note", "root_index"):
        if not vault.get(key):
            raise ValueError(f"blueprint.vault.{key} is required")
    return dict(styles), {str(key): str(value) for key, value in vault.items()}


def parse_type_guards(raw: dict[str, Any]) -> tuple[TypeGuard, ...]:
    """Build every declarative reclassification guard."""
    return tuple(
        TypeGuard(
            to_type=str(guard["to_type"]),
            from_type=str(guard.get("from_type") or ""),
            name_patterns=str_tuple(guard.get("name_patterns"), lower=False),
            summary_patterns=str_tuple(guard.get("summary_patterns"), lower=False),
        )
        for guard in raw.get("type_guards") or []
        if isinstance(guard, dict) and guard.get("to_type")
    )


def parse_content_filters(raw: dict[str, Any]) -> dict[str, tuple[str, ...]]:
    """Collect declarative noise tokens merged on top of the generic defaults."""
    raw_filters = raw.get("content_filters")
    if not isinstance(raw_filters, dict):
        return {}
    return {
        str(key): tuple(str_tuple(value, lower=False))
        for key, value in raw_filters.items()
        if isinstance(value, (list, tuple))
    }


def parse_promotion(raw: dict[str, Any]) -> PromotionSpec:
    """Build the optional politics/lexicon domain-promotion specification."""
    promo = raw.get("domain_promotion")
    promo = promo if isinstance(promo, dict) else {}
    return PromotionSpec(
        polity_from=str(promo.get("polity_from") or "faction"),
        polity_to=str(promo.get("polity_to") or "polity"),
        polity_attributes=str_tuple(promo.get("polity_attributes")),
        polity_relation=str(promo.get("polity_relation") or "GOVERNS"),
        lexicon_min_terms=max(0, int(promo.get("lexicon_min_terms") or 0)),
        lexicon_from=str_tuple(promo.get("lexicon_from")),
        lexicon_to=str(promo.get("lexicon_to") or "lexicon"),
        lexicon_attribute=str(promo.get("lexicon_attribute") or "definition"),
        lexicon_exclude_categories=str_tuple(
            promo.get("lexicon_exclude_categories")
        ),
        lexicon_exclude_hints=str_tuple(promo.get("lexicon_exclude_hints")),
    )
