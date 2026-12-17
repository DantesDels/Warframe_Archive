"""End-to-end semantic extraction pipeline with blob hydration and provenance."""

from __future__ import annotations

import time
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from typing import Any

from ..capabilities.models import LlmBudget, UniverseCapabilities
from ..ports.outbound.llm import LlmPort
from .aliases import resolve_aliases
from .doc_extract import extract_doc_entities
from .models import Entity, Mention, Relation, SemanticBundle
from .noise import prune_corpus_entities
from .runtime_helpers import bind_adapter_abort, hydrate_doc, resolve_llm_adapter


def extract_docs_semantics(
    docs: list[dict[str, Any]],
    universe_id: str,
    *,
    blob_root: Path | None = None,
    llm_budget: LlmBudget | dict[str, Any] | None = None,
    llm_adapter: LlmPort | None = None,
    max_docs: int = 500,
    should_stop: Callable[[], bool] | None = None,
    on_progress: Callable[[int, int], None] | None = None,
    control: Any = None,
    max_llm_chunks_per_doc: int = 0,
    max_llm_seconds: float = 0.0,
    on_llm_progress: Callable[[int, int, int], None] | None = None,
) -> SemanticBundle:
    """Extract entities, typed relations and chunk provenance from documents."""
    adapter = resolve_llm_adapter(llm_budget, llm_adapter)
    all_ents: list[Entity] = []
    all_rels: list[Relation] = []
    all_mens: list[Mention] = []
    tax_counts: Counter[str] = Counter()
    chunk_count, processed = 0, 0
    selected = docs[:max_docs]
    deadline = time.monotonic() + max_llm_seconds if max_llm_seconds > 0 else None
    with bind_adapter_abort(adapter, control):
        for idx, doc in enumerate(selected, start=1):
            if should_stop is not None and should_stop():
                break
            hydrated = hydrate_doc(doc, blob_root)
            llm_cb = (
                (lambda calls, i=idx: on_llm_progress(i, len(selected), calls))
                if on_llm_progress is not None
                else None
            )
            ents, rels, mens, n_chunks = extract_doc_entities(
                hydrated, adapter, tax_counts, should_stop=should_stop,
                max_llm_chunks=max_llm_chunks_per_doc, llm_deadline=deadline,
                on_llm_call=llm_cb,
            )
            all_ents.extend(ents)
            all_rels.extend(rels)
            all_mens.extend(mens)
            chunk_count += n_chunks
            processed += 1
            if on_progress is not None:
                on_progress(processed, len(selected))

    entities, relations, mentions = resolve_aliases(all_ents, all_rels, all_mens)
    entities, relations, mentions = prune_corpus_entities(
        entities, relations, mentions, len(selected)
    )
    stats = {
        "document_count": processed,
        "chunk_count": chunk_count,
        "entity_count": len(entities),
        "relation_count": len(relations),
        "mention_count": len(mentions),
        "llm_calls": int(getattr(adapter, "calls", 0)) if adapter else 0,
        "llm_tokens": int(getattr(adapter, "tokens_used", 0)) if adapter else 0,
    }
    return SemanticBundle(
        universe_id=universe_id,
        entities=entities,
        relations=relations,
        mentions=mentions,
        taxonomy=dict(tax_counts.most_common(50)),
        stats=stats,
    )


def extract_universe_semantics(
    workspace: Any,
    universe_id: str,
    *,
    max_docs: int = 500,
    llm_adapter: LlmPort | None = None,
    persist: bool = True,
) -> SemanticBundle:
    """Run semantic extraction for one universe in the workspace."""
    docs = [
        d for d in workspace.data.get("documents", [])
        if d.get("universeId") == universe_id
    ]
    caps = UniverseCapabilities.from_dict(
        workspace.data.get("capabilities", {}).get(universe_id)
    )
    ws_path = getattr(workspace, "path", None)
    blob_root = ws_path.parent if isinstance(ws_path, Path) else None
    bundle = extract_docs_semantics(
        docs, universe_id, blob_root=blob_root,
        llm_budget=caps.graph_rag, llm_adapter=llm_adapter, max_docs=max_docs,
    )
    if persist:
        workspace.data.setdefault("knowledge_graphs", {})[universe_id] = (
            bundle.to_dict()
        )
        if hasattr(workspace, "save"):
            workspace.save()
    return bundle
