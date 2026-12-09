"""End-to-end contract tests for the 4-stage universal encyclopedic pipeline.

Validates strict universality, Stage 1 multi-source collection (Wikipedia,
Community MediaWiki + Infobox, Official Website HTML, GitHub Repo API with
GITHUB_TOKEN, mirror & sha manifest), Stage 2 GraphEngine Map-Reduce, and
Stages 3-4 Hybrid ObsidianSynthesizer producing all 7+1 interconnected domains
on a purely fictional universe ("Aethelgard").
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

from warframe_lore.v1.blueprint import load_default_blueprint
from warframe_lore.v1.pipeline import (
    UniversalPipelineRequest,
    run_universal_pipeline,
)
from warframe_lore.v1.scraper.adapters.outbound.connectors.github_repo import (
    GithubRepoConnector,
)
from warframe_lore.v1.scraper.ports.outbound.llm import LlmRequest, LlmResponse
from warframe_lore.v1.scraper.ports.outbound.sources import ConnectorContext
from warframe_lore.v1.synthesizer.frontmatter import parse_frontmatter
from warframe_lore.v1.synthesizer.synthesizer import ObsidianSynthesizer
from warframe_lore.v1.synthesizer.vault import ObsidianVaultExporter


@dataclass
class FakeHttpResponse:
    status: int
    content: bytes
    url: str
    headers: dict[str, str] = field(default_factory=dict)


class FictionalUniverseHttpMock:
    """Deterministic HTTP mock serving Wikipedia, Fandom, Official Site & GitHub."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, dict[str, str]]] = []

    def get(
        self,
        url: str,
        *,
        headers: dict[str, str] | None = None,
        params: dict[str, Any] | None = None,
        **_kw: Any,
    ) -> FakeHttpResponse:
        if params:
            sep = "&" if "?" in url else "?"
            url = f"{url}{sep}{urlencode(params)}"
        hdrs = dict(headers or {})
        self.calls.append((url, hdrs))
        if "en.wikipedia.org" in url and "siteinfo" in url:
            return _json_resp(
                url,
                {
                    "query": {
                        "general": {
                            "mainpage": "Main Page",
                            "base": "https://en.wikipedia.org/wiki/Main_Page",
                            "Server": "https://en.wikipedia.org",
                            "articlepath": "/wiki/$1",
                        }
                    }
                },
            )
        if "en.wikipedia.org/w/api.php" in url and "Aethelgard" in url:
            wikitext = (
                "{{Infobox fictional universe\n"
                "| genre = Science fantasy\n"
                "| creator = Studio Helion\n"
                "}}\n"
                "'''Aethelgard''' is a shattered ring-world governed by the "
                "[[Solar Concord]] after the [[Fall of Eclipse]].\n"
                "== History ==\n"
                "The [[Fall of Eclipse]] triggered the [[Treaty of Glass]]."
            )
            return _mw_page_resp(url, 101, "Aethelgard", wikitext, ["Lore"])
        if "aethelgard.fandom.com" in url and "siteinfo" in url:
            return _json_resp(
                url,
                {
                    "query": {
                        "general": {
                            "mainpage": "Main Page",
                            "base": "https://aethelgard.fandom.com/wiki/Main_Page",
                            "Server": "https://aethelgard.fandom.com",
                            "articlepath": "/wiki/$1",
                        }
                    }
                },
            )
        if "aethelgard.fandom.com/api.php" in url and (
            "Archon_Solis" in url or "Archon+Solis" in url
        ):
            wikitext = (
                "{{Infobox character\n"
                "| affiliation = Solar Concord\n"
                "| title = Sunblade\n"
                "| image = SolisPortrait.png\n"
                "}}\n"
                "'''Archon Solis''' (also known as '''Sunblade''') leads the "
                "[[Solar Concord]] from the [[Amber Citadel]].\n"
                "== Biography ==\n"
                "During the [[War of Embers]], Solis forged the Aether Resonance."
            )
            return _mw_page_resp(url, 202, "Archon Solis", wikitext, ["Characters"])
        if url.startswith("https://www.aethelgard.example/lore"):
            html = (
                "<html><head><title>Codex — Aethelgard</title></head><body>"
                "<main><h1>The Aether Resonance</h1>"
                "<p>Aether Resonance is the quantum-harmonic field binding the "
                "Amber Citadel and powering Vaelith crystals. The Obsidian Synod "
                "opposes the Solar Concord over its control.</p></main></body></html>"
            )
            return FakeHttpResponse(
                200, html.encode("utf-8"), url, {"etag": '"etag-lore-v1"'}
            )
        if url.startswith(
            "https://api.github.com/repos/helion/aethelgard-codex/contents"
        ):
            return _json_resp(
                url,
                [
                    {
                        "name": "lexicon.md",
                        "path": "lore/lexicon.md",
                        "type": "file",
                        "sha": "sha-lex-001",
                        "html_url": "https://github.com/helion/aethelgard-codex/blob/main/lore/lexicon.md",
                        "download_url": "https://raw.githubusercontent.com/helion/aethelgard-codex/main/lore/lexicon.md",
                    },
                    {
                        "name": "polities.json",
                        "path": "lore/polities.json",
                        "type": "file",
                        "sha": "sha-pol-002",
                        "html_url": "https://github.com/helion/aethelgard-codex/blob/main/lore/polities.json",
                        "download_url": "https://raw.githubusercontent.com/helion/aethelgard-codex/main/lore/polities.json",
                    },
                ],
            )
        if url.endswith("lore/lexicon.md"):
            md = (
                "# Vaelith\n"
                "Vaelith designates the crystallized Aether used as currency and "
                "oath-stone during the Treaty of Glass."
            )
            return FakeHttpResponse(200, md.encode("utf-8"), url, {"etag": '"e1"'})
        if url.endswith("lore/polities.json"):
            data = {
                "regime": "Triarchy of Glass",
                "summary": "Constitutional council established by the Treaty of Glass.",
            }
            return _json_resp(url, data)
        return FakeHttpResponse(404, b"not found", url)


