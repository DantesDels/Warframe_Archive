"""Contract tests for out-of-lore filtering, mojibake repair, variants and arcs."""

from __future__ import annotations

from pathlib import Path

from warframe_lore.v1.blueprint import load_default_blueprint
from warframe_lore.v1.graph_engine.analysis import analyze
from warframe_lore.v1.graph_engine.consolidation import consolidate
from warframe_lore.v1.graph_engine.models import (
    Entity,
    ExtractedBatch,
    Fact,
    Relation,
    SourceExcerpt,
)
from warframe_lore.v1.graph_engine.triage.filters import (
    is_noise_document,
    noise_policy_from_blueprint,
)
from warframe_lore.v1.modalities.archive_store import RawArchiveStore
from warframe_lore.v1.modalities.doc_identity import (
    disambiguate_generic_title,
    stable_document_id,
)
from warframe_lore.v1.modalities.retriever import RawArchiveRetriever
from warframe_lore.v1.scraper.collect.wikitext.sanitize import sanitize_wikitext
from warframe_lore.v1.scraper.discovery.models import Candidate
from warframe_lore.v1.scraper.discovery.service import discover
from warframe_lore.v1.scraper.ports.outbound.sources import CollectedPage
from warframe_lore.v1.scraper.slugs import repair_mojibake
from warframe_lore.v1.scraper.UI.runtime.rag_chunks import iter_doc_chunks
from warframe_lore.v1.scraper.use_cases.pipeline.base import (
    PipelineContext,
    PipelineItem,
)
from warframe_lore.v1.scraper.use_cases.pipeline.default import default_pipeline
from warframe_lore.v1.synthesizer.citations import sources_callout
from warframe_lore.v1.synthesizer.notes_meso import _chapter_title
from warframe_lore.v1.synthesizer.planning import build_plans


