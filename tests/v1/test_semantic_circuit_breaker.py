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
