"""Outbound LLM adapter: OpenAI-compatible HTTP client with strict budgets."""

from __future__ import annotations

from dataclasses import dataclass
from threading import Lock, local
from typing import Any, cast

import requests

from ....ports.outbound.llm import LlmRequest, LlmResponse
from .endpoint_probe import normalize_openai_endpoint

_DEFAULT_TIMEOUT = (10.0, 300.0)
_UNLIMITED = 1_000_000_000
_EXT_KEYS = frozenset({"response_format", "cache_prompt", "chat_template_kwargs"})


@dataclass(slots=True)
class LlmBudget:
    """Per-universe LLM guardrails (calls, token cap, endpoint and VRAM hint)."""

    enabled: bool = False
    endpoint: str = "http://127.0.0.1:8080/v1"
    model: str = ""
    max_tokens: int = 2048
    max_calls: int = 20
    vram_gb: float = 0.0
    api_key: str = ""


class OpenAiCompatLlmAdapter:
    """Budget-enforcing OpenAI-compatible chat completion adapter."""

    def __init__(
        self, budget: Any, *, api_key: str = "", http_client: Any | None = None,
        timeout: tuple[float, float] = _DEFAULT_TIMEOUT,
    ) -> None:
        self.budget, self.http_client, self.timeout = budget, http_client, timeout
        self.api_key = api_key or str(getattr(budget, "api_key", "") or "")
        self._tls, self._lock = local(), Lock()
        self.calls = self.failed_calls = self.consecutive_failures = 0
        self.tokens_used = 0
        self.last_error = ""

    def remaining_tokens(self) -> int:
        cap = int(self.budget.max_tokens)
        return _UNLIMITED if cap <= 0 else max(0, cap - self.tokens_used)

    def remaining_calls(self) -> int:
        cap = int(self.budget.max_calls)
        return _UNLIMITED if cap <= 0 else max(0, cap - self.calls)

    def generate(self, request: LlmRequest) -> LlmResponse:
        if not self.budget.enabled:
            raise RuntimeError("LLM désactivé pour cet Univers.")
        if self.remaining_calls() <= 0:
            raise RuntimeError("Budget LLM atteint (appels max).")
        remaining = self.remaining_tokens()
        if remaining <= 0:
            raise RuntimeError("Budget LLM atteint (tokens max).")
        if not self.budget.model.strip() and self.http_client is None:
            return LlmResponse(text="", tokens_used=0, model="")
        url = f"{normalize_openai_endpoint(str(self.budget.endpoint))}/chat/completions"
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        sys_p = request.system_prompt
        msgs = [{"role": "system", "content": sys_p}] if sys_p else []
        msgs.append({"role": "user", "content": request.prompt})
        payload: dict[str, Any] = {
            "model": self.budget.model, "messages": msgs,
            "max_tokens": min(max(1, request.max_tokens), remaining),
            "temperature": float(request.temperature), "cache_prompt": True,
            "chat_template_kwargs": {"enable_thinking": False},
        }
        if request.json_mode:
            payload["response_format"] = {"type": "json_object"}
        data = self._post_completion(url, payload, headers)
        choices = data.get("choices") or []
        first = choices[0] if choices and isinstance(choices[0], dict) else {}
        raw_msg, raw_usage = first.get("message"), data.get("usage")
        msg = cast(dict[str, Any], raw_msg) if isinstance(raw_msg, dict) else {}
        usage = cast(dict[str, Any], raw_usage) if isinstance(raw_usage, dict) else {}
        text = str(msg.get("content") or "").strip()
        used = int(usage.get("total_tokens", 0) or max(1, len(text) // 4))
        with self._lock:
            self.calls += 1
            self.tokens_used += used
            self.consecutive_failures = 0
        model = str(data.get("model") or self.budget.model)
        return LlmResponse(
            text=text, tokens_used=used, model=model,
            finish_reason=str(first.get("finish_reason") or ""),
        )

    def _post_completion(
        self, url: str, payload: dict[str, Any], headers: dict[str, str]
    ) -> dict[str, Any]:
        client = self.http_client or getattr(self._tls, "session", None)
        if client is None:
            client = self._tls.session = requests.Session()
        try:
            resp = client.post(url, json=payload, headers=headers, timeout=self.timeout)
            status = int(getattr(resp, "status_code", 0))
            if status in {400, 422} and (_EXT_KEYS & payload.keys()):
                plain = {k: v for k, v in payload.items() if k not in _EXT_KEYS}
                resp = client.post(
                    url, json=plain, headers=headers, timeout=self.timeout
                )
                status = int(getattr(resp, "status_code", 0))
        except Exception as exc:
            self.failed_calls += 1
            self.consecutive_failures += 1
            self.last_error = f"{url} -> {exc}"
            raise
        if status >= 400 or status == 0:
            self.failed_calls += 1
            self.consecutive_failures += 1
            det = str(getattr(resp, "text", "") or "")[:240].strip()
            self.last_error = f"HTTP {status} sur {url}" + (f" ({det})" if det else "")
            tail = f" : {det}" if det else ""
            raise RuntimeError(f"Erreur HTTP LLM ({status}){tail}")
        return resp.json()