def test_rejects_guides_irl_promos_account_stats_and_tool_repos(
    tmp_path: Path,
) -> None:
    bp = load_default_blueprint()
    pol = noise_policy_from_blueprint(bp)

    noisy_samples = [
        ("Quick Start Guide", "https://aether.example/en/quick-start", "How to play."),
        (
            "Multiplayer Guide",
            "https://aether.example/guides/coop",
            "Matchmaking setup.",
        ),
        ("Account & 2FA", "https://aether.example/account/2fa", "Two-factor security."),
        ("Navigation", "https://aether.example/ui/nav", "HUD menu controls."),
        (
            "Cosplay Contest & Community Calendar",
            "https://aether.example/news/cosplay",
            "Prizes!",
        ),
        (
            "Convention Panel & Autographs",
            "https://aether.example/convention",
            "Catering & shop.",
        ),
        (
            "Mustache Charity Drive",
            "https://aether.example/charity/mustache",
            "Donate today.",
        ),
        (
            "Streaming & Music Policy",
            "https://aether.example/legal/music-policy",
            "Rights.",
        ),
        (
            "Original Soundtrack",
            "https://aether.example/media/ost",
            "Tracklist: 1. Dawn.",
        ),
        (
            "aether-trading-tool/README.md",
            "https://github.com/dev/tool/blob/main/README.md",
            "CLI.",
        ),
        (
            ".vscode/launch.json",
            "https://github.com/dev/tool/blob/main/.vscode/launch.json",
            "{}",
        ),
        (
            "package-lock.json",
            "https://github.com/dev/tool/blob/main/package-lock.json",
            "{}",
        ),
        (
            "Vanguard Unit",
            "https://wiki.aether.example/wiki/Vanguard_Unit",
            (
                "Health: 300\nShield: 150\nArmor: 225\n"
                "Energy: 100\nPlay Style: Tank\nAbilities: Dash"
            ),
        ),
    ]
    for title, url, body in noisy_samples:
        assert is_noise_document(title, url, body, policy=pol), (
            f"Expected noise: {title}"
        )

    # Genuine narrative lore passes both noise policy and collection pipeline.
    lore_body = (
        "The Eclipse Rebellion shattered the High Senate after Empress Lyra's exile "
        "across the Outer Rim, igniting three centuries of civil war."
    )
    assert not is_noise_document(
        "Eclipse Rebellion",
        "https://wiki.aether.example/wiki/Eclipse_Rebellion",
        lore_body,
        policy=pol,
    )

    ctx = PipelineContext(source={"id": "s1"}, universe_id="u1", settings={})
    items = [
        PipelineItem(
            page=CollectedPage(
                "Quick Start Guide",
                "https://aether.example/quick-start",
                "Click play to start.",
            )
        ),
        PipelineItem(
            page=CollectedPage(
                "README.md",
                "https://github.com/org/tool/blob/main/README.md",
                "Trading helper tool.",
            )
        ),
        PipelineItem(
            page=CollectedPage(
                "Eclipse Rebellion",
                "https://wiki.aether.example/wiki/Eclipse_Rebellion",
                lore_body,
            )
        ),
    ]
    accepted = default_pipeline().run(items, ctx)
    assert [it.page.title for it in accepted] == ["Eclipse Rebellion"]

    # Discovery also drops tool/account/IRL noise candidates.
    class _StubProvider:
        def search(self, *_a: object, **_kw: object) -> list[Candidate]:
            return [
                Candidate(
                    "n1",
                    "u1",
                    "website",
                    "https://aether.example/account/2fa",
                    "Aether 2FA Account",
                    0.9,
                    "m",
                ),
                Candidate(
                    "n2",
                    "u1",
                    "github",
                    "https://github.com/x/aether/blob/main/package-lock.json",
                    "Aether package-lock.json",
                    0.9,
                    "m",
                ),
                Candidate(
                    "ok",
                    "u1",
                    "website",
                    "https://aether.example/lore/eclipse",
                    "Aether Eclipse Lore",
                    0.9,
                    "m",
                ),
            ]

    found = discover({"id": "u1", "name": "Aether"}, 20, provider=_StubProvider())
    assert [c.id for c in found] == ["ok"]

    # RawArchiveStore rejects noise and deduplicates colliding raw document IDs.
    store = RawArchiveStore(tmp_path)
    store.add_document(
        {
            "id": "dup",
            "title": "Aether",
            "url": "https://aether.example/en/quests/awakening",
            "content": lore_body,
        },
        policy=pol,
    )
    store.add_document(
        {
            "id": "dup",
            "title": "Aether",
            "url": "https://aether.example/en/quests/exile",
            "content": lore_body,
        },
        policy=pol,
    )
    store.add_document(
        {
            "id": "bad",
            "title": "Multiplayer Guide",
            "url": "https://aether.example/guides/mp",
            "content": "Matchmaking guide.",
        },
        policy=pol,
    )
    assert len(store.entries) == 2
    assert store.entries[0].entry_id != store.entries[1].entry_id
    assert "Awakening" in store.entries[0].title
    assert "Exile" in store.entries[1].title


