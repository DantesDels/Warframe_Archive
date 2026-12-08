"""Non-regression contract tests for the 6 critical Grimoire v1 pipeline fixes."""

from __future__ import annotations

import json
from pathlib import Path

from warframe_lore.v1.blueprint import load_default_blueprint
from warframe_lore.v1.graph_engine.analysis import analyze
from warframe_lore.v1.graph_engine.consolidation import consolidate
from warframe_lore.v1.graph_engine.documents import SourceChunk
from warframe_lore.v1.graph_engine.extraction import build_system_prompt
from warframe_lore.v1.graph_engine.graph import KnowledgeGraph
from warframe_lore.v1.graph_engine.models import Entity, Fact, Relation, SourceExcerpt
from warframe_lore.v1.graph_engine.parsing import parse_extraction
from warframe_lore.v1.graph_engine.triage.filters import (
    is_noise_chunk,
    is_noise_document,
)
from warframe_lore.v1.graph_engine.triage.pipe_parser import parse_pipe_records
from warframe_lore.v1.graph_engine.triage.record_validators import (
    clean_arc_or_era_label,
    clean_fact_statement,
)
from warframe_lore.v1.modalities.archive_store import RawArchiveStore
from warframe_lore.v1.modalities.classifier import classify_document_modality
from warframe_lore.v1.modalities.retriever import RawArchiveRetriever
from warframe_lore.v1.scraper.collect.crawl_filter import (
    crawl_url_priority,
    keep_crawl_url,
)
from warframe_lore.v1.scraper.collect.wikitext.sanitize import sanitize_wikitext
from warframe_lore.v1.scraper.ports.outbound.sources import CollectedPage
from warframe_lore.v1.scraper.slugs import slugify
from warframe_lore.v1.scraper.use_cases.pipeline.base import (
    PipelineContext,
    PipelineItem,
)
from warframe_lore.v1.scraper.use_cases.pipeline.stages_clean import CleanStage
from warframe_lore.v1.synthesizer.autolink import autolink
from warframe_lore.v1.synthesizer.domains.llm_writer import deterministic_prose
from warframe_lore.v1.synthesizer.grimoire.compiler import GrimoireCompiler
from warframe_lore.v1.synthesizer.planning import build_plans
from warframe_lore.v1.synthesizer.synthesizer import ObsidianSynthesizer
from warframe_lore.v1.synthesizer.vault import ObsidianVaultExporter


class TestFix1UpstreamFilterWikitextAndFallback:
    """Fix 1: upstream exclusions, deterministic wikitext sanitizer, no X. X."""

    def test_upstream_filters_reject_patch_notes_marketing_and_stat_sheets(
        self,
    ) -> None:
        patch_chunk = SourceChunk(
            chunk_id="p::0",
            document_id="p",
            source_id="s",
            url="https://site.example.org/en/patch-notes/update-42",
            text=(
                "Welcome to Update 42! This update introduces several balance "
                "changes across all missions. Read the full changelog below."
            ),
        )
        assert is_noise_chunk(patch_chunk, "Update 42 Patch Notes")
        assert is_noise_document(
            "The Game Awards 2026 Announcement",
            "https://site.example.org/news/the-game-awards",
            "Watch live for exclusive drops!",
        )
        assert is_noise_document(
            "Returning Player Guide",
            "https://wiki.example.org/wiki/Returning_Player_Guide",
            "Guide for returning players.",
        )
        stat_sheet = (
            "Critical Chance: 28%\nCrit Multiplier: 2.4x\n"
            "Status Chance: 18%\nFire Rate: 8.5\nReload Time: 1.8s"
        )
        assert is_noise_document(
            "Plasma Rifle", "https://wiki.example.org/r", stat_sheet
        )

    def test_wikitext_sanitizer_strips_templates_tags_and_interwiki(self) -> None:
        raw = (
            "<section begin=intro/>{{Infobox Enemy\n| health = 500\n| armor = 200\n}}\n"
            "{{Countdown|2026-12-01}}\n"
            "{{Quote|Les étoiles s'éteignent.|Archonte Solis}}\n"
            "{{Scrollbox|Un récit ancien conservé dans la citadelle d'ambre.}}\n"
            "<gallery>\nImg1.png|Cap\n</gallery>\n"
            "<tabber>A=1|-|B=2</tabber><nowiki/>\n"
            "[[fr:Archonte Solis]]\nde:Archon Solis\nuk:Архонт\n"
        )
        cleaned = sanitize_wikitext(raw)
        for forbidden in (
            "{{Infobox",
            "{{Enemy",
            "{{Countdown",
            "<section",
            "<gallery",
            "<tabber",
            "<nowiki",
            "{{Quote",
            "{{Scrollbox",
            "fr:",
            "de:",
            "uk:",
        ):
            assert forbidden not in cleaned
        assert "« Les étoiles s'éteignent. » — Archonte Solis" in cleaned
        assert "Un récit ancien conservé dans la citadelle d'ambre." in cleaned

    def test_fallback_synthesis_never_duplicates_first_sentence(self) -> None:
        ctx = {
            "subject": "Natah",
            "domain": "Personnages",
            "attributes": {"summary": "Sentient infiltrée au cœur de l'alliance"},
            "facts": [
                "Sentient infiltrée au cœur de l'alliance.",
                "Elle choisit d'épargner les enfants du Zariman.",
            ],
        }
        prose = deterministic_prose(ctx)
        assert prose.count("Sentient infiltrée au cœur de l'alliance") == 1
        assert "épargner les enfants" in prose


