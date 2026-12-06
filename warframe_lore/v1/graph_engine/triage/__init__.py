"""Universal encyclopedic triage, mirror deduplication and document compaction."""

from __future__ import annotations

from .compactor import TriageResult, triage_and_compact_chunks
from .filters import is_noise_chunk, score_chunk

__all__ = [
    "TriageResult",
    "is_noise_chunk",
    "score_chunk",
    "triage_and_compact_chunks",
]
