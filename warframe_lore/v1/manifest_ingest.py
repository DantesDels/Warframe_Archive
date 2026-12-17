"""Structured (GitHub/local) ingestion with declarative upstream noise filtering."""

from __future__ import annotations

import fnmatch
import json
from pathlib import Path

from .blueprint import Blueprint
from .graph_engine.triage.noise_policy import (
    NoisePolicy,
    is_skipped_repo_path,
    noise_policy_from_blueprint,
)
from .manifest_models import ManifestSourceSpec, UniverseManifest
from .modalities.archive_helpers import expand_local_file_docs
from .modalities.archive_store import RawArchiveStore
from .scraper.json_collection.http_adapter import HttpxJsonAdapter
from .scraper.json_collection.manifest import ManifestStore
from .scraper.json_collection.models import GithubDirectoryConfig, JsonCollectionPreset
from .scraper.json_collection.service import JsonCollectionService


def ingest_structured_sources(
    manifest: UniverseManifest, archive: RawArchiveStore, work_dir: Path,
    *, blueprint: Blueprint | None = None,
) -> None:
    """Ingest github_directory and local_directory sources, filtering noise upstream."""
    policy = noise_policy_from_blueprint(blueprint)
    for spec in manifest.sources:
        if spec.source_type == "github_directory" and spec.repo:
            _ingest_github_dir(spec, archive, work_dir, policy)
        elif spec.source_type in {"local_directory", "local_files"} and spec.path:
            _ingest_local_dir(spec, archive, manifest.base_dir, policy)


def _excluded(spec: ManifestSourceSpec, rel_path: str) -> bool:
    """Return True when a path matches a declarative ``exclude_paths`` pattern."""
    norm = rel_path.replace("\\", "/").strip("/")
    name = Path(norm).name
    return any(
        fnmatch.fnmatch(norm, pat) or fnmatch.fnmatch(name, pat)
        for pat in spec.exclude_paths
    )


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
    spec: ManifestSourceSpec, archive: RawArchiveStore, work_dir: Path,
    policy: NoisePolicy,
) -> None:
    adapter = HttpxJsonAdapter()
    try:
        dicts = _load_dicts(spec.dict_lookup, Path.cwd(), adapter)
        disc = GithubDirectoryConfig(spec.repo, spec.path, spec.ref, spec.pattern)
        preset = JsonCollectionPreset(name=spec.repo, discovery=disc)
        m_store = ManifestStore(work_dir / "github_manifest.json")
        svc = JsonCollectionService(adapter=adapter, manifest=m_store)
        for doc in svc.run(preset).documents:
            if is_skipped_repo_path(doc.source_url or doc.name, policy):
                continue
            if _excluded(spec, doc.name):
                continue
            archive.add_document(
                {"name": doc.name, "source_url": doc.source_url, "data": doc.data},
                source_modalities=spec.modalities, dictionaries=dicts, policy=policy,
            )
    finally:
        adapter.close()


def _ingest_local_dir(
    spec: ManifestSourceSpec, archive: RawArchiveStore, base_dir: Path,
    policy: NoisePolicy,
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
        if not fp.is_file() or not fnmatch.fnmatch(fp.name, spec.pattern):
            continue
        rel = fp.relative_to(folder).as_posix()
        if is_skipped_repo_path(rel, policy) or _excluded(spec, rel):
            continue
        raw_txt = fp.read_text(encoding="utf-8", errors="replace")
        for doc in expand_local_file_docs(fp, raw_txt, is_diag):
            archive.add_document(
                doc, source_modalities=spec.modalities, dictionaries=dicts,
                policy=policy,
            )
