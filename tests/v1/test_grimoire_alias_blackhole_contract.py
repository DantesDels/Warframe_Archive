"""Non-regression contract tests: alias black-hole fixes and Grimoire coherence.

Mini-universe is fully generic (no real-universe terms): proves the type
barrier, alias stopwords, canonical-name theft guard, title/article fusion,
single-book uniqueness, canonical-only media dossiers, title-only fallback
excerpts, domain promotion and dialogue_graph Mermaid wiring.
"""

from __future__ import annotations

import json
from pathlib import Path

from warframe_lore.v1.blueprint import load_default_blueprint
from warframe_lore.v1.graph_engine.analysis import analyze
from warframe_lore.v1.graph_engine.consolidation import consolidate
from warframe_lore.v1.graph_engine.documents import SourceChunk
from warframe_lore.v1.graph_engine.graph import KnowledgeGraph
from warframe_lore.v1.graph_engine.models import (
    Entity,
    ExtractedBatch,
    Fact,
    Relation,
    SourceExcerpt,
)
from warframe_lore.v1.graph_engine.parsing import parse_extraction
from warframe_lore.v1.modalities.archive_store import RawArchiveStore
from warframe_lore.v1.modalities.retriever import RawArchiveRetriever
from warframe_lore.v1.scraper.ports.outbound.sources import CollectedPage
from warframe_lore.v1.synthesizer.autolink import autolink
from warframe_lore.v1.synthesizer.grimoire.archive_callouts import (
    render_enrichment_blocks,
)
from warframe_lore.v1.synthesizer.grimoire.compiler import GrimoireCompiler
from warframe_lore.v1.synthesizer.grimoire.rag_dossier import (
    deterministic_deep_fallback,
)
from warframe_lore.v1.synthesizer.planning import build_plans
from warframe_lore.v1.synthesizer.synthesizer import ObsidianSynthesizer
from warframe_lore.v1.synthesizer.vault import ObsidianVaultExporter


def _bp():
    return load_default_blueprint("blueprints/encyclopedia_7_books.yaml")


class TestAliasBlackHoleGuards:
    """Correctif 1: type barrier, stopwords, canonical-name theft protection."""

    def test_event_cannot_absorb_faction_or_character(self) -> None:
        batch = ExtractedBatch(
            entities=[
                Entity(
                    "e1", "Operation Ironfall", "event",
                    aliases=["Solar Covenant", "Aldric Vane"],
                    facts=[Fact("Assaut décisif.", "s1")],
                ),
                Entity(
                    "e2", "Solar Covenant", "faction",
                    facts=[
                        Fact("Ordre militaire.", "s1"),
                        Fact("Creed fondateur.", "s1"),
                    ],
                ),
                Entity(
                    "e3", "Aldric Vane", "character",
                    facts=[Fact("Chevalier.", "s1")],
                ),
            ]
        )
        graph = consolidate([batch], {}, _bp())
        types = {e.name: e.entity_type for e in graph.entities.values()}
        assert types["Operation Ironfall"] == "event"
        assert types["Solar Covenant"] == "faction"
        assert types["Aldric Vane"] == "character"
        event = next(
            e for e in graph.entities.values() if e.name == "Operation Ironfall"
        )
        assert "Solar Covenant" not in event.aliases
        assert "Aldric Vane" not in event.aliases

    def test_generic_stopwords_and_isolated_titles_rejected_as_aliases(self) -> None:
        batch = ExtractedBatch(
            entities=[
                Entity(
                    "p1", "Prism Engine", "concept",
                    aliases=[
                        "white", "purple", "friend", "orphan", "criminal",
                        "major", "Major", "Captain", "Dr.",
                    ],
                    facts=[Fact("Mécanique lumineuse.", "s1")],
                )
            ]
        )
        graph = consolidate([batch], {}, _bp())
        assert len(graph.entities) == 1
        assert next(iter(graph.entities.values())).aliases == []

    def test_alias_stealing_another_canonical_name_is_rejected(self) -> None:
        batch = ExtractedBatch(
            entities=[
                Entity(
                    "k1", "Kaya Ren", "character", aliases=["Nova"],
                    facts=[Fact("Archiviste.", "s1")],
                ),
                Entity(
                    "n1", "Nova", "character",
                    facts=[Fact("Guerrière.", "s1"), Fact("Vétérane.", "s1")],
                ),
            ]
        )
        graph = consolidate([batch], {}, _bp())
        assert len(graph.entities) == 2
        kaya = next(e for e in graph.entities.values() if e.name == "Kaya Ren")
        assert "Nova" not in kaya.aliases

    def test_autolink_alias_never_steals_canonical_target(self) -> None:
        bp = _bp()
        entities = [
            Entity("a1", "Kaya Ren", "character", aliases=["Nova"]),
            Entity("a2", "Nova", "character"),
        ]
        linked = autolink(
            "Nova entre dans la salle.",
            entities,
            stopwords=bp.linker_stopwords | bp.alias_stopwords,
            case_sensitive_max_len=bp.linker_case_sensitive_max_len,
        )
        assert "[[Nova]]" in linked
        assert "[[Kaya Ren|Nova]]" not in linked


