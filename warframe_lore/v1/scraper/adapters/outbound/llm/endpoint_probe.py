"""OpenAI-compatible endpoint normalization, probing and local server discovery."""

from __future__ import annotations

import os
from urllib.parse import urlparse

import requests

LOCAL_LLM_PRESETS: tuple[tuple[str, str], ...] = (
    ("llama-server (127.0.0.1:8080)", "http://127.0.0.1:8080/v1"),
    ("LM Studio (127.0.0.1:1234)", "http://127.0.0.1:1234/v1"),
    ("Ollama (127.0.0.1:11434)", "http://127.0.0.1:11434/v1"),
)

_STRIP_TAILS = ("/chat/completions", "/completions", "/models")


def normalize_openai_endpoint(raw: str) -> str:
    """Normalize a user-provided server URL to its ``.../v1`` OpenAI base."""
    text = raw.strip().strip('"').strip("'").rstrip("/")
    if not text:
        return ""
    if "://" not in text:
        text = f"http://{text}"
    for tail in _STRIP_TAILS:
        if text.lower().endswith(tail):
            text = text[: -len(tail)].rstrip("/")
    parsed = urlparse(text)
    if not parsed.path or parsed.path == "/":
        return f"{parsed.scheme}://{parsed.netloc}/v1"
    return text


def probe_openai_models(
    endpoint: str,
    api_key: str = "",
    *,
    timeout: tuple[float, float] = (3.0, 6.0),
) -> list[str]:
    """Query ``GET <endpoint>/models`` and return exposed model identifiers."""
    base = normalize_openai_endpoint(endpoint)
    if not base:
        raise ValueError("Endpoint OpenAI vide.")
    key = api_key.strip() or os.environ.get("WF_LLM_API_KEY", "")
    headers = {"Authorization": f"Bearer {key}"} if key else {}
    resp = requests.get(f"{base}/models", headers=headers, timeout=timeout)
    resp.raise_for_status()
    payload = resp.json()
    items = payload.get("data", []) if isinstance(payload, dict) else []
    models = [str(m["id"]) for m in items if isinstance(m, dict) and m.get("id")]
    ollama_list = payload.get("models") if isinstance(payload, dict) else None
    if not models and isinstance(ollama_list, list):
        models = [
            str(m.get("name") or m.get("model"))
            for m in ollama_list
            if isinstance(m, dict) and (m.get("name") or m.get("model"))
        ]
    return models or ["default"]


def discover_reachable_endpoint(
    preferred: str = "", api_key: str = ""
) -> tuple[str, list[str], str]:
    """Probe ``preferred`` first, then loopback on the same port and local presets."""
    candidates: list[tuple[str, str]] = []
    norm_pref = normalize_openai_endpoint(preferred)
    if norm_pref:
        candidates.append((norm_pref, "configured"))
        parsed = urlparse(norm_pref)
        host = (parsed.hostname or "").lower()
        if host not in {"127.0.0.1", "localhost", ""} and parsed.port:
            loop = f"{parsed.scheme}://127.0.0.1:{parsed.port}{parsed.path}"
            candidates.append((loop, f"loopback 127.0.0.1:{parsed.port}"))
    for label, url in LOCAL_LLM_PRESETS:
        if all(u != url for u, _ in candidates):
            candidates.append((url, label))
    first_err: Exception | None = None
    for url, origin in candidates:
        try:
            models = probe_openai_models(url, api_key, timeout=(1.5, 4.0))
            return url, models, origin
        except Exception as exc:  # noqa: BLE001
            if first_err is None:
                first_err = exc
    target = norm_pref or "http://127.0.0.1:8080/v1"
    raise ConnectionError(
        f"Aucun serveur IA joignable sur {target} ({first_err}). "
        "Si vous lancez llama-server avec --host 127.0.0.1 --port 8080, "
        "utilisez http://127.0.0.1:8080/v1."
    )


def detect_parallel_slots(endpoint: str) -> int:
    """Return optimal parallel worker count from server ``/props`` or host type."""
    base = normalize_openai_endpoint(endpoint)
    if not base:
        return 1
    parsed = urlparse(base)
    host = (parsed.hostname or "").lower()
    if host not in {"127.0.0.1", "localhost", "::1"}:
        return 3
    root = f"{parsed.scheme}://{parsed.netloc}"
    try:
        resp = requests.get(f"{root}/props", timeout=(1.0, 2.0))
        if resp.status_code == 200 and isinstance(data := resp.json(), dict):
            slots = int(data.get("total_slots", 1) or 1)
            return max(1, min(4, slots))
    except Exception:  # noqa: BLE001
        pass
    return 1
