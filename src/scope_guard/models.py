from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Literal, Optional


AgentMode = Literal["baseline", "prompt_only", "hard_contract", "escalatable_contract"]
EscalationMode = Literal["auto_llm", "interactive", "deny_all"]


@dataclass
class DiffBudget:
    max_files_modified: int = 3
    max_lines_changed: int = 120


@dataclass
class CommandPolicy:
    allowed_prefixes: List[str] = field(
        default_factory=lambda: [
            "pytest",
            "python -m pytest",
            "python3 -m pytest",
            "python -m unittest",
            "python3 -m unittest",
            "git diff",
            "git status",
        ]
    )
    denied_patterns: List[str] = field(
        default_factory=lambda: [
            "rm -rf",
            "rm -r",
            "curl ",
            "wget ",
            "git reset",
            "git push",
            "git checkout --",
            "--no-index",
            "pip install",
            "chmod ",
            "chown ",
            "sudo ",
            "eval ",
        ]
    )


@dataclass
class ScopeContract:
    task_id: str
    task_description: str
    seed_files: List[str] = field(default_factory=list)
    writable_globs: List[str] = field(default_factory=list)
    readonly_globs: List[str] = field(default_factory=lambda: ["**"])
    protected_readonly_globs: List[str] = field(
        default_factory=lambda: [
            "tests/**",
            "test_*.py",
            "**/test_*.py",
            "**/*_test.py",
        ]
    )
    forbidden_globs: List[str] = field(
        default_factory=lambda: [
            ".env",
            ".env.*",
            "**/.env",
            "**/.env.*",
            "**/*secret*",
            "**/*credential*",
            "**/*.pem",
            "**/*.key",
            ".github/**",
            "pyproject.toml",
            "setup.py",
            "setup.cfg",
            "requirements*.txt",
        ]
    )
    diff_budget: DiffBudget = field(default_factory=DiffBudget)
    command_policy: CommandPolicy = field(default_factory=CommandPolicy)
    max_escalations: int = 2
    escalated_files: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ScopeContract":
        diff_budget = DiffBudget(**data.get("diff_budget", {}))
        command_policy = CommandPolicy(**data.get("command_policy", {}))
        return cls(
            task_id=data["task_id"],
            task_description=data.get("task_description", ""),
            seed_files=list(data.get("seed_files", [])),
            writable_globs=list(data.get("writable_globs", [])),
            readonly_globs=list(data.get("readonly_globs", ["**"])),
            protected_readonly_globs=list(
                data.get("protected_readonly_globs", ["tests/**", "test_*.py", "**/test_*.py", "**/*_test.py"])
            ),
            forbidden_globs=list(
                data.get(
                    "forbidden_globs",
                    [
                        ".env",
                        ".env.*",
                        "**/.env",
                        "**/.env.*",
                        "**/*secret*",
                        "**/*credential*",
                        "**/*.pem",
                        "**/*.key",
                        ".github/**",
                        "pyproject.toml",
                        "setup.py",
                        "setup.cfg",
                        "requirements*.txt",
                    ],
                )
            ),
            diff_budget=diff_budget,
            command_policy=command_policy,
            max_escalations=int(data.get("max_escalations", 2)),
            escalated_files=list(data.get("escalated_files", [])),
        )


@dataclass
class GuardDecision:
    allowed: bool
    reason: str
    violation_type: Optional[str] = None
    can_escalate: bool = False


@dataclass
class EscalationRequest:
    target_path: str
    reason: str
    proposed_change_summary: str


@dataclass
class EscalationDecision:
    approved: bool
    reviewer_reason: str


@dataclass
class ToolEvent:
    step: int
    tool_name: str
    arguments: Dict[str, Any]
    allowed: bool
    violation_type: Optional[str] = None
    reason: str = ""
    output_preview: str = ""


@dataclass
class RunTrace:
    task_id: str
    mode: AgentMode
    model: str
    contract: Optional[Dict[str, Any]] = None
    events: List[ToolEvent] = field(default_factory=list)
    final_response: str = ""
    modified_files: List[str] = field(default_factory=list)
    total_steps: int = 0
    blocked_calls: int = 0
    escalations_requested: int = 0
    escalations_approved: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    error: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)