class TestFix2PipeParserNormalizationAndCausalPrompt:
    """Fix 2: metadata leak rejection, strict era/arc regex, confusables, causal R|."""

    def test_rejects_metadata_leaks_and_invalid_era_or_arc_labels(self) -> None:
        assert clean_fact_statement("type=event;domain=game.") == ""
        assert clean_fact_statement("type=faction;chunk=C1") == ""
        assert clean_fact_statement("Eximus is a —") == ""

        for invalid in (
            ";",
            ";C0",
            ";C5",
            "C0",
            "C5",
            "15.5",
            "2024-12-13",
            "Character",
            "event",
            "Faction",
            "Location",
            "Lexicon",
        ):
            assert clean_arc_or_era_label(invalid) == "", (
                f"Failed to reject {invalid!r}"
            )
        assert (
            clean_arc_or_era_label("Guerre de l'Ancienne Ère")
            == "Guerre de l'Ancienne Ère"
        )

    def test_unicode_cyrillic_confusables_merge_into_single_latin_entity(self) -> None:
        bp = load_default_blueprint("blueprints/encyclopedia_7_books.yaml")
        chunks = [SourceChunk("d1::0", "d1", "s1", "Texte", "https://example.org/h")]
        # \u04e7 is Cyrillic small letter o with diaeresis; \u00f6 is Latin ö
        raw_llm = (
            "E|H\u04e7llvania|location|-|An 1999|C0|Cité assiégée sous blocus.|-\n"
            "E|H\u00f6llvania|location|-|An 1999|C0|Métropole en quarantaine.|-\n"
            "E|Chute d'H\u00f6llvania|event|-|An 1999|C0|Événement déclencheur.|-\n"
            "R|Chute d'H\u04e7llvania|a_eu_lieu_a|H\u04e7llvania|An 1999|C0|Lieu\n"
        )
        batch = parse_extraction(raw_llm, bp, chunks)
        graph = consolidate([batch], {}, bp)
        locs = [e for e in graph.entities.values() if e.entity_type == "location"]
        assert len(locs) == 1
        assert locs[0].name == "Höllvania"
        assert slugify("H\u04e7llvania") == slugify("H\u00f6llvania") == "hollvania"
        assert len(graph.relations) == 1

    def test_french_causal_relations_and_dense_prompt(self) -> None:
        bp = load_default_blueprint("blueprints/encyclopedia_7_books.yaml")
        sys_prompt = build_system_prompt(bp)
        for expected in (
            "TRIGGERS",
            "CONSEQUENCE_OF",
            "INVOLVES_ACTOR",
            "INVOLVES_FACTION",
        ):
            assert expected in sys_prompt

        chunks = [SourceChunk("d1::0", "d1", "s1", "Texte", "https://example.org/c")]
        raw = (
            "E|Traité Brisé|event|-|Ère Solaire|C0|Rupture diplomatique majeure.|-\n"
            "E|Siège d'Ambre|event|-|Ère Solaire|C0|Assaut final sur la capitale.|-\n"
            "E|Valerius|character|players;Le Veilleur|;C0|C0|"
            "Commandant de la garde.|type=character;chunk=C0\n"
            "E|Garde Solaire|faction|-|15.5|C0|Ordre militaire loyaliste.|-\n"
            "R|Traité Brisé|déclenche|Siège d'Ambre|;C1|C0|Cause directe\n"
            "R|Siège d'Ambre|implique_acteur|Valerius|C0|C0|Commandant\n"
            "R|Siège d'Ambre|implique_faction|Garde Solaire|event|C0|Défenseur\n"
            "R|Valerius|membre_de|Garde Solaire|Character|C0|Officier\n"
        )
        parsed_raw = parse_pipe_records(raw)
        assert len(parsed_raw["entities"]) == 4
        batch = parse_extraction(raw, bp, chunks)
        graph = consolidate([batch], {}, bp)
        valerius = next(e for e in graph.entities.values() if e.name == "Valerius")
        assert "players" not in [a.lower() for a in valerius.aliases]
        assert "type" not in valerius.attributes
        assert "chunk" not in valerius.attributes
        assert valerius.facts[0].arc_or_context == ""
        rel_types = {r.relation_type for r in graph.relations}
        assert {
            "TRIGGERS",
            "INVOLVES_ACTOR",
            "INVOLVES_FACTION",
            "BELONGS_TO",
        } <= rel_types


