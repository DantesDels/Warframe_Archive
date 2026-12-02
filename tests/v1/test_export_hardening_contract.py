"""Contract tests for exports_bruts, source/candidate manual import and v1 paths."""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from warframe_lore.v1.scraper.UI.artifacts import emit_artifacts
from warframe_lore.v1.scraper.UI.manual_import import (
    infer_source_kind,
    normalize_location,
    register_manual_candidate,
    register_manual_source,
)
from warframe_lore.v1.scraper.UI.workspace import WorkshopWorkspace


class ExportAndManualImportTests(unittest.TestCase):
    def test_emit_artifacts_writes_explicit_raw_exports_and_manifest_relpaths(
        self,
    ) -> None:
        docs = [
            {
                "id": "d1", "title": "Adis", "category": "Characters",
                "language": "en", "canon_status": "canon",
                "url": "https://wiki.warframe.com/w/Adis",
                "content_markdown": "Adis is a Sentient.",
            }
        ]
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "run-demo"
            manifest = emit_artifacts(
                out_dir, {"id": "demo", "name": "Demo"}, docs, ["jsonl", "json"]
            )
            rel_paths = {f["relative_path"] for f in manifest["files"]}
            self.assertIn("exports_bruts/corpus_stream_rag.jsonl", rel_paths)
            self.assertIn("exports_bruts/corpus_brut_complet.json", rel_paths)
            # Raw-only default: no premature heuristic exports before AI synthesis
            self.assertFalse((out_dir / "Demo_Atlas.md").exists())
            self.assertFalse((out_dir / "Demo_Complete.md").exists())
            self.assertFalse((out_dir / "Demo_Canon.md").exists())
            self.assertFalse((out_dir / "Characters_EN.json").exists())

    def test_graph_engine_reads_new_and_legacy_document_streams(self) -> None:
        from warframe_lore.v1.graph_engine.documents import load_document_titles

        with tempfile.TemporaryDirectory() as tmp:
            new_run = Path(tmp) / "new_run"
            raw_dir = new_run / "exports_bruts"
            raw_dir.mkdir(parents=True)
            (raw_dir / "corpus_stream_rag.jsonl").write_text(
                json.dumps({"id": "d1", "title": "Adis"}) + "\n", encoding="utf-8"
            )
            self.assertEqual(load_document_titles(new_run), {"d1": "Adis"})

            legacy_run = Path(tmp) / "legacy_run"
            legacy_run.mkdir()
            (legacy_run / "documents.jsonl").write_text(
                json.dumps({"id": "d2", "title": "Ballas"}) + "\n", encoding="utf-8"
            )
            self.assertEqual(load_document_titles(legacy_run), {"d2": "Ballas"})

    def test_workspace_dedupes_source_ids_and_balances_wiki_categories(self) -> None:
        from warframe_lore.v1.scraper.adapters.outbound.connectors.wiki.search import (
            titles_for_categories,
        )
        from warframe_lore.v1.scraper.UI.exports.pages import bucket_title

        ws = WorkshopWorkspace()
        uni = ws.create("Warframe")
        s1 = ws.add_manual_source(
            uni["id"], "https://wiki.warframe.com/w/Category:Lore", kind="wiki"
        )
        s2 = ws.add_manual_source(
            uni["id"], "https://wiki.warframe.com/w/Category:Quest", kind="wiki"
        )
        self.assertNotEqual(s1["id"], s2["id"])

        persisted = WorkshopWorkspace(
            data={
                "universes": [uni],
                "sources": [
                    {"id": "src-dup", "universeId": uni["id"], "location": "a"},
                    {"id": "src-dup", "universeId": uni["id"], "location": "b"},
                ],
            }
        )
        ids = [s["id"] for s in persisted.sources_for(uni["id"])]
        self.assertEqual(len(set(ids)), 2)

        def _fake_members(_ctx, _api, cat, limit, max_depth=2):
            return [f"{cat}-{i}" for i in range(limit)]

        with patch(
            "warframe_lore.v1.scraper.adapters.outbound.connectors.wiki.search."
            "category_members",
            side_effect=_fake_members,
        ):
            titles = titles_for_categories(
                None, "https://wiki.warframe.com/api.php",  # type: ignore[arg-type]
                ["Lore", "Quest", "Characters"], 9, 2,
            )
        self.assertEqual(len(titles), 9)
        self.assertTrue(any(t.startswith("Quest-") for t in titles))
        self.assertEqual(
            bucket_title({
                "title": "Vor's Prize",
                "url": "https://www.warframe.com/en/guides/quest-guide/vors-prize",
            }),
            "Lore_Quetes",
        )
        self.assertNotEqual(
            bucket_title({
                "title": "Broken War",
                "category": "Lore, Melee Weapons, Quest",
                "url": "https://wiki.warframe.com/w/Broken_War",
            }),
            "Lore_Quetes",
        )

    def test_default_data_dir_avoids_redundant_v1_nesting(self) -> None:
        from warframe_lore.v1.scraper.storage import (
            default_data_dir,
            workspace_data_dir,
        )

        with tempfile.TemporaryDirectory() as tmp:
            v1_dir = Path(tmp) / "v1"
            v1_dir.mkdir()
            self.assertEqual(default_data_dir(v1_dir), v1_dir / "data")
            root_dir = Path(tmp) / "repo"
            root_dir.mkdir()
            self.assertEqual(default_data_dir(root_dir), root_dir / "data" / "v1")
            dummy_ws = type("Ws", (), {"path": v1_dir / "data" / "workspace.json"})()
            self.assertEqual(workspace_data_dir(dummy_ws), v1_dir / "data")

    def test_manual_source_and_candidate_registration_and_dialog(self) -> None:
        from PySide6.QtWidgets import QApplication

        from warframe_lore.v1.scraper.UI.dialogs.add_source_dialog import (
            AddSourceDialog,
        )

        self.assertEqual(
            normalize_location("wiki.warframe.com/w/The_New_War"),
            "https://wiki.warframe.com/w/The_New_War",
        )
        self.assertEqual(
            infer_source_kind("https://wiki.warframe.com/w/The_New_War"), "wiki"
        )
        self.assertEqual(
            infer_source_kind("https://example.org/news/feed.xml"), "feed"
        )
        ws = WorkshopWorkspace()
        uni = ws.create("Warframe")
        ws.add_manual_source(uni["id"], "https://existing.example/1")
        src, created = register_manual_source(
            ws, uni["id"], "wiki.warframe.com/w/The_New_War", "wiki", ["Quest"]
        )
        self.assertTrue(created)
        self.assertEqual(src["categories"], ["Quest"])
        # New manual source is inserted at the top so it is immediately visible
        self.assertEqual(
            ws.sources_for(uni["id"])[0]["location"],
            "https://wiki.warframe.com/w/The_New_War",
        )
        _, dup = register_manual_source(
            ws, uni["id"], "https://wiki.warframe.com/w/The_New_War/", "wiki"
        )
        self.assertFalse(dup)

        cand, c_created = register_manual_candidate(
            ws, uni["id"], "wiki.warframe.com/w/The_Sacrifice", "wiki", promote=False
        )
        self.assertTrue(c_created)
        self.assertEqual(cand["status"], "proposed")
        self.assertEqual(len(ws.candidates_for(uni["id"])), 1)
        self.assertEqual(len(ws.sources_for(uni["id"])), 2)

        cand2, c2_created = register_manual_candidate(
            ws, uni["id"], "wiki.warframe.com/w/The_Hex", "wiki", promote=True
        )
        self.assertTrue(c2_created)
        self.assertEqual(cand2["status"], "active")
        self.assertEqual(len(ws.sources_for(uni["id"])), 3)

        app = QApplication.instance() or QApplication([])
        self._qt_app = app
        dlg = AddSourceDialog(None, mode="candidate")
        dlg.location_input.setText("wiki.warframe.com/w/Natah")
        self.assertEqual(dlg.kind_combo.currentData(), "wiki")
        self.assertTrue(dlg.categories_input.isEnabled())
        dlg.categories_input.setText("Quest, Lore")
        assert dlg.promote_check is not None
        dlg.promote_check.setChecked(True)
        dlg._submit()
        self.assertIsNotNone(dlg.result_payload)
        assert dlg.result_payload is not None
        self.assertEqual(
            dlg.result_payload["location"], "https://wiki.warframe.com/w/Natah"
        )
        self.assertEqual(dlg.result_payload["categories"], ["Quest", "Lore"])
        self.assertTrue(dlg.result_payload["promote"])
        dlg.deleteLater()
        app.processEvents()

    def test_ai_synthesis_pipeline_and_dialog_require_llm_then_write_vault(
        self,
    ) -> None:
        from PySide6.QtWidgets import QApplication

        from warframe_lore.v1.scraper.ports.outbound.llm import LlmResponse
        from warframe_lore.v1.scraper.UI.dialogs.ai_synthesis_dialog import (
            AiSynthesisDialog,
        )
        from warframe_lore.v1.scraper.UI.views.data.ai_pipeline import (
            AiSynthesisConfig,
            run_ai_synthesis,
        )

        class _FakeLlm:
            calls = 0
            tokens_used = 0

            def generate(self, _req: object) -> LlmResponse:
                self.calls += 1
                self.tokens_used += 120
                payload = {
                    "entities": [
                        {
                            "name": "Ballas",
                            "type": "character",
                            "summary": "Orokin Executor.",
                            "facts": ["Orchestrated the Sentient war."],
                        },
                        {
                            "name": "Orokin",
                            "type": "faction",
                            "summary": "Ancient empire.",
                            "facts": ["Ruled the Origin System."],
                        },
                    ],
                    "relations": [
                        {
                            "source": "Ballas",
                            "target": "Orokin",
                            "type": "BELONGS_TO",
                            "evidence": "Ballas was an Executor of the Orokin.",
                        }
                    ],
                }
                return LlmResponse(
                    text=json.dumps(payload), tokens_used=120, model="fake-llm"
                )

        docs = [
            {
                "id": "d1", "title": "Ballas", "sourceId": "src-1",
                "url": "https://wiki.warframe.com/w/Ballas",
                "content": "Ballas was an Executor of the Orokin Empire.",
                "content_markdown": "Ballas was an Executor of the Orokin Empire.",
            }
        ]
        with tempfile.TemporaryDirectory() as tmp:
            run_dir = Path(tmp) / "run-demo-1"
            emit_artifacts(
                run_dir, {"id": "demo", "name": "Demo"}, docs, ["jsonl"],
                rag_coupling=True,
            )
            with self.assertRaises(ValueError):
                run_ai_synthesis(
                    run_dir,
                    AiSynthesisConfig(endpoint="http://127.0.0.1:1234/v1", model=""),
                )
            outcome = run_ai_synthesis(
                run_dir,
                AiSynthesisConfig(
                    endpoint="http://127.0.0.1:1234/v1", model="fake-llm"
                ),
                llm_adapter=_FakeLlm(),
            )
            self.assertGreaterEqual(outcome.entities, 2)
            self.assertGreaterEqual(outcome.relations, 1)
            self.assertTrue((outcome.vault_dir / "00_Index.md").is_file())
            self.assertTrue(
                (
                    outcome.vault_dir / "02_Histoire_et_Arcs" / "00_Vue_Globale.md"
                ).is_file()
            )

            app = QApplication.instance() or QApplication([])
            self._qt_app = app
            dlg = AiSynthesisDialog(None, run_dir, {"endpoint": "http://127.0.0.1:11434/v1"})
            dlg._submit()
            self.assertIsNone(dlg.result_config)
            dlg.model_combo.setCurrentText("qwen2.5:14b")
            dlg._submit()
            self.assertIsNotNone(dlg.result_config)
            assert dlg.result_config is not None
            self.assertEqual(dlg.result_config.model, "qwen2.5:14b")
            dlg.deleteLater()
            app.processEvents()