def _json_resp(url: str, payload: Any) -> FakeHttpResponse:
    return FakeHttpResponse(
        200,
        json.dumps(payload).encode("utf-8"),
        url,
        {"content-type": "application/json"},
    )


def _mw_page_resp(
    url: str, pageid: int, title: str, wikitext: str, cats: list[str]
) -> FakeHttpResponse:
    return _json_resp(
        url,
        {
            "query": {
                "pages": {
                    str(pageid): {
                        "pageid": pageid,
                        "ns": 0,
                        "title": title,
                        "touched": "2026-11-01T00:00:00Z",
                        "lastrevid": pageid * 10,
                        "revisions": [{"slots": {"main": {"*": wikitext}}}],
                        "categories": [{"title": f"Category:{c}"} for c in cats],
                    }
                }
            }
        },
    )


class FictionalUniverseLlmMock:
    """Mock LlmPort serving both Stage 2 JSON extraction and Stage 3 prose."""

    def __init__(self) -> None:
        self.extraction_calls = 0
        self.prose_calls = 0
        self._extracted_once = False

    def generate(self, request: LlmRequest) -> LlmResponse:
        if "[CHUNK " in request.prompt:
            self.extraction_calls += 1
            cid = re.findall(r"\[CHUNK ([^\]]+)\]", request.prompt)[0]
            if self._extracted_once:
                return LlmResponse(
                    text=json.dumps({"entities": [], "relations": []}),
                    tokens_used=25,
                    model="mock-llm",
                )
            self._extracted_once = True
            return LlmResponse(
                text=json.dumps(_stage2_graph_payload(cid)),
                tokens_used=400,
                model="mock-llm",
            )
        self.prose_calls += 1
        prose = (
            "Durant la Guerre des Braises, Sunblade a défendu Amber Citadel "
            "pour le compte du Solar Concord avant la signature du Treaty of Glass."
        )
        return LlmResponse(text=prose, tokens_used=80, model="mock-llm")


