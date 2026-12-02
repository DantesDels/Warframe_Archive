"""Reasoning-tag stripper and truncated-JSON recovery for local GGUF LLMs."""

from __future__ import annotations

import json
import re
from typing import Any

_THINK_RE = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)
_FENCE_RE = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", re.DOTALL)


def strip_reasoning(text: str) -> str:
    """Remove Qwen/DeepSeek ``<think>...</think>`` reasoning blocks."""
    cleaned = _THINK_RE.sub("", text)
    if "</think>" in cleaned:
        cleaned = cleaned.split("</think>", 1)[1]
    return cleaned.strip()


def decode_llm_json(text: str) -> dict[str, Any]:
    """Decode complete or length-truncated LLM JSON into a dict."""
    raw = strip_reasoning(text)
    if match := _FENCE_RE.search(raw):
        raw = match.group(1)
    start = raw.find("{")
    candidate = raw[start:] if start >= 0 else raw
    if candidate:
        try:
            parsed, _ = json.JSONDecoder().raw_decode(candidate)
            if isinstance(parsed, dict):
                return parsed
        except ValueError:
            pass
    return salvage_truncated_json(candidate)


def salvage_truncated_json(raw: str) -> dict[str, Any]:
    """Recover completed ``entities`` and ``relations`` dicts from cut-off JSON."""
    if not raw or "{" not in raw:
        return {}
    entities = _extract_array_objects(raw, "entities")
    relations = _extract_array_objects(raw, "relations")
    if not entities and not relations:
        return {}
    return {"entities": entities, "relations": relations}


def _extract_array_objects(raw: str, key: str) -> list[dict[str, Any]]:
    marker = re.search(rf'"{key}"\s*:\s*\[', raw)
    if not marker:
        return []
    pos = marker.end()
    decoder = json.JSONDecoder()
    items: list[dict[str, Any]] = []
    n = len(raw)
    while pos < n:
        while pos < n and raw[pos] in " \t\r\n,":
            pos += 1
        if pos >= n or raw[pos] == "]":
            break
        if raw[pos] != "{":
            break
        try:
            obj, end = decoder.raw_decode(raw, pos)
        except ValueError:
            break
        if isinstance(obj, dict):
            items.append(obj)
        pos = end
    return items
