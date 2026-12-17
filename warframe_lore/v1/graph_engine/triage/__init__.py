"""Universal encyclopedic triage, mirror deduplication and document compaction."""

from __future__ import annotations

from .compactor import TriageResult, triage_and_compact_chunks
from .filters import (
    NoisePolicy,
    is_noise_chunk,
    noise_policy_from_blueprint,
    score_chunk,
)

__all__ = [
    "NoisePolicy",
    "TriageResult",
    "is_noise_chunk",
    "noise_policy_from_blueprint",
    "score_chunk",
    "triage_and_compact_chunks",
]
