"""Contract tests for editable candidate titles, multi-preview and sync options."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from warframe_lore.v1.scraper.discovery.models import Candidate
from warframe_lore.v1.scraper.discovery.service import discover
from warframe_lore.v1.scraper.discovery.sync_scope import SyncOptions
from warframe_lore.v1.scraper.UI.actions import discovery_actions
from warframe_lore.v1.scraper.UI.dialogs.sync_options_dialog import SyncOptionsDialog
from warframe_lore.v1.scraper.UI.views.candidates import actions as cand_actions
from warframe_lore.v1.scraper.UI.views.candidates.bulk import apply_bulk_status
from warframe_lore.v1.scraper.UI.views.candidates.preview_worker import PreviewWorker
from warframe_lore.v1.scraper.UI.views.candidates.view import candidates_view
from warframe_lore.v1.scraper.UI.views.simple_table import SimpleTable
from warframe_lore.v1.scraper.UI.workspace import WorkshopWorkspace
from warframe_lore.v1.scraper.use_cases.discover_universe import discover_universe


def _qt_app() -> QApplication:
    app = QApplication.instance()
    return app if isinstance(app, QApplication) else QApplication([])


def _make_workspace(tmp_path: Path) -> tuple[WorkshopWorkspace, dict[str, Any]]:
    ws = WorkshopWorkspace(path=tmp_path / "workspace.json")
    uni = ws.create("Aether Chronicles", "Mythic sci-fi saga")
    uid = str(uni["id"])
    ws.data["candidates"] = [
        {
            "id": "cand-1",
            "universeId": uid,
            "kind": "website",
            "location": "https://aether.example/lore/overview",
            "title": "Overview",
            "score": 0.72,
            "status": "pending",
            "proof": "match",
            "scoreBreakdown": {"authority": 0.5, "freshness": 0.9},
        },
        {
            "id": "cand-2",
            "universeId": uid,
            "kind": "website",
            "location": "https://aether.example/lore/chronicles",
            "title": "Chronicles",
            "score": 0.85,
            "status": "pending",
            "proof": "match",
            "scoreBreakdown": {"authority": 0.95, "freshness": 0.4},
        },
    ]
    ws.save()
    return ws, uni


def test_candidates_title_column_is_editable_and_persists(tmp_path: Path) -> None:
    _qt_app()
    ws, uni = _make_workspace(tmp_path)
    view = candidates_view(ws, uni, lambda: None)
    table = view.findChild(SimpleTable)
    assert table is not None

    # Only column 1 ("Titre") is editable.
    item_loc = table.model_data.item(0, 0)
    item_title = table.model_data.item(0, 1)
    item_type = table.model_data.item(0, 2)
    assert item_loc is not None and item_title is not None and item_type is not None
    assert not bool(item_loc.flags() & Qt.ItemFlag.ItemIsEditable)
    assert bool(item_title.flags() & Qt.ItemFlag.ItemIsEditable)
    assert not bool(item_type.flags() & Qt.ItemFlag.ItemIsEditable)

    # Edit title inline and verify disk persistence + reload + promotion to source.
    item_title.setText("  Custom Aether Guide  ")
    reloaded = WorkshopWorkspace(path=tmp_path / "workspace.json")
    cands = reloaded.candidates_for(str(uni["id"]))
    assert cands[0]["title"] == "Custom Aether Guide"

    apply_bulk_status(reloaded, ["cand-1"], "active")
    sources = reloaded.sources_for(str(uni["id"]))
    assert sources and sources[0]["title"] == "Custom Aether Guide"


def test_preview_children_runs_for_all_selected_candidates(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _qt_app()
    ws, uni = _make_workspace(tmp_path)
    view = candidates_view(ws, uni, lambda: None)
    table = view.findChild(SimpleTable)
    assert table is not None
    table.selectAll()

    captured: list[Any] = []
    monkeypatch.setattr(
        cand_actions,
        "start_preview",
        lambda _t, _w, _u, locs, _cb: captured.append(locs),
    )
    cand_actions.preview_children(table, ws, uni, lambda: None)
    assert len(captured) == 1
    assert captured[0] == [
        "https://aether.example/lore/overview",
        "https://aether.example/lore/chronicles",
    ]

    # PreviewWorker iterates every location and tolerates a single failing URL.
    visited: list[str] = []

    def _fake_preview(
        _ws: Any, _u: dict[str, Any], loc: str, **_kw: Any
    ) -> list[dict[str, Any]]:
        visited.append(loc)
        if loc.endswith("broken"):
            raise RuntimeError("boom")
        return [{"id": f"child-{len(visited)}"}]

    monkeypatch.setattr(
        "warframe_lore.v1.scraper.UI.views.candidates.preview_worker.preview_child_candidates",
        _fake_preview,
    )
    results: list[dict[str, Any]] = []
    worker = PreviewWorker(
        ws,
        uni,
        [
            "https://aether.example/a",
            "https://aether.example/broken",
            "https://aether.example/b",
        ],
    )
    worker.finished.connect(results.append)
    worker.run()
    assert visited == [
        "https://aether.example/a",
        "https://aether.example/broken",
        "https://aether.example/b",
    ]
    assert results == [{
        "ok": True,
        "count": 2,
        "scanned": 2,
        "errors": ["https://aether.example/broken: boom"],
    }]


class _RecordingProvider:
    def __init__(self, items: list[Candidate]) -> None:
        self.items = items
        self.queries: list[list[str]] = []

    def search(self, keywords: list[str], _uid: str, **_kw: Any) -> list[Candidate]:
        self.queries.append(list(keywords))
        return list(self.items)


def test_sync_scope_prequels_sequels_arc_and_sorting(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    uni = {"id": "u-1", "name": "Aether Chronicles", "description": "Mythic saga"}
    base_items = [
        Candidate(
            id="c1", universe_id="u-1", kind="website",
            location="https://aether.example/zeta-main",
            title="Zeta Aether Chronicles Main",
            score=0.75, proof="match",
            score_breakdown={"authority": 0.4, "freshness": 0.9},
        ),
        Candidate(
            id="c2", universe_id="u-1", kind="website",
            location="https://aether.example/alpha-prequel-origins",
            title="Alpha Aether Chronicles Prequel Origins",
            score=0.70, proof="match",
            score_breakdown={"authority": 0.95, "freshness": 0.3},
        ),
        Candidate(
            id="c3", universe_id="u-1", kind="website",
            location="https://aether.example/eclipse-rebellion-arc",
            title="Eclipse Rebellion Aether Chronicles",
            score=0.68, proof="match",
            score_breakdown={"authority": 0.6, "freshness": 0.6},
        ),
    ]

    # 1. Prequels & Sequels expands query batches and boosts prequel/sequel matches.
    prov_ps = _RecordingProvider(base_items)
    res_ps = discover(
        uni, 50, provider=prov_ps,
        settings={"sync_options": SyncOptions("score", "prequels_sequels").to_dict()},
    )
    assert len(prov_ps.queries) >= 3
    assert any("prequel" in q for q in prov_ps.queries)
    assert any("sequel" in q for q in prov_ps.queries)
    prequel_cand = next(c for c in res_ps if c.id == "c2")
    assert prequel_cand.metadata.get("sync_scope") == "prequels_sequels"

    # 2. Specific narrative arc focuses queries and boosts arc-matching candidates.
    prov_arc = _RecordingProvider(base_items)
    res_arc = discover(
        uni, 50, provider=prov_arc,
        settings={
            "sync_options": SyncOptions("score", "arc", "Eclipse Rebellion").to_dict()
        },
    )
    assert any("Eclipse" in q and "Rebellion" in q for q in prov_arc.queries)
    assert res_arc[0].id == "c3"
    assert res_arc[0].metadata.get("sync_scope") == "arc"

    # 3. Title sorting puts Alpha before Eclipse before Zeta.
    res_title = discover(
        uni, 50, provider=_RecordingProvider(base_items),
        settings={"sync_options": SyncOptions("title", "standard").to_dict()},
    )
    assert [c.title for c in res_title] == sorted(c.title for c in res_title)

    # 4. discover_universe reorders existing workspace candidates using sort_by.
    monkeypatch.setattr(
        "warframe_lore.v1.scraper.use_cases.discover_universe.discover",
        lambda *_a, **_kw: [],
    )
    ws, u2 = _make_workspace(tmp_path)
    u2["sync_options"] = SyncOptions("title", "standard").to_dict()
    discover_universe(ws, u2, {"min_relevance": 99, "discovery_seeds": []})
    ordered = [c["title"] for c in ws.candidates_for(str(u2["id"]))]
    assert ordered == ["Chronicles", "Overview"]


def test_sync_options_dialog_and_persistence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _qt_app()
    dialog = SyncOptionsDialog(
        None, "Aether Chronicles", SyncOptions("authority", "standard")
    )
    assert not dialog.arc_input.isEnabled()
    assert dialog._ok_btn.isEnabled()

    # Switching to specific arc enables arc_input and requires non-empty text.
    arc_idx = dialog.scope_combo.findData("arc")
    dialog.scope_combo.setCurrentIndex(arc_idx)
    assert dialog.arc_input.isEnabled()
    assert not dialog._ok_btn.isEnabled()
    dialog.arc_input.setText("Eclipse Rebellion")
    assert dialog._ok_btn.isEnabled()
    opts = dialog.selected_options()
    assert opts == SyncOptions("authority", "arc", "Eclipse Rebellion")

    # sync_selected persists chosen options on the universe and calls apply_discovery.
    ws, uni = _make_workspace(tmp_path)
    called: list[dict[str, Any]] = []

    class _FakeApp:
        workspace = ws

        def selected_id(self) -> str:
            return str(uni["id"])

    monkeypatch.setattr(
        discovery_actions,
        "apply_discovery",
        lambda _app, u, _cb=None: called.append(dict(u)) or 0,
    )
    discovery_actions.sync_selected(_FakeApp(), sync_options=opts)
    reloaded = WorkshopWorkspace(path=tmp_path / "workspace.json")
    saved_uni = reloaded.get(str(uni["id"]))
    assert saved_uni is not None
    assert saved_uni["sync_options"] == opts.to_dict()
    assert called and called[0]["sync_options"] == opts.to_dict()