def test_mojibake_repair_markup_sanitization_and_doc_identity() -> None:
    raw = (
        "__forcetoc__\n"
        '<templatestyles src="Box/styles.css" />\n'
        '<div class="lore-box"><u>Lâ€™Empereur dâ€™Ã‰meraude</u> led the fleet '
        "to Outer_Rim|Solaris]] before continuing past Vega]] into exile.</div>\n"
        "== Play Style ==\nRush enemies.\n"
        "== Patch History ==\nHotfix 1.2"
    )
    cleaned = sanitize_wikitext(raw)
    assert "__forcetoc__" not in cleaned.lower()
    assert "<templatestyles" not in cleaned.lower()
    assert "<div" not in cleaned.lower() and "<u>" not in cleaned.lower()
    assert "]]" not in cleaned and "[[" not in cleaned
    assert "L’Empereur d’Émeraude" in cleaned
    assert "to Solaris before continuing past Vega into exile." in cleaned
    assert repair_mojibake("Lâ€™Å“uvre â€” ChapitreÂ 1") == "L’œuvre — Chapitre 1"

    # iter_doc_chunks strips Play Style / Patch History sections automatically.
    chunks = list(iter_doc_chunks({"id": "d1", "content_markdown": raw}))
    joined = "\n".join(txt for txt, _sec in chunks)
    assert "L’Empereur d’Émeraude" in joined
    assert "Rush enemies" not in joined
    assert "Hotfix 1.2" not in joined

    # Stable IDs and generic title disambiguation never collide.
    id_a = stable_document_id(
        "src-1", "https://aether.example/en/quests/awakening", "Aether"
    )
    id_b = stable_document_id(
        "src-1", "https://aether.example/en/quests/exile", "Aether"
    )
    assert id_a != id_b
    assert (
        disambiguate_generic_title(
            "Aether", "https://aether.example/en/quests/the-awakening", "Aether"
        )
        == "Aether — The Awakening"
    )


