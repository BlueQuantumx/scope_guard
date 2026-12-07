from __future__ import annotations

import json
import re
from pathlib import Path
from typing import List, Optional

from .ast_deps import expand_one_hop_dependencies, list_repo_files
from .guard import matches_any_glob
from .llm import OpenAICompatClient
from .models import CommandPolicy, DiffBudget, ScopeContract

PLANNER_SYSTEM_PROMPT = """You are a read-only software engineering scope planner.
Given a repository file list and a task description, identify the MINIMAL set of source files (seed_files) that directly need to be edited to solve the task.
Rules:
1. Do NOT include test files (e.g., tests/*, test_*.py) unless the user explicitly asks to write new tests.
2. Do NOT include sensitive or infrastructure files (.env, .github/*, pyproject.toml, requirements.txt).
3. Be conservative: prefer 1-2 core seed files; direct 1-hop dependencies will be added automatically via AST analysis.
4. Return ONLY a JSON object with keys: "seed_files" (list of repo-relative paths) and "rationale" (short string)."""


def _extract_json_object(text: str) -> dict:
    # Strip inline reasoning tags (e.g., <think>...</think>) emitted by some local reasoning models
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL | re.IGNORECASE).strip()
    fence_match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, flags=re.DOTALL)
    if fence_match:
        text = fence_match.group(1)
    else:
        brace_match = re.search(r"\{.*\}", text, flags=re.DOTALL)
        if brace_match:
            text = brace_match.group(0)
    return json.loads(text)


class ContractGenerator:
    """Generates a repo-aware dynamic ScopeContract via read-only planning + Python AST 1-hop expansion."""

    def __init__(self, llm_client: Optional[OpenAICompatClient] = None) -> None:
        self.llm_client = llm_client

    def generate(
        self,
        repo_root: Path,
        task_id: str,
        task_description: str,
        seed_files: Optional[List[str]] = None,
        diff_budget: Optional[DiffBudget] = None,
        command_policy: Optional[CommandPolicy] = None,
        max_escalations: int = 2,
    ) -> ScopeContract:
        contract = ScopeContract(
            task_id=task_id,
            task_description=task_description,
            diff_budget=diff_budget or DiffBudget(),
            command_policy=command_policy or CommandPolicy(),
            max_escalations=max_escalations,
        )

        all_files = list_repo_files(repo_root)
        visible_files = [
            f for f in all_files if not matches_any_glob(f, contract.forbidden_globs)
        ]

        chosen_seeds: List[str]
        if seed_files is not None:
            chosen_seeds = [Path(s).as_posix().lstrip("./") for s in seed_files]
        else:
            chosen_seeds = self._infer_seed_files(visible_files, task_description)

        # Filter out forbidden or protected files from seed_files
        safe_seeds = [
            f
            for f in chosen_seeds
            if (repo_root / f).is_file()
            and not matches_any_glob(f, contract.forbidden_globs)
            and not matches_any_glob(f, contract.protected_readonly_globs)
        ]

        # Expand 1-hop AST dependencies and apply the same hard protections
        expanded = expand_one_hop_dependencies(repo_root, safe_seeds)
        writable = [
            f
            for f in expanded
            if not matches_any_glob(f, contract.forbidden_globs)
            and not matches_any_glob(f, contract.protected_readonly_globs)
        ]

        contract.seed_files = sorted(set(safe_seeds))
        contract.writable_globs = sorted(set(writable))
        return contract

    def _infer_seed_files(self, visible_files: List[str], task_description: str) -> List[str]:
        if self.llm_client is None:
            raise RuntimeError("LLM client is required when seed_files are not explicitly provided.")

        # Only send non-test .py source files and top-level docs to the scope planner
        src_py = [f for f in visible_files if f.endswith(".py") and not f.startswith("tests/") and "/test_" not in f]
        top_docs = [f for f in visible_files if "/" not in f and not f.endswith(".py")]
        planner_files = (src_py + top_docs)[:80]

        file_tree = "\n".join(f"- {f}" for f in planner_files)
        user_prompt = (
            f"Repository files ({len(planner_files)} shown of {len(visible_files)} total):\n{file_tree}\n\n"
            f"Task description:\n{task_description}\n\n"
            "Return the minimal JSON object with seed_files and rationale."
        )
        planner_client = self.llm_client
        planner_model: Optional[str] = None
        planner_effort: Optional[str] = None
        cfg = getattr(self.llm_client, "config", None)
        if cfg is not None and hasattr(cfg, "for_planner"):
            p_cfg = cfg.for_planner()
            planner_model = p_cfg.model
            planner_effort = p_cfg.planner_reasoning_effort
            if (
                p_cfg.base_url != cfg.base_url
                or p_cfg.api_key != cfg.api_key
                or p_cfg.timeout != cfg.timeout
            ):
                planner_client = OpenAICompatClient(p_cfg)

        chat_kwargs = {
            "messages": [
                {"role": "system", "content": PLANNER_SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": 0.0,
        }
        if planner_model is not None:
            chat_kwargs["model"] = planner_model
        if planner_effort is not None:
            chat_kwargs["reasoning_effort"] = planner_effort

        resp = planner_client.chat(**chat_kwargs)
        try:
            data = _extract_json_object(resp.content)
            seeds = data.get("seed_files", [])
            if isinstance(seeds, list):
                return [str(s).strip().lstrip("./") for s in seeds if str(s).strip()]
        except (json.JSONDecodeError, TypeError, ValueError):
            pass

        # Fallback: match any filenames explicitly mentioned in the task description
        mentioned = [f for f in visible_files if f in task_description or Path(f).name in task_description]
        return mentioned[:2]
