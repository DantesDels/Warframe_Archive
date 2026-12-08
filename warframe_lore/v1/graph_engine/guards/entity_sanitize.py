"""Per-entity sanitization of cached/extracted records against the blueprint."""

from __future__ import annotations

from ...blueprint import Blueprint
from ...scraper.semantic.models import canonical_key, normalize_mixed_script
from ..models import Entity, Fact
from ..triage.record_validators import (
    RESERVED_ARC_LABELS,
    RESERVED_ATTR_KEYS,
    clean_arc_or_era_label,
    clean_fact_statement,
)
from .alias_rules import is_valid_alias
from .type_guards import apply_type_guards


def sanitize_cached_entity(
    ent: Entity, blueprint: Blueprint | None
) -> Entity | None:
    """Clean one raw entity, apply typing guards and exclusions, or drop it."""
    name = normalize_mixed_script(ent.name)
    ckey = canonical_key(name)
    etype = ent.entity_type
    if not ckey or name.startswith(";") or ckey in RESERVED_ARC_LABELS:
        return None
    if etype == "arc" and not clean_arc_or_era_label(name):
        return None
    facts = [
        Fact(s, f.source_id, clean_arc_or_era_label(f.arc_or_context))
        for f in ent.facts
        if (s := clean_fact_statement(f.statement))
    ]
    attrs: dict[str, object] = {}
    for k, v in ent.attributes.items():
        kl = k.lower()
        if kl in RESERVED_ATTR_KEYS or v in (None, "", []):
            continue
        if kl in {"era", "arc", "date"}:
            v = clean_arc_or_era_label(str(v))
        elif kl in {"summary", "definition"}:
            v = clean_fact_statement(str(v))
        if v not in (None, "", []):
            attrs[k] = v
    cat = str(attrs.get("category") or ent.attributes.get("category") or "")
    probe = str(attrs.get("summary") or (facts[0].statement if facts else ""))
    etype = apply_type_guards(name, etype, probe, blueprint)
    if (
        blueprint is not None
        and (spec := blueprint.entity_types.get(etype)) is not None
    ):
        if spec.should_drop(name, cat, probe):
            return None
        if spec.is_excluded(name, cat, probe):
            if spec.reclassify_excluded_to not in blueprint.entity_types:
                return None
            etype = spec.reclassify_excluded_to
    aliases = [
        s
        for a in ent.aliases
        if is_valid_alias(s := normalize_mixed_script(a), ckey, blueprint)
    ]
    return Entity(ent.id, name, etype, aliases=aliases, attributes=attrs, facts=facts)
