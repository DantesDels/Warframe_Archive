"""Contract tests: Grimoire coherence v2 (corpus-guarded aliases, one-entity-one-book).

Mini-universe is fully generic (no real-universe terms). It proves that an
omnipresent non-entity term can never become an alias, that two entities never
share an alias, that title-prefixed duplicates fuse, that no chapter title is
duplicated across books, that media/fallback retrieval never uses aliases or a
foreign document, and that Books V/VII stay populated.
"""

from __future__ import annotations

from pathlib import Path

from warframe_lore.v1.blueprint import load_default_blueprint
from warframe_lore.v1.graph_engine.analysis import analyze
from warframe_lore.v1.graph_engine.consolidation import consolidate
from warframe_lore.v1.graph_engine.extraction import build_system_prompt
from warframe_lore.v1.graph_engine.models import (
    Entity,
    ExtractedBatch,
    Fact,
    Relation,
    SourceExcerpt,
)
from warframe_lore.v1.graph_engine.triage.filters import is_noise_document
from warframe_lore.v1.modalities.archive_store import RawArchiveEntry, RawArchiveStore
from warframe_lore.v1.modalities.retriever import RawArchiveRetriever
from warframe_lore.v1.synthesizer.grimoire.archive_callouts import (
    render_enrichment_blocks,
)
from warframe_lore.v1.synthesizer.grimoire.compiler_markdown import extract_h1
from warframe_lore.v1.synthesizer.grimoire.rag_dossier import (
    deterministic_deep_fallback,
)
from warframe_lore.v1.synthesizer.planning import (
    NotePlan,
    build_plans,
    dedupe_note_plans,
)


def _bp():
    return load_default_blueprint("blueprints/encyclopedia_7_books.yaml")


def _source(text: str, title: str) -> SourceExcerpt:
    return SourceExcerpt(text=text, url=f"https://x/{title}", document_title=title)


def _chapter_titles(plans: list[NotePlan]) -> list[str]:
    return [extract_h1(p.body) for p in plans if p.relative_path.endswith(".md")]


def test_corpus_frequent_term_is_rejected_as_alias() -> None:
    batch = ExtractedBatch(
        entities=[
            Entity(
                "e1",
                "Ashva Vey",
                "character",
                aliases=["Cycle", "Vey"],
                facts=[Fact("Ashva Vey rules the Ember Court.", "doc0::0")],
            )
        ]
    )
    sources = {
        "doc0::0": _source("Ashva Vey rules the Ember Court.", "Ashva Vey"),
        "doc1::0": _source("The Cycle returns each age.", "Cycle"),
        "doc2::0": _source("The Cycle ends every age.", "Cycle II"),
        "doc3::0": _source("The Cycle is endless.", "Cycle III"),
        "doc4::0": _source("The Cycle devours kingdoms.", "Cycle IV"),
    }
    graph = consolidate([batch], sources, _bp())
    entity = next(iter(graph.entities.values()))
    assert entity.aliases == ["Vey"]


def test_alias_shared_by_two_entities_is_rejected_everywhere() -> None:
    batch = ExtractedBatch(
        entities=[
            Entity("e1", "Kesh", "character", aliases=["Wanderer"]),
            Entity("e2", "Rul", "character", aliases=["Wanderer"]),
        ]
    )
    graph = consolidate([batch], {}, _bp())
    assert len(graph.entities) == 2
    assert all("Wanderer" not in e.aliases for e in graph.entities.values())


def test_title_prefix_variants_fuse_into_one_entity() -> None:
    batch = ExtractedBatch(
        entities=[
            Entity("a1", "General Kael", "character"),
            Entity("a2", "Kael", "character"),
            Entity("b1", "Archimedian Veyra", "character"),
            Entity("b2", "Veyra", "character"),
            Entity("c1", "House Zephyr", "faction"),
            Entity("c2", "Zephyr", "faction"),
        ]
    )
    graph = consolidate([batch], {}, _bp())
    assert len(graph.entities) == 3
    names = {e.name for e in graph.entities.values()}
    assert names == {"General Kael", "Archimedian Veyra", "House Zephyr"}