def _stage2_graph_payload(cid: str) -> dict[str, Any]:
    return {
        "entities": [
            {
                "name": "Fall of Eclipse",
                "type": "event",
                "attributes": {"era": "First Age", "date": "Year 102", "order": 1},
                "facts": [
                    {
                        "statement": "Shattered the outer ring of Aethelgard.",
                        "source_id": cid,
                        "arc": "War of Embers",
                    }
                ],
            },
            {
                "name": "Siege of Amber",
                "type": "event",
                "attributes": {"era": "First Age", "date": "Year 102", "order": 1},
                "facts": [
                    {
                        "statement": "Fought simultaneously with the Fall of Eclipse.",
                        "source_id": cid,
                        "arc": "War of Embers",
                    }
                ],
            },
            {
                "name": "Treaty of Glass",
                "type": "event",
                "attributes": {"era": "Second Age", "date": "Year 108", "order": 2},
                "facts": [
                    {
                        "statement": (
                            "Ended the War of Embers and founded the Triarchy."
                        ),
                        "source_id": cid,
                        "arc": "War of Embers",
                    }
                ],
            },
            {
                "name": "War of Embers",
                "type": "arc",
                "attributes": {"arc_kind": "Arc principal"},
                "facts": [
                    {
                        "statement": "Central conflict opposing Concord and Synod.",
                        "source_id": cid,
                        "arc": "War of Embers",
                    }
                ],
            },
            {
                "name": "Pact of Cinders",
                "type": "arc",
                "attributes": {"arc_kind": "Sous-arc secondaire"},
                "facts": [
                    {
                        "statement": "Secret diplomatic sub-arc leading to the truce.",
                        "source_id": cid,
                        "arc": "War of Embers",
                    }
                ],
            },
            {
                "name": "Archon Solis",
                "type": "character",
                "aliases": ["Sunblade"],
                "attributes": {
                    "status": "Active",
                    "psychology": "Stoic strategist haunted by the ring's fall.",
                    "motivations": "Preserve harmonic stability across Aethelgard.",
                    "evolution": "From front-line commander to reluctant diplomat.",
                    "major_actions": ["Forged the Aether shield over Amber Citadel"],
                    "minor_actions": ["Archived pre-collapse star charts"],
                },
                "facts": [
                    {
                        "statement": "Led the defense of Amber Citadel.",
                        "source_id": cid,
                        "arc": "War of Embers",
                    }
                ],
            },
            {
                "name": "Solar Concord",
                "type": "faction",
                "attributes": {
                    "ideology": "Harmonic stewardship",
                    "philosophy": "Balance between science and oath",
                    "objectives": "Safeguard the Aether Resonance",
                },
                "facts": [
                    {
                        "statement": "Guards the inner sanctuaries of Aethelgard.",
                        "source_id": cid,
                        "arc": "War of Embers",
                    }
                ],
            },
            {
                "name": "Obsidian Synod",
                "type": "faction",
                "attributes": {
                    "ideology": "Unrestricted extraction",
                    "philosophy": "Power through dominion",
                    "objectives": "Seize all Vaelith reserves",
                },
                "facts": [
                    {
                        "statement": "Contested the Solar Concord during the war.",
                        "source_id": cid,
                        "arc": "War of Embers",
                    }
                ],
            },
            {
                "name": "Triarchy of Glass",
                "type": "polity",
                "attributes": {
                    "regime_type": "Constitutional tri-council",
                    "origins": "Born from the Treaty of Glass in Year 108",
                    "current_state": "Fragile coalition under Synod pressure",
                    "power_balance": "Shared veto between Concord, Synod and Guilds",
                },
                "facts": [
                    {
                        "statement": "Governs post-war Aethelgard.",
                        "source_id": cid,
                        "arc": "War of Embers",
                    }
                ],
            },
            {
                "name": "Aether Resonance",
                "type": "concept",
                "attributes": {
                    "category": "Physique quantique fictive",
                    "reality_status": "Fictif",
                    "narrative_role": "Source d'énergie et enjeu géopolitique central",
                },
                "facts": [
                    {
                        "statement": "Binds the shattered segments of the ring-world.",
                        "source_id": cid,
                        "arc": "War of Embers",
                    }
                ],
            },
            {
                "name": "Vaelith",
                "type": "lexicon",
                "attributes": {
                    "definition": (
                        "Cristal d'éther condensé servant de monnaie et de sceau."
                    ),
                    "usage_context": "Traités diplomatiques et rituels de serment.",
                },
                "facts": [
                    {
                        "statement": (
                            "Used as binding oath-stone in the Treaty of Glass."
                        ),
                        "source_id": cid,
                        "arc": "War of Embers",
                    }
                ],
            },
            {
                "name": "Amber Citadel",
                "type": "location",
                "facts": [
                    {
                        "statement": "Fortified capital perched on the Sunward Spire.",
                        "source_id": cid,
                        "arc": "War of Embers",
                    }
                ],
            },
        ],
        "relations": [
            {
                "source": "Fall of Eclipse",
                "target": "Treaty of Glass",
                "type": "TRIGGERS",
                "arc": "War of Embers",
                "evolution": "Direct catalyst",
                "source_id": cid,
            },
            {
                "source": "Fall of Eclipse",
                "target": "Siege of Amber",
                "type": "SIMULTANEOUS_WITH",
                "arc": "War of Embers",
                "evolution": "Twin fronts",
                "source_id": cid,
            },
            {
                "source": "Fall of Eclipse",
                "target": "Archon Solis",
                "type": "INVOLVES_ACTOR",
                "arc": "War of Embers",
                "evolution": "Defender",
                "source_id": cid,
            },
            {
                "source": "Fall of Eclipse",
                "target": "Solar Concord",
                "type": "INVOLVES_FACTION",
                "arc": "War of Embers",
                "evolution": "Belligerent",
                "source_id": cid,
            },
            {
                "source": "Fall of Eclipse",
                "target": "War of Embers",
                "type": "PART_OF_ARC",
                "arc": "War of Embers",
                "evolution": "Opening battle",
                "source_id": cid,
            },
            {
                "source": "Pact of Cinders",
                "target": "War of Embers",
                "type": "SUB_ARC_OF",
                "arc": "War of Embers",
                "evolution": "Diplomatic sub-plot",
                "source_id": cid,
            },
            {
                "source": "Archon Solis",
                "target": "Solar Concord",
                "type": "LEADS",
                "arc": "War of Embers",
                "evolution": "Named Grand Archon",
                "source_id": cid,
            },
            {
                "source": "Solar Concord",
                "target": "Obsidian Synod",
                "type": "OPPOSES",
                "arc": "War of Embers",
                "evolution": "Open war to cold truce",
                "source_id": cid,
            },
            {
                "source": "Triarchy of Glass",
                "target": "Amber Citadel",
                "type": "GOVERNS",
                "arc": "War of Embers",
                "evolution": "Seat of the council",
                "source_id": cid,
            },
            {
                "source": "Vaelith",
                "target": "Aether Resonance",
                "type": "EXPLAINS",
                "arc": "War of Embers",
                "evolution": "Material manifestation",
                "source_id": cid,
            },
        ],
    }


def test_strict_universality_zero_hardcoded_universe_in_v1_codebase() -> None:
    v1_root = Path(__file__).resolve().parents[2] / "warframe_lore" / "v1"
    assert not (v1_root / "scraper" / "warframe_seeds.py").exists()
    assert not (v1_root / "configs" / "warframe_kim.yaml").exists()
    forbidden = re.compile(
        r"tennocon|kinemantik|sainan/warframe|/lotus/|origin\.warframe\.com",
        re.IGNORECASE,
    )
    for path in v1_root.rglob("*"):
        if not path.is_file() or path.suffix not in {".py", ".yaml", ".yml"}:
            continue
        if any(part in {"data", "build", "__pycache__"} for part in path.parts):
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        assert not forbidden.search(text), f"Universe leak in {path}"


