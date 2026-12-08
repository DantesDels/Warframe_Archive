"""Web and structured source ingestion helpers for UniverseManifest execution."""

from __future__ import annotations

import fnmatch
import json
from pathlib import Path
from typing import Any

from .manifest_models import ManifestSourceSpec, UniverseManifest
from .modalities.archive_helpers import expand_local_file_docs
from .modalities.archive_store import RawArchiveStore
from .pipeline_stage1 import prepare_universe_sources, run_stage1_collection
from .scraper.adapters.outbound.http.client import HttpClientAdapter
from .scraper.collect.cache import FetchCache
from .scraper.json_collection.http_adapter import HttpxJsonAdapter
from .scraper.json_collection.manifest import ManifestStore
from .scraper.json_collection.models import GithubDirectoryConfig, JsonCollectionPreset
from .scraper.json_collection.service import JsonCollectionService
from .scraper.UI.workspace import WorkshopWorkspace

_WEB_TYPES = frozenset({"official_site", "website", "mediawiki", "wiki", "wikipedia"})


def collect_web_sources(
    manifest: UniverseManifest, work_dir: Path, http_client: Any
) -> Path:
    """Collect web/wiki/official sources declared in ``manifest`` via Stage 1."""
    web_specs = [s for s in manifest.sources if s.url and s.source_type in _WEB_TYPES]
    ws = WorkshopWorkspace(path=work_dir / "workspace.json")
    target = manifest.universe_name.casefold()
    uni = next(
        (u for u in ws.universes() if str(u.get("name", "")).casefold() == target),
        None,
    ) or ws.create(manifest.universe_name)
    client = http_client or HttpClientAdapter(cache=FetchCache(work_dir / "cache"))
    prepare_universe_sources(
        ws, uni, [s.url for s in web_specs], False, ("en", "fr"), client
    )
    by_url = {s.url.rstrip("/").casefold(): s for s in web_specs}
    manifest_keys = (
        "priority_categories", "priority_paths", "exclude_paths", "modalities",
    )
    for src in ws.sources_for(str(uni["id"])):
        spec = by_url.get(str(src.get("location", "")).rstrip("/").casefold())
        if spec:
            for k in manifest_keys:
                if vals := getattr(spec, k, None):
                    src[k] = list(vals)
    ws.save()
    max_d = max((s.crawl_depth for s in web_specs), default=2)
    max_p = max((s.max_pages for s in web_specs), default=100)
    export_dir, _n = run_stage1_collection(
        ws, uni, work_dir, ("en", "fr"), max_p, max_d, client
    )
    return export_dir


def ingest_structured_sources(
    manifest: UniverseManifest, archive: RawArchiveStore, work_dir: Path
) -> None:
    """Ingest github_directory and local_directory sources into ``archive``."""
    for spec in manifest.sources:
        if spec.source_type == "github_directory" and spec.repo:
            _ingest_github_dir(spec, archive, work_dir)
        elif spec.source_type in {"local_directory", "local_files"} and spec.path:
            _ingest_local_dir(spec, archive, manifest.base_dir)


def _load_dicts(
    dict_spec: dict[str, str], base_dir: Path, adapter: HttpxJsonAdapter | None = None
) -> dict[str, dict[str, str]]:
    loaded: dict[str, dict[str, str]] = {}
    m_store = ManifestStore()
    for lang, loc in dict_spec.items():
        if loc.startswith(("http://", "https://")) and adapter is not None:
            try:
                loaded[lang] = adapter.fetch_dictionary(lang, loc, m_store)
            except Exception:  # noqa: BLE001
                continue
            continue
        for root in (Path.cwd(), base_dir):
            if (fp := root / loc).is_file():
                if isinstance(data := json.loads(fp.read_text(encoding="utf-8")), dict):
                    loaded[lang] = {str(k): str(v) for k, v in data.items()}
                break
    return loaded


def _ingest_github_dir(
    spec: ManifestSourceSpec, archive: RawArchiveStore, work_dir: Path
) -> None:
    adapter = HttpxJsonAdapter()
    try:
        dicts = _load_dicts(spec.dict_lookup, Path.cwd(), adapter)
        disc = GithubDirectoryConfig(spec.repo, spec.path, spec.ref, spec.pattern)
        preset = JsonCollectionPreset(name=spec.repo, discovery=disc)
        m_store = ManifestStore(work_dir / "github_manifest.json")
        svc = JsonCollectionService(adapter=adapter, manifest=m_store)
        for doc in svc.run(preset).documents:
            archive.add_document(
                {"name": doc.name, "source_url": doc.source_url, "data": doc.data},
                source_modalities=spec.modalities,
                dictionaries=dicts,
            )
    finally:
        adapter.close()


def _ingest_local_dir(
    spec: ManifestSourceSpec, archive: RawArchiveStore, base_dir: Path
) -> None:
    dicts = _load_dicts(spec.dict_lookup, base_dir)
    folder = Path(spec.path)
    if not folder.is_absolute():
        folder = (
            (Path.cwd() / folder)
            if (Path.cwd() / folder).exists()
            else (base_dir / folder)
        )
    if not folder.is_dir():
        return
    is_diag = "dialogue_graph" in spec.modalities
    it = folder.glob(spec.pattern) if "/" not in spec.pattern else folder.rglob("*")
    for fp in sorted(it):
        if fp.is_file() and fnmatch.fnmatch(fp.name, spec.pattern):
            raw_txt = fp.read_text(encoding="utf-8", errors="replace")
            for doc in expand_local_file_docs(fp, raw_txt, is_diag):
                archive.add_document(
                    doc, source_modalities=spec.modalities, dictionaries=dicts
                )