def _arc_graph():
    batch = ExtractedBatch(
        entities=[
            Entity(
                "e1",
                "Vega",
                "character",
                facts=[Fact("Vega forges the pact.", "doc-a::0")],
            ),
            Entity(
                "e2",
                "Rook",
                "character",
                facts=[Fact("Rook breaks the pact.", "doc-a::0")],
            ),
        ],
        relations=[Relation("e1", "e2", "OPPOSES")],
    )
    graph = consolidate([batch], {}, _bp())
    graph.analysis = analyze(graph)
    return graph


def test_no_chapter_title_is_duplicated_across_books() -> None:
    graph = _arc_graph()
    analysis = analyze(graph)
    graph.analysis = analysis
    labels = {c.label for c in analysis.communities}
    entity_names = {e.name for e in graph.entities.values()}
    assert labels & entity_names
    plans = build_plans(graph, _bp())
    entity_plan = [p for p in plans if p.self_name == "Vega"]
    arc_plan = [p for p in plans if p.entity_type == "arc"]
    assert entity_plan and arc_plan
    titles = _chapter_titles(plans)
    assert len(titles) == len(set(titles))


def test_duplicate_entity_plans_collapse_to_one_chapter() -> None:
    plans = [
        NotePlan("03_Personnages/vega.md", {}, "# Vega\n", self_name="Vega"),
        NotePlan("06_Arcs/arc-vega.md", {}, "# Vega\n", self_name="Vega"),
    ]
    assert len(dedupe_note_plans(plans)) == 1


def test_media_and_fallback_never_use_aliases_or_foreign_documents() -> None:
    store = RawArchiveStore(Path("."))
    store.entries = [
        RawArchiveEntry(
            "m1",
            "Ashva Vey",
            "media_feed",
            "Ashva Vey stars in the official record.",
        ),
        RawArchiveEntry(
            "m2", "Kael", "media_feed", "Kael is another unrelated figure."
        ),
        RawArchiveEntry(
            "n1",
            "Ashva Vey",
            "narrative_article",
            "Ashva Vey rules the Ember Court since the first age.",
        ),
        RawArchiveEntry(
            "n2",
            "Cycle",
            "narrative_article",
            "The Cycle devours every kingdom in time.",
        ),
    ]
    retriever = RawArchiveRetriever(store)
    names = ["Ashva Vey", "Kael", "Cycle"]
    media = render_enrichment_blocks(names, retriever)
    assert "Ashva Vey stars" in media
    assert "Kael is another" not in media
    assert "devours every kingdom" not in media

    context = {"facts": ["Ashva Vey rules the court."]}
    fallback = deterministic_deep_fallback(context, retriever, names)
    assert "rules the Ember Court" in fallback
    assert "devours every kingdom" not in fallback


def test_books_v_and_vii_stay_populated() -> None:
    batch = ExtractedBatch(
        entities=[
            Entity(
                "p1",
                "Ember Synod",
                "faction",
                attributes={
                    "regime_type": "Sacred council",
                    "ideology": "Ash stewardship",
                },
                facts=[Fact("The synod rules the ember coast.", "doc-p::0")],
            ),
            Entity(
                "l1",
                "Aether Thread",
                "concept",
                attributes={"definition": "A woven current of living light."},
                facts=[Fact("Aether Thread binds the citadel.", "doc-l::0")],
            ),
        ]
    )
    graph = consolidate([batch], {}, _bp())
    graph.analysis = analyze(graph)
    plans = build_plans(graph, _bp())
    paths = {p.relative_path for p in plans}
    assert "05_Systeme_Politique/ember-synod.md" in paths
    assert "07_Lexique/aether-thread.md" in paths


def test_prompt_demands_corpus_safe_aliases_and_domain_attributes() -> None:
    prompt = build_system_prompt(_bp())
    assert "exclusive nickname" in prompt
    assert "the title of another document" in prompt
    assert "regime_type" in prompt
    assert "lexicon" in prompt


def test_cosmetic_and_ui_pages_are_filtered_without_word_theft() -> None:
    lore = "Ashva Vey rules the Ember Court since the first age of glass."
    assert is_noise_document("Nova Skin Bundle", "https://x/nova", lore)
    assert is_noise_document("Survival Mission", "https://x/mission", lore)
    assert is_noise_document("HUD Mechanics", "https://x/hud", lore)
    assert not is_noise_document("Skinwalker Legend", "https://x/skinwalker", lore)
    assert not is_noise_document("Ashva Vey", "https://x/ashva", lore)
