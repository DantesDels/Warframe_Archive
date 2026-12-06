"""Runtime helpers for GraphEngine source mapping and LLM budget checks."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, cast

from ..documents import SourceChunk
from ..models import SourceExcerpt


def build_sources(
    raw: list[SourceChunk], digests: list[SourceChunk], titles: dict[str, str]
) -> dict[str, SourceExcerpt]:
    """Build the ``chunk_id -> SourceExcerpt`` provenance dictionary."""
    return {
        c.chunk_id: SourceExcerpt(
            text=c.text,
            url=c.url,
            source_id=c.source_id,
            document_title=(
                titles.get(c.url) or titles.get(c.document_id, c.document_id)
            ),
        )
        for c in (*raw, *digests)
    }


def budget_exhausted(llm: Any) -> bool:
    """Return True when ``llm`` reports zero remaining calls or tokens."""
    for attr in ("remaining_calls", "remaining_tokens"):
        fn = getattr(llm, attr, None)
        if callable(fn) and cast(Callable[[], int], fn)() <= 0:
            return True
    return False
