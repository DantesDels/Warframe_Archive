"""Pipeline stage: declarative upstream rejection of non-narrative noise."""

from __future__ import annotations

import re
from functools import lru_cache

from ....blueprint import load_default_blueprint
from ....graph_engine.triage.filters import (
    NoisePolicy,
    is_noise_document,
    is_skipped_repo_path,
    noise_policy_from_blueprint,
)
from .base import PipelineContext, PipelineItem

_DATA_URI_RE = re.compile(r"data:image/[^\s\"')>]+", re.IGNORECASE)


@lru_cache(maxsize=1)
def _default_policy() -> NoisePolicy:
    return noise_policy_from_blueprint(load_default_blueprint())


class LoreFilterStage:
    """Reject code/config boilerplate, legal/store pages and pure stat sheets."""

    name = "lore_filter"

    def run(
        self, items: list[PipelineItem], _ctx: PipelineContext
    ) -> list[PipelineItem]:
        policy = _default_policy()
        for item in items:
            if not item.accepted:
                continue
            url = str(getattr(item.page, "url", "") or "")
            title = str(getattr(item.page, "title", "") or "")
            if is_skipped_repo_path(url, policy) or is_skipped_repo_path(title, policy):
                item.accepted = False
                item.reason = "non_encyclopedic_noise"
                continue
            ctype = str(getattr(item.page, "content_type", "") or "").lower()
            text = str(getattr(item.page, "content", "") or "").strip()
            is_json = "json" in ctype or (
                text.startswith(("{", "[")) and text.endswith(("}", "]"))
            )
            if is_json:
                continue
            cleaned = _DATA_URI_RE.sub("", text).strip()
            item.page.content = cleaned
            meta = getattr(item.page, "metadata", None) or {}
            cat = str(meta.get("category") or "") if isinstance(meta, dict) else ""
            noisy = not cleaned or is_noise_document(
                title, url, cleaned, cat, policy=policy
            )
            if noisy:
                item.accepted = False
                item.reason = "non_encyclopedic_noise"
        return items
