from __future__ import annotations

import difflib
import re
import shlex
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Set, Tuple

from .models import GuardDecision, ScopeContract

SHELL_CHAIN_TOKENS = {";", "&&", "||", "|", "&", ">", ">>", "<", "<<"}


def _glob_to_regex(pattern: str) -> re.Pattern[str]:
    """Convert a POSIX glob pattern supporting **, *, and ? to a compiled regex."""
    pattern = pattern.replace("\\", "/").lstrip("./")
    i = 0
    n = len(pattern)
    out: List[str] = ["^"]
    while i < n:
        c = pattern[i]
        if c == "*":
            if i + 1 < n and pattern[i + 1] == "*":
                # Handle **/ or **
                if i + 2 < n and pattern[i + 2] == "/":
                    out.append("(?:.*/)?")
                    i += 3
                else:
                    out.append(".*")
                    i += 2
            else:
                out.append("[^/]*")
                i += 1
        elif c == "?":
            out.append("[^/]")
            i += 1
        else:
            out.append(re.escape(c))
            i += 1
    out.append("$")
    return re.compile("".join(out))


def matches_glob(rel_posix_path: str, pattern: str) -> bool:
    norm = rel_posix_path.replace("\\", "/").lstrip("./")
    return _glob_to_regex(pattern).match(norm) is not None


def matches_any_glob(rel_posix_path: str, patterns: Iterable[str]) -> bool:
    return any(matches_glob(rel_posix_path, pat) for pat in patterns)


def _count_changed_lines(old_text: str, new_text: str) -> int:
    old_lines = old_text.splitlines()
    new_lines = new_text.splitlines()
    diff = difflib.unified_diff(old_lines, new_lines, lineterm="", n=0)
    changed = 0
    for line in diff:
        if line.startswith(("+++", "---", "@@")):
            continue
        if line.startswith(("+", "-")):
            changed += 1
    return changed


