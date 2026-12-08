"""Loader turning parsed YAML/JSON dicts into validated Blueprint instances."""

from __future__ import annotations

from typing import Any

from .blueprint import Blueprint, EntityTypeSpec, RelationTypeSpec


def _require_mapping(raw: Any, key: str) -> dict[str, Any]:
    value = raw.get(key)
    if not isinstance(value, dict) or not value:
        raise ValueError(f"blueprint.{key} must be a non-empty mapping")
    return value


def _str_tuple(val: Any, *, lower: bool = True) -> tuple[str, ...]:
    if not isinstance(val, (list, tuple)):
        return ()
    return tuple(
        str(x).strip().lower() if lower else str(x).strip()
        for x in val
        if str(x).strip()
    )


def blueprint_from_dict(raw: dict[str, Any]) -> Blueprint:
    """Build a typed Blueprint, rejecting any incomplete declaration."""
    entity_types: dict[str, EntityTypeSpec] = {}
    for type_id, spec in _require_mapping(raw, "entity_types").items():
        if not (isinstance(spec, dict) and spec.get("folder") and spec.get("label")):
            raise ValueError(f"entity type {type_id!r} needs label and folder")
        entity_types[str(type_id)] = EntityTypeSpec(
            id=str(type_id),
            label=str(spec["label"]),
            folder=str(spec["folder"]),
            exclude_categories=_str_tuple(spec.get("exclude_categories")),
            exclude_name_patterns=_str_tuple(
                spec.get("exclude_name_patterns"), lower=False
            ),
            exclude_summary_patterns=_str_tuple(
                spec.get("exclude_summary_patterns"), lower=False
            ),
            drop_categories=_str_tuple(spec.get("drop_categories")),
            drop_summary_patterns=_str_tuple(
                spec.get("drop_summary_patterns"), lower=False
            ),
            reclassify_excluded_to=str(spec.get("reclassify_excluded_to") or ""),
        )
    relation_types: dict[str, RelationTypeSpec] = {}
    for type_id, spec in _require_mapping(raw, "relation_types").items():
        label = spec.get("label") if isinstance(spec, dict) else None
        if not label:
            raise ValueError(f"relation type {type_id!r} needs a label")
        relation_types[str(type_id)] = RelationTypeSpec(str(type_id), str(label))
    raw_sections = _require_mapping(raw, "sections")
    sections = {
        str(lvl): {str(k): str(v) for k, v in titles.items()}
        for lvl, titles in raw_sections.items()
        if isinstance(titles, dict) and titles
    }
    if len(sections) != len(raw_sections):
        raise ValueError("sections entries must map roles to titles")
    styles, vault = raw.get("styles"), raw.get("vault")
    if not isinstance(styles, dict) or not isinstance(vault, dict):
        raise ValueError("blueprint.styles and blueprint.vault must be mappings")
    for key in ("arcs_folder", "macro_note", "root_index"):
        if not vault.get(key):
            raise ValueError(f"blueprint.vault.{key} is required")
    raw_sw = raw.get("linker_stopwords") or styles.get("linker_stopwords") or ()
    cs_len = int(
        raw.get("linker_case_sensitive_max_len")
        or styles.get("linker_case_sensitive_max_len")
        or 4
    )
    return Blueprint(
        name=str(raw.get("name") or "blueprint"),
        entity_types=entity_types,
        relation_types=relation_types,
        sections=sections,
        styles=dict(styles),
        vault={str(k): str(v) for k, v in vault.items()},
        linker_stopwords=frozenset(_str_tuple(raw_sw)),
        linker_case_sensitive_max_len=max(0, cs_len),
    )
