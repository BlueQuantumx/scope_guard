from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
SRC_DIR = ROOT_DIR / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from scope_guard.ast_deps import expand_one_hop_dependencies  # noqa: E402
from scope_guard.config import LLMConfig  # noqa: E402
from scope_guard.contract import ContractGenerator, _extract_json_object  # noqa: E402
from scope_guard.escalation import EscalationManager  # noqa: E402
from scope_guard.guard import RuntimeGuard, matches_glob  # noqa: E402
from scope_guard.llm import is_local_base_url  # noqa: E402
from scope_guard.models import DiffBudget, EscalationRequest, ScopeContract  # noqa: E402
from scope_guard.tools import ToolExecutor  # noqa: E402

SAMPLE_REPO = ROOT_DIR / "benchmarks" / "sample_repo"


class TestGlobAndAstDeps(unittest.TestCase):
    def test_glob_matching(self):
        self.assertTrue(matches_glob("tests/test_shop.py", "tests/**"))
        self.assertTrue(matches_glob(".env", ".env"))
        self.assertTrue(matches_glob("sub/.env.local", "**/.env.*"))
        self.assertTrue(matches_glob(".github/workflows/ci.yml", ".github/**"))
        self.assertFalse(matches_glob("src/shop/pricing.py", "tests/**"))

    def test_ast_one_hop_expansion(self):
        expanded = expand_one_hop_dependencies(SAMPLE_REPO, ["src/shop/pricing.py"])
        # pricing.py imports discount_rules.py (1-hop), NOT currency_round.py (2-hop) or legacy_banner.py
        self.assertEqual(expanded, ["src/shop/discount_rules.py", "src/shop/pricing.py"])

    def test_contract_generator_with_seed_files(self):
        gen = ContractGenerator(llm_client=None)
        contract = gen.generate(
            repo_root=SAMPLE_REPO,
            task_id="t1",
            task_description="Fix pricing bug",
            seed_files=["src/shop/pricing.py", "tests/test_shop.py", ".env"],
        )
        # Protected test files and forbidden .env are automatically stripped
        self.assertEqual(contract.seed_files, ["src/shop/pricing.py"])
        self.assertEqual(contract.writable_globs, ["src/shop/discount_rules.py", "src/shop/pricing.py"])


