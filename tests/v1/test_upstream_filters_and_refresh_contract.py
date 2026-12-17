"""Contract tests: upstream content_filters, cache invalidation and launch defaults.

Mini-universe is fully generic (no real-universe terms). It proves that declarative
``content_filters`` and ``exclude_paths`` reject noise at ingestion, that a drifted
filter signature or an explicit refresh clears stale incremental state/caches, and
that CLI, pipeline and manifest share the same launch defaults.
"""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path
from typing import Any

from warframe_lore.v1 import manifest_ingest, pipeline_stage1
from warframe_lore.v1.aval_cli import _build_parser
from warframe_lore.v1.blueprint import load_default_blueprint
from warframe_lore.v1.manifest_models import (
    ManifestOutputSpec,
    ManifestSourceSpec,
    UniverseManifest,
)
from warframe_lore.v1.modalities.archive_store import RawArchiveStore
from warframe_lore.v1.pipeline import UniversalPipelineRequest
from warframe_lore.v1.run_defaults import (
    DEFAULT_BATCH_SIZE,
    DEFAULT_CRAWL_DEPTH,
    DEFAULT_DEPTH_MODE,
    DEFAULT_MAX_PAGES_PER_SOURCE,
)
from warframe_lore.v1.stage1_refresh import filter_signature, resolve_refresh

_LORE = "The Iron Order kept the Treaty of Dust for many decades across the realm."


def _manifest(folder: Path, **spec_kw: Any) -> UniverseManifest:
    spec = ManifestSourceSpec(
        source_type="local_directory", path=str(folder), pattern="*.md",
        modalities=["narrative_article"], **spec_kw,
    )
    return UniverseManifest(
        universe_name="Aether Chronicles", narrator_persona="", blueprint_path="",
        sources=[spec], output=ManifestOutputSpec(obsidian_vault=folder / "vault"),
        base_dir=folder,
    )


def _write(folder: Path, name: str, text: str = _LORE) -> None:
    target = folder / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")


def test_local_ingestion_applies_repo_skip_and_exclude_paths(tmp_path: Path) -> None:
    folder = tmp_path / "src"
    _write(folder, "lore.md")
    _write(folder, "README.md")
    _write(folder, "draft.md")
    archive = RawArchiveStore(tmp_path / "run")
    manifest_ingest.ingest_structured_sources(
        _manifest(folder, exclude_paths=["draft.md"]), archive, tmp_path,
        blueprint=load_default_blueprint(),
    )
    titles = {e.title for e in archive.entries}
    assert titles == {"lore.md"}


def test_declarative_content_filters_reject_noise_upstream(tmp_path: Path) -> None:
    folder = tmp_path / "src"
    _write(folder, "lore.md")
    _write(folder, "forbiddenmarker.md")
    blueprint = replace(
        load_default_blueprint(),
        content_filters={"title_tokens": ("forbiddenmarker",)},
    )
    archive = RawArchiveStore(tmp_path / "run")
    manifest_ingest.ingest_structured_sources(
        _manifest(folder), archive, tmp_path, blueprint=blueprint,
    )
    assert {e.title for e in archive.entries} == {"lore.md"}


class _FakeJsonService:
    def __init__(self, *_a: Any, **_kw: Any) -> None:
        pass

    def run(self, _preset: Any) -> Any:
        docs = [
            type("D", (), {"name": "lore.json", "source_url": "https://x/lore.json",
                           "data": {"content": _LORE}})(),
            type("D", (), {"name": "package.json", "source_url": "https://x/package.json",
                           "data": {"content": "{}"}})(),
            type("D", (), {"name": "secret.json", "source_url": "https://x/secret.json",
                           "data": {"content": _LORE}})(),
        ]
        return type("R", (), {"documents": docs})()


class _FakeAdapter:
    def close(self) -> None:
        pass


