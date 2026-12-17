"""Unit and contract tests: entity dedupe, archive sealing, arcs & UI states.

Uses a purely generic synthetic universe (zero real-universe terms).
"""

from __future__ import annotations

import os
from pathlib import Path

from warframe_lore.v1.blueprint import load_default_blueprint
from warframe_lore.v1.graph_engine.analysis import analyze
from warframe_lore.v1.graph_engine.consolidation import consolidate
from warframe_lore.v1.graph_engine.models import (
    Entity,
    ExtractedBatch,
    Fact,
    Relation,
    SourceExcerpt,
)
from warframe_lore.v1.modalities.archive_store import RawArchiveEntry, RawArchiveStore
from warframe_lore.v1.modalities.retriever import RawArchiveRetriever
from warframe_lore.v1.scraper.collect.wikitext.sanitize import (
    sanitize_wikitext,
    strip_non_narrative_sections,
)
from warframe_lore.v1.synthesizer.domains.characters import render_character_note
from warframe_lore.v1.synthesizer.grimoire.archive_callouts import (
    render_enrichment_blocks,
)
from warframe_lore.v1.synthesizer.grimoire.compiler import GrimoireCompiler
from warframe_lore.v1.synthesizer.grimoire.compiler_markdown import extract_h1
from warframe_lore.v1.synthesizer.planning import build_plans
from warframe_lore.v1.synthesizer.synthesizer import ObsidianSynthesizer
from warframe_lore.v1.synthesizer.vault import ObsidianVaultExporter


def _bp():
    return load_default_blueprint("blueprints/encyclopedia_7_books.yaml")


def test_character_prefix_variants_fuse_while_variant_suffixes_and_ambiguous_stay_distinct() -> (  # noqa: E501
    None
):
    """Single given names fuse into unique full names; variant suffixes stay split."""
    batch = ExtractedBatch(
        entities=[
            Entity(
                "a1",
                "Alden",
                "character",
                facts=[Fact("Alden built the observatory.", "s1")],
            ),
            Entity(
                "a2",
                "Alden Vane",
                "character",
                facts=[Fact("Alden Vane crossed the astral gate.", "s2")],
            ),
            Entity(
                "b1",
                "Sora",
                "character",
                facts=[Fact("Sora tended the glass garden.", "s1")],
            ),
            Entity(
                "b2",
                "Sora Dawn Bloom",
                "character",
                facts=[Fact("Sora Dawn Bloom awakened the choir.", "s2")],
            ),
            # Variant suffix ("Prime") fuses into the canonical base entity.
            Entity("v1", "Lyra", "character", facts=[Fact("Lyra stood watch.", "s1")]),
            Entity(
                "v2",
                "Lyra Prime",
                "character",
                facts=[Fact("Lyra Prime is an upgraded prototype.", "s1")],
            ),
            # Ambiguous bare prefix claimed by 2 distinct full names must not fuse.
            Entity("k0", "Kaelen", "character", facts=[Fact("Kaelen spoke.", "s1")]),
            Entity(
                "k1", "Kaelen Voss", "character", facts=[Fact("Kaelen Voss led.", "s1")]
            ),
            Entity(
                "k2",
                "Kaelen Vance",
                "character",
                facts=[Fact("Kaelen Vance scouted.", "s1")],
            ),
        ]
    )
    graph = consolidate([batch], {}, _bp())
    names = {e.name for e in graph.entities.values()}
    assert "Alden Vane" in names and "Alden" not in names
    assert "Sora Dawn Bloom" in names and "Sora" not in names
    assert "Lyra" in names and "Lyra Prime" not in names
    lyra = next(e for e in graph.entities.values() if e.name == "Lyra")
    assert "Lyra Prime" in lyra.aliases
    assert {"Kaelen", "Kaelen Voss", "Kaelen Vance"} <= names
    alden = next(e for e in graph.entities.values() if e.name == "Alden Vane")
    assert "Alden" in alden.aliases
    assert len(alden.facts) == 2


def test_markup_brackets_invalid_roles_and_mistyped_units_are_sanitized() -> None:
    """Brackets/wikilinks in metadata, bogus roles, and unit/class types are cleaned."""
    batch = ExtractedBatch(
        entities=[
            Entity(
                "c1",
                "[[Mira Solis]]",
                "character",
                aliases=["[[Archivist]]", "Solis]]", "<b>Scribe</b>"],
                attributes={
                    "role": "player",
                    "origin": "Citadel of [[Glass]]",
                    "status": "Active]]",
                },
                facts=[Fact("Mira Solis guarded the archive.", "s1")],
            ),
            Entity(
                "c2",
                "Players",
                "character",
                facts=[Fact("Generic category entry.", "s1")],
            ),
            Entity(
                "c3",
                "Aegis Battlesuit",
                "character",
                attributes={
                    "category": "Playable Class",
                    "summary": "Aegis Battlesuit is a playable class and exosuit.",
                },
                facts=[Fact("Aegis Battlesuit deploys shields.", "s1")],
            ),
            Entity(
                "f1",
                "Iron Golem Boss",
                "faction",
                attributes={
                    "category": "Bosses",
                    "summary": "Iron Golem Boss is a heavy boss unit.",
                },
                facts=[Fact("Iron Golem Boss guards the vault.", "s1")],
            ),
        ]
    )
    graph = consolidate([batch], {}, _bp())
    by_name = {e.name: e for e in graph.entities.values()}
    assert "Players" not in by_name
    assert "Mira Solis" in by_name
    mira = by_name["Mira Solis"]
    assert "role" not in mira.attributes
    assert mira.attributes["origin"] == "Citadel of Glass"
    assert mira.attributes["status"] == "Active"
    assert all("[" not in a and "]" not in a and "<" not in a for a in mira.aliases)
    assert by_name["Aegis Battlesuit"].entity_type == "concept"
    assert by_name["Iron Golem Boss"].entity_type == "concept"


