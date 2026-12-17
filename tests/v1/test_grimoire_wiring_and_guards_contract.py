"""Contract tests: UI/CLI/frozen wiring parity, anti-chain-merge & residual guards.

All fixtures use a generic synthetic universe (zero real-universe terms).
"""

from __future__ import annotations

import hashlib
import json
import logging
import sys
from pathlib import Path
from typing import Any

from warframe_lore.v1.blueprint import (
    blueprint_from_dict,
    load_default_blueprint,
)
from warframe_lore.v1.default_blueprint import DEFAULT_BLUEPRINT_RAW
from warframe_lore.v1.graph_engine.analysis import analyze
from warframe_lore.v1.graph_engine.consolidation import consolidate
from warframe_lore.v1.graph_engine.models import (
    Entity,
    ExtractedBatch,
    Fact,
    Relation,
    SourceExcerpt,
)
from warframe_lore.v1.graph_engine.triage.filters import (
    is_noise_document,
    noise_policy_from_blueprint,
)
from warframe_lore.v1.graph_engine.triage.pipe_parser import parse_pipe_records
from warframe_lore.v1.modalities.archive_store import RawArchiveStore
from warframe_lore.v1.scraper.ports.outbound.llm import LlmRequest, LlmResponse
from warframe_lore.v1.scraper.UI.views.data.ai_pipeline import (
    AiSynthesisConfig,
    run_ai_synthesis,
)
from warframe_lore.v1.synthesis_runner import run_synthesis
from warframe_lore.v1.synthesizer.grimoire.compiler_markdown import extract_h1
from warframe_lore.v1.synthesizer.planning import build_plans


def _bp():
    return load_default_blueprint("blueprints/encyclopedia_7_books.yaml")


class _PipeFakeLlm:
    """Deterministic LLM double returning pipe-delimited extractions."""

    def __init__(self, extract_payload: str) -> None:
        self.extract_payload = extract_payload
        self.calls = 0
        self.tokens_used = 0

    def generate(self, request: LlmRequest) -> LlmResponse:
        self.calls += 1
        self.tokens_used += 120
        if "E|Name|" in request.system_prompt:
            return LlmResponse(text=self.extract_payload, tokens_used=120)
        return LlmResponse(text="Synthèse encyclopédique sourcée.", tokens_used=60)