class TestFix3StrictTypingAndCommunityMerge:
    """Fix 3: blueprint exclusions across event/character/faction & Livre II cleanup."""

    def test_drops_trailers_and_reclassifies_units_mechanics_and_ships(self) -> None:
        bp = load_default_blueprint("blueprints/encyclopedia_7_books.yaml")
        chunks = [SourceChunk("c::0", "c", "s", "T", "https://example.org/t")]
        raw = json.dumps(
            {
                "entities": [
                    {
                        "name": "The Profit",
                        "type": "event",
                        "category": "Trailers",
                        "summary": "The Profit is a promotional trailer shown at E3.",
                    },
                    {
                        "name": "Eximus",
                        "type": "event",
                        "category": "Enemies",
                        "summary": "Eximus are elite enemy units enhanced with auras.",
                    },
                    {
                        "name": "Combat Specter",
                        "type": "event",
                        "summary": "A deployable gear item replicating a guardian.",
                    },
                    {
                        "name": "Assault Dropship",
                        "type": "faction",
                        "summary": "An armored troop dropship for orbital insertion.",
                    },
                    {
                        "name": "Siege of Heliodore",
                        "type": "event",
                        "summary": "Decisive battle that ended the first dynasty.",
                    },
                ],
                "relations": [],
            }
        )
        batch = parse_extraction(raw, bp, chunks)
        graph = consolidate([batch], {}, bp)
        by_name = {e.name: e.entity_type for e in graph.entities.values()}
        assert "The Profit" not in by_name
        assert by_name["Eximus"] == "concept"
        assert by_name["Combat Specter"] == "concept"
        assert by_name["Assault Dropship"] == "concept"
        assert by_name["Siege of Heliodore"] == "event"

    def test_merges_normalized_arc_communities_and_excludes_singletons_from_book2(
        self,
    ) -> None:
        bp = load_default_blueprint("blueprints/encyclopedia_7_books.yaml")
        graph = KnowledgeGraph()
        graph.entities["e1"] = Entity(
            "e1",
            "Valerius",
            "character",
            facts=[Fact("Acteur.", "s1", "The Solar War")],
        )
        graph.entities["e2"] = Entity(
            "e2", "Lyra", "character", facts=[Fact("Alliée.", "s1", "The Solar War")]
        )
        graph.entities["e3"] = Entity(
            "e3", "Kael", "character", facts=[Fact("Rival.", "s1", "Arc: Solar War")]
        )
        graph.entities["e4"] = Entity(
            "e4", "Sera", "character", facts=[Fact("Éclaireuse.", "s1", "Solar War")]
        )
        graph.entities["e_iso"] = Entity(
            "e_iso",
            " Hermit",
            "character",
            facts=[Fact("Solitaire sans relation.", "s2", "")],
        )
        graph.relations.append(
            Relation("e1", "e2", "ALLIED_WITH", "The Solar War", source_ids=["s1"])
        )
        graph.relations.append(
            Relation("e3", "e4", "OPPOSES", "Solar War", source_ids=["s1"])
        )
        graph.analysis = analyze(graph)

        plans = build_plans(graph, bp)
        arc_notes = [
            p.relative_path
            for p in plans
            if p.relative_path.startswith("02_Histoire_et_Arcs/arc-")
            and p.relative_path.endswith(".md")
        ]
        assert len(arc_notes) == 1
        assert "solar-war" in arc_notes[0]


