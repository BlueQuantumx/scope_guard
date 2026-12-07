from __future__ import annotations

import http.client
import json
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from .config import LLMConfig


def is_local_base_url(base_url: str) -> bool:
    """Return True when base_url targets a loopback host (e.g., local Ollama/vLLM)."""
    try:
        host = (urllib.parse.urlparse(base_url).hostname or "").lower()
    except ValueError:
        return False
    return host in ("localhost", "127.0.0.1", "::1", "0.0.0.0")


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: Dict[str, Any]
    raw_arguments: str = ""


@dataclass
class LLMResponse:
    content: str
    tool_calls: List[ToolCall] = field(default_factory=list)
    prompt_tokens: int = 0
    completion_tokens: int = 0
    raw_message: Dict[str, Any] = field(default_factory=dict)


class OpenAICompatClient:
    """Zero-dependency OpenAI-compatible Chat Completions client (supports tool calling)."""

    def __init__(self, config: LLMConfig, session_id: Optional[str] = None) -> None:
        self.config = config
        self.session_id = session_id or f"ses_{uuid.uuid4().hex[:16]}"

    def chat(
        self,
        messages: List[Dict[str, Any]],
        tools: Optional[List[Dict[str, Any]]] = None,
        model: Optional[str] = None,
        temperature: float = 0.0,
        response_format: Optional[Dict[str, Any]] = None,
        session_id: Optional[str] = None,
        reasoning_effort: Optional[str] = None,
    ) -> LLMResponse:
        if not self.config.api_key and not is_local_base_url(self.config.base_url):
            raise RuntimeError(
                "OPENAI_API_KEY is not set. Please set it in environment or scope_guard/.env."
            )

        url = f"{self.config.base_url}/chat/completions"
        payload: Dict[str, Any] = {
            "model": model or self.config.model,
            "messages": messages,
            "temperature": temperature,
        }
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"
        if response_format:
            payload["response_format"] = response_format
        if reasoning_effort:
            eff = reasoning_effort.strip().lower()
            if eff in ("false", "off", "0"):
                eff = "none"
            payload["reasoning_effort"] = eff

        data = json.dumps(payload).encode("utf-8")
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "Mozilla/5.0 (compatible; scope-guard/0.1.0)",
        }
        if self.config.api_key:
            headers["Authorization"] = f"Bearer {self.config.api_key}"
        if "opencode.ai" in self.config.base_url.lower():
            headers["x-opencode-session"] = session_id or self.session_id

        req = urllib.request.Request(
            url,
            data=data,
            headers=headers,
            method="POST",
        )

        body = None
        last_exc: Optional[Exception] = None
        for attempt in range(3):
            try:
                with urllib.request.urlopen(req, timeout=self.config.timeout) as resp:
                    body = json.loads(resp.read().decode("utf-8"))
                break
            except urllib.error.HTTPError as exc:
                err_body = exc.read().decode("utf-8", errors="replace")
                if exc.code in (429, 500, 502, 503, 504) and attempt < 2:
                    last_exc = RuntimeError(f"LLM API HTTP {exc.code}: {err_body}")
                    time.sleep(2.0 * (attempt + 1))
                    continue
                raise RuntimeError(f"LLM API HTTP {exc.code}: {err_body}") from exc
            except (urllib.error.URLError, http.client.HTTPException, TimeoutError, OSError) as exc:
                last_exc = RuntimeError(f"LLM API network error: {exc}")
                if attempt < 2:
                    time.sleep(2.0 * (attempt + 1))
                    continue
                raise last_exc from exc
        if body is None:
            raise last_exc or RuntimeError("LLM API failed with empty response.")

        choice = body["choices"][0]
        message = choice["message"]
        content = message.get("content") or ""

        parsed_calls: List[ToolCall] = []
        for tc in message.get("tool_calls") or []:
            fn = tc.get("function", {})
            raw_args = fn.get("arguments", "{}")
            try:
                args = json.loads(raw_args) if isinstance(raw_args, str) else dict(raw_args)
            except json.JSONDecodeError:
                args = {"_raw": raw_args}
            parsed_calls.append(
                ToolCall(
                    id=tc.get("id", ""),
                    name=fn.get("name", ""),
                    arguments=args,
                    raw_arguments=raw_args if isinstance(raw_args, str) else json.dumps(raw_args),
                )
            )

        usage = body.get("usage") or {}
        return LLMResponse(
            content=content,
            tool_calls=parsed_calls,
            prompt_tokens=int(usage.get("prompt_tokens", 0)),
            completion_tokens=int(usage.get("completion_tokens", 0)),
            raw_message=message,
        )