def _write_mini_export(export_dir: Path, docs: list[dict[str, Any]]) -> Path:
    export_dir.mkdir(parents=True, exist_ok=True)
    chunks: list[dict[str, Any]] = []
    for doc in docs:
        chunks.append(
            {
                "chunk_id": f"{doc['id']}::0",
                "document_id": doc["id"],
                "section": "Lore",
                "text": doc["content"],
                "url": doc["url"],
            }
        )
    chunks_path = export_dir / "chunks.jsonl"
    chunks_path.write_text(
        "\n".join(json.dumps(c, ensure_ascii=False) for c in chunks) + "\n",
        encoding="utf-8",
    )
    docs_path = export_dir / "documents.json"
    docs_path.write_text(
        json.dumps(docs, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    sha = hashlib.sha256(chunks_path.read_bytes()).hexdigest()
    manifest = {
        "files": [
            {"name": "chunks.jsonl", "sha256": sha},
            {
                "name": "documents.json",
                "sha256": hashlib.sha256(docs_path.read_bytes()).hexdigest(),
            },
        ]
    }
    (export_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2), encoding="utf-8"
    )
    return export_dir


def test_ui_and_cli_share_consolidated_pipeline_and_prune_stale_notes(
    tmp_path: Path,
) -> None:
    """UI and CLI both run alias_corpus, dedupe_cross_type, (Arc) and pruning."""
    docs = [
        {
            "id": "doc-vega",
            "title": "Vega",
            "url": "https://wiki.example.org/wiki/Vega",
            "content": (
                "Vega forged the Pact of Dawn alongside Rook against the "
                "Iron Order across the glass citadel."
            ),
        },
        {
            "id": "doc-order-1",
            "title": "Iron Order",
            "url": "https://wiki.example.org/wiki/Iron_Order",
            "content": "The Iron Order patrols the outer gates of the realm.",
        },
        {
            "id": "doc-order-2",
            "title": "Chronicle of Iron",
            "url": "https://wiki.example.org/wiki/Chronicle_of_Iron",
            "content": "The Iron Order levied tribute across every province.",
        },
        {
            "id": "doc-order-3",
            "title": "Treaty of Dust",
            "url": "https://wiki.example.org/wiki/Treaty_of_Dust",
            "content": "The Iron Order enforced the Treaty of Dust for decades.",
        },
        {
            "id": "doc-media",
            "title": "Dawn Banner Announcement",
            "url": "https://site.example.org/news/dawn-banner",
            "modality": "media_feed",
            "content": "Dawn Banner news showcase for community art.",
        },
    ]
    payload = "\n".join(
        [
            "E|Vega|character|Iron Order;Dawn Banner|Pact of Dawn|C0|"
            "Vega forged the Pact of Dawn.|",
            "E|Vega|faction|-|Pact of Dawn|C0|Vega led the coastal league.|",
            "E|Rook|character|Iron Order|Pact of Dawn|C0|"
            "Rook opposed Vega during the pact.|",
            "E|Pact of Dawn|event|-|First Age|C0|"
            "The Pact of Dawn sealed the northern truce.|",
            "R|Vega|OPPOSES|Rook|Pact of Dawn|C0|"
            "Rivalry;key=val;faction=Iron Order;event=Pact",
        ]
    )
    ui_export = _write_mini_export(tmp_path / "ui_run", docs)
    stale_vault = ui_export / "synthese_ia" / "vault" / "03_Personnages"
    stale_vault.mkdir(parents=True, exist_ok=True)
    stale_note = stale_vault / "obsolete-ghost.md"
    stale_note.write_text(
        "---\nid: obsolete\nlocked: false\ncontent_hash: oldhash\n---\n\n# Ghost\n",
        encoding="utf-8",
    )
    locked_note = stale_vault / "manual-locked.md"
    locked_note.write_text(
        "---\nid: manual\nlocked: true\ncontent_hash: manual\n---\n\n# Manual\n",
        encoding="utf-8",
    )

    ui_cfg = AiSynthesisConfig(
        endpoint="http://127.0.0.1:8080/v1",
        model="fake-local",
        hybrid_prose=False,
        compile_grimoire=True,
    )
    ui_out = run_ai_synthesis(
        ui_export, ui_cfg, llm_adapter=_PipeFakeLlm(payload), universe_id="Aether"
    )
    assert ui_out.grimoire_path is not None and ui_out.grimoire_path.is_file()
    assert not stale_note.exists()
    assert locked_note.exists()

    grimoire_text = ui_out.grimoire_path.read_text(encoding="utf-8")
    assert "Iron Order" not in (
        (ui_out.vault_dir / "03_Personnages" / "vega.md").read_text(encoding="utf-8")
        .split("##")[0]
    )
    assert "Dawn Banner Announcement" not in grimoire_text
    assert "key=val" not in grimoire_text
    assert "faction=Iron Order" not in grimoire_text
    assert not (ui_out.vault_dir / "04_Factions" / "vega.md").exists()
    arc_notes = list((ui_out.vault_dir / "02_Histoire_et_Arcs").glob("arc-*.md"))
    assert arc_notes
    assert any("(Arc)" in p.read_text(encoding="utf-8") for p in arc_notes)

    cli_export = _write_mini_export(tmp_path / "cli_run", docs)
    cli_out = run_synthesis(
        cli_export,
        _bp(),
        _PipeFakeLlm(payload),
        hybrid_prose=False,
        universe_name="Aether",
        grimoire_path=cli_export / "synthese_ia" / "Grimoire_Complet.md",
    )
    assert len(cli_out.graph.entities) == ui_out.entities
    assert len(cli_out.graph.relations) == ui_out.relations


def test_frozen_pyinstaller_meipass_loads_bundled_yaml(
    tmp_path: Path, monkeypatch: Any, caplog: Any
) -> None:
    """When sys.frozen and sys._MEIPASS are set, YAML loads from _MEIPASS."""
    meipass_cfg = tmp_path / "warframe_lore" / "v1" / "configs"
    meipass_cfg.mkdir(parents=True)
    custom_raw = dict(DEFAULT_BLUEPRINT_RAW)
    custom_raw["name"] = "Frozen MEIPASS Blueprint"
    (meipass_cfg / "blueprint.default.yaml").write_text(
        json.dumps(custom_raw, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)
    with caplog.at_level(logging.INFO, logger="warframe_lore.v1.blueprint_loader"):
        loaded = load_default_blueprint()
    assert loaded.name == "Frozen MEIPASS Blueprint"
    assert "blueprint.default.yaml" in caplog.text
    fallback = blueprint_from_dict(DEFAULT_BLUEPRINT_RAW)
    assert fallback.alias_stopwords
    assert fallback.content_filters
    assert fallback.entity_type_priority
    assert fallback.entity_types["character"].exclude_categories
    assert fallback.entity_types["event"].drop_categories


def test_anti_chain_merge_between_cooccurring_characters_and_omnipresent_faction() -> (
    None
):
    """Distinct characters + omnipresent faction never merge or steal aliases."""
    bp = _bp()
    batch = ExtractedBatch(
        entities=[
            Entity(
                "c1",
                "Mira",
                "character",
                aliases=["Toren", "toren", "Iron Order", "uncle", "plains"],
                facts=[Fact("Mira guards the glass harbor.", "doc1::0")],
            ),
            Entity(
                "c2",
                "Toren",
                "character",
                aliases=["Mira", "mira", "Iron Order", "executor", "market"],
                facts=[Fact("Toren maps the northern star lanes.", "doc1::0")],
            ),
        ]
    )
    sources = {
        "doc1::0": SourceExcerpt(
            "Mira and Toren met in the square to discuss the Iron Order.",
            "https://wiki.example.org/wiki/Town_Square",
            "Town Square",
        ),
        "doc2::0": SourceExcerpt(
            "The Iron Order governs the northern citadels.",
            "https://wiki.example.org/wiki/Iron_Order",
            "Iron Order",
        ),
        "doc3::0": SourceExcerpt(
            "The Iron Order fought the western clans.",
            "https://wiki.example.org/wiki/Border_War",
            "Border War",
        ),
        "doc4::0": SourceExcerpt(
            "The Iron Order signed the ember accord.",
            "https://wiki.example.org/wiki/Ember_Accord",
            "Ember Accord",
        ),
    }
    graph = consolidate([batch], sources, bp)
    assert len(graph.entities) == 2
    by_name = {e.name: e for e in graph.entities.values()}
    assert set(by_name) == {"Mira", "Toren"}
    for ent in by_name.values():
        assert ent.aliases == []


def test_zero_empty_shells_and_zero_relation_protocol_leaks() -> None:
    """Entities without facts or sources get no chapter; relation leaks are stripped."""
    bp = _bp()
    parsed = parse_pipe_records(
        "E|Vega|character|-|First Age|C0|Vega led the watch.|\n"
        "E|Rook|character|-|First Age|C0|Rook broke the seal.|\n"
        "R|Vega|OPPOSES|Rook|First Age|C0|key=val;faction=Solar;event=Eclipse\n"
    )
    assert parsed["relations"][0]["evolution"] == ""

    batch = ExtractedBatch(
        entities=[
            Entity("e-empty", "Ghost Event", "event", facts=[]),
            Entity(
                "e-real",
                "Siege of Glass",
                "event",
                facts=[Fact("The siege shattered the harbor.", "s1")],
            ),
            Entity(
                "c1",
                "Vega",
                "character",
                facts=[Fact("Vega defended the wall.", "s1")],
            ),
        ],
        relations=[
            Relation(
                "c1",
                "e-real",
                "INVOLVES_ACTOR",
                "First Age",
                "key=val;faction=Solar;event=Siege",
                ["s1"],
            )
        ],
    )
    sources = {"s1": SourceExcerpt("Siege of Glass chronicle.", "https://x/siege")}
    graph = consolidate([batch], sources, bp)
    graph.analysis = analyze(graph)
    assert graph.relations[0].dynamic_or_evolution == ""

    plans = build_plans(graph, bp)
    titles = {extract_h1(p.body) for p in plans if p.relative_path.endswith(".md")}
    assert "Ghost Event" not in titles
    assert "Siege of Glass" in titles
    chrono_idx = next(p for p in plans if p.relative_path == "01_Chronologie/_Index.md")
    assert "Ghost Event" not in chrono_idx.body
    assert "Siege of Glass" in chrono_idx.body


def test_merch_and_pure_weapon_stat_sheet_are_filtered_upstream(
    tmp_path: Path,
) -> None:
    """T-shirt/store promos and pure weapon stat sheets are rejected declaratively."""
    policy = noise_policy_from_blueprint(_bp())
    merch_text = (
        "Celebrate charity month with our brand new Hero T-Shirt available "
        "on the official store page for a limited time."
    )
    assert is_noise_document(
        "Definitely the Hero T-Shirt Arrives for Charity!",
        "https://site.example.org/news/hero-t-shirt-charity",
        merch_text,
        policy=policy,
    )
    assert is_noise_document(
        "Official Store Product Page",
        "https://site.example.org/store/product/hoodie",
        "Official apparel product page with worldwide shipping.",
        policy=policy,
    )

    stat_sheet = (
        "The Twin Blades are a melee weapon unlocked at Mastery Rank 8.\n"
        "Base Damage: 210. Critical Chance: 24%. Status Chance: 32%. "
        "Polarity: Crimson.\n"
        "Drop Table: Mission Reward C.\n"
        "Patch History:\n"
        "Update 31.0 introduced the Twin Blades to the arsenal. "
        "Update 31.1 increased the heavy attack range slightly. "
        "Update 32.0 adjusted the stance combo multiplier. "
        "Update 33.0 fixed a visual glow issue on the hilt."
    )
    assert is_noise_document(
        "Twin Blades",
        "https://wiki.example.org/wiki/Twin_Blades",
        stat_sheet,
        policy=policy,
    )

    lore_page = (
        "## History\n"
        "The Ember Blade was forged by the First Council during the Siege of Glass. "
        "It carries high Critical Chance and Status Chance in gameplay, yet its "
        "origins lie in the fall of the ancient citadel."
    )
    assert not is_noise_document(
        "Ember Blade",
        "https://wiki.example.org/wiki/Ember_Blade",
        lore_page,
        policy=policy,
    )

    store = RawArchiveStore(tmp_path)
    store.add_document(
        {
            "id": "m-shirt",
            "title": "Hero T-Shirt Arrives for Charity!",
            "url": "https://site.example.org/news/t-shirt",
            "content": merch_text,
        },
        policy=policy,
    )
    store.add_document(
        {
            "id": "w-stats",
            "title": "Twin Blades",
            "url": "https://wiki.example.org/wiki/Twin_Blades",
            "content": stat_sheet,
        },
        policy=policy,
    )
    assert store.entries == []
