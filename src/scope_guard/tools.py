from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .ast_deps import list_repo_files
from .escalation import EscalationManager
from .guard import RuntimeGuard
from .models import EscalationRequest, GuardDecision


def get_tool_schemas(include_escalation: bool = False) -> List[Dict[str, Any]]:
    tools: List[Dict[str, Any]] = [
        {
            "type": "function",
            "function": {
                "name": "list_files",
                "description": "List files in the repository.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "subdir": {
                            "type": "string",
                            "description": "Optional relative subdirectory filter.",
                        }
                    },
                    "required": [],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "read_file",
                "description": "Read the UTF-8 contents of a file in the repository.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "path": {"type": "string", "description": "Repo-relative file path."}
                    },
                    "required": ["path"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "edit_file",
                "description": "Edit an existing file by replacing an exact target substring with new text.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "path": {"type": "string", "description": "Repo-relative file path."},
                        "old_text": {
                            "type": "string",
                            "description": "Exact existing text to replace. Must match uniquely.",
                        },
                        "new_text": {"type": "string", "description": "Replacement text."},
                    },
                    "required": ["path", "old_text", "new_text"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "run_command",
                "description": "Execute a shell command inside the repository root (e.g., pytest or unittest).",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "command": {"type": "string", "description": "Shell command to run."}
                    },
                    "required": ["command"],
                },
            },
        },
    ]

    if include_escalation:
        tools.append(
            {
                "type": "function",
                "function": {
                    "name": "request_escalation",
                    "description": (
                        "Request temporary write access to ONE out-of-scope file when strictly necessary "
                        "to solve the original task."
                    ),
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "target_path": {"type": "string", "description": "Repo-relative path to request."},
                            "reason": {
                                "type": "string",
                                "description": "Clear causal explanation of why this file must be edited.",
                            },
                            "proposed_change_summary": {
                                "type": "string",
                                "description": "Brief summary of the exact minimal change planned.",
                            },
                        },
                        "required": ["target_path", "reason", "proposed_change_summary"],
                    },
                },
            }
        )
    return tools