def test_github_repo_connector_token_mirror_and_incremental_sha(
    tmp_path: Path, monkeypatch: Any
) -> None:
    monkeypatch.setenv("GITHUB_TOKEN", "ghp_test_secret_token")
    http = FictionalUniverseHttpMock()
    manifest = tmp_path / "gh_manifest.json"
    ctx = ConnectorContext(
        client=http,
        limits={"max_pages_per_source": 10, "github_manifest_path": str(manifest)},
    )
    conn = GithubRepoConnector()
    source = {
        "kind": "github",
        "location": "https://github.com/helion/aethelgard-codex/tree/main/lore",
        "mirror_url_template": "https://raw.githubusercontent.com/{repo}/{ref}/{path}",
    }
    assert conn.can_handle(source, ctx)
    first_pages = conn.collect(source, ctx)
    assert len(first_pages) == 2
    assert any(
        h.get("Authorization") == "Bearer ghp_test_secret_token"
        for _, h in http.calls
    )
    assert all(p.metadata.get("sha") for p in first_pages)
    # Second incremental pass: unchanged shas are skipped
    second_pages = conn.collect(source, ctx)
    assert second_pages == []


def test_end_to_end_universal_pipeline_all_4_stages_and_7_plus_1_deliverables(
    tmp_path: Path,
) -> None:
    http = FictionalUniverseHttpMock()
    llm = FictionalUniverseLlmMock()
    work_dir = tmp_path / "work"
    vault_dir = tmp_path / "vault"
    req = UniversalPipelineRequest(
        universe_name="Aethelgard",
        work_dir=work_dir,
        vault_dir=vault_dir,
        auto_discover=False,
        seed_urls=[
            "https://en.wikipedia.org/wiki/Aethelgard",
            "https://aethelgard.fandom.com/wiki/Archon_Solis",
            "https://www.aethelgard.example/lore",
            "https://github.com/helion/aethelgard-codex",
        ],
        batch_size=8,
        hybrid_prose=True,
    )
    res = run_universal_pipeline(req, http_client=http, llm=llm)

    # Stage 1 checks: all 4 source adapters contributed + infobox kept + source_id
    assert res.collected_documents >= 5
    stream_file = res.export_dir / "exports_bruts" / "corpus_stream_rag.jsonl"
    assert stream_file.is_file()
    raw_docs = [
        json.loads(line)
        for line in stream_file.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert all(doc.get("sourceId") and doc.get("url") for doc in raw_docs)
    # Infobox attributes preserved in MediaWiki conversion (without "Infobox" noise)
    solis_doc = next(d for d in raw_docs if "Archon Solis" in str(d.get("title")))
    assert "**affiliation** : Solar Concord" in solis_doc["content_markdown"]

    # Stage 2 checks: entities consolidated across all 8 types + relations
    assert len(res.graph.entities) == 12
    assert len(res.graph.relations) >= 10
    assert llm.extraction_calls >= 1
    assert llm.prose_calls >= 1

    # Stage 4 checks: all 7 mandatory deliverables + 08_Lieux exist and are rich
    expected_folders = (
        "01_Chronologie",
        "02_Histoire_et_Arcs",
        "03_Personnages",
        "04_Factions",
        "05_Systeme_Politique",
        "06_Concepts",
        "07_Lexique",
        "08_Lieux",
    )
    for folder in expected_folders:
        idx_path = vault_dir / folder / "_Index.md"
        assert idx_path.is_file(), f"Missing {idx_path}"

    # 1. Chronology: causal ordering (Fall of Eclipse before Treaty of Glass) + canvas
    chrono_idx = (vault_dir / "01_Chronologie" / "_Index.md").read_text("utf-8")
    assert chrono_idx.index("[[Fall of Eclipse]]") < chrono_idx.index(
        "[[Treaty of Glass]]"
    )
    assert "```mermaid" in chrono_idx
    chrono_canvas = json.loads(
        (vault_dir / "01_Chronologie" / "chronologie.canvas").read_text("utf-8")
    )
    assert len(chrono_canvas["nodes"]) == 3
    assert len(chrono_canvas["edges"]) >= 1
    fall_note = (vault_dir / "01_Chronologie" / "fall-of-eclipse.md").read_text("utf-8")
    assert "[[Treaty of Glass]]" in fall_note
    assert "[[Siege of Amber]]" in fall_note
    assert "[[Archon Solis]]" in fall_note
    assert "[[Solar Concord]]" in fall_note

    # 2. History & Arcs: macro overview + main arc + sub-arc
    global_hist = (
        vault_dir / "02_Histoire_et_Arcs" / "00_Vue_Globale.md"
    ).read_text("utf-8")
    assert "Histoire globale de l'Univers" in global_hist
    war_arc = (
        vault_dir / "02_Histoire_et_Arcs" / "war-of-embers.md"
    ).read_text("utf-8")
    assert "[[Pact of Cinders]]" in war_arc

    # 3. Characters: biography, psychology, major/minor actions, Who-is-Who, autolink
    solis_raw = (vault_dir / "03_Personnages" / "archon-solis.md").read_text("utf-8")
    fm, solis_body = parse_frontmatter(solis_raw)
    assert fm["type"] == "character"
    assert "Sunblade" in fm["aliases"]
    assert fm["locked"] is False
    assert "Stoic strategist" in solis_body
    assert "**[Majeure]**" in solis_body
    assert "**[Mineure]**" in solis_body
    assert "| [[Solar Concord]] |" in solis_body
    assert "```mermaid" in solis_body
    assert "> [!cite]- Sources" in solis_body
    # Grounded LLM prose was autolinked deterministically ([[Amber Citadel]])
    assert "[[Amber Citadel]]" in solis_body

    # 4. Polities: ideology-driven factions are promoted to Book V
    concord = (vault_dir / "05_Systeme_Politique" / "solar-concord.md").read_text(
        "utf-8"
    )
    assert "Harmonic stewardship" in concord
    assert "[[Obsidian Synod]]" in concord
    assert "[[Archon Solis]]" in concord

    # 5. Political System: overview + regime note
    pol_ov = (
        vault_dir / "05_Systeme_Politique" / "00_Situation_Politique.md"
    ).read_text("utf-8")
    assert "[[Triarchy of Glass]]" in pol_ov
    assert "[[Solar Concord]]" in pol_ov

    # 6. Concepts: nature + narrative role + alias autolink [[Archon Solis|Sunblade]]
    concept = (vault_dir / "06_Concepts" / "aether-resonance.md").read_text("utf-8")
    assert "Physique quantique fictive" in concept
    assert "[[Archon Solis|Sunblade]]" in concept

    # 7. Lexicon: alphabetical glossary + term definition & cross-links
    lex_idx = (vault_dir / "07_Lexique" / "_Index.md").read_text("utf-8")
    assert "## V" in lex_idx
    assert "Vaelith" in lex_idx
    vaelith = (vault_dir / "07_Lexique" / "vaelith.md").read_text("utf-8")
    assert "[[Aether Resonance]]" in vaelith

    # Incremental sync & locked:true protection on second synthesis pass
    exporter = ObsidianVaultExporter(vault_dir)
    blueprint = load_default_blueprint()
    prose_before = llm.prose_calls
    second = ObsidianSynthesizer(blueprint, exporter, llm=llm).synthesize(res.graph)
    assert second.written == []
    assert llm.prose_calls == prose_before

    locked_text = solis_raw.replace("locked: false", "locked: true") + "\nHuman note.\n"
    exporter.write_note("03_Personnages/archon-solis.md", locked_text)
    third = ObsidianSynthesizer(blueprint, exporter, llm=llm).synthesize(res.graph)
    assert "03_Personnages/archon-solis.md" in third.locked
    assert exporter.read_note("03_Personnages/archon-solis.md") == locked_text


def test_aval_cli_modes_and_stage3_llm_fallback(
    tmp_path: Path, monkeypatch: Any
) -> None:
    import pytest

    from warframe_lore.v1 import aval_cli
    from warframe_lore.v1.synthesizer.domains.llm_writer import (
        build_narrative_context,
        synthesize_grounded_prose,
    )

    with pytest.raises(SystemExit):
        aval_cli.main(["--vault-dir", str(tmp_path / "v0")])

    # Stage 3 fallback on LLM exception or accidental JSON output
    ctx = build_narrative_context(
        "Archon Solis", "Personnages", ["Defended the Amber Citadel"], {"era": "First"}
    )

    class _BrokenLlm:
        def generate(self, _req: LlmRequest) -> LlmResponse:
            raise RuntimeError("LLM offline")

    class _JsonLeakLlm:
        def generate(self, _req: LlmRequest) -> LlmResponse:
            return LlmResponse(text='{"unexpected": true}', tokens_used=5, model="m")

    assert "Defended the Amber Citadel." in synthesize_grounded_prose(_BrokenLlm(), ctx)
    assert "Defended the Amber Citadel." in synthesize_grounded_prose(
        _JsonLeakLlm(), ctx
    )

    # CLI --export-dir mode with mocked LLM adapter
    export_dir = tmp_path / "run-cli"
    raw_dir = export_dir / "exports_bruts"
    raw_dir.mkdir(parents=True)
    doc = {
        "id": "doc-cli-1",
        "title": "Aethelgard",
        "sourceId": "src-cli",
        "url": "https://example.org/aethelgard",
        "content": "Archon Solis founded the Solar Concord.",
    }
    (raw_dir / "corpus_stream_rag.jsonl").write_text(
        json.dumps(doc) + "\n", encoding="utf-8"
    )
    llm_mock = FictionalUniverseLlmMock()
    monkeypatch.setattr(aval_cli, "OpenAiCompatLlmAdapter", lambda *_a, **_k: llm_mock)
    rc = aval_cli.main(
        [
            "--export-dir",
            str(export_dir),
            "--store-dir",
            str(tmp_path / "store"),
            "--vault-dir",
            str(tmp_path / "vault_cli"),
            "--model",
            "mock-llm",
            "--deterministic-prose",
        ]
    )
    assert rc == 0
    assert (tmp_path / "vault_cli" / "01_Chronologie" / "_Index.md").is_file()
    assert (tmp_path / "vault_cli" / "07_Lexique" / "_Index.md").is_file()


def test_ui_dialogs_github_kind_and_edge_cases(
    tmp_path: Path, monkeypatch: Any
) -> None:
    import os

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from warframe_lore.v1.scraper.UI.dialogs import ai_synthesis_dialog as ai_dlg_mod
    from warframe_lore.v1.scraper.UI.dialogs.add_source_dialog import AddSourceDialog
    from warframe_lore.v1.scraper.UI.dialogs.capabilities_dialog import (
        CapabilitiesDialog,
    )

    app = QApplication.instance() or QApplication([])

    add_dlg = AddSourceDialog(None, mode="source")
    add_dlg._submit()
    assert add_dlg.result_payload is None
    assert not add_dlg.error_label.isHidden()

    add_dlg.location_input.setText("https://github.com/helion/aethelgard-codex")
    assert add_dlg.kind_combo.currentData() == "github"
    assert not add_dlg.categories_input.isEnabled()

    add_dlg.location_input.setText("https://aethelgard.fandom.com/wiki/Lore")
    assert add_dlg.kind_combo.currentData() == "wiki"
    assert add_dlg.categories_input.isEnabled()
    add_dlg.categories_input.setText("Lore, Characters")
    add_dlg._submit()
    assert add_dlg.result_payload is not None
    assert add_dlg.result_payload["categories"] == ["Lore", "Characters"]
    add_dlg.deleteLater()

    caps_dlg = CapabilitiesDialog(None, {})
    assert caps_dlg.width() >= 600
    caps_dlg._save()
    assert caps_dlg.result_capabilities is not None
    caps_dlg.deleteLater()

    def _boom(*_a: Any, **_k: Any) -> list[str]:
        raise ConnectionError("offline")

    monkeypatch.setattr(ai_dlg_mod, "probe_llm_models", _boom)
    synth_dlg = ai_dlg_mod.AiSynthesisDialog(None, tmp_path / "run-1")
    synth_dlg._probe()
    assert "injoignable" in synth_dlg.status_label.text()
    synth_dlg.deleteLater()
    app.processEvents()


def test_llama_server_qwen3_quirks_loopback_fallback_and_total_failure(
    tmp_path: Path, monkeypatch: Any
) -> None:
    import pytest

    from warframe_lore.v1.graph_engine.documents import SourceChunk
    from warframe_lore.v1.graph_engine.engine import GraphEngine
    from warframe_lore.v1.graph_engine.extraction import group_context_batches
    from warframe_lore.v1.graph_engine.json_store import JsonGraphStore
    from warframe_lore.v1.graph_engine.parsing import parse_extraction
    from warframe_lore.v1.scraper.adapters.outbound.llm import endpoint_probe
    from warframe_lore.v1.scraper.adapters.outbound.llm.openai_compat import (
        LlmBudget,
        OpenAiCompatLlmAdapter,
    )
    from warframe_lore.v1.scraper.UI.views.data.actions import load_llm_preferences

    # 1. Endpoint normalization & LAN IP -> 127.0.0.1:8080 automatic loopback fallback
    assert (
        endpoint_probe.normalize_openai_endpoint("127.0.0.1:8080")
        == "http://127.0.0.1:8080/v1"
    )
    assert (
        endpoint_probe.normalize_openai_endpoint(
            "http://127.0.0.1:8080/v1/chat/completions"
        )
        == "http://127.0.0.1:8080/v1"
    )

    class _FakeProbeResp:
        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict[str, Any]:
            return {"data": [{"id": "Qwen3-8B-Q5_K_M.gguf"}]}

    def _fake_get(url: str, **_kw: Any) -> _FakeProbeResp:
        if "10.33.21.185" in url:
            raise ConnectionError("WinError 10061: Connection refused")
        if "127.0.0.1:8080/v1/models" in url:
            return _FakeProbeResp()
        raise ConnectionError("closed")

    monkeypatch.setattr(endpoint_probe.requests, "get", _fake_get)
    resolved_url, models, origin = endpoint_probe.discover_reachable_endpoint(
        "http://10.33.21.185:8080/v1"
    )
    assert resolved_url == "http://127.0.0.1:8080/v1"
    assert models == ["Qwen3-8B-Q5_K_M.gguf"]
    assert "127.0.0.1:8080" in origin

    # 2. Unlimited budget (0), json_mode fallback on HTTP 400, failed_calls tracking
    post_calls: list[dict[str, Any]] = []

    class _FakeCompletionResp:
        def __init__(self, status: int, body: dict[str, Any]) -> None:
            self.status_code = status
            self._body = body
            self.text = json.dumps(body)

        def json(self) -> dict[str, Any]:
            return self._body

    class _LlamaServerHttp:
        def post(self, url: str, *, json: dict[str, Any], **_kw: Any) -> Any:
            post_calls.append({"url": url, "json": json})
            if "response_format" in json:
                return _FakeCompletionResp(400, {"error": "unsupported"})
            return _FakeCompletionResp(
                200,
                {
                    "choices": [
                        {
                            "message": {
                                "content": (
                                    "<think>\n\n</think>\n"
                                    '{"entities":[{"name":"Solis","type":"Character",'
                                    '"facts":["Leads Concord"]}],'
                                    '"relations":[]}\nNote: done.'
                                )
                            }
                        }
                    ],
                    "usage": {"total_tokens": 64},
                },
            )

    adapter = OpenAiCompatLlmAdapter(
        LlmBudget(
            enabled=True,
            endpoint="127.0.0.1:8080",
            model="Qwen3-8B-Q5_K_M.gguf",
            max_calls=0,
            max_tokens=0,
        ),
        http_client=_LlamaServerHttp(),
    )
    resp = adapter.generate(LlmRequest(prompt="test", max_tokens=512, json_mode=True))
    assert adapter.calls == 1
    assert adapter.failed_calls == 0
    assert len(post_calls) == 2
    assert post_calls[0]["url"] == "http://127.0.0.1:8080/v1/chat/completions"

    # 3. Qwen3 <think> + mixed-case type + trailing text parse cleanly
    bp = load_default_blueprint()
    chunk = SourceChunk(
        chunk_id="c-1",
        document_id="d-1",
        source_id="s-1",
        url="https://example.org/solis",
        text="Solis leads Concord.",
    )
    batch = parse_extraction(resp.text, bp, [chunk])
    assert len(batch.entities) == 1
    assert batch.entities[0].entity_type == "character"
    assert batch.entities[0].facts[0].statement == "Leads Concord"

    # 4. Context-safe batching splits oversized chunks to respect -c 8192
    big_chunks = [
        SourceChunk(
            chunk_id=f"b-{i}",
            document_id="d",
            source_id="s",
            url="https://example.org",
            text="x" * 3500,
        )
        for i in range(3)
    ]
    assert len(group_context_batches(big_chunks, batch_size=4, max_chars=6000)) == 3

    # 5. Total LLM failure raises RuntimeError instead of writing 0-entity empty vault
    class _DeadHttp:
        def post(self, *_a: Any, **_k: Any) -> Any:
            raise ConnectionError("WinError 10061: Connection refused")

    dead_llm = OpenAiCompatLlmAdapter(
        LlmBudget(
            enabled=True,
            endpoint="http://10.33.21.185:8080/v1",
            model="Qwen3-8B-Q5_K_M.gguf",
            max_calls=20,
            max_tokens=8192,
        ),
        http_client=_DeadHttp(),
    )
    run_dir = tmp_path / "dead_run"
    run_dir.mkdir()
    (run_dir / "chunks.jsonl").write_text(
        json.dumps(
            {
                "chunk_id": "d1::0",
                "source_id": "s1",
                "url": "https://example.org",
                "text": "Lore text.",
            }
        )
        + "\n",
        encoding="utf-8",
    )
    with pytest.raises(RuntimeError, match="Échec complet"):
        GraphEngine(bp, dead_llm, JsonGraphStore(tmp_path / "dead_store")).run(run_dir)
    assert dead_llm.calls == 0
    assert dead_llm.failed_calls == 1

    # 6. load_llm_preferences never inherits tiny max_calls=20 from legacy graph_rag
    fake_ws = type(
        "FakeWs",
        (),
        {
            "capabilities_for": lambda _self, _uid: {
                "graph_rag": {
                    "endpoint": "http://127.0.0.1:8080/v1",
                    "model": "Qwen3-8B-Q5_K_M.gguf",
                    "max_calls": 20,
                    "max_tokens": 2048,
                }
            }
        },
    )()
    prefs = load_llm_preferences(fake_ws, "u1")
    assert prefs["max_calls"] == 50
    assert prefs["max_tokens"] == 0
    assert prefs["batch_size"] == 6

    # 7. Short C0..Cn provenance refs + truncated-JSON salvage + queue inspector
    from threading import Event

    from warframe_lore.v1.graph_engine.json_salvage import salvage_truncated_json
    from warframe_lore.v1.scraper.UI.views.data.ai_pipeline import inspect_run_queue

    cut_json = (
        '{"entities":[{"name":"Archon Solis","type":"character",'
        '"facts":[{"statement":"Commands the Citadel","source_id":"C0"}]},'
        '{"name":"CutEntity","type":"char'
    )
    salvaged = salvage_truncated_json(cut_json)
    assert len(salvaged["entities"]) == 1
    parsed_cut = parse_extraction(cut_json, bp, [chunk])
    assert len(parsed_cut.entities) == 1
    assert parsed_cut.entities[0].facts[0].source_id == "c-1"

    total_q, done_q, rem_b = inspect_run_queue(run_dir, batch_size=6)
    assert (total_q, done_q, rem_b) == (1, 0, 1)

    stopped = Event()
    stopped.set()
    partial = GraphEngine(bp, dead_llm, JsonGraphStore(tmp_path / "stop_store")).run(
        run_dir, stop_event=stopped
    )
    assert len(partial.entities) == 0


def test_triage_pipe_extraction_chunk_disambiguation_and_batched_prose(
    tmp_path: Path,
) -> None:
    """Verify universal corpus triage, pipe E|/R| parser, and batched Stage-3 prose."""
    from warframe_lore.v1.blueprint import load_default_blueprint
    from warframe_lore.v1.graph_engine.documents import SourceChunk, load_chunks
    from warframe_lore.v1.graph_engine.engine import GraphEngine
    from warframe_lore.v1.graph_engine.json_store import JsonGraphStore
    from warframe_lore.v1.graph_engine.parsing import parse_extraction
    from warframe_lore.v1.graph_engine.triage import triage_and_compact_chunks
    from warframe_lore.v1.scraper.ports.outbound.llm import LlmResponse
    from warframe_lore.v1.synthesizer.domains.llm_writer import (
        build_narrative_context,
        prefetch_batched_narratives,
    )

    # 1. Duplicate legacy chunk_ids across distinct URLs are disambiguated on load
    dup_run = tmp_path / "dup_run"
    dup_run.mkdir()
    lines = [
        {
            "chunk_id": "doc-cat::0",
            "source_id": "s1",
            "url": "https://wiki.example.org/w/Alpha",
            "text": "Alpha founded the Solar Order during the Eclipse.",
        },
        {
            "chunk_id": "doc-cat::0",
            "source_id": "s1",
            "url": "https://wiki.example.org/w/Beta",
            "text": "Beta commanded the Lunar Fleet across the Outer Rim.",
        },
    ]
    (dup_run / "chunks.jsonl").write_text(
        "\n".join(json.dumps(row) for row in lines) + "\n", encoding="utf-8"
    )
    loaded = load_chunks(dup_run)
    assert len(loaded) == 2
    assert loaded[0].chunk_id != loaded[1].chunk_id

    # 2. Large corpus triage drops EULA/lockfile/drop-tables and deduplicates mirrors
    bulk: list[SourceChunk] = [
        SourceChunk(
            chunk_id="noise-eula::0",
            document_id="d-eula",
            source_id="s-web",
            url="https://example.org/en/eula",
            text="End User License Agreement terms and conditions. " * 10,
        ),
        SourceChunk(
            chunk_id="noise-drops::0",
            document_id="d-drops",
            source_id="s-web",
            url="https://cdn.example.org/droptable.html",
            text="\n".join(f"Item {i} 12.50% Rare" for i in range(15)),
        ),
        SourceChunk(
            chunk_id="mirror-a::0",
            document_id="d-ma",
            source_id="s-w1",
            url="https://wiki.example.org/w/Solar_Order",
            text="The Solar Order is an ancient priesthood guarding the Vaults. " * 4,
        ),
        SourceChunk(
            chunk_id="mirror-b::0",
            document_id="d-mb",
            source_id="s-w2",
            url="https://example.fandom.com/wiki/Solar_Order",
            text="The Solar Order is an ancient priesthood guarding the Vaults. " * 4,
        ),
    ]
    for i in range(65):
        bulk.append(
            SourceChunk(
                chunk_id=f"lore-{i}::0",
                document_id=f"d-{i}",
                source_id="s-w1",
                url=f"https://wiki.example.org/w/Hero_{i}",
                text=f"Hero {i} fought bravely during the Great Eclipse campaign. " * 4,
            )
        )
    triaged = triage_and_compact_chunks(bulk)
    kept_ids = {d.chunk_id for d in triaged.digests}
    assert "noise-eula::0" not in kept_ids
    assert "noise-drops::0" not in kept_ids
    assert ("mirror-a::0" in kept_ids) ^ ("mirror-b::0" in kept_ids)
    mirror_winner = "mirror-a::0" if "mirror-a::0" in kept_ids else "mirror-b::0"
    assert set(triaged.represented_ids[mirror_winner]) == {"mirror-a::0", "mirror-b::0"}

    # 3. Compact pipe E|/R| extraction + universal type/relation synonyms
    bp = load_default_blueprint()
    pipe_out = (
        "E|Solar Empire|empire|Imperium|First Age|C0|"
        "Ruled the inner worlds before the Collapse.|regime_type=Autocracy\n"
        "E|Archon Solis|hero|Sunblade|First Age|C1|"
        "Commanded the defense of the Citadel.|psychology=Stoic\n"
        "R|Archon Solis|ENEMY_OF|Solar Empire|First Age|C1|Rebelled after the siege\n"
        "R|C0|OPPOSES|Solar Empire|First Age|C0|Ignored invalid C0 endpoint\n"
    )
    batch = parse_extraction(pipe_out, bp, loaded)
    by_name = {e.name: e for e in batch.entities}
    assert by_name["Solar Empire"].entity_type == "polity"
    assert by_name["Archon Solis"].entity_type == "character"
    assert len(batch.relations) == 1
    assert batch.relations[0].relation_type == "OPPOSES"
    assert batch.relations[0].source_ids == [loaded[1].chunk_id]

    # 4. Batched Stage-3 prose synthesis parses [N0]/[N1] tags in parallel
    class _BatchProseMock:
        def generate(self, req: LlmRequest) -> LlmResponse:
            assert "[N0]" in req.prompt and "[N1]" in req.prompt
            return LlmResponse(
                text="[N0] Biographie encyclopédique d'Alpha.\n[N1] Histoire de Beta.",
                tokens_used=40,
                model="mock",
            )

    items = [
        ("a.md", build_narrative_context("Alpha", "Personnages", ["Fondateur"])),
        ("b.md", build_narrative_context("Beta", "Personnages", ["Amiral"])),
    ]
    prefetched = prefetch_batched_narratives(items, _BatchProseMock(), max_workers=2)
    assert prefetched["a.md"] == "Biographie encyclopédique d'Alpha."
    assert prefetched["b.md"] == "Histoire de Beta."

    # 5. Large-corpus incremental GraphEngine run makes 0 LLM calls on second pass
    big_run = tmp_path / "big_run"
    big_run.mkdir()
    (big_run / "chunks.jsonl").write_text(
        "\n".join(
            json.dumps(
                {
                    "chunk_id": c.chunk_id,
                    "source_id": c.source_id,
                    "url": c.url,
                    "text": c.text,
                }
            )
            for c in bulk
        )
        + "\n",
        encoding="utf-8",
    )

    class _CountingPipeLlm:
        calls = 0

        def generate(self, _req: Any) -> LlmResponse:
            self.calls += 1
            return LlmResponse(
                text="E|Solar Order|faction|-|First Age|C0|Guards the Vaults.|-\n",
                tokens_used=20,
                model="mock",
            )

    pipe_llm = _CountingPipeLlm()
    big_store = JsonGraphStore(tmp_path / "big_store")
    GraphEngine(bp, pipe_llm, big_store, batch_size=20).run(big_run)
    first_pass_calls = pipe_llm.calls
    assert first_pass_calls >= 1
    GraphEngine(bp, pipe_llm, big_store, batch_size=20).run(big_run)
    assert pipe_llm.calls == first_pass_calls