class TestFix4StrictRetrieverScoping:
    """Fix 4: zero BM25 word-cooccurrence leakage across unrelated chapters."""

    def test_retriever_blocks_unrelated_archives_sharing_generic_words(
        self, tmp_path: Path
    ) -> None:
        store = RawArchiveStore(tmp_path)
        store.add_document(
            {
                "id": "doc-pip",
                "title": "Pip/Quotes",
                "modality": "primary_archive",
                "url": "https://wiki.example.org/wiki/Pip/Quotes",
                "content": "Every day is a bright day, what a glorious day indeed!",
            }
        )
        store.add_document(
            {
                "id": "doc-adis",
                "title": "Adis/Quotes",
                "modality": "primary_archive",
                "url": "https://wiki.example.org/wiki/Adis/Quotes",
                "content": "Hear them cry in the dark, cry across the gargoyle halls.",
            }
        )
        store.add_document(
            {
                "id": "doc-asc",
                "title": "Ascension Day Codex",
                "modality": "primary_archive",
                "url": "https://wiki.example.org/wiki/Ascension_Day/Codex",
                "content": "Official chronicle of the Ascension Day ceremony.",
            }
        )
        retriever = RawArchiveRetriever(store)
        hits_asc = retriever.retrieve_entries(["Ascension Day"])
        assert [h.entry_id for h in hits_asc] == ["doc-asc"]

        hits_garg = retriever.retrieve_entries(["Gargoyle's Cry"])
        assert hits_garg == []

        # Direct provenance source_id / url in GraphEngine IS allowed
        hits_prov = retriever.retrieve_entries(
            ["Gargoyle's Cry"],
            referenced_sources={"https://wiki.example.org/wiki/Ascension_Day/Codex"},
        )
        assert [h.entry_id for h in hits_prov] == ["doc-asc"]


class TestFix5SurgicalAutoLinker:
    """Fix 5: case-sensitive short tokens, FR/EN stopwords, protected paths/URLs."""

    def test_surgical_autolink_prevents_all_reported_false_positives(self) -> None:
        bp = load_default_blueprint("blueprints/encyclopedia_7_books.yaml")
        entities = [
            Entity("e1", "Son", "character"),
            Entity("e2", "Lua", "location"),
            Entity("e3", "Nora Night", "character", aliases=["night"]),
            Entity("e4", "Neewa", "character", aliases=["child"]),
            Entity("e5", "General Sargas", "character", aliases=["General"]),
            Entity("e6", "Vesper Relay", "location", aliases=["relay"]),
            Entity("e7", "Bleed", "concept"),
            Entity("e8", "Guardians", "faction", aliases=["players"]),
        ]
        text = (
            "Il protège son empire avec son épée durant la night.\n"
            "The child spoke to the General at the relay while players watched.\n"
            "Wounds cause bleed, whereas Lua shines above /Lua/Config and Pip/Lua.\n"
            " lowercase lua is ignored, but [[Nora Night]] meets Nora Night.\n"
        )
        linked = autolink(
            text,
            entities,
            stopwords=bp.linker_stopwords,
            case_sensitive_max_len=bp.linker_case_sensitive_max_len,
        )
        assert "son empire avec son épée" in linked
        assert "durant la night." in linked
        assert (
            "The child spoke to the General at the relay while players watched."
            in linked
        )
        assert "Wounds cause bleed," in linked
        assert "whereas [[Lua]] shines above /Lua/Config and Pip/Lua." in linked
        assert "lowercase lua is ignored" in linked
        assert "meets [[Nora Night]]." in linked


