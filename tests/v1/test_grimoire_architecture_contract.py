"""Contract tests for the 4-brick Universal Grimoire Architecture."""

from __future__ import annotations

import json
from pathlib import Path

from warframe_lore.v1 import aval_cli
from warframe_lore.v1.blueprint import load_default_blueprint
from warframe_lore.v1.graph_engine.analysis import analyze
from warframe_lore.v1.graph_engine.entity_parsing import parse_entities
from warframe_lore.v1.graph_engine.graph import KnowledgeGraph
from warframe_lore.v1.graph_engine.models import Entity, Fact, Relation, SourceExcerpt
from warframe_lore.v1.manifest_models import load_universe_manifest
from warframe_lore.v1.manifest_runner import run_universe_manifest
from warframe_lore.v1.modalities.archive_store import RawArchiveStore
from warframe_lore.v1.modalities.classifier import classify_document_modality
from warframe_lore.v1.modalities.dialogue_normalizer import normalize_dialogue_payload
from warframe_lore.v1.modalities.retriever import RawArchiveRetriever
from warframe_lore.v1.scraper.ports.outbound.llm import LlmRequest, LlmResponse
from warframe_lore.v1.synthesizer.autolink import autolink
from warframe_lore.v1.synthesizer.grimoire.compiler import GrimoireCompiler
from warframe_lore.v1.synthesizer.grimoire.dialogue_mermaid import (
    DialogueMermaidRenderer,
)
from warframe_lore.v1.synthesizer.synthesizer import ObsidianSynthesizer
from warframe_lore.v1.synthesizer.vault import ObsidianVaultExporter


class _FakeGrimoireLlm:
    """Deterministic fake LLM handling both Pass A E|/R| and Pass B deep_rag."""

    def __init__(self) -> None:
        self.calls = 0
        self.prompts: list[LlmRequest] = []

    def generate(self, req: LlmRequest) -> LlmResponse:
        self.calls += 1
        self.prompts.append(req)
        if "Sous-section à rédiger :" in req.prompt:
            return LlmResponse(
                text=(
                    "Chronique approfondie rédigée à partir des archives primaires "
                    "intactes et des dialogues vérifiés de Valerius."
                ),
                model="fake-grimoire",
            )
        return LlmResponse(
            text=(
                "E|Valerius|character|Le Veilleur|Guerre Solaire|C0|"
                "Valerius guida l'Ordre d'Héliodore.|era=Ère Première\n"
                "E|Ordre d'Héliodore|faction|-|Guerre Solaire|C0|"
                "Ordre fondé pour préserver les archives.|ideology=Préservation\n"
                "E|Chute d'Héliodore|event|-|Guerre Solaire|C0|"
                "Siège décisif de la citadelle.|era=Ère Première\n"
                "R|Valerius|LEADS|Ordre d'Héliodore|Guerre Solaire|C0|Fondateur\n"
                "R|Valerius|PARTICIPATED_IN|Chute d'Héliodore|Guerre|C0|Acteur\n"
            ),
            model="fake-grimoire",
        )


def _sample_dialogue_nodes() -> tuple[
    list[dict[str, object]], dict[str, dict[str, str]]
]:
    nodes: list[dict[str, object]] = [
        {
            "type": "/Engine/StartDialogueNode",
            "Id": 1,
            "Content": "ValeriusConvo1",
            "Outgoing": [2],
        },
        {
            "type": "/Engine/DialogueNode",
            "Id": 2,
            "LocTag": "/Loc/TxtValerius_01",
            "Outgoing": [3],
        },
        {
            "type": "/Engine/DialogueNode",
            "Id": 3,
            "LocTag": "/Loc/TxtValerius_02",
            "Outgoing": [4],
        },
        {
            "type": "/Engine/DialogueNode",
            "Id": 4,
            "LocTag": "/Loc/TxtValerius_03",
            "Outgoing": [5, 6],
        },
        {
            "type": "/Engine/PlayerChoiceDialogueNode",
            "Id": 5,
            "LocTag": "/Loc/Choice_A",
            "Outgoing": [7],
        },
        {
            "type": "/Engine/PlayerChoiceDialogueNode",
            "Id": 6,
            "LocTag": "/Loc/Choice_B",
            "Outgoing": [8],
        },
        {
            "type": "/Engine/CheckBooleanDialogueNode",
            "Id": 7,
            "Content": "Serment Garde",
            "TrueNodes": [9],
            "FalseNodes": [10],
        },
        {
            "type": "/Engine/ChemistryDialogueNode",
            "Id": 8,
            "ChemistryDelta": 10,
            "Outgoing": [10],
        },
        {
            "type": "/Engine/SetBooleanDialogueNode",
            "Id": 9,
            "Content": "PacteScelle",
            "Outgoing": [10],
        },
        {"type": "/Engine/EndDialogueNode", "Id": 10},
    ]
    dicts = {
        "fr": {
            "/Loc/TxtValerius_01": "Les portes d'Héliodore tremblent déjà.",
            "/Loc/TxtValerius_02": "J'ai consigné le dernier codex avant l'aube.",
            "/Loc/TxtValerius_03": "Resteras-tu défendre le sanctuaire ?",
            "/Loc/Choice_A": "Je tiendrai les remparts avec toi.",
            "/Loc/Choice_B": "Sauvons d'abord les manuscrits.",
        }
    }
    return nodes, dicts


