"""Declarative Universe Manifest models & YAML loader."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .run_defaults import DEFAULT_CRAWL_DEPTH, DEFAULT_MAX_PAGES_PER_SOURCE
from .scraper.json_collection.config_parser import parse_config_text


@dataclass(slots=True)
class ManifestSourceSpec:
    """One declarative source entry inside a universe manifest."""

    source_type: str
    url: str = ""
    repo: str = ""
    path: str = ""
    ref: str = "main"
    pattern: str = "*.json"
    modalities: list[str] = field(default_factory=list)
    crawl_depth: int = DEFAULT_CRAWL_DEPTH
    max_pages: int = DEFAULT_MAX_PAGES_PER_SOURCE
    dict_lookup: dict[str, str] = field(default_factory=dict)
    priority_categories: list[str] = field(default_factory=list)
    priority_paths: list[str] = field(default_factory=list)
    exclude_paths: list[str] = field(default_factory=list)


@dataclass(slots=True)
class ManifestOutputSpec:
    """Declarative Vault + Mega-Grimoire output configuration."""

    obsidian_vault: Path
    mega_grimoire: Path | None = None
    depth_mode: str = "fast_batch"


@dataclass(slots=True)
class UniverseManifest:
    """Complete parsed universe manifest driving all 4 pipeline bricks."""

    universe_name: str
    narrator_persona: str
    blueprint_path: str
    sources: list[ManifestSourceSpec]
    output: ManifestOutputSpec
    base_dir: Path = field(default_factory=Path.cwd)


def manifest_from_dict(
    raw: dict[str, Any], *, base_dir: Path | None = None
) -> UniverseManifest:
    """Validate and construct a ``UniverseManifest`` from parsed YAML/JSON."""
    root = base_dir or Path.cwd()
    uni = raw.get("universe")
    if not isinstance(uni, dict) or not str(uni.get("name") or "").strip():
        raise ValueError("manifest.universe.name is required")

    sources: list[ManifestSourceSpec] = []
    for item in raw.get("sources") or []:
        if not isinstance(item, dict):
            continue
        mods = item.get("modalities")
        if isinstance(mods, list):
            mod_list = [str(m).strip() for m in mods if str(m).strip()]
        elif item.get("modality"):
            mod_list = [str(item["modality"]).strip()]
        else:
            mod_list = ["narrative_article"]
        raw_dicts = item.get("dict_lookup")
        d_map = (
            {str(k): str(v) for k, v in raw_dicts.items()}
            if isinstance(raw_dicts, dict)
            else {}
        )
        sources.append(
            ManifestSourceSpec(
                source_type=str(item.get("type") or "official_site").strip().lower(),
                url=str(item.get("url") or "").strip(),
                repo=str(item.get("repo") or "").strip(),
                path=str(item.get("path") or "").strip(),
                ref=str(item.get("ref") or "main").strip(),
                pattern=str(item.get("pattern") or "*.json").strip(),
                modalities=mod_list,
                crawl_depth=int(item.get("crawl_depth") or DEFAULT_CRAWL_DEPTH),
                max_pages=int(item.get("max_pages") or DEFAULT_MAX_PAGES_PER_SOURCE),
                dict_lookup=d_map,
                priority_categories=_str_list(item.get("priority_categories")),
                priority_paths=_str_list(item.get("priority_paths")),
                exclude_paths=_str_list(item.get("exclude_paths")),
            )
        )

    raw_out = raw.get("output")
    out_raw: dict[str, Any] = raw_out if isinstance(raw_out, dict) else {}
    vault_str = str(out_raw.get("obsidian_vault") or "out/vault").strip()
    grim_str = str(out_raw.get("mega_grimoire") or "").strip()
    depth = str(out_raw.get("depth_mode") or "fast_batch").strip().lower()
    if depth not in {"fast_batch", "deep_rag"}:
        depth = "fast_batch"

    return UniverseManifest(
        universe_name=str(uni["name"]).strip(),
        narrator_persona=str(uni.get("narrator_persona") or "").strip(),
        blueprint_path=str(uni.get("blueprint") or "").strip(),
        sources=sources,
        output=ManifestOutputSpec(
            obsidian_vault=_resolve_out(root, vault_str),
            mega_grimoire=_resolve_out(root, grim_str) if grim_str else None,
            depth_mode=depth,
        ),
        base_dir=root,
    )


def load_universe_manifest(path: Path | str) -> UniverseManifest:
    """Load a declarative ``universe.yaml`` manifest from disk."""
    file_path = Path(path).resolve()
    raw = parse_config_text(file_path.read_text(encoding="utf-8"))
    return manifest_from_dict(raw, base_dir=file_path.parent)


def _str_list(val: Any) -> list[str]:
    if isinstance(val, (list, tuple)):
        return [str(x).strip() for x in val if str(x).strip()]
    return []


def _resolve_out(base_dir: Path, raw_path: str) -> Path:
    cand = Path(raw_path)
    return cand if cand.is_absolute() else (Path.cwd() / cand)
