"""Regression tests: LLM circuit breaker, cooperative stop and GraphRAG progress.

Covers the stuck-at-95% run: a dead/hung endpoint must not turn the per-chunk
enrichment loop into an unbounded retry storm, and the post-export AI passes
must honor pause/cancel and emit progress events.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from warframe_lore.v1.scraper.adapters.outbound.llm.openai_compat import (
    OpenAiCompatLlmAdapter,
)
from warframe_lore.v1.scraper.capabilities.models import LlmBudget
from warframe_lore.v1.scraper.ports.outbound.llm import LlmRequest
from warframe_lore.v1.scraper.semantic import extract_docs_semantics
from warframe_lore.v1.scraper.semantic.runtime_helpers import (
    can_call_llm,
    resolve_llm_adapter,
)
from warframe_lore.v1.scraper.UI.artifacts import emit_artifacts
from warframe_lore.v1.scraper.use_cases.run_controls import RunControl


class _OkResp:
    status_code = 200

    def json(self) -> dict[str, Any]:
        return {
            "choices": [{"message": {"content": '{"entities":[],"relations":[]}'}}],
            "usage": {"total_tokens": 10},
        }


class _DeadHttp:
    """Simulate an unreachable endpoint (connection refused on every call)."""

    def __init__(self) -> None:
        self.attempts = 0

    def post(self, *_args: Any, **_kwargs: Any) -> Any:
        self.attempts += 1
        raise ConnectionError("connection refused")


class _FlakyHttp:
    """Fail the first ``fail_times`` calls, then answer normally."""

    def __init__(self, fail_times: int) -> None:
        self.fail_times = fail_times
        self.attempts = 0

    def post(self, *_args: Any, **_kwargs: Any) -> Any:
        self.attempts += 1
        if self.attempts <= self.fail_times:
            raise ConnectionError("connection refused")
        return _OkResp()


def _lore_doc(doc_id: str, repeat: int = 80) -> dict[str, Any]:
    sentence = (
        "Commander Valen belongs to the Iron Covenant. "
        "The Iron Covenant opposes the Crimson Syndicate in Sector Aurelia. "
    )
    return {
        "id": doc_id,
        "title": "Commander Valen",
        "url": f"https://example.org/{doc_id}",
        "content": sentence * repeat,
    }


def test_adapter_counts_consecutive_failures_and_resets_on_success() -> None:
    adapter = OpenAiCompatLlmAdapter(
        LlmBudget(enabled=True, model="m", max_calls=10),
        http_client=_FlakyHttp(fail_times=2),
    )
    for _ in range(2):
        with pytest.raises(ConnectionError):
            adapter.generate(LlmRequest(prompt="x", max_tokens=32))
    assert adapter.consecutive_failures == 2
    assert adapter.failed_calls == 2
    assert adapter.calls == 0
    adapter.generate(LlmRequest(prompt="x", max_tokens=32))
    assert adapter.consecutive_failures == 0
    assert adapter.calls == 1


def test_can_call_llm_trips_breaker_while_success_budget_remains() -> None:
    adapter = OpenAiCompatLlmAdapter(
        LlmBudget(enabled=True, model="m", max_calls=100),
        http_client=_DeadHttp(),
    )
    assert can_call_llm(adapter) is True
    for _ in range(3):
        with pytest.raises(ConnectionError):
            adapter.generate(LlmRequest(prompt="x", max_tokens=32))
    # Failures never consumed the success budget: the breaker must stop the loop.
    assert adapter.remaining_calls() == 100
    assert can_call_llm(adapter) is False


def test_resolve_llm_adapter_uses_short_extraction_timeout() -> None:
    adapter = resolve_llm_adapter({"enabled": True, "model": "m"}, None)
    assert isinstance(adapter, OpenAiCompatLlmAdapter)
    assert adapter.timeout == (5.0, 60.0)


def test_semantic_pipeline_stops_llm_attempts_after_breaker() -> None:
    http = _DeadHttp()
    adapter = OpenAiCompatLlmAdapter(
        LlmBudget(enabled=True, model="m", max_calls=0), http_client=http
    )
    bundle = extract_docs_semantics([_lore_doc("doc-1")], "u", llm_adapter=adapter)
    assert http.attempts == 3
    assert bundle.stats["chunk_count"] > http.attempts
    assert bundle.stats["document_count"] == 1
    assert bundle.entities


def test_semantic_pipeline_honors_should_stop_and_reports_progress() -> None:
    docs = [_lore_doc(f"doc-{i}", repeat=1) for i in range(3)]
    seen: list[tuple[int, int]] = []
    checks = {"n": 0}

    def should_stop() -> bool:
        checks["n"] += 1
        return checks["n"] > 1

    bundle = extract_docs_semantics(
        docs, "u", should_stop=should_stop,
        on_progress=lambda d, t: seen.append((d, t)),
    )
    assert bundle.stats["document_count"] == 1
    assert seen == [(1, 3)]


def test_emit_artifacts_graphrag_honors_cancelled_control(tmp_path: Path) -> None:
    control = RunControl()
    control.cancel()
    uni = {"id": "u", "name": "Universe"}
    manifest = emit_artifacts(
        tmp_path / "run", uni, [_lore_doc("doc-1", repeat=1)], ["json"],
        graph_enabled=False,
        graph_rag_config={"enabled": True, "model": ""},
        control=control,
    )
    bundle_path = tmp_path / "run" / "graphrag" / "graphrag_bundle.json"
    assert bundle_path.is_file()
    data = json.loads(bundle_path.read_text(encoding="utf-8"))
    assert data["stats"]["document_count"] == 0
    assert manifest["document_count"] == 1


class _RecordingReporter:
    def __init__(self) -> None:
        self.events: list[tuple[str, int]] = []

    def emit(
        self, stage: str, message: str, *,
        current: int = 0, total: int = 0, percent: int = 0,
    ) -> None:
        self.events.append((stage, percent))

    def export(self, name: str) -> None:
        self.events.append(("export", 95))


def test_emit_artifacts_semantic_progress_band(tmp_path: Path) -> None:
    reporter = _RecordingReporter()
    uni = {"id": "u", "name": "Universe"}
    emit_artifacts(
        tmp_path / "run", uni, [_lore_doc("doc-1", repeat=1)], ["json"],
        graph_enabled=False,
        graph_rag_config={"enabled": True, "model": ""},
        reporter=reporter,
    )
    assert ("export", 95) in reporter.events
    assert ("semantic", 98) in reporter.events


def test_cancel_propagates_through_collect_source_and_async_collect() -> None:
    import asyncio
    from types import SimpleNamespace

    from warframe_lore.v1.scraper.use_cases.collection.async_collect import (
        collect_sources_async,
    )
    from warframe_lore.v1.scraper.use_cases.collection.collect_source import (
        collect_source,
    )

    control = RunControl()
    calls = {"n": 0}

    class _CancellingClient:
        def get(self, *_a: Any, **_k: Any) -> Any:
            calls["n"] += 1
            control.cancel()
            raise InterruptedError("Exécution annulée par l'utilisateur.")

    src = {"id": "s1", "location": "https://example.org/page", "kind": "website"}
    with pytest.raises(InterruptedError):
        collect_source(src, "u", _CancellingClient(), {"control": control}, {})

    control2 = RunControl()
    ctx = SimpleNamespace(
        client=_CancellingClient(),
        state={},
        control=control2,
    )
    sources = [
        {"id": f"s{i}", "location": f"https://example.org/{i}", "kind": "website"}
        for i in range(12)
    ]

    def _cancel_on_first(*_a: Any, **_k: Any) -> Any:
        control2.cancel()
        raise InterruptedError("Exécution annulée par l'utilisateur.")

    ctx.client.get = _cancel_on_first  # type: ignore[assignment]
    _d, errs, _p, cancelled = asyncio.run(
        collect_sources_async(
            ctx,
            sources,
            "u",
            {"max_concurrency": 2, "max_retries": 2, "control": control2},
            resume_completed=set(),
            checkpoint_cb=lambda *_a: None,
            progress_cb=lambda *_a: None,
        )
    )
    assert cancelled is True
    assert errs == []


def test_ui_pause_resume_cancel_buttons_and_heartbeat_freeze() -> None:
    import os

    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    from types import SimpleNamespace

    from PySide6.QtWidgets import QApplication

    from warframe_lore.v1.scraper.UI.execution_panel import ExecutionPanel
    from warframe_lore.v1.scraper.UI.runtime.worker_support import (
        bind_execution_controls,
    )

    _qapp = QApplication.instance() or QApplication([])
    panel = ExecutionPanel()
    panel.set_state("running", "Collecte en cours")
    aborted = {"closed": False}
    events: list[str] = []
    worker = SimpleNamespace(
        control=RunControl(),
        events=SimpleNamespace(emit=lambda name, **_kw: events.append(name)),
        abort_network=lambda: aborted.__setitem__("closed", True),
    )
    app = SimpleNamespace(execution=panel)
    bind_execution_controls(app, worker)

    panel.pause_btn.click()
    assert worker.control.is_paused() is True
    assert panel.state == "paused"
    before_logs = panel.logs.toPlainText()
    panel._on_heartbeat()
    panel._on_tick(42)
    assert panel.logs.toPlainText() == before_logs
    assert panel.elapsed_seconds == 0

    panel.resume_btn.click()
    assert worker.control.is_paused() is False
    assert panel.state == "running"

    panel.cancel_btn.click()
    assert worker.control.is_cancelled() is True
    assert aborted["closed"] is True
    assert panel.cancel_btn.isEnabled() is False
    assert events == ["run_paused", "run_resumed", "run_cancel_requested"]
    panel.deleteLater()


def test_merge_caps_bounds_zero_source_timeout_to_finite_budget() -> None:
    from warframe_lore.v1.scraper.use_cases.universe_run_helpers import merge_caps

    merged = merge_caps(
        {"max_pages_per_source": 25},
        {"crawl": {"max_pages": 25000, "source_timeout_seconds": 0}},
    )
    assert 120 <= float(merged["source_timeout_seconds"]) <= 600


def test_semantic_rules_fast_on_large_corpus() -> None:
    import time

    docs = [_lore_doc(f"doc-{i}", repeat=40) for i in range(40)]
    t0 = time.perf_counter()
    bundle = extract_docs_semantics(docs, "u", llm_budget=None)
    elapsed = time.perf_counter() - t0
    assert elapsed < 3.0
    assert bundle.stats["document_count"] == 40
    assert bundle.entities


def test_per_doc_llm_cap_and_wall_clock_deadline_prevent_95_stall() -> None:
    import time

    class _SlowOkHttp:
        def __init__(self, delay: float = 0.0) -> None:
            self.delay = delay
            self.attempts = 0

        def post(self, *_args: Any, **_kwargs: Any) -> Any:
            self.attempts += 1
            if self.delay:
                time.sleep(self.delay)
            return _OkResp()

    docs = [_lore_doc(f"doc-{i}", repeat=40) for i in range(4)]
    http = _SlowOkHttp()
    adapter = OpenAiCompatLlmAdapter(
        LlmBudget(enabled=True, model="m", max_calls=20, max_tokens=8192),
        http_client=http,
    )
    llm_ticks: list[tuple[int, int, int]] = []
    bundle = extract_docs_semantics(
        docs, "u", llm_adapter=adapter, max_llm_chunks_per_doc=1,
        on_llm_progress=lambda i, t, c: llm_ticks.append((i, t, c)),
    )
    assert http.attempts == 4
    assert len(llm_ticks) == 4
    assert bundle.stats["document_count"] == 4

    # Wall-clock deadline stops LLM enrichment and completes remaining docs via rules.
    slow_http = _SlowOkHttp(delay=0.05)
    slow_adapter = OpenAiCompatLlmAdapter(
        LlmBudget(enabled=True, model="m", max_calls=20, max_tokens=8192),
        http_client=slow_http,
    )
    bounded = extract_docs_semantics(
        docs, "u", llm_adapter=slow_adapter, max_llm_chunks_per_doc=1,
        max_llm_seconds=0.08,
    )
    assert 1 <= slow_http.attempts < 4
    assert bounded.stats["document_count"] == 4
    assert bounded.entities


def test_run_control_cancel_immediately_aborts_registered_llm_adapter() -> None:
    control = RunControl()
    closed = {"called": False}

    class _FakeSession:
        def close(self) -> None:
            closed["called"] = True

    adapter = OpenAiCompatLlmAdapter(LlmBudget(enabled=True, model="m"))
    adapter._sessions.append(_FakeSession())  # type: ignore[arg-type]
    control.register_abort(adapter.close)
    control.cancel()
    assert closed["called"] is True


def test_emit_artifacts_emits_entry_96_and_merge_emits_99_without_cloning_kg(
    tmp_path: Path,
) -> None:
    from types import SimpleNamespace

    from warframe_lore.v1.scraper.UI.runtime.worker_support import (
        merge_result_in_worker,
    )

    reporter = _RecordingReporter()
    uni = {"id": "u", "name": "Universe"}
    emit_artifacts(
        tmp_path / "run", uni, [_lore_doc("doc-1", repeat=1)], ["json"],
        graph_enabled=False,
        graph_rag_config={"enabled": True, "model": ""},
        reporter=reporter,
    )
    assert ("semantic", 96) in reporter.events
    assert ("semantic", 98) in reporter.events

    big_kg = {"u": {"entities": ["keep-identity"]}}
    raw = {
        "universes": [uni],
        "sources": [],
        "documents": [],
        "runs": [],
        "candidates": [],
        "knowledge_graphs": big_kg,
    }
    snap = SimpleNamespace(raw_data=raw, workspace_path=tmp_path / "workspace.json")
    status_seen: list[tuple[int, str]] = []
    res: dict[str, Any] = {
        "ok": True,
        "runs": [{"universeId": "u", "docs": [], "run": {"id": "r1"}}],
    }
    merge_result_in_worker(
        snap, res, on_status=lambda p, m: status_seen.append((p, m))
    )
    assert status_seen == [(99, "Sauvegarde du workspace...")]
    assert res["merged_workspace_data"]["knowledge_graphs"] == big_kg
    assert len(res["merged_workspace_data"]["runs"]) == 1
    assert raw["runs"] == []