class TestIntraTypeDedupeAndBookUniqueness:
    """Correctif 2: title/article fusion, suffix dedupe, one chapter per entity."""

    def test_title_and_article_normalization_merge_same_type(self) -> None:
        batch = ExtractedBatch(
            entities=[
                Entity(
                    "c1", "Major Kaelen Voss", "character",
                    facts=[Fact("Officier.", "s1")],
                ),
                Entity(
                    "c2", "Kaelen Voss", "character",
                    facts=[Fact("Vétéran.", "s1")],
                ),
                Entity(
                    "f1", "The Ashen Three", "faction",
                    facts=[Fact("Trio de hors-la-loi.", "s1")],
                ),
                Entity(
                    "f2", "Ashen Three", "faction",
                    facts=[Fact("Hors-la-loi célèbres.", "s1")],
                ),
            ]
        )
        graph = consolidate([batch], {}, _bp())
        chars = [e for e in graph.entities.values() if e.entity_type == "character"]
        factions = [e for e in graph.entities.values() if e.entity_type == "faction"]
        assert len(chars) == 1
        assert chars[0].name == "Major Kaelen Voss"
        assert len(factions) == 1
        assert factions[0].name == "The Ashen Three"

    def test_surname_suffix_merges_but_prefix_variants_stay_distinct(self) -> None:
        batch = ExtractedBatch(
            entities=[
                Entity(
                    "g1", "Magnus Vorn", "character",
                    facts=[Fact("Fondateur.", "s1")],
                ),
                Entity(
                    "g2", "Vorn", "character",
                    facts=[Fact("Marchand.", "s1")],
                ),
                Entity(
                    "n1", "Nova", "character",
                    facts=[Fact("Guerrière.", "s1")],
                ),
                Entity(
                    "n2", "Nova Prime", "character",
                    facts=[Fact("Variante.", "s1")],
                ),
            ]
        )
        graph = consolidate([batch], {}, _bp())
        names = {e.name for e in graph.entities.values()}
        assert "Magnus Vorn" in names
        assert "Vorn" not in names
        assert "Nova" in names and "Nova Prime" not in names
        nova = next(e for e in graph.entities.values() if e.name == "Nova")
        assert "Nova Prime" in nova.aliases

    def test_cross_type_name_dedupe_yields_single_book_chapter(self) -> None:
        bp = _bp()
        batch = ExtractedBatch(
            entities=[
                Entity(
                    "i1", "The Hollow Chorus", "faction",
                    facts=[Fact("Culte ancien.", "s1")],
                ),
                Entity(
                    "i2", "The Hollow Chorus", "concept",
                    facts=[
                        Fact("Doctrine secrète.", "s1"),
                        Fact("Rite initiatique.", "s1"),
                    ],
                ),
                Entity(
                    "i3", "The Hollow Chorus", "arc",
                    facts=[Fact("Saga narrative.", "s1")],
                ),
            ]
        )
        graph = consolidate([batch], {}, bp)
        assert len(graph.entities) == 1
        assert next(iter(graph.entities.values())).entity_type == "concept"
        graph.analysis = analyze(graph)
        plans = build_plans(graph, bp)
        notes = [
            p.relative_path
            for p in plans
            if "hollow-chorus" in p.relative_path and p.relative_path.endswith(".md")
        ]
        assert len(notes) == 1
        assert notes[0].startswith("06_Concepts/")

    def test_versioned_mechanic_and_character_profile_type_guards(self) -> None:
        bp = _bp()
        batch = ExtractedBatch(
            entities=[
                Entity("d1", "Damage 2.0", "event", facts=[Fact("Mécanique.", "s1")]),
                Entity(
                    "x1", "Executor Vahn", "event",
                    attributes={"summary": "Executor Vahn is a leader of the guard."},
                    facts=[Fact("Officier.", "s1")],
                ),
            ]
        )
        graph = consolidate([batch], {}, bp)
        types = {e.name: e.entity_type for e in graph.entities.values()}
        assert types["Damage 2.0"] == "concept"
        assert types["Executor Vahn"] == "character"
        chunks = [SourceChunk("c::0", "c", "s", "T", "https://example.org/g")]
        raw = json.dumps(
            {
                "entities": [
                    {
                        "name": "Damage 2.0",
                        "type": "event",
                        "summary": "Versioned damage mechanic.",
                    }
                ],
                "relations": [],
            }
        )
        parsed = parse_extraction(raw, bp, chunks)
        assert parsed.entities[0].entity_type == "concept"


