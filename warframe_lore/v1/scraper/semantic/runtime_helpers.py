"""Blob hydration and budget-aware LLM adapter helpers for semantic pipeline."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any, cast

from ..adapters.outbound.llm.openai_compat import OpenAiCompatLlmAdapter
from ..capabilities.models import LlmBudget, UniverseCapabilities
from ..ports.outbound.llm import LlmPort

# Extraction/verification calls are short (<=512 output tokens): a 60s read cap
# keeps cooperative cancellation responsive when a local endpoint stalls.
_EXTRACTION_TIMEOUT = (5.0, 60.0)
# Stop LLM enrichment after this many consecutive endpoint failures so a dead
# or hung server cannot turn a per-chunk loop into an unbounded retry storm.
_MAX_CONSECUTIVE_FAILURES = 3


def hydrate_doc(doc: dict[str, Any], blob_root: Path | None) -> dict[str, Any]:
    """Load full offloaded text from blobs/<blobRef> when available."""
    blob_ref = str(doc.get("blobRef") or "").strip()
    if not blob_ref or blob_root is None:
        return doc
    blob_path = blob_root / "blobs" / blob_ref
    if not blob_path.is_file():
        return doc
    try:
        full_text = blob_path.read_text(encoding="utf-8")
    except OSError:
        return doc
    if len(full_text) <= len(str(doc.get("content") or "")):
        return doc
    clone = dict(doc)
    clone["content"] = full_text
    return clone


def resolve_llm_adapter(
    budget: LlmBudget | dict[str, Any] | None,
    explicit: LlmPort | None,
) -> LlmPort | None:
    """Return explicit adapter or build one when GraphRAG LLM budget is enabled."""
    if explicit is not None:
        return explicit
    if isinstance(budget, dict):
        cfg = UniverseCapabilities.from_dict({"graph_rag": budget}).graph_rag
    elif isinstance(budget, LlmBudget):
        cfg = budget
    else:
        return None
    if not cfg.enabled or not cfg.model.strip():
        return None
    return OpenAiCompatLlmAdapter(cfg, timeout=_EXTRACTION_TIMEOUT)


def can_call_llm(adapter: LlmPort) -> bool:
    """Return True when the adapter still has budget and a responsive endpoint."""
    rem_calls = cast(
        Callable[[], int] | None, getattr(adapter, "remaining_calls", None)
    )
    rem_tokens = cast(
        Callable[[], int] | None, getattr(adapter, "remaining_tokens", None)
    )
    if rem_calls is not None and rem_calls() <= 0:
        return False
    if rem_tokens is not None and rem_tokens() <= 0:
        return False
    failures = int(getattr(adapter, "consecutive_failures", 0) or 0)
    return failures < _MAX_CONSECUTIVE_FAILURES


@contextmanager
def bind_adapter_abort(adapter: Any, control: Any) -> Iterator[None]:
    """Bind ``adapter.close`` to ``control`` so Cancel aborts active HTTP calls."""
    close_fn = getattr(adapter, "close", None)
    reg_fn = getattr(control, "register_abort", None)
    unreg_fn = getattr(control, "unregister_abort", None)
    if callable(close_fn) and callable(reg_fn):
        reg_fn(close_fn)
    try:
        yield
    finally:
        if callable(close_fn) and callable(unreg_fn):
            unreg_fn(close_fn)