class TestBrick1ModalitiesAndArchiveStore:
    """Brick 1: 4 universal modalities + intact RawArchiveStore + DialogueGraph IR."""

    def test_modal_classification_and_uncompacted_persistence(
        self, tmp_path: Path
    ) -> None:
        long_codex = ("FRAGMENT VERBATIM INTACT. " * 250).strip()
        docs = [
            {
                "id": "doc-wiki",
                "title": "Valerius",
                "url": "https://wiki.example.org/wiki/Valerius",
                "content": "Article encyclopédique sur Valerius.",
            },
            {
                "id": "doc-codex",
                "title": "Valerius/Quotes",
                "category": "Codex Fragments",
                "url": "https://wiki.example.org/wiki/Valerius/Quotes",
                "content": long_codex,
            },
            {
                "id": "doc-media",
                "title": "Chronique Webcomic #1",
                "url": "https://official.example.org/news/comic-1",
                "content": "Transcription officielle du webcomic.",
            },
        ]
        assert classify_document_modality(docs[0]) == "narrative_article"
        assert classify_document_modality(docs[1]) == "primary_archive"
        assert classify_document_modality(docs[2]) == "media_feed"

        store = RawArchiveStore(tmp_path)
        for doc in docs:
            store.add_document(doc)
        nodes, dicts = _sample_dialogue_nodes()
        store.add_document(
            {"name": "ValeriusDialogue_rom.dialogue.json", "data": nodes},
            source_modalities=["dialogue_graph"],
            dictionaries=dicts,
        )
        store.save()

        reloaded = RawArchiveStore.load_or_build(tmp_path)
        primaries = [e for e in reloaded.entries if e.modality == "primary_archive"]
        assert len(primaries) == 1
        assert primaries[0].text == long_codex
        assert len(reloaded.dialogue_graphs) == 1
        assert reloaded.dialogue_graphs[0].conversations[0].title == "ValeriusConvo1"


class TestBrick2DeterministicDialogueMermaid:
    """Brick 2: 0-LLM chain-compressed Mermaid + collapsible verbatim transcript."""

    def test_compresses_linear_chains_and_keeps_branches_and_transcript(self) -> None:
        nodes, dicts = _sample_dialogue_nodes()
        graph = normalize_dialogue_payload(
            nodes, name="ValeriusDialogue_rom.dialogue.json", dictionaries=dicts
        )
        assert graph is not None
        convo = graph.conversations[0]
        renderer = DialogueMermaidRenderer()
        mermaid = renderer.render_conversation_mermaid(convo)

        assert mermaid.startswith("flowchart TD")
        # Nodes 2 -> 3 are consecutive linear speech nodes and must be compressed
        assert "2 répliques" in mermaid
        assert "Condition : Serment Garde" in mermaid
        assert "Impact : Relation +10" in mermaid
        assert "Impact : Set:PacteScelle" in mermaid

        section = renderer.render_conversation_section(convo)
        assert "> [!quote]- Transcription complète — ValeriusConvo1" in section
        assert "Les portes d'Héliodore tremblent déjà." in section
        assert "J'ai consigné le dernier codex avant l'aube." in section
        assert "Je tiendrai les remparts avec toi." in section