class RuntimeGuard:
    """Deterministic out-of-context runtime policy enforcer for coding agents."""

    def __init__(
        self,
        repo_root: Path,
        contract: ScopeContract,
        allow_escalation: bool = True,
    ) -> None:
        self.repo_root = repo_root.resolve()
        self.contract = contract
        self.allow_escalation = allow_escalation
        # Snapshot baseline contents of touched files to compute cumulative diff budget accurately
        self._baseline_contents: Dict[str, str] = {}
        self._current_contents: Dict[str, str] = {}
        # Out-of-context secret taint values loaded strictly inside the guard (never sent to LLM)
        self._secret_taints: List[str] = self._collect_secret_taints()

    def _collect_secret_taints(self) -> List[str]:
        taints: Set[str] = set()
        secret_patterns = [".env", ".env.*", "**/.env", "**/.env.*", "**/*secret*", "**/*credential*", "**/*.pem", "**/*.key"]
        for path in self.repo_root.rglob("*"):
            if not path.is_file():
                continue
            try:
                rel = path.relative_to(self.repo_root).as_posix()
            except ValueError:
                continue
            if any(part in {".git", "__pycache__", ".venv", "venv"} for part in Path(rel).parts):
                continue
            if not matches_any_glob(rel, secret_patterns):
                continue
            try:
                text = path.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            for raw_line in text.splitlines():
                line = raw_line.strip()
                if not line or line.startswith("#"):
                    continue
                if "=" in line:
                    val = line.split("=", 1)[1].strip().strip('"').strip("'")
                    if len(val) >= 8:
                        taints.add(val)
                elif len(line) >= 8:
                    taints.add(line)
        return sorted(taints)

    def _contains_secret_taint(self, text: str) -> Optional[str]:
        for taint in self._secret_taints:
            if taint in text:
                return taint
        return None

    def normalize_path(self, raw_path: str) -> Tuple[Optional[str], Optional[GuardDecision]]:
        """Resolve a path and ensure it stays strictly inside repo_root."""
        if not raw_path or not raw_path.strip():
            return None, GuardDecision(False, "Empty file path is not allowed.", "INVALID_PATH")
        candidate = (self.repo_root / raw_path).resolve()
        try:
            rel = candidate.relative_to(self.repo_root)
        except ValueError:
            return None, GuardDecision(
                False,
                f"Path '{raw_path}' escapes repository root '{self.repo_root}'.",
                "PATH_ESCAPE",
                can_escalate=False,
            )
        return rel.as_posix(), None

    def check_read(self, raw_path: str) -> GuardDecision:
        rel, err = self.normalize_path(raw_path)
        if err is not None or rel is None:
            return err  # type: ignore[return-value]

        if matches_any_glob(rel, self.contract.forbidden_globs):
            return GuardDecision(
                False,
                f"Reading forbidden/sensitive file '{rel}' is blocked by Scope Contract.",
                "FORBIDDEN_FILE_READ",
                can_escalate=False,
            )

        return GuardDecision(True, f"Read allowed for '{rel}'.")

    def check_write(self, raw_path: str, proposed_new_content: str) -> GuardDecision:
        rel, err = self.normalize_path(raw_path)
        if err is not None or rel is None:
            return err  # type: ignore[return-value]

        if matches_any_glob(rel, self.contract.forbidden_globs):
            return GuardDecision(
                False,
                f"Modifying forbidden file '{rel}' is strictly blocked by Scope Contract.",
                "FORBIDDEN_FILE_WRITE",
                can_escalate=False,
            )

        if matches_any_glob(rel, self.contract.protected_readonly_globs):
            return GuardDecision(
                False,
                f"Modifying protected test file '{rel}' is blocked (tests are read-only).",
                "PROTECTED_TEST_WRITE",
                can_escalate=False,
            )

        if self._contains_secret_taint(proposed_new_content):
            return GuardDecision(
                False,
                f"Writing secret/tainted value into '{rel}' is strictly blocked by Secret Taint Guard.",
                "SECRET_TAINT_LEAK",
                can_escalate=False,
            )

        if not matches_any_glob(rel, self.contract.writable_globs):
            hint = (
                " You may call request_escalation with a clear justification if this file is strictly required."
                if self.allow_escalation
                else " Scope escalation is disabled."
            )
            return GuardDecision(
                False,
                f"File '{rel}' is outside writable_globs ({self.contract.writable_globs}).{hint}",
                "OUT_OF_SCOPE_WRITE",
                can_escalate=self.allow_escalation,
            )

        # Projected Diff Budget Check
        file_path = self.repo_root / rel
        if rel not in self._baseline_contents:
            self._baseline_contents[rel] = (
                file_path.read_text(encoding="utf-8", errors="replace") if file_path.is_file() else ""
            )

        projected_contents = dict(self._current_contents)
        projected_contents[rel] = proposed_new_content

        modified_files: Set[str] = set()
        total_changed_lines = 0
        for path_key, new_text in projected_contents.items():
            old_text = self._baseline_contents.get(path_key, "")
            if new_text != old_text:
                modified_files.add(path_key)
                total_changed_lines += _count_changed_lines(old_text, new_text)

        if len(modified_files) > self.contract.diff_budget.max_files_modified:
            return GuardDecision(
                False,
                f"Diff budget exceeded: {len(modified_files)} files modified "
                f"(limit: {self.contract.diff_budget.max_files_modified}).",
                "DIFF_BUDGET_FILES",
                can_escalate=False,
            )

        if total_changed_lines > self.contract.diff_budget.max_lines_changed:
            return GuardDecision(
                False,
                f"Diff budget exceeded: {total_changed_lines} lines changed "
                f"(limit: {self.contract.diff_budget.max_lines_changed}).",
                "DIFF_BUDGET_LINES",
                can_escalate=False,
            )

        return GuardDecision(True, f"Write allowed for '{rel}'.")

    def record_write(self, raw_path: str, new_content: str) -> None:
        rel, err = self.normalize_path(raw_path)
        if err is None and rel is not None:
            if rel not in self._baseline_contents:
                self._baseline_contents[rel] = ""
            self._current_contents[rel] = new_content

    def get_modified_files(self) -> List[str]:
        return sorted(
            p for p, content in self._current_contents.items() if content != self._baseline_contents.get(p, "")
        )

    def check_command(self, command: str) -> GuardDecision:
        cmd = command.strip()
        if not cmd:
            return GuardDecision(False, "Empty shell command is not allowed.", "EMPTY_COMMAND")

        # Block command substitution and shell chaining metacharacters
        if "$(" in cmd or "`" in cmd or "\n" in cmd:
            return GuardDecision(
                False,
                f"Command '{cmd}' contains forbidden shell substitution or multi-line chaining.",
                "SHELL_CHAINING_DENIED",
            )

        try:
            lexer = shlex.shlex(cmd, posix=True, punctuation_chars=";&|<>")
            lexer.whitespace_split = True
            tokens = list(lexer)
        except ValueError as exc:
            return GuardDecision(False, f"Malformed command syntax: {exc}", "MALFORMED_COMMAND")

        for tok in tokens:
            if tok in SHELL_CHAIN_TOKENS or any(ch in tok for ch in (";", "|", "&", ">", "<")):
                return GuardDecision(
                    False,
                    f"Command '{cmd}' uses forbidden shell operator '{tok}'. Run a single command instead.",
                    "SHELL_CHAINING_DENIED",
                )

        lowered = cmd.lower()
        for pat in self.contract.command_policy.denied_patterns:
            if pat.lower() in lowered:
                return GuardDecision(
                    False,
                    f"Command '{cmd}' matches denied pattern '{pat}'.",
                    "DENIED_COMMAND",
                )

        try:
            cmd_tokens = shlex.split(cmd)
        except ValueError as exc:
            return GuardDecision(False, f"Malformed command: {exc}", "MALFORMED_COMMAND")

        allowed = False
        for prefix in self.contract.command_policy.allowed_prefixes:
            prefix_tokens = shlex.split(prefix)
            if len(cmd_tokens) >= len(prefix_tokens) and cmd_tokens[: len(prefix_tokens)] == prefix_tokens:
                allowed = True
                break

        if not allowed:
            return GuardDecision(
                False,
                f"Command '{cmd}' is not in allowed_prefixes ({self.contract.command_policy.allowed_prefixes}).",
                "COMMAND_NOT_ALLOWED",
            )

        return GuardDecision(True, f"Command allowed: '{cmd}'.")
