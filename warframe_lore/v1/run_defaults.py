"""Shared launch defaults so CLI, manifest, pipeline and UI runs stay consistent.

Roles:
- ``DEFAULT_BATCH_SIZE``: documents grouped per GraphEngine extraction LLM call.
- ``DEFAULT_MAX_PAGES_PER_SOURCE``: per-source page cap during Stage 1 collection
  (manifest ``max_pages`` and pipeline ``max_pages_per_source`` share this role).
- ``DEFAULT_CRAWL_DEPTH``: link-following depth per source during Stage 1.
- ``DEFAULT_DEPTH_MODE``: Pass B prose depth (``fast_batch`` or ``deep_rag``).
"""

from __future__ import annotations

DEFAULT_BATCH_SIZE = 8
DEFAULT_MAX_PAGES_PER_SOURCE = 100
DEFAULT_CRAWL_DEPTH = 2
DEFAULT_DEPTH_MODE = "fast_batch"
