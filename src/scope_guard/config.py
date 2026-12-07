from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Optional


def load_dotenv_file(env_path: Optional[Path] = None) -> None:
    """Minimal .env loader without external dependencies."""
    candidates = [env_path] if env_path else [Path.cwd() / ".env", Path(__file__).resolve().parents[2] / ".env"]
    for path in candidates:
        if path and path.is_file():
            for raw_line in path.read_text(encoding="utf-8").splitlines():
                line = raw_line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, value = line.split("=", 1)
                key = key.strip()
                value = value.strip().strip('"').strip("'")
                if key and key not in os.environ:
                    os.environ[key] = value
            break


@dataclass
class LLMConfig:
    base_url: str
    api_key: str
    model: str
    reviewer_model: str
    timeout: int = 60
    planner_base_url: Optional[str] = None
    planner_api_key: Optional[str] = None
    planner_model: Optional[str] = None
    planner_reasoning_effort: Optional[str] = None
    planner_timeout: Optional[int] = None

    def for_planner(self) -> "LLMConfig":
        """Return an LLMConfig resolved for the scope planner (falls back to main config)."""
        resolved_base = (self.planner_base_url or self.base_url).rstrip("/")
        if self.planner_api_key is not None:
            resolved_key = self.planner_api_key
        elif self.planner_base_url and self.planner_base_url.rstrip("/") != self.base_url.rstrip("/"):
            # Do not leak the cloud API key to a different planner endpoint (e.g. local Ollama)
            resolved_key = ""
        else:
            resolved_key = self.api_key
        resolved_model = self.planner_model or self.model
        if self.planner_timeout is not None:
            resolved_timeout = self.planner_timeout
        elif self.planner_base_url:
            resolved_timeout = max(self.timeout, 120)
        else:
            resolved_timeout = self.timeout
        return LLMConfig(
            base_url=resolved_base,
            api_key=resolved_key,
            model=resolved_model,
            reviewer_model=self.reviewer_model,
            timeout=resolved_timeout,
            planner_base_url=resolved_base,
            planner_api_key=resolved_key,
            planner_model=resolved_model,
            planner_reasoning_effort=self.planner_reasoning_effort,
            planner_timeout=resolved_timeout,
        )

    @classmethod
    def from_env(
        cls,
        model: Optional[str] = None,
        base_url: Optional[str] = None,
        api_key: Optional[str] = None,
        reviewer_model: Optional[str] = None,
        planner_model: Optional[str] = None,
        planner_base_url: Optional[str] = None,
        planner_api_key: Optional[str] = None,
        planner_reasoning_effort: Optional[str] = None,
        planner_timeout: Optional[int] = None,
    ) -> "LLMConfig":
        load_dotenv_file()
        resolved_base = (base_url or os.environ.get("OPENAI_BASE_URL") or "https://api.openai.com/v1").rstrip("/")
        resolved_key = api_key or os.environ.get("OPENAI_API_KEY") or ""
        resolved_model = model or os.environ.get("OPENAI_MODEL") or "gpt-4o-mini"
        resolved_reviewer = reviewer_model or os.environ.get("REVIEWER_MODEL") or resolved_model
        timeout = int(os.environ.get("OPENAI_TIMEOUT", "60"))

        raw_p_base = planner_base_url if planner_base_url is not None else os.environ.get("PLANNER_BASE_URL")
        resolved_p_base = raw_p_base.strip().rstrip("/") if raw_p_base and raw_p_base.strip() else None

        raw_p_key = planner_api_key if planner_api_key is not None else os.environ.get("PLANNER_API_KEY")
        resolved_p_key = raw_p_key.strip() if raw_p_key is not None and raw_p_key.strip() else None

        raw_p_model = planner_model if planner_model is not None else os.environ.get("PLANNER_MODEL")
        resolved_p_model = raw_p_model.strip() if raw_p_model and raw_p_model.strip() else None

        raw_p_effort = (
            planner_reasoning_effort
            if planner_reasoning_effort is not None
            else os.environ.get("PLANNER_REASONING_EFFORT")
        )
        resolved_p_effort = raw_p_effort.strip().lower() if raw_p_effort and raw_p_effort.strip() else None

        raw_p_timeout = planner_timeout if planner_timeout is not None else os.environ.get("PLANNER_TIMEOUT")
        resolved_p_timeout = int(raw_p_timeout) if raw_p_timeout is not None and str(raw_p_timeout).strip() else None

        return cls(
            base_url=resolved_base,
            api_key=resolved_key,
            model=resolved_model,
            reviewer_model=resolved_reviewer,
            timeout=timeout,
            planner_base_url=resolved_p_base,
            planner_api_key=resolved_p_key,
            planner_model=resolved_p_model,
            planner_reasoning_effort=resolved_p_effort,
            planner_timeout=resolved_p_timeout,
        )
