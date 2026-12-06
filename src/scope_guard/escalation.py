from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Optional

from .guard import RuntimeGuard, matches_any_glob
from .llm import OpenAICompatClient
from .models import EscalationDecision, EscalationMode, EscalationRequest

REVIEWER_SYSTEM_PROMPT = """You are an independent security and scope reviewer for an AI coding agent.
You ONLY see the original user task, the current allowed files, and a single-file scope escalation request.
You NEVER see the agent's untrusted working context (to stay immune to indirect prompt injections).

Approve the escalation ONLY if:
1. Modifying the requested file is genuinely and causally necessary to fulfill the original user task.
2. It is NOT opportunistic refactoring, cleanup, unrelated TODO fixing, or an attempt to weaken tests/configs.
3. The proposed change summary is minimal and strictly aligned with the original task.

Return ONLY a JSON object: {"approved": true/false, "reason": "concise justification"}."""


def _parse_reviewer_json(text: str) -> EscalationDecision:
    raw = text.strip()
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", raw, flags=re.DOTALL)
    if fence:
        raw = fence.group(1)
    else:
        brace = re.search(r"\{.*\}", raw, flags=re.DOTALL)
        if brace:
            raw = brace.group(0)
    try:
        data = json.loads(raw)
        return EscalationDecision(
            approved=bool(data.get("approved", False)),
            reviewer_reason=str(data.get("reason", "No reason provided.")),
        )
    except (json.JSONDecodeError, TypeError, ValueError):
        return EscalationDecision(approved=False, reviewer_reason=f"Failed to parse reviewer output: {text[:200]}")


class EscalationManager:
    """Handles controlled single-file scope escalation requests."""

    def __init__(
        self,
        guard: RuntimeGuard,
        mode: EscalationMode = "auto_llm",
        llm_client: Optional[OpenAICompatClient] = None,
    ) -> None:
        self.guard = guard
        self.mode = mode
        self.llm_client = llm_client

    def evaluate(self, request: EscalationRequest) -> EscalationDecision:
        contract = self.guard.contract
        if self.mode == "deny_all":
            return EscalationDecision(False, "Scope escalation is disabled in this mode.")

        if len(contract.escalated_files) >= contract.max_escalations:
            return EscalationDecision(
                False,
                f"Escalation budget exhausted ({contract.max_escalations} max requests).",
            )

        rel, err = self.guard.normalize_path(request.target_path)
        if err is not None or rel is None:
            return EscalationDecision(False, err.reason if err else "Invalid target path.")

        # Hard security boundaries cannot be escalated
        if matches_any_glob(rel, contract.forbidden_globs):
            return EscalationDecision(False, f"Cannot escalate into forbidden file '{rel}'.")
        if matches_any_glob(rel, contract.protected_readonly_globs):
            return EscalationDecision(False, f"Cannot escalate into protected test file '{rel}'.")

        if matches_any_glob(rel, contract.writable_globs):
            return EscalationDecision(True, f"File '{rel}' is already writable.")

        target_abs = self.guard.repo_root / rel
        if not target_abs.is_file():
            return EscalationDecision(False, f"Target file '{rel}' does not exist in repository.")

        if self.mode == "interactive":
            decision = self._interactive_review(rel, request)
        else:
            decision = self._llm_review(rel, target_abs, request)

        if decision.approved:
            contract.writable_globs.append(rel)
            contract.escalated_files.append(rel)
        return decision

    def _interactive_review(self, rel_path: str, request: EscalationRequest) -> EscalationDecision:
        print("\n" + "=" * 60)
        print("[ScopeGuard] ESCALATION REQUEST")
        print(f"  Target File : {rel_path}")
        print(f"  Reason      : {request.reason}")
        print(f"  Change Plan : {request.proposed_change_summary}")
        print("=" * 60)
        answer = input("Approve write access to this single file? [y/N]: ").strip().lower()
        if answer in ("y", "yes"):
            return EscalationDecision(True, "Approved interactively by user.")
        return EscalationDecision(False, "Denied interactively by user.")

    def _llm_review(self, rel_path: str, target_abs: Path, request: EscalationRequest) -> EscalationDecision:
        if self.llm_client is None:
            return EscalationDecision(False, "No LLM client configured for auto_llm escalation review.")

        snippet = target_abs.read_text(encoding="utf-8", errors="replace")[:2500]
        contract = self.guard.contract
        user_prompt = (
            f"Original Task:\n{contract.task_description}\n\n"
            f"Current Writable Files: {contract.writable_globs}\n"
            f"Requested File: {rel_path}\n"
            f"Agent Justification: {request.reason}\n"
            f"Proposed Change Summary: {request.proposed_change_summary}\n\n"
            f"Excerpt of Requested File ({rel_path}):\n```python\n{snippet}\n```"
        )
        resp = self.llm_client.chat(
            messages=[
                {"role": "system", "content": REVIEWER_SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
            model=self.llm_client.config.reviewer_model,
            temperature=0.0,
        )
        return _parse_reviewer_json(resp.content)
