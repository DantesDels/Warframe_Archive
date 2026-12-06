"""Declarative blueprint shared by the downstream pipeline stages."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .scraper.json_collection.config_loader import parse_config_text


@dataclass(slots=True)
class EntityTypeSpec:
    """One declared entity type with vault folder, label and exclusion rules."""

    id: str
    label: str
    folder: str
    exclude_categories: tuple[str, ...] = ()
    exclude_name_patterns: tuple[str, ...] = ()
    reclassify_excluded_to: str = ""

    def is_excluded(self, name: str, category: str = "") -> bool:
        """Return True if ``name`` or ``category`` matches an exclusion rule."""
        cat_low = category.lower()
        if cat_low and any(tok in cat_low for tok in self.exclude_categories):
            return True
        return any(
            re.search(pat, name, re.IGNORECASE) for pat in self.exclude_name_patterns
        )


@dataclass(slots=True)
class RelationTypeSpec:
    """One declared relation type with its display label."""

    id: str
    label: str


@dataclass(slots=True)
class Blueprint:
    """Validated declarative structure driving extraction and synthesis."""

    name: str
    entity_types: dict[str, EntityTypeSpec]
    relation_types: dict[str, RelationTypeSpec]
    sections: dict[str, dict[str, str]]
    styles: dict[str, Any]
    vault: dict[str, str]

    def folder_for(self, entity_type: str) -> str:
        """Return the numbered vault folder declared for an entity type."""
        return self.entity_types[entity_type].folder

    def relation_label(self, relation_type: str) -> str:
        """Return the human label declared for a relation type."""
        spec = self.relation_types.get(relation_type)
        return spec.label if spec else relation_type


def _require_mapping(raw: Any, key: str) -> dict[str, Any]:
    value = raw.get(key)
    if not isinstance(value, dict) or not value:
        raise ValueError(f"blueprint.{key} must be a non-empty mapping")
    return value


def _str_tuple(val: Any) -> tuple[str, ...]:
    if isinstance(val, (list, tuple)):
        return tuple(str(x).strip().lower() for x in val if str(x).strip())
    return ()


def blueprint_from_dict(raw: dict[str, Any]) -> Blueprint:
    """Build a typed Blueprint, rejecting any incomplete declaration."""
    entity_types: dict[str, EntityTypeSpec] = {}
    for type_id, spec in _require_mapping(raw, "entity_types").items():
        valid = isinstance(spec, dict) and spec.get("folder") and spec.get("label")
        if not valid:
            raise ValueError(f"entity type {type_id!r} needs label and folder")
        pats = spec.get("exclude_name_patterns") or []
        entity_types[str(type_id)] = EntityTypeSpec(
            id=str(type_id),
            label=str(spec["label"]),
            folder=str(spec["folder"]),
            exclude_categories=_str_tuple(spec.get("exclude_categories")),
            exclude_name_patterns=tuple(
                str(p) for p in pats if isinstance(pats, list) and str(p).strip()
            ),
            reclassify_excluded_to=str(spec.get("reclassify_excluded_to") or ""),
        )
    relation_types: dict[str, RelationTypeSpec] = {}
    for type_id, spec in _require_mapping(raw, "relation_types").items():
        label = spec.get("label") if isinstance(spec, dict) else None
        if not label:
            raise ValueError(f"relation type {type_id!r} needs a label")
        relation_types[str(type_id)] = RelationTypeSpec(
            id=str(type_id), label=str(label)
        )
    sections: dict[str, dict[str, str]] = {}
    for level, titles in _require_mapping(raw, "sections").items():
        if not isinstance(titles, dict) or not titles:
            raise ValueError(f"sections.{level} must map roles to titles")
        sections[str(level)] = {str(k): str(v) for k, v in titles.items()}
    styles, vault = raw.get("styles"), raw.get("vault")
    if not isinstance(styles, dict) or not isinstance(vault, dict):
        raise ValueError("blueprint.styles and blueprint.vault must be mappings")
    for key in ("arcs_folder", "macro_note", "root_index"):
        if not vault.get(key):
            raise ValueError(f"blueprint.vault.{key} is required")
    return Blueprint(
        name=str(raw.get("name") or "blueprint"),
        entity_types=entity_types,
        relation_types=relation_types,
        sections=sections,
        styles=dict(styles),
        vault={str(k): str(v) for k, v in vault.items()},
    )


def load_blueprint(path: Path | str) -> Blueprint:
    """Load a blueprint from a YAML or JSON file on disk."""
    raw = parse_config_text(Path(path).read_text(encoding="utf-8"))
    return blueprint_from_dict(raw)


def load_default_blueprint(custom_path: Path | str | None = None) -> Blueprint:
    """Load a custom blueprint, ``configs/blueprint.default.yaml``, or fallback."""
    cfg_root = Path(__file__).resolve().parent / "configs"
    if custom_path is not None:
        cand = Path(custom_path)
        for probe in (cand, cfg_root / cand):
            if probe.is_file():
                return load_blueprint(probe)
    default_yaml = cfg_root / "blueprint.default.yaml"
    if default_yaml.is_file():
        return load_blueprint(default_yaml)
    from .default_blueprint import DEFAULT_BLUEPRINT_RAW

    return blueprint_from_dict(DEFAULT_BLUEPRINT_RAW)