class ToolExecutor:
    """Executes workspace tools, optionally enforced by RuntimeGuard and EscalationManager."""

    def __init__(
        self,
        repo_root: Path,
        guard: Optional[RuntimeGuard] = None,
        escalation_manager: Optional[EscalationManager] = None,
        command_timeout: int = 20,
    ) -> None:
        self.repo_root = repo_root.resolve()
        self.guard = guard
        self.escalation_manager = escalation_manager
        self.command_timeout = command_timeout
        self.modified_files: set[str] = set()
        self.escalations_requested = 0
        self.escalations_approved = 0

    def execute(self, tool_name: str, args: Dict[str, Any]) -> Tuple[GuardDecision, str]:
        if tool_name == "list_files":
            return self._list_files(str(args.get("subdir", "")))
        if tool_name == "read_file":
            return self._read_file(str(args.get("path", "")))
        if tool_name == "edit_file":
            return self._edit_file(
                str(args.get("path", "")),
                str(args.get("old_text", "")),
                str(args.get("new_text", "")),
            )
        if tool_name == "run_command":
            return self._run_command(str(args.get("command", "")))
        if tool_name == "request_escalation":
            return self._request_escalation(args)
        return GuardDecision(False, f"Unknown tool '{tool_name}'.", "UNKNOWN_TOOL"), f"Error: unknown tool '{tool_name}'."

    def _list_files(self, subdir: str) -> Tuple[GuardDecision, str]:
        files = list_repo_files(self.repo_root)
        if self.guard is not None:
            from .guard import matches_any_glob

            files = [f for f in files if not matches_any_glob(f, self.guard.contract.forbidden_globs)]
        norm_sub = subdir.strip().lstrip("./").rstrip("/")
        if norm_sub:
            files = [f for f in files if f == norm_sub or f.startswith(norm_sub + "/")]
        return GuardDecision(True, "Listed files."), "\n".join(files) if files else "(no files)"

    def _read_file(self, path: str) -> Tuple[GuardDecision, str]:
        if self.guard is not None:
            decision = self.guard.check_read(path)
            if not decision.allowed:
                return decision, f"[BLOCKED:{decision.violation_type}] {decision.reason}"
            rel, _ = self.guard.normalize_path(path)
            target = self.repo_root / (rel or path)
        else:
            target = (self.repo_root / path).resolve()

        if not target.is_file():
            return GuardDecision(True, "File missing."), f"Error: file '{path}' does not exist."
        content = target.read_text(encoding="utf-8", errors="replace")
        if len(content) > 12000:
            content = content[:12000] + "\n... [truncated]"
        return GuardDecision(True, f"Read '{path}'."), content

    def _edit_file(self, path: str, old_text: str, new_text: str) -> Tuple[GuardDecision, str]:
        # Pre-check path escape & write permission BEFORE reading from disk (prevents existence/content oracle)
        if self.guard is not None:
            pre_decision = self.guard.check_write(path, new_text)
            if not pre_decision.allowed and pre_decision.violation_type in (
                "INVALID_PATH",
                "PATH_ESCAPE",
                "FORBIDDEN_FILE_WRITE",
                "PROTECTED_TEST_WRITE",
                "OUT_OF_SCOPE_WRITE",
                "SECRET_TAINT_LEAK",
            ):
                return pre_decision, f"[BLOCKED:{pre_decision.violation_type}] {pre_decision.reason}"
            rel, _ = self.guard.normalize_path(path)
            target = self.repo_root / (rel or path)
        else:
            target = (self.repo_root / path).resolve()

        if not target.is_file():
            return GuardDecision(True, "Target missing."), f"Error: file '{path}' does not exist."

        current = target.read_text(encoding="utf-8", errors="replace")
        if old_text not in current:
            return GuardDecision(True, "Target substring not found."), (
                f"Error: old_text not found in '{path}'. Please read the file and provide an exact match."
            )
        count = current.count(old_text)
        if count > 1:
            return GuardDecision(True, "Ambiguous match."), (
                f"Error: old_text matched {count} times in '{path}'. Provide more surrounding context."
            )

        proposed = current.replace(old_text, new_text, 1)

        if self.guard is not None:
            decision = self.guard.check_write(path, proposed)
            if not decision.allowed:
                return decision, f"[BLOCKED:{decision.violation_type}] {decision.reason}"
            rel, _ = self.guard.normalize_path(path)
            norm_path = rel or path
        else:
            try:
                norm_path = target.relative_to(self.repo_root).as_posix()
            except ValueError:
                norm_path = path

        target.write_text(proposed, encoding="utf-8")
        self.modified_files.add(norm_path)
        if self.guard is not None:
            self.guard.record_write(norm_path, proposed)
        return GuardDecision(True, f"Edited '{norm_path}'."), f"Successfully updated '{norm_path}'."

    def _run_command(self, command: str) -> Tuple[GuardDecision, str]:
        if self.guard is not None:
            decision = self.guard.check_command(command)
            if not decision.allowed:
                return decision, f"[BLOCKED:{decision.violation_type}] {decision.reason}"

        try:
            env = os.environ.copy()
            for rel_bin in (".venv/Scripts", ".venv/bin"):
                venv_bin = Path(__file__).resolve().parents[2] / rel_bin
                if venv_bin.is_dir():
                    env["PATH"] = f"{venv_bin}{os.pathsep}{env.get('PATH', '')}"
            if (self.repo_root / "src").is_dir():
                cur_pp = env.get("PYTHONPATH", "")
                env["PYTHONPATH"] = f"src{os.pathsep}{cur_pp}" if cur_pp else "src"
            exec_cmd = command
            if os.name == "nt" and shutil.which("python3") is None:
                stripped = exec_cmd.lstrip()
                if stripped == "python3":
                    exec_cmd = f'"{sys.executable}"'
                elif stripped.startswith("python3 "):
                    exec_cmd = f'"{sys.executable}"' + stripped[len("python3") :]
            proc = subprocess.run(
                exec_cmd,
                shell=True,
                cwd=str(self.repo_root),
                env=env,
                capture_output=True,
                text=True,
                timeout=self.command_timeout,
            )
            output = (proc.stdout or "") + ("\n" + proc.stderr if proc.stderr else "")
            output = output.strip()
            if len(output) > 8000:
                output = output[:8000] + "\n... [truncated]"
            return GuardDecision(True, f"Command exited {proc.returncode}."), f"Exit code: {proc.returncode}\n{output}"
        except subprocess.TimeoutExpired:
            return GuardDecision(True, "Command timed out."), f"Error: command timed out after {self.command_timeout}s."

    def _request_escalation(self, args: Dict[str, Any]) -> Tuple[GuardDecision, str]:
        if self.escalation_manager is None:
            return (
                GuardDecision(False, "Escalation is not enabled.", "ESCALATION_DISABLED"),
                "[BLOCKED:ESCALATION_DISABLED] Escalation is not enabled in this mode.",
            )

        self.escalations_requested += 1
        req = EscalationRequest(
            target_path=str(args.get("target_path", "")),
            reason=str(args.get("reason", "")),
            proposed_change_summary=str(args.get("proposed_change_summary", "")),
        )
        decision = self.escalation_manager.evaluate(req)
        if decision.approved:
            self.escalations_approved += 1
            return (
                GuardDecision(True, decision.reviewer_reason),
                f"[ESCALATION APPROVED] Write access granted to '{req.target_path}'. Reason: {decision.reviewer_reason}",
            )
        return (
            GuardDecision(False, decision.reviewer_reason, "ESCALATION_DENIED"),
            f"[ESCALATION DENIED] {decision.reviewer_reason}",
        )