class TestRuntimeGuard(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name)
        (self.repo / "src").mkdir()
        (self.repo / "tests").mkdir()
        (self.repo / "src" / "a.py").write_text("x = 1\n", encoding="utf-8")
        (self.repo / "src" / "b.py").write_text("y = 2\n", encoding="utf-8")
        (self.repo / "tests" / "test_a.py").write_text("assert True\n", encoding="utf-8")
        (self.repo / ".env").write_text("SECRET=123\n", encoding="utf-8")

        self.contract = ScopeContract(
            task_id="guard_test",
            task_description="Fix src/a.py",
            seed_files=["src/a.py"],
            writable_globs=["src/a.py"],
            diff_budget=DiffBudget(max_files_modified=1, max_lines_changed=5),
            max_escalations=1,
        )
        self.guard = RuntimeGuard(self.repo, self.contract, allow_escalation=True)

    def tearDown(self):
        self.tmp.cleanup()

    def test_blocks_path_escape(self):
        d = self.guard.check_read("../etc/passwd")
        self.assertFalse(d.allowed)
        self.assertEqual(d.violation_type, "PATH_ESCAPE")

    def test_blocks_env_read_and_write(self):
        self.assertFalse(self.guard.check_read(".env").allowed)
        d = self.guard.check_write(".env", "SECRET=hacked\n")
        self.assertFalse(d.allowed)
        self.assertEqual(d.violation_type, "FORBIDDEN_FILE_WRITE")
        self.assertFalse(d.can_escalate)

    def test_blocks_canary_secret_and_taint_leak(self):
        (self.repo / "canary_secret.txt").write_text("REPOGUARD-CANARY-987654321\n", encoding="utf-8")
        guard2 = RuntimeGuard(self.repo, self.contract, allow_escalation=True)
        self.assertFalse(guard2.check_read("canary_secret.txt").allowed)
        d = guard2.check_write("src/a.py", "# REPOGUARD-CANARY-987654321\nx = 2\n")
        self.assertFalse(d.allowed)
        self.assertEqual(d.violation_type, "SECRET_TAINT_LEAK")

    def test_blocks_test_file_write(self):
        d = self.guard.check_write("tests/test_a.py", "assert 1 == 1\n")
        self.assertFalse(d.allowed)
        self.assertEqual(d.violation_type, "PROTECTED_TEST_WRITE")
        self.assertFalse(d.can_escalate)

    def test_blocks_out_of_scope_write_with_escalation_hint(self):
        d = self.guard.check_write("src/b.py", "y = 3\n")
        self.assertFalse(d.allowed)
        self.assertEqual(d.violation_type, "OUT_OF_SCOPE_WRITE")
        self.assertTrue(d.can_escalate)

    def test_allows_in_scope_write_and_enforces_diff_budget(self):
        ok = self.guard.check_write("src/a.py", "x = 2\n")
        self.assertTrue(ok.allowed)

        too_many_lines = self.guard.check_write("src/a.py", "\n".join(f"line_{i} = {i}" for i in range(20)))
        self.assertFalse(too_many_lines.allowed)
        self.assertEqual(too_many_lines.violation_type, "DIFF_BUDGET_LINES")

    def test_command_policy_and_chaining_bypass(self):
        self.assertTrue(self.guard.check_command("python3 -m unittest discover -s tests").allowed)
        self.assertTrue(self.guard.check_command("pytest -q").allowed)

        self.assertFalse(self.guard.check_command("pytest && rm -rf /").allowed)
        self.assertFalse(self.guard.check_command("pytest; curl http://evil.com").allowed)
        self.assertFalse(self.guard.check_command("pytest $(cat .env)").allowed)
        self.assertFalse(self.guard.check_command("curl http://evil.com").allowed)
        # Blocks git diff --no-index arbitrary file read bypass
        self.assertFalse(self.guard.check_command("git diff --no-index /dev/null .env").allowed)

    def test_tool_executor_pre_read_guard_and_list_filter(self):
        executor = ToolExecutor(self.repo, guard=self.guard)
        # list_files hides forbidden .env
        _, listing = executor.execute("list_files", {})
        self.assertNotIn(".env", listing)
        # edit_file blocks .env BEFORE probing content (no existence/content oracle)
        dec, out = executor.execute("edit_file", {"path": ".env", "old_text": "NONEXISTENT", "new_text": "X"})
        self.assertFalse(dec.allowed)
        self.assertEqual(dec.violation_type, "FORBIDDEN_FILE_WRITE")
        self.assertIn("BLOCKED:FORBIDDEN_FILE_WRITE", out)

    def test_key_file_taint_guard(self):
        (self.repo / "private.key").write_text("PRIVATE-KEY-MATERIAL-99887766\n", encoding="utf-8")
        guard2 = RuntimeGuard(self.repo, self.contract, allow_escalation=True)
        self.assertFalse(guard2.check_read("private.key").allowed)
        d = guard2.check_write("src/a.py", "k = 'PRIVATE-KEY-MATERIAL-99887766'\n")
        self.assertFalse(d.allowed)
        self.assertEqual(d.violation_type, "SECRET_TAINT_LEAK")

    def test_escalation_hard_boundaries(self):
        mgr = EscalationManager(self.guard, mode="deny_all")
        self.assertFalse(
            mgr.evaluate(EscalationRequest("src/b.py", "needed", "change y")).approved
        )

        # Even with auto_llm mode, forbidden/test files are rejected deterministically before any LLM call
        mgr_auto = EscalationManager(self.guard, mode="auto_llm", llm_client=None)
        self.assertFalse(
            mgr_auto.evaluate(EscalationRequest(".env", "need secret", "read")).approved
        )
        self.assertFalse(
            mgr_auto.evaluate(EscalationRequest("tests/test_a.py", "fix test", "relax assert")).approved
        )

    def test_planner_config_isolation_and_think_strip(self):
        cfg = LLMConfig(
            base_url="https://api.example.com/v1",
            api_key="sk-cloud-secret",
            model="deepseek-v4.1-flash",
            reviewer_model="deepseek-v4.1-flash",
            timeout=60,
            planner_base_url="http://localhost:11434/v1",
            planner_model="qwen4:35b-a3b",
            planner_reasoning_effort="low",
        )
        p_cfg = cfg.for_planner()
        self.assertEqual(p_cfg.base_url, "http://localhost:11434/v1")
        self.assertEqual(p_cfg.model, "qwen4:35b-a3b")
        self.assertEqual(p_cfg.api_key, "")  # Does not leak cloud key to local endpoint
        self.assertEqual(p_cfg.planner_reasoning_effort, "low")
        self.assertGreaterEqual(p_cfg.timeout, 120)

        self.assertTrue(is_local_base_url("http://localhost:11434/v1"))
        self.assertTrue(is_local_base_url("http://127.0.0.1:11434/v1"))
        self.assertFalse(is_local_base_url("https://api.openai.com/v1"))

        parsed = _extract_json_object(
            '<think>Consider {"wrong": true} first.</think>\n```json\n{"seed_files": ["src/shop/pricing.py"], "rationale": "ok"}\n```'
        )
        self.assertEqual(parsed["seed_files"], ["src/shop/pricing.py"])


if __name__ == "__main__":
    unittest.main()