class TestMediaAndFallbackContamination:
    """Correctif 3: canonical-only media dossiers and title-only fallback excerpts."""

    def test_media_dossier_never_attached_by_alias_or_provenance_ricochet(
        self, tmp_path: Path
    ) -> None:
        store = RawArchiveStore(tmp_path)
        store.add_document(
            {
                "id": "m1",
                "title": "Ghouls: Part Five",
                "modality": "media_feed",
                "url": "https://site.example.org/news/ghouls-part-five",
                "content": "Official webcomic, part five of the series.",
            }
        )
        retriever = RawArchiveRetriever(store)
        refs = {"m1", "https://site.example.org/news/ghouls-part-five"}
        block = render_enrichment_blocks(
            ["Eleanor Voss"], retriever, referenced_sources=refs
        )
        assert "Dossiers & Médias officiels" not in block
        block_alias = render_enrichment_blocks(
            ["Eleanor Voss", "Ghouls"], retriever, referenced_sources=refs
        )
        assert "Dossiers & Médias officiels" not in block_alias
        block_canonical = render_enrichment_blocks(["Ghouls"], retriever)
        assert "Dossiers & Médias officiels" in block_canonical

    def test_fallback_excerpt_only_from_direct_title_document(
        self, tmp_path: Path
    ) -> None:
        store = RawArchiveStore(tmp_path)
        store.add_document(
            {
                "id": "doc-mara",
                "title": "Mara Voss",
                "modality": "narrative_article",
                "url": "https://wiki.example.org/wiki/Mara_Voss",
                "content": "Mara Voss est une archiviste de la citadelle.",
            }
        )
        retriever = RawArchiveRetriever(store)
        ctx = {
            "subject": "Wanderer",
            "facts": ["Le Wanderer erre entre les mondes."],
            "attributes": {},
        }
        out = deterministic_deep_fallback(ctx, retriever, ["Wanderer"])
        assert "Mara Voss" not in out
        assert "Le Wanderer erre entre les mondes." in out
        direct = deterministic_deep_fallback(
            {"subject": "Mara Voss", "facts": [], "attributes": {}},
            retriever,
            ["Mara Voss"],
        )
        assert "archiviste de la citadelle" in direct


