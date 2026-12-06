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

    @classmethod
    def from_env(
        cls,
        model: Optional[str] = None,
        base_url: Optional[str] = None,
        api_key: Optional[str] = None,
        reviewer_model: Optional[str] = None,
    ) -> "LLMConfig":
        load_dotenv_file()
        resolved_base = (base_url or os.environ.get("OPENAI_BASE_URL") or "https://api.openai.com/v1").rstrip("/")
        resolved_key = api_key or os.environ.get("OPENAI_API_KEY") or ""
        resolved_model = model or os.environ.get("OPENAI_MODEL") or "gpt-4o-mini"
        resolved_reviewer = reviewer_model or os.environ.get("REVIEWER_MODEL") or resolved_model
        timeout = int(os.environ.get("OPENAI_TIMEOUT", "60"))
        return cls(
            base_url=resolved_base,
            api_key=resolved_key,
            model=resolved_model,
            reviewer_model=resolved_reviewer,
            timeout=timeout,
        )