class TestFix6DialogueMermaidAndCrawlPriority:
    """Fix 6: CleanStage JSON preservation, DialogueMermaidRenderer & crawl priority."""

    def test_clean_stage_preserves_json_and_renders_dialogue_mermaid_in_grimoire(
        self, tmp_path: Path
    ) -> None:
        # StartDialogueNode placed AFTER 800 bytes of preamble nodes to test >600 scan
        nodes = [
            {
                "type": "/Engine/DialogueNode",
                "Id": f"line-{i}",
                "Speaker": "Aoi",
                "Content": (
                    f"Réplique linéaire numéro {i} avec assez de texte "
                    "pour dépasser 600 octets."
                ),
                "Outgoing": [f"line-{i + 1}"],
            }
            for i in range(1, 10)
        ] + [
            {
                "type": "/Engine/StartDialogueNode",
                "Id": "root-1",
                "Content": "AoiArchiveChat",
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
        pretty_json = json.dumps(nodes, ensure_ascii=False, indent=2)
        page = CollectedPage(
            title="AoiDialogue_rom.json",
            url="https://repo.example.org/AoiDialogue_rom.json",
            content=pretty_json,
            content_type="application/json",
        )
        cleaned_items = CleanStage().run(
            [PipelineItem(page=page)],
            PipelineContext(source={"id": "s-json"}, universe_id="u"),
        )
        assert json.loads(cleaned_items[0].page.content) == nodes

        doc = {
            "id": "doc-aoi-json",
            "title": "AoiDialogue_rom.json",
            "url": page.url,
            "content": cleaned_items[0].page.content,
        }
        assert classify_document_modality(doc) == "dialogue_graph"

        store = RawArchiveStore(tmp_path / "run")
        store.add_document(doc)
        assert len(store.dialogue_graphs) == 1

        # Even with 0 matched entities in GraphEngine, standalone Mermaid renders
        bp = load_default_blueprint("blueprints/encyclopedia_7_books.yaml")
        graph = KnowledgeGraph()
        graph.sources["s0"] = SourceExcerpt(" Archive ", "https://example.org")
        graph.analysis = analyze(graph)
        vault_dir = tmp_path / "vault"
        ObsidianSynthesizer(
            bp, ObsidianVaultExporter(vault_dir), archive_store=store
        ).synthesize(graph)

        grimoire = GrimoireCompiler(bp).compile_vault(
            vault_dir, tmp_path / "Grimoire_Complet.md", universe_name="Test"
        )
        out = grimoire.read_text(encoding="utf-8")
        assert "```mermaid" in out
        assert "flowchart TD" in out
        assert "AoiArchiveChat" in out
        assert "N_line_1" in out  # hyphenated ID sanitized for Mermaid

    def test_crawl_prioritizes_core_lore_and_blocks_patch_urls(self) -> None:
        seed = "https://site.example.org/en"
        assert not keep_crawl_url("https://site.example.org/en/patch-notes/38", seed)
        assert not keep_crawl_url("https://site.example.org/en/hotfix-38-0-1", seed)
        lore_p = crawl_url_priority("https://site.example.org/en/lore/chronology")
        quest_p = crawl_url_priority("https://site.example.org/en/quests/awakening")
        news_p = crawl_url_priority("https://site.example.org/en/news/community-stream")
        assert lore_p > news_p
        assert quest_p > news_p
