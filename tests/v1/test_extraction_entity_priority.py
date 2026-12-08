"""Contract tests: extraction must declare entities before relations."""

from __future__ import annotations

from warframe_lore.v1.blueprint import load_default_blueprint
from warframe_lore.v1.graph_engine.extraction import (
    DEFAULT_EXTRACT_MAX_TOKENS,
    build_system_prompt,
)


def test_system_prompt_orders_entities_before_relations() -> None:
    prompt = build_system_prompt(load_default_blueprint())
    order = prompt.index("MANDATORY ORDER")
    first_entity = prompt.index("one E| line", order)
    first_relation = prompt.index("THEN write R| lines", order)
    assert first_entity < first_relation
    assert "Never name an entity in an R| line" in prompt


def test_system_prompt_keeps_relation_vocabulary_for_density() -> None:
    prompt = build_system_prompt(load_default_blueprint())
    for relation_type in ("TRIGGERS", "CONSEQUENCE_OF", "INVOLVES_ACTOR"):
        assert relation_type in prompt


def test_output_budget_leaves_room_for_entity_lines() -> None:
    """A 768-token cap truncated answers after a handful of E| lines."""

    assert DEFAULT_EXTRACT_MAX_TOKENS >= 1_536
