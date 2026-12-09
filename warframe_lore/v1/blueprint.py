"""Declarative blueprint shared by the downstream pipeline stages."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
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
    exclude_summary_patterns: tuple[str, ...] = ()
    drop_categories: tuple[str, ...] = ()
    drop_summary_patterns: tuple[str, ...] = ()
    reclassify_excluded_to: str = ""

    def should_drop(self, name: str, category: str = "", summary: str = "") -> bool:
        """Return True when the entity is out-of-scope meta noise (e.g. trailer)."""
        cat_low = category.lower()
        if cat_low and any(tok in cat_low for tok in self.drop_categories):
            return True
        probe = f"{name} — {summary}".strip()
        return any(
            re.search(pat, probe, re.IGNORECASE) for pat in self.drop_summary_patterns
        )

    def is_excluded(self, name: str, category: str = "", summary: str = "") -> bool:
        """Return True if ``name``, ``category`` or ``summary`` violates this type."""
        cat_low = category.lower()
        if cat_low and any(tok in cat_low for tok in self.exclude_categories):
            return True
        if any(re.search(p, name, re.IGNORECASE) for p in self.exclude_name_patterns):
            return True
        return bool(
            summary
            and any(
                re.search(pat, summary, re.IGNORECASE)
                for pat in self.exclude_summary_patterns
            )
        )


@dataclass(slots=True)
class RelationTypeSpec:
    """One declared relation type with its display label."""

    id: str
    label: str


@dataclass(slots=True)
class TypeGuard:
    """Declarative reclassification rule applied before type exclusions."""

    to_type: str
    from_type: str = ""
    name_patterns: tuple[str, ...] = ()
    summary_patterns: tuple[str, ...] = ()


@dataclass(slots=True)
class PromotionSpec:
    """Deterministic domain promotion keeping politics/lexicon books populated."""

    polity_from: str = "faction"
    polity_to: str = "polity"
    polity_attributes: tuple[str, ...] = ()
    polity_relation: str = "GOVERNS"
    lexicon_min_terms: int = 0
    lexicon_from: tuple[str, ...] = ()
    lexicon_to: str = "lexicon"
    lexicon_attribute: str = "definition"
    lexicon_exclude_categories: tuple[str, ...] = ()
    lexicon_exclude_hints: tuple[str, ...] = ()


@dataclass(slots=True)
class Blueprint:
    """Validated declarative structure driving extraction and synthesis."""

    name: str
    entity_types: dict[str, EntityTypeSpec]
    relation_types: dict[str, RelationTypeSpec]
    sections: dict[str, dict[str, str]]
    styles: dict[str, Any]
    vault: dict[str, str]
    linker_stopwords: frozenset[str] = field(default_factory=frozenset)
    linker_case_sensitive_max_len: int = 4
    alias_stopwords: frozenset[str] = field(default_factory=frozenset)
    alias_reject_patterns: tuple[str, ...] = ()
    alias_doc_freq_factor: int = 3
    alias_doc_freq_floor: int = 3
    alias_max_entity_owners: int = 1
    name_articles: tuple[str, ...] = ()
    name_titles: tuple[str, ...] = ()
    entity_type_priority: tuple[str, ...] = ()
    type_guards: tuple[TypeGuard, ...] = ()
    domain_promotion: PromotionSpec = field(default_factory=PromotionSpec)

    def folder_for(self, entity_type: str) -> str:
        """Return the numbered vault folder declared for an entity type."""
        return self.entity_types[entity_type].folder

    def relation_label(self, relation_type: str) -> str:
        """Return the human label declared for a relation type."""
        spec = self.relation_types.get(relation_type)
        return spec.label if spec else relation_type


def blueprint_from_dict(raw: dict[str, Any]) -> Blueprint:
    """Build a typed Blueprint, rejecting any incomplete declaration."""
    from .blueprint_loader import blueprint_from_dict as _build

    return _build(raw)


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
