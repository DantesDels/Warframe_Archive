"""Small helpers used by the bounded async collection scheduler."""

from __future__ import annotations

import time
from typing import Any, cast

from ...observability.deadline import DEFAULT_SOURCE_TIMEOUT, SourceDeadline
from ..ports import UniverseRunContext


def rate_wait(host: str, host_next: dict[str, float], delay: float) -> float:
    """Reserve the next slot for a host and return the wait in seconds."""
    now = time.monotonic()
    wait = max(0.0, host_next.get(host, 0.0) - now)
    host_next[host] = max(now, host_next.get(host, 0.0)) + delay
    return wait


def source_timeout(limits: dict[str, Any]) -> float:
    """Read the configured per-source budget with a safe default."""
    try:
        return float(limits.get("source_timeout_seconds", DEFAULT_SOURCE_TIMEOUT))
    except (TypeError, ValueError):
        return DEFAULT_SOURCE_TIMEOUT


def retry_delay(exc: Exception, attempt: int) -> float:
    """Return a bounded delay for HTTP 429 and generic failures."""
    message = str(exc)
    if "429" in message:
        for token in message.replace(":", " ").split():
            if token.isdigit() and 1 <= int(token) <= 120:
                return float(int(token))
        return float(min(2**attempt + 2, 15))
    return float(min(2**attempt, 5))


def new_deadline(limits: dict[str, Any]) -> SourceDeadline:
    return SourceDeadline(source_timeout(limits))


def host_key(location: str) -> str:
    return str(location).split("//")[-1].split("/")[0].lower() or "_local"


def store_updates(
    state_dict: dict[str, Any], updates: list[dict[str, str]]
) -> None:
    for item in updates:
        if str(item.get("hash")):
            state_dict[str(item["url"])] = {
                "hash": item["hash"],
                "title": item["title"],
            }


def sync_incremental_state(ctx: UniverseRunContext, uid: str) -> None:
    """Prune stale incremental markers for URLs/wikis missing from workspace docs."""
    u_state = cast(dict[str, Any], getattr(ctx, "state", None) or {}).get(uid)
    if not isinstance(u_state, dict):
        return
    raw = getattr(getattr(ctx, "snapshot", None), "raw_data", None)
    docs = raw.get("documents", []) if isinstance(raw, dict) else []
    urls = {str(d.get("url", "")) for d in docs if str(d.get("universeId")) == uid}
    for k in [k for k in u_state if k != "_connector_state" and k not in urls]:
        u_state.pop(k, None)
    mw = (u_state.get("_connector_state") or {}).get("mediawiki")
    if isinstance(mw, dict):
        for api_url in list(mw):
            host = api_url.split("/api.php")[0].split("/w/api.php")[0].lower()
            if not any(u.lower().startswith(host) for u in urls):
                mw.pop(api_url, None)