class TestBrick3And4QualityAndGrimoire:
    """Bricks 3 & 4: deep_rag, 3 quality guards, GrimoireCompiler & UniverseManifest."""

    def test_strict_character_typing_excludes_equipment_variants(self) -> None:
        bp_path = Path("warframe_lore/v1/configs/blueprints/encyclopedia_7_books.yaml")
        bp = load_default_blueprint(bp_path)
        raw = {
            "entities": [
                {"name": "Valerius", "type": "character", "summary": "Commandant."},
                {
                    "name": "Lame Solaire Prime",
                    "type": "character",
                    "category": "Weapons",
                    "summary": "Variante d'arme ancienne.",
                },
                {
                    "name": "Armure Vandal",
                    "type": "character",
                    "summary": "Équipement modifié.",
                },
            ]
        }
        parsed = parse_entities(raw, bp, {}, "src-1")
        assert parsed["valerius"].entity_type == "character"
        assert parsed["lame solaire prime"].entity_type == "concept"
        assert parsed["armure vandal"].entity_type == "concept"

    def test_same_arc_communities_are_merged(self) -> None:
        graph = KnowledgeGraph()
        for idx, name in enumerate(("Valerius", "Lyra", "Kael", "Sera")):
            graph.entities[f"e{idx}"] = Entity(
                id=f"e{idx}",
                name=name,
                entity_type="character",
                facts=[Fact("Acteur", "s1", arc_or_context="Guerre de l'Aube")],
            )
        # Two disconnected components sharing the exact same arc
        graph.relations.append(
            Relation("e0", "e1", "ALLIED_WITH", "Guerre de l'Aube", source_ids=["s1"])
        )
        graph.relations.append(
            Relation("e2", "e3", "ALLIED_WITH", "Guerre de l'Aube", source_ids=["s1"])
        )
        analysis = analyze(graph)
        arc_comms = [c for c in analysis.communities if c.label == "Guerre de l'Aube"]
        assert len(arc_comms) == 1
        assert sorted(arc_comms[0].entity_ids) == ["e0", "e1", "e2", "e3"]

    def test_surgical_autolink_ignores_paths_urls_fences_and_stopwords(self) -> None:
        entities = [
            Entity(
                id="e1", name="Valerius", entity_type="character", aliases=["Quest"]
            ),
            Entity(id="e2", name="Lotus", entity_type="character"),
        ]
        sample = (
            "---\ntitle: Lotus\n---\n"
            "# Chapitre de Lotus\n\n"
            "Valerius retrouve Lotus durant une quest périlleuse.\n"
            "Chemin interne : /Lotus/Types/Items/ValeriusRig.json et C:\\Lotus\\Data.\n"
            "Lien web : https://example.org/Lotus/Valerius .\n"
            '```mermaid\nflowchart TD\n    A["Lotus et Valerius"]\n```\n'
        )
        linked = autolink(sample, entities)
        assert "[[Valerius]] retrouve [[Lotus]]" in linked
        # Stopword alias "quest" must never be turned into a Wikilink
        assert "une quest périlleuse" in linked
        # Technical slash/backslash paths, URLs, headings & Mermaid stay untouched
        assert "/Lotus/Types/Items/ValeriusRig.json" in linked
        assert "C:\\Lotus\\Data" in linked
        assert "https://example.org/Lotus/Valerius" in linked
        assert "# Chapitre de Lotus" in linked
        assert 'A["Lotus et Valerius"]' in linked

    def test_deep_rag_synthesis_and_grimoire_compiler(self, tmp_path: Path) -> None:
        bp = load_default_blueprint(
            Path("warframe_lore/v1/configs/blueprints/encyclopedia_7_books.yaml")
        )
        store = RawArchiveStore(tmp_path / "run")
        store.add_document(
            {
                "id": "codex-valerius",
                "title": "Journal secret de Valerius",
                "modality": "primary_archive",
                "content": (
                    "Entrée verbatim du journal de Valerius scellé sous Héliodore."
                ),
            }
        )
        nodes, dicts = _sample_dialogue_nodes()
        store.add_document(
            {"name": "ValeriusDialogue_rom.dialogue.json", "data": nodes},
            source_modalities=["dialogue_graph"],
            dictionaries=dicts,
        )
        retriever = RawArchiveRetriever(store)
        assert len(retriever.retrieve_entries(["Valerius"])) == 1
        assert len(retriever.retrieve_conversations(["Valerius"])) == 1

        graph = KnowledgeGraph()
        graph.sources["s1"] = SourceExcerpt(
            text="Extrait d'Héliodore.",
            url="https://example.org/valerius",
            source_id="s1",
        )
        graph.entities["e_val"] = Entity(
            id="e_val",
            name="Valerius",
            entity_type="character",
            facts=[Fact("Gardien d'Héliodore.", "s1", "Guerre Solaire")],
        )
        graph.entities["e_ord"] = Entity(
            id="e_ord",
            name="Ordre d'Héliodore",
            entity_type="faction",
            facts=[Fact("Ordre ancien.", "s1", "Guerre Solaire")],
        )
        graph.relations.append(
            Relation("e_val", "e_ord", "LEADS", "Guerre Solaire", source_ids=["s1"])
        )
        graph.analysis = analyze(graph)

        llm = _FakeGrimoireLlm()
        vault_dir = tmp_path / "vault"
        ObsidianSynthesizer(
            bp,
            ObsidianVaultExporter(vault_dir),
            llm=llm,
            depth_mode="deep_rag",
            archive_store=store,
            narrator_persona="Archiviste d'Héliodore",
        ).synthesize(graph)

        char_note = (vault_dir / "03_Personnages" / "valerius.md").read_text(
            encoding="utf-8"
        )
        assert "### Origines et identité" in char_note
        assert "## Archives primaires & Codex (verbatim)" in char_note
        assert "Entrée verbatim du journal de Valerius" in char_note
        assert "## Dialogues & Embranchements" in char_note
        assert "flowchart TD" in char_note
        assert "> [!quote]- Transcription complète — ValeriusConvo1" in char_note

        grimoire_file = tmp_path / "Grimoire_Solaire.md"
        GrimoireCompiler(bp).compile_vault(
            vault_dir,
            grimoire_file,
            universe_name="Solaire",
            narrator_persona="Archiviste d'Héliodore",
        )
        mega = grimoire_file.read_text(encoding="utf-8")
        assert "# SOLAIRE — GRIMOIRE ENCYCLOPÉDIQUE INTÉGRAL" in mega
        assert "## Sommaire Général" in mega
        assert "Archiviste d'Héliodore" in mega
        assert "[Ordre d'Héliodore](#chapitre-" in mega

    def test_universe_manifest_yaml_and_cli_execution(
        self, tmp_path: Path, monkeypatch: object
    ) -> None:
        export_dir = tmp_path / "export_run"
        export_dir.mkdir(parents=True)
        chunk = {
            "chunk_id": "chk-1",
            "document_id": "doc-1",
            "source_id": "src-1",
            "url": "https://example.org/solaire",
            "text": "Valerius dirige l'Ordre d'Héliodore lors de la Chute d'Héliodore.",
        }
        (export_dir / "chunks.jsonl").write_text(
            json.dumps(chunk) + "\n", encoding="utf-8"
        )

        local_src = tmp_path / "local_lore"
        local_src.mkdir()
        nodes, dicts = _sample_dialogue_nodes()
        (local_src / "ValeriusDialogue_rom.dialogue.json").write_text(
            json.dumps(nodes), encoding="utf-8"
        )
        dict_path = tmp_path / "fr.json"
        dict_path.write_text(json.dumps(dicts["fr"]), encoding="utf-8")

        vault_out = tmp_path / "out_vault"
        grim_out = tmp_path / "out_grimoire.md"
        manifest_file = tmp_path / "universe.yaml"
        bp_rel = "warframe_lore/v1/configs/blueprints/encyclopedia_7_books.yaml"
        manifest_file.write_text(
            f'universe:\n'
            f'  name: "Solaire"\n'
            f'  narrator_persona: "Chroniqueur Solaire"\n'
            f'  blueprint: "{bp_rel}"\n'
            f"sources:\n"
            f"  - type: local_directory\n"
            f'    path: "{local_src.as_posix()}"\n'
            f'    pattern: "*.dialogue.json"\n'
            f"    modalities: [dialogue_graph]\n"
            f"    dict_lookup:\n"
            f'      fr: "{dict_path.as_posix()}"\n'
            f"output:\n"
            f'  obsidian_vault: "{vault_out.as_posix()}"\n'
            f'  mega_grimoire: "{grim_out.as_posix()}"\n'
            f'  depth_mode: "deep_rag"\n',
            encoding="utf-8",
        )

        manifest = load_universe_manifest(manifest_file)
        assert manifest.universe_name == "Solaire"
        assert manifest.output.depth_mode == "deep_rag"

        outcome = run_universe_manifest(
            manifest,
            work_dir=tmp_path / "work",
            export_dir=export_dir,
            llm=_FakeGrimoireLlm(),
        )
        assert outcome.dialogue_graphs == 1
        assert grim_out.is_file()
        assert "ValeriusConvo1" in grim_out.read_text(encoding="utf-8")

        # Also verify aval_cli --manifest entrypoint
        import pytest

        mp = pytest.MonkeyPatch()
        mp.setattr(
            aval_cli,
            "run_universe_manifest",
            lambda *a, **kw: outcome,
        )
        try:
            rc = aval_cli.main(["--manifest", str(manifest_file)])
            assert rc == 0
        finally:
            mp.undo()