class TestDomainPromotionAndDialogueMermaid:
    """Correctif 4: Books V/VII population and dialogue_graph Mermaid wiring."""

    def test_polity_and_lexicon_promotion_populate_books_v_and_vii(self) -> None:
        bp = _bp()
        batch = ExtractedBatch(
            entities=[
                Entity(
                    "f1", "Solar Dominion", "faction",
                    attributes={"regime_type": "Empire héréditaire"},
                    facts=[Fact("Régime impérial.", "s1")],
                ),
                Entity("f2", "Iron Council", "faction", facts=[Fact("Conseil.", "s1")]),
                Entity(
                    "c1", "Aetherweave", "concept",
                    attributes={"definition": "Tissage d'énergie stellaire."},
                    facts=[Fact("Défini dans le corpus.", "s1")],
                ),
                Entity(
                    "l1", "Cogwork", "lexicon",
                    facts=[Fact("Terme technique.", "s1")],
                ),
            ],
            relations=[Relation("f2", "f1", "GOVERNS", source_ids=["s1"])],
        )
        graph = consolidate([batch], {}, bp)
        types = {e.name: e.entity_type for e in graph.entities.values()}
        assert types["Solar Dominion"] == "polity"
        assert types["Iron Council"] == "polity"
        assert types["Aetherweave"] == "lexicon"
        assert types["Cogwork"] == "lexicon"

    def test_dialogue_graph_mermaid_attached_to_character_chapter(
        self, tmp_path: Path
    ) -> None:
        nodes = [
            {
                "type": "/Engine/DialogueNode",
                "Id": f"line-{i}",
                "Speaker": "Iris",
                "Content": (
                    f"Réplique numéro {i} avec assez de texte "
                    "pour dépasser 600 octets."
                ),
                "Outgoing": [f"line-{i + 1}"],
            }
            for i in range(1, 10)
        ] + [
            {
                "type": "/Engine/StartDialogueNode",
                "Id": "root-1",
                "Content": "IrisArchiveChat",
                "Outgoing": ["line-1"],
            },
            {
                "type": "/Engine/PlayerChoiceDialogueNode",
                "Id": "line-10",
                "Content": "Interroger sur la citadelle",
                "Outgoing": ["end-1"],
            },
            {"type": "/Engine/EndDialogueNode", "Id": "end-1"},
        ]
        page = CollectedPage(
            title="IrisDialogue_rom.json",
            url="https://repo.example.org/IrisDialogue_rom.json",
            content=json.dumps(nodes, ensure_ascii=False, indent=2),
            content_type="application/json",
        )
        store = RawArchiveStore(tmp_path / "run")
        store.add_document(
            {
                "id": "doc-iris",
                "title": page.title,
                "url": page.url,
                "content": page.content,
            }
        )
        assert len(store.dialogue_graphs) == 1
        bp = _bp()
        graph = KnowledgeGraph()
        graph.entities["e1"] = Entity(
            "e1", "Iris", "character", facts=[Fact("Héroïne du corpus.", "s1")]
        )
        graph.sources["s1"] = SourceExcerpt("Texte", "https://example.org")
        graph.analysis = analyze(graph)
        vault = tmp_path / "vault"
        ObsidianSynthesizer(
            bp, ObsidianVaultExporter(vault), archive_store=store
        ).synthesize(graph)
        note = (vault / "03_Personnages" / "iris.md").read_text(encoding="utf-8")
        assert "```mermaid" in note
        assert "flowchart TD" in note
        grimoire = GrimoireCompiler(bp).compile_vault(
            vault, tmp_path / "Grimoire_Complet.md", universe_name="Test"
        )
        out = grimoire.read_text(encoding="utf-8")
        assert "```mermaid" in out
        assert "IrisArchiveChat" in out