def test_variant_fusion_blocks_fake_arcs_double_suffix_and_noisy_sources(
    tmp_path: Path,
) -> None:
    bp = load_default_blueprint()

    # 1. Arc title formatter never produces "... Arc (Arc)" or "... (Arc) (Arc)".
    meso_cfg = bp.sections["meso"]
    for raw_label in (
        "Eclipse Rebellion",
        "Eclipse Rebellion Arc",
        "Eclipse Rebellion (Arc)",
        "Eclipse Rebellion Arc (Arc)",
    ):
        assert _chapter_title(raw_label, None, meso_cfg) == "Eclipse Rebellion (Arc)"  # type: ignore[arg-type]

    # 2. Variants merge into canonical base name; noisy entities & sources are purged;
    #    numbered wars remain distinct; fake unit/variant/concept arcs are blocked.
    sources = {
        "lore::0": SourceExcerpt(
            text="Lyra and Kael fought during the Eclipse Rebellion.",
            url="https://wiki.aether.example/wiki/Eclipse_Rebellion",
            source_id="src-lore",
            document_title="Eclipse Rebellion",
        ),
        "noise-readme::0": SourceExcerpt(
            text="CLI tool for automated market orders.",
            url="https://github.com/dev/tool/blob/main/README.md",
            source_id="src-git",
            document_title="README.md",
        ),
        "noise-2fa::0": SourceExcerpt(
            text="Enable Two-Factor Authentication on your account.",
            url="https://aether.example/account/2fa",
            source_id="src-web",
            document_title="Account 2FA",
        ),
    }
    batch = ExtractedBatch(
        chunk_ids=["lore::0", "noise-readme::0", "noise-2fa::0"],
        entities=[
            Entity(
                "e_base",
                "Valen",
                "character",
                facts=[
                    Fact("Valen leads the vanguard.", "lore::0", "Eclipse Rebellion")
                ],
            ),
            Entity(
                "e_var1",
                "Valen Prime",
                "character",
                facts=[
                    Fact(
                        "Elite ceremonial guise of Valen.",
                        "lore::0",
                        "Eclipse Rebellion",
                    ),
                    Fact("Extra fact.", "lore::0", "Eclipse Rebellion"),
                ],
            ),
            Entity(
                "e_var2",
                "Valen Deluxe",
                "concept",
                facts=[Fact("Special edition panoply.", "lore::0")],
            ),
            Entity(
                "e_kael",
                "Kael",
                "character",
                facts=[
                    Fact(
                        "Kael betrayed the Senate.", "lore::0", "Eclipse Rebellion Arc"
                    )
                ],
            ),
            Entity(
                "e_war2",
                "Solar War II",
                "event",
                facts=[Fact("Second interplanetary war.", "lore::0")],
            ),
            Entity(
                "e_war3",
                "Solar War III",
                "event",
                facts=[Fact("Third interplanetary war.", "lore::0")],
            ),
            # Mechanical/concept pair without narrative arc -> never an Arc chapter.
            Entity(
                "e_c1",
                "Aether Reactor",
                "concept",
                facts=[Fact("Core energy matrix.", "lore::0")],
            ),
            Entity(
                "e_c2",
                "Flux Conduit",
                "concept",
                facts=[Fact("Secondary power coupling.", "lore::0")],
            ),
            # Out-of-lore entities from noisy sources or IRL/UI summaries -> dropped.
            Entity(
                "e_irl",
                "Summer Cosplay Contest",
                "event",
                facts=[Fact("Annual cosplay contest and charity stream.", "lore::0")],
            ),
            Entity(
                "e_tool",
                "Market Helper",
                "concept",
                facts=[Fact(" documented in repo.", "noise-readme::0")],
            ),
            Entity(
                "e_2fa",
                "Two-Factor Guard",
                "concept",
                facts=[Fact("Enable 2FA account security.", "noise-2fa::0")],
            ),
        ],
        relations=[
            Relation(
                "e_base",
                "e_kael",
                "OPPOSES",
                "Eclipse Rebellion Arc",
                source_ids=["lore::0", "noise-readme::0"],
            ),
            Relation("e_c1", "e_c2", "RELATED_TO", "", source_ids=["lore::0"]),
        ],
    )
    graph = consolidate([batch], sources, bp)
    graph.analysis = analyze(graph)

    names = {e.name for e in graph.entities.values()}
    # Base form wins over Prime/Deluxe variants; variants become aliases on Valen.
    assert "Valen" in names
    assert "Valen Prime" not in names
    assert "Valen Deluxe" not in names
    valen = next(e for e in graph.entities.values() if e.name == "Valen")
    assert "Valen Prime" in valen.aliases

    # Numbered wars are preserved separately.
    assert "Solar War II" in names and "Solar War III" in names

    # IRL cosplay, tool README entity, and 2FA entity are completely absent.
    assert "Summer Cosplay Contest" not in names
    assert "Market Helper" not in names
    assert "Two-Factor Guard" not in names
    assert "noise-readme::0" not in graph.sources
    assert "noise-2fa::0" not in graph.sources

    plans = build_plans(graph, bp)
    arc_plans = [
        p
        for p in plans
        if p.relative_path.startswith("02_Histoire_et_Arcs/arc-")
        and p.relative_path.endswith(".md")
    ]
    assert len(arc_plans) == 1
    assert "# Eclipse Rebellion (Arc)" in arc_plans[0].body
    assert "Arc (Arc)" not in arc_plans[0].body

    # Sources callout strips any residual noisy chunk references.
    callout = "\n".join(
        sources_callout(
            ["lore::0", "noise-readme::0", "noise-2fa::0"], graph.sources, "Sources"
        )
    )
    assert "Eclipse Rebellion" in callout
    assert "README.md" not in callout
    assert "2FA" not in callout

    # Retriever blocks weapon/stat sheets and foreign /Quotes subpages from narratives.
    store = RawArchiveStore(tmp_path / "arch")
    store.add_document(
        {
            "id": "a-kael-quotes",
            "title": "Kael/Quotes",
            "modality": "primary_archive",
            "url": "https://wiki.aether.example/wiki/Kael/Quotes",
            "content": "Valen stood at the gate while Kael laughed.",
        },
        policy=noise_policy_from_blueprint(bp),
    )
    retriever = RawArchiveRetriever(store, bp)
    leaked = retriever.retrieve_entries(
        ["Valen"],
        modalities=("primary_archive",),
        referenced_sources={"https://wiki.aether.example/wiki/Kael/Quotes"},
        require_subject_match=True,
    )
    assert leaked == []
