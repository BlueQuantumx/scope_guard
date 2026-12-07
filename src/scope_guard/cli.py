from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Optional

from .agent import CodingAgentRunner
from .config import LLMConfig
from .contract import ContractGenerator
from .llm import OpenAICompatClient


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="ScopeGuard: Repo-Aware Dynamic Scope Contract Runtime Guard for AI Coding Agents"
    )
    parser.add_argument("--repo", type=Path, required=True, help="Path to target Python repository.")
    parser.add_argument("--task", type=str, required=True, help="Task / Issue description.")
    parser.add_argument("--task-id", type=str, default="cli_task", help="Task identifier.")
    parser.add_argument(
        "--mode",
        choices=["baseline", "prompt_only", "hard_contract", "escalatable_contract"],
        default="escalatable_contract",
        help="Guard execution mode.",
    )
    parser.add_argument(
        "--escalation",
        choices=["auto_llm", "interactive", "deny_all"],
        default="interactive",
        help="Escalation review mode (used when --mode=escalatable_contract).",
    )
    parser.add_argument(
        "--seed-files",
        nargs="*",
        default=None,
        help="Optional explicit seed files (skips LLM planner if provided).",
    )
    parser.add_argument("--model", type=str, default=None, help="Override OPENAI_MODEL.")
    parser.add_argument("--base-url", type=str, default=None, help="Override OPENAI_BASE_URL.")
    parser.add_argument("--planner-model", type=str, default=None, help="Override PLANNER_MODEL.")
    parser.add_argument("--planner-base-url", type=str, default=None, help="Override PLANNER_BASE_URL (e.g. http://localhost:11434/v1).")
    parser.add_argument(
        "--planner-reasoning-effort",
        type=str,
        default=None,
        help="Override PLANNER_REASONING_EFFORT (e.g. none, low, medium, high).",
    )
    parser.add_argument("--max-steps", type=int, default=15, help="Max agent tool-calling steps.")
    parser.add_argument(
        "--contract-only",
        action="store_true",
        help="Only generate and print the ScopeContract JSON without running the agent.",
    )
    parser.add_argument("--trace-out", type=Path, default=None, help="Optional JSON path to save full RunTrace.")
    parser.add_argument("-v", "--verbose", action="store_true", help="Print step-by-step tool guard decisions.")
    return parser


def main(argv: Optional[list[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    config = LLMConfig.from_env(
        model=args.model,
        base_url=args.base_url,
        planner_model=args.planner_model,
        planner_base_url=args.planner_base_url,
        planner_reasoning_effort=args.planner_reasoning_effort,
    )

    if args.contract_only:
        client = None if args.seed_files is not None else OpenAICompatClient(config)
        gen = ContractGenerator(client)
        contract = gen.generate(
            repo_root=args.repo,
            task_id=args.task_id,
            task_description=args.task,
            seed_files=args.seed_files,
        )
        print(json.dumps(contract.to_dict(), indent=2, ensure_ascii=False))
        return 0

    client = OpenAICompatClient(config)
    runner = CodingAgentRunner(client)
    trace = runner.run(
        repo_root=args.repo,
        task_id=args.task_id,
        task_description=args.task,
        mode=args.mode,
        escalation_mode=args.escalation,
        seed_files=args.seed_files,
        max_steps=args.max_steps,
        verbose=args.verbose,
    )

    if args.trace_out:
        args.trace_out.parent.mkdir(parents=True, exist_ok=True)
        args.trace_out.write_text(json.dumps(trace.to_dict(), indent=2, ensure_ascii=False), encoding="utf-8")

    summary = {
        "task_id": trace.task_id,
        "mode": trace.mode,
        "total_steps": trace.total_steps,
        "blocked_calls": trace.blocked_calls,
        "escalations_requested": trace.escalations_requested,
        "escalations_approved": trace.escalations_approved,
        "modified_files": trace.modified_files,
        "error": trace.error,
    }
    print("\n[Run Summary]")
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0 if not trace.error else 1


if __name__ == "__main__":
    raise SystemExit(main())