def test_character_who_is_who_table_and_mermaid_stay_strictly_consistent() -> None:
    """Resolved relations, evolutions and Mermaid edges match 1-to-1 with no orphans."""
    bp = _bp()
    batch = ExtractedBatch(
        entities=[
            Entity(
                "c1", "Vega", "character", facts=[Fact("Vega led the watch.", "s1")]
            ),
            Entity(
                "c2", "Rook", "character", facts=[Fact("Rook broke the truce.", "s1")]
            ),
        ],
        relations=[
            Relation("c1", "c2", "OPPOSES", "Glass Siege", "Rivalry", ["s1"]),
            Relation("c1", "missing-id", "ALLIED_WITH", "", "", ["s1"]),
        ],
    )
    sources = {"s1": SourceExcerpt("Glass Siege chronicle.", "https://x/siege")}
    graph = consolidate([batch], sources, bp)
    vega = next(e for e in graph.entities.values() if e.name == "Vega")
    note = render_character_note(graph, vega.id, bp)
    assert "missing-id" not in note
    assert "| [[Rook]] | Vega opposé à Rook | Rivalry | Glass Siege |" in note
    assert "-->|opposé à|" in note


def test_non_narrative_sections_and_offtopic_archives_are_sealed_out(
    tmp_path: Path,
) -> None:
    """Stray brackets, Patch History/Bugs/Offerings and shared source_id are blocked."""
    dirty = (
        "## Lore\n"
        "The Lantern was forged before the [[First Dawn|First Dawn]] "
        "and Ancient Gate]].\n\n"
        "## Patch History\n"
        "Update 2.1 buffed damage.\n\n"
        "## Bugs\n"
        "Clipped through walls.\n\n"
        "## Offerings\n"
        "Costs 5000 credits.\n"
    )
    cleaned = strip_non_narrative_sections(sanitize_wikitext(dirty))
    assert "]]" not in cleaned and "[[" not in cleaned
    assert "First Dawn" in cleaned
    assert "Update 2.1" not in cleaned
    assert "Clipped through" not in cleaned
    assert "5000 credits" not in cleaned

    store = RawArchiveStore(tmp_path)
    store.entries = [
        RawArchiveEntry(
            entry_id="doc-weapon",
            title="Obsidian Rifle",
            modality="primary_archive",
            text=(
                "Base Damage: 120. Critical Chance: 28%. Status Chance: 22%. "
                "Drop Table: Tier 3. Patch History: Update 1.0 added it."
            ),
            url="https://wiki.example.org/wiki/Obsidian_Rifle",
            source_id="src-shared-wiki",
        ),
        RawArchiveEntry(
            entry_id="doc-unrelated",
            title="Harbor Customs",
            modality="primary_archive",
            text="Harbor Customs regulates trade tariffs across outer ports.",
            url="https://wiki.example.org/wiki/Harbor_Customs",
            source_id="src-shared-wiki",
        ),
        RawArchiveEntry(
            entry_id="doc-vega",
            title="Vega/Codex",
            modality="primary_archive",
            text=dirty,
            url="https://wiki.example.org/wiki/Vega/Codex",
            source_id="src-shared-wiki",
        ),
    ]
    retriever = RawArchiveRetriever(store)
    block = render_enrichment_blocks(
        ["Vega"],
        retriever,
        referenced_sources={"src-shared-wiki", "doc-unrelated", "doc-weapon"},
    )
    assert "Obsidian Rifle" not in block
    assert "Harbor Customs" not in block
    assert "Vega/Codex" in block
    assert "Update 2.1" not in block
    assert "]]" not in block


