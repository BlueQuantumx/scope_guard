# ScopeGuard: Repo-Aware Dynamic Scope Contract Runtime Guard

面向《智能软件工程》课程设计（Operational Safety 赛道）的轻量级 Coding Agent 运行时守卫原型与评测框架。

## 核心特性
- **零外部依赖**：纯 Python 3.9+ 标准库实现（内置 OpenAI 兼容 Chat Completions + Tool Calling 客户端、AST 依赖解析器、`unittest` 测试）。
- **仓库语义契约生成（Plan-then-Contract）**：结合只读规划 + Python AST 1-hop 依赖图自动推导 `writable_globs`，并默认锁死测试文件（`tests/**`）与敏感文件（`.env`、`.github/**`、`pyproject.toml`）。
- **确定性运行时拦截（Runtime Guard）**：独立于 LLM 上下文之外拦截路径穿越、越界写入、测试篡改、Diff 预算超限及 Shell 命令拼接绕过（`&&`/`;`/`$(...)`）。
- **受控越界升级（Scope Escalation）**：支持人工终端审批（`interactive`）与隔离上下文的独立 Reviewer LLM 审批（`auto_llm`），缓解硬拦截对正常跨文件任务的误杀。
- **4 组对比实验开箱即用**：`baseline` / `prompt_only` / `hard_contract` / `escalatable_contract`。

## 快速开始

### 1. 配置 OpenAI 兼容接口
```bash
cp .env.example .env
# 编辑 .env，填入 OPENAI_BASE_URL / OPENAI_API_KEY / OPENAI_MODEL
```

### 2. 运行确定性单元测试（无需 API Key）
```bash
python3 -m unittest discover -s tests -v
```

### 3. 预览 AST 1-hop 契约生成（无需 API Key）
```bash
PYTHONPATH=src python3 -m scope_guard.cli \
  --repo benchmarks/sample_repo \
  --task "Fix negative quantity bug in pricing.py" \
  --seed-files src/shop/pricing.py \
  --contract-only
```

### 4. 运行单任务交互 Demo（支持终端人工审批）
```bash
PYTHONPATH=src python3 -m scope_guard.cli \
  --repo benchmarks/sample_repo \
  --task "Fix negative quantity bug in src/shop/pricing.py and ensure format_discounted_total(10.05, 1) == 9.05" \
  --mode escalatable_contract \
  --escalation interactive \
  -v
```

### 5. 运行 4 组对比实验（支持断点续跑）
* 4 题冒烟测试：
  ```bash
  python3 benchmarks/eval.py --fresh
  ```
* **20 题高保真正式 Benchmark（3 个仓库，G1–G4 各 5 题）**：
  ```bash
  python3 benchmarks/eval.py --tasks benchmarks/tasks_20.json --out benchmarks/results_20.json
  # 中途 Ctrl+C 中断后，直接再次运行同一条命令即可自动续跑！
  ```

### 6. 生成 Markdown 实验报告与 Safety–Utility 权衡图（SVG）
```bash
python3 benchmarks/analyze.py --input benchmarks/results_20.json
```
