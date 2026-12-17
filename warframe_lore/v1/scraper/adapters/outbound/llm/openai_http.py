"""HTTP transport helper for OpenAI-compatible chat completions."""

from __future__ import annotations

from typing import Any

_EXT_KEYS = frozenset({"response_format", "cache_prompt", "chat_template_kwargs"})


def post_openai_completion(
    client: Any,
    url: str,
    payload: dict[str, Any],
    headers: dict[str, str],
    timeout: tuple[float, float],
) -> dict[str, Any]:
    """POST one chat-completion request with automatic extension fallback."""
    resp = client.post(url, json=payload, headers=headers, timeout=timeout)
    status = int(getattr(resp, "status_code", 0))
    if status in {400, 422} and (_EXT_KEYS & payload.keys()):
        plain = {k: v for k, v in payload.items() if k not in _EXT_KEYS}
        resp = client.post(url, json=plain, headers=headers, timeout=timeout)
        status = int(getattr(resp, "status_code", 0))
    if status >= 400 or status == 0:
        det = str(getattr(resp, "text", "") or "")[:240].strip()
        suffix = f" : {det}" if det else ""
        raise RuntimeError(f"Erreur HTTP LLM ({status}){suffix}")
    return resp.json()