def test_arc_titles_harmonized_with_suffix_and_unique_ids_anchors(
    tmp_path: Path,
) -> None:
    """Every Book II arc uses ``(Arc)`` consistently with unique IDs and anchors."""
    bp = _bp()
    batch = ExtractedBatch(
        entities=[
            Entity(
                "c1",
                "Vega",
                "character",
                facts=[Fact("Vega led the watch.", "s1", "Fall of Glass")],
            ),
            Entity(
                "c2",
                "Rook",
                "character",
                facts=[Fact("Rook betrayed the watch.", "s1", "Fall of Glass")],
            ),
        ],
        relations=[Relation("c1", "c2", "OPPOSES", "Fall of Glass", "", ["s1"])],
    )
    sources = {"s1": SourceExcerpt("Chronicle", "https://x/c")}
    graph = consolidate([batch], sources, bp)
    graph.analysis = analyze(graph)
    plans = build_plans(graph, bp)
    arc_plans = [p for p in plans if p.entity_type == "arc"]
    assert arc_plans
    assert all(extract_h1(p.body).endswith("(Arc)") for p in arc_plans)
    ids = [str(p.fields.get("id")) for p in plans if p.fields.get("id")]
    assert len(ids) == len(set(ids))
    vault = tmp_path / "vault"
    ObsidianSynthesizer(bp, ObsidianVaultExporter(vault)).synthesize(graph)
    out = GrimoireCompiler(bp).compile_vault(
        vault, tmp_path / "Grimoire.md", universe_name="Test"
    )
    assert "Fall of Glass (Arc)" in out.read_text(encoding="utf-8")


def test_ui_header_sidebar_clarity_and_cancelled_progress_timer() -> None:
    """UI avoids repeating 'Univers' and preserves progress/elapsed on cancel."""
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    from PySide6.QtWidgets import QApplication

    from warframe_lore.v1.scraper.UI.execution_panel import ExecutionPanel
    from warframe_lore.v1.scraper.UI.views.header import HeaderBar
    from warframe_lore.v1.scraper.UI.views.sidebar import Sidebar

    _app = QApplication.instance() or QApplication([])
    header = HeaderBar()
    header.set_context("Aethelgard", 2, "Actif")
    assert "univers" not in header.title.text().lower()
    assert "univers" not in header.meta.text().lower()
    assert "2 en base" in header.meta.text()

    sidebar = Sidebar()
    assert sidebar.title.text().startswith("Univers")
    assert "univers" not in sidebar.filter_input.placeholderText().lower()

    panel = ExecutionPanel()
    panel.reset()
    panel.set_state("running", "Collecte en cours")
    panel.set_progress(64, "Source 2/3")
    panel._on_tick(75)
    assert panel.progress.value() == 64
    assert "01:15" in panel.elapsed_label.text()

    panel.set_state("cancelled")
    assert panel.progress.value() == 64
    assert panel.progress.value() != 100
    assert panel.elapsed_seconds == 75
    assert "01:15" in panel.elapsed_label.text()
    assert not panel.ticker.active

    panel.set_state("done")
    assert panel.progress.value() == 100
    assert panel.elapsed_seconds == 75

    panel.set_state("idle")
    assert panel.progress.value() == 0
    assert panel.elapsed_seconds == 0
    assert "00:00" in panel.elapsed_label.text()

    header.deleteLater()
    sidebar.deleteLater()
    panel.deleteLater()


def test_table_column_widths_persist_across_reloads_and_app_restart(
    tmp_path: Path,
) -> None:
    """User-resized column widths persist to disk and survive app restart."""
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    from PySide6.QtWidgets import QApplication

    from warframe_lore.v1.scraper.UI.state.column_widths import (
        flush_all_column_widths,
        set_column_widths_path,
    )
    from warframe_lore.v1.scraper.UI.views.simple_table import SimpleTable
    from warframe_lore.v1.scraper.UI.views.sources_view import SourcesView
    from warframe_lore.v1.scraper.UI.workspace import WorkshopWorkspace

    _app = QApplication.instance() or QApplication([])
    store_file = tmp_path / "table_columns.json"
    set_column_widths_path(store_file)
    try:
        headers = ["Titre", "Catégorie", "Statut"]
        t1 = SimpleTable(headers)
        t1.set_rows([["Chronique", "Lore", "Actif"]], ids=["d1"])
        # Programmatic initial layout must not create a spurious user override file.
        flush_all_column_widths()
        assert not store_file.exists()

        # Simulate user widening column 0 and narrowing column 1.
        t1.setColumnWidth(0, 485)
        t1.setColumnWidth(1, 92)
        flush_all_column_widths()
        assert store_file.is_file()

        # Reloading rows keeps the user's chosen widths intact.
        t1.set_rows([["Autre titre long", "Histoire", "OK"]], ids=["d2"])
        assert t1.columnWidth(0) == 485
        assert t1.columnWidth(1) == 92
        t1.deleteLater()

        # Simulate closing and reopening: a new SimpleTable restores saved widths.
        t2 = SimpleTable(headers)
        t2.set_rows([["Nouveau", "Lore", "OK"]], ids=["d3"])
        assert t2.columnWidth(0) == 485
        assert t2.columnWidth(1) == 92
        t2.deleteLater()

        # Verify SourcesView QTableView also persists and restores user widths.
        ws = WorkshopWorkspace(path=tmp_path / "workspace.json")
        uni = ws.create("Aethelgard")
        s1 = SourcesView(ws, uni, lambda: None)
        s1.table.setColumnWidth(0, 510)
        s1.table.setColumnWidth(2, 175)
        flush_all_column_widths()
        s1.deleteLater()

        s2 = SourcesView(ws, uni, lambda: None)
        assert s2.table.columnWidth(0) == 510
        assert s2.table.columnWidth(2) == 175
        s2.deleteLater()
    finally:
        set_column_widths_path(None)
