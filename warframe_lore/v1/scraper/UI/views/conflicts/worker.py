"""Background QThread worker for P4 truth, AI filtering & conflict arbitration."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from PySide6.QtCore import QThread, Signal

from ....truth.export import export_truth_report
from ....truth.pipeline import analyze_universe_truth


class TruthAnalysisWorker(QThread):
    """Run conflict detection and AI arbitration off the UI thread."""

    finished_summary = Signal(str)
    failed = Signal(str)

    def __init__(
        self,
        workspace: Any,
        universe: dict[str, Any],
        *,
        use_ai: bool = True,
        auto_resolve: bool = False,
    ) -> None:
        super().__init__()
        self._workspace = workspace
        self._universe = universe
        self._use_ai = use_ai
        self._auto_resolve = auto_resolve

    def run(self) -> None:
        try:
            uid = str(self._universe.get("id", ""))
            report = analyze_universe_truth(
                self._workspace,
                uid,
                use_ai=self._use_ai,
                auto_resolve=self._auto_resolve,
            )
            ws_path = getattr(self._workspace, "path", None)
            if isinstance(ws_path, Path):
                out_dir = ws_path.parent / "exports" / uid / "truth"
                export_truth_report(out_dir, self._universe, report)
            st = report.stats
            ai_note = (
                f" · {st.get('ai_dismissed', 0)} écarté(s) par IA"
                if st.get("llm_verified")
                else ""
            )
            summary = (
                f"{st.get('claim_count', 0)} affirmations · "
                f"{st.get('open_conflicts', 0)} conflit(s) ouvert(s)"
                f"{ai_note} · {st.get('temporal_events', 0)} évolution(s)"
            )
            self.finished_summary.emit(summary)
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(str(exc))
