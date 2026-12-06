"""End-to-end truth, conflict detection, AI filtering and temporal tracking."""

from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import Any

from ..capabilities.models import LlmBudget, UniverseCapabilities
from ..ports.outbound.llm import LlmPort
from ..semantic.runtime_helpers import resolve_llm_adapter
from .arbitration import conflicts_for
from .claims import extract_doc_claims
from .detector import detect_conflicts_and_history
from .llm_apply import resolve_workspace_truth_llm
from .llm_verify import verify_candidate_conflicts_with_llm
from .models import Claim, ConflictRecord, TruthReport
from .trust import infer_trust_profile


def analyze_docs_truth(
    docs: list[dict[str, Any]],
    sources: list[dict[str, Any]],
    universe_id: str,
    *,
    blob_root: Path | None = None,
    llm_budget: LlmBudget | dict[str, Any] | None = None,
    llm_adapter: LlmPort | None = None,
    previous_conflicts: list[dict[str, Any]] | None = None,
    auto_resolve: bool = False,
    max_docs: int = 700,
) -> TruthReport:
    """Extract claims, detect cross-source conflicts and adjudicate via AI."""
    src_by_id = {str(s.get("id", "")): s for s in sources}
    all_claims: list[Claim] = []
    selected = docs[:max_docs]
    for doc in selected:
        src = src_by_id.get(str(doc.get("sourceId", "")))
        prof = infer_trust_profile(src, str(doc.get("url", "")))
        doc_claims = extract_doc_claims(doc, trust_profile=prof, blob_root=blob_root)
        all_claims.extend(doc_claims)

    claims, conflicts, history = detect_conflicts_and_history(all_claims, universe_id)
    _preserve_arbitrations(conflicts, previous_conflicts or [])
    adapter = resolve_llm_adapter(llm_budget, llm_adapter)
    verified = (
        verify_candidate_conflicts_with_llm(
            adapter,
            conflicts,
            claims=claims,
            history=history,
            auto_resolve=auto_resolve,
        )
        if adapter is not None and conflicts
        else 0
    )
    sc = Counter(c.status for c in claims)
    stats = {
        "document_count": len(selected), "claim_count": len(claims),
        "confirmed_claims": sc.get("confirmed", 0),
        "conflicting_claims": sc.get("conflicting", 0),
        "obsolete_claims": sc.get("obsolete", 0),
        "conflict_count": len(conflicts),
        "open_conflicts": sum(1 for c in conflicts if c.status == "open"),
        "ai_dismissed": sum(1 for c in conflicts if c.status == "dismissed"),
        "temporal_events": len(history), "llm_verified": verified,
        "llm_calls": int(getattr(adapter, "calls", 0)) if adapter else 0,
    }
    return TruthReport(universe_id, claims, conflicts, history, stats)


def analyze_universe_truth(
    workspace: Any,
    universe_id: str,
    *,
    llm_adapter: LlmPort | None = None,
    use_ai: bool = False,
    auto_resolve: bool = False,
    persist: bool = True,
    max_docs: int = 700,
) -> TruthReport:
    """Run truth & conflict analysis (with optional AI arbitration) for a universe."""
    all_docs = workspace.data.get("documents", [])
    all_srcs = workspace.data.get("sources", [])
    docs = [d for d in all_docs if d.get("universeId") == universe_id]
    srcs = [s for s in all_srcs if s.get("universeId") == universe_id]
    raw_caps = workspace.data.get("capabilities", {}).get(universe_id)
    caps = UniverseCapabilities.from_dict(raw_caps)
    adapter = llm_adapter or (
        resolve_workspace_truth_llm(workspace, universe_id) if use_ai else None
    )
    ws_path = getattr(workspace, "path", None)
    report = analyze_docs_truth(
        docs, srcs, universe_id,
        blob_root=ws_path.parent if isinstance(ws_path, Path) else None,
        llm_budget=caps.fact_check, llm_adapter=adapter,
        previous_conflicts=conflicts_for(workspace, universe_id),
        auto_resolve=auto_resolve, max_docs=max_docs,
    )
    if persist:
        workspace.data.setdefault("truth_state", {})[universe_id] = report.to_dict()
        if hasattr(workspace, "save"):
            workspace.save()
    return report


def _preserve_arbitrations(
    conflicts: list[ConflictRecord], previous: list[dict[str, Any]]
) -> None:
    prev = {
        str(i.get("id", "")): i
        for i in previous
        if isinstance(i, dict) and i.get("status") != "open"
    }
    for c in conflicts:
        if old := prev.get(c.id):
            c.status = str(old.get("status", "open"))
            c.winning_claim_id = str(old.get("winning_claim_id", ""))
            c.resolution_note = str(old.get("resolution_note", ""))
            c.resolved_at = str(old.get("resolved_at", ""))