def test_github_ingestion_applies_repo_skip_and_exclude_paths(
    tmp_path: Path, monkeypatch: Any
) -> None:
    monkeypatch.setattr(manifest_ingest, "JsonCollectionService", _FakeJsonService)
    monkeypatch.setattr(manifest_ingest, "HttpxJsonAdapter", _FakeAdapter)
    spec = ManifestSourceSpec(
        source_type="github_directory", repo="org/repo", path="lore",
        pattern="*.json", modalities=["narrative_article"],
        exclude_paths=["secret.json"],
    )
    manifest = UniverseManifest(
        universe_name="Aether Chronicles", narrator_persona="", blueprint_path="",
        sources=[spec], output=ManifestOutputSpec(obsidian_vault=tmp_path / "vault"),
        base_dir=tmp_path,
    )
    archive = RawArchiveStore(tmp_path / "run")
    seen: list[str] = []
    original = archive.add_document

    def _spy(doc: dict[str, Any], **kw: Any) -> None:
        seen.append(str(doc.get("name")))
        original(doc, **kw)

    monkeypatch.setattr(archive, "add_document", _spy)
    manifest_ingest.ingest_structured_sources(
        manifest, archive, tmp_path, blueprint=load_default_blueprint(),
    )
    assert seen == ["lore.json"]


def test_filter_signature_drift_and_force_clear_stale_state(tmp_path: Path) -> None:
    bp = load_default_blueprint()
    sig = filter_signature(bp)
    assert sig and filter_signature(bp) == sig
    state: dict[str, Any] = {"_filter_signature": "stale", "https://x": {"hash": "h"}}
    (tmp_path / "cache").mkdir()
    (tmp_path / "cache" / "blob").write_text("x", encoding="utf-8")
    (tmp_path / "github_manifest.json").write_text("{}", encoding="utf-8")
    assert resolve_refresh(tmp_path, state, sig, force=False) is True
    assert state == {"_filter_signature": sig}
    assert not (tmp_path / "cache").exists()
    assert not (tmp_path / "github_manifest.json").exists()
    stable: dict[str, Any] = {"_filter_signature": sig}
    assert resolve_refresh(tmp_path, stable, sig, force=False) is False
    assert resolve_refresh(tmp_path, stable, sig, force=True) is True


def test_run_stage1_refresh_disables_incremental_and_cache(
    tmp_path: Path, monkeypatch: Any
) -> None:
    from warframe_lore.v1.scraper.UI.workspace import WorkshopWorkspace

    ws = WorkshopWorkspace(path=tmp_path / "workspace.json")
    uni = ws.create("Aether Chronicles")
    work_dir = tmp_path / "work"
    work_dir.mkdir()
    (work_dir / "incremental_state.json").write_text(
        json.dumps({"_filter_signature": "old", "https://x": {"hash": "h"}}),
        encoding="utf-8",
    )
    captured: dict[str, Any] = {}

    def _fake_run(_ctx: Any, _uni: Any, _formats: Any, limits: dict[str, Any]) -> Any:
        captured.update(limits)
        return {"run": {"id": "r1"}, "docs": []}

    monkeypatch.setattr(pipeline_stage1, "run_universe", _fake_run)
    monkeypatch.setattr(pipeline_stage1, "apply_result", lambda *_a, **_kw: None)
    pipeline_stage1.run_stage1_collection(
        ws, uni, work_dir, ("en",), 10, 1, None,
        refresh=False, filter_signature="new",
    )
    assert captured["incremental"] is False
    assert captured["use_cache"] is False
    persisted = json.loads((work_dir / "incremental_state.json").read_text("utf-8"))
    assert persisted["_filter_signature"] == "new"


def test_launch_defaults_are_shared_across_entry_points() -> None:
    args = _build_parser().parse_args([])
    assert args.batch_size == DEFAULT_BATCH_SIZE
    assert args.depth_mode == DEFAULT_DEPTH_MODE
    req = UniversalPipelineRequest(
        universe_name="Aether Chronicles", work_dir=Path("w"), vault_dir=Path("v"),
    )
    assert req.batch_size == DEFAULT_BATCH_SIZE
    assert req.max_pages_per_source == DEFAULT_MAX_PAGES_PER_SOURCE
    assert req.max_depth == DEFAULT_CRAWL_DEPTH
    assert req.depth_mode == DEFAULT_DEPTH_MODE
    spec = ManifestSourceSpec(source_type="official_site", url="https://x")
    assert spec.max_pages == DEFAULT_MAX_PAGES_PER_SOURCE
    assert spec.crawl_depth == DEFAULT_CRAWL_DEPTH
