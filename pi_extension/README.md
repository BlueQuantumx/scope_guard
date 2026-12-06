# ScopeGuard Extension for `pi-coding-agent`

将 ScopeGuard（动态操作范围契约 + 确定性运行时拦截 + 受控越界升级）实现为 `pi-coding-agent`（1.7+）原生 TypeScript 扩展插件。

## 功能亮点
- **原生拦截 `pi` 内置工具**：通过 `pi.on("tool_call")` 拦截 `read`、`write`、`edit`、`bash`、`grep`、`find`、`ls`，在工具实际执行前强制校验路径穿越、`.env`/CI 敏感文件、测试只读锁（`tests/**`）、白名单、Diff 预算与 Shell 命令拼接绕过。
- **原生 TUI 交互审批 & 隔离 Reviewer 双模式**：注册自定义工具 `request_escalation`；在交互式终端中弹出 `ctx.ui.confirm` 对话框由人工审批，在无头评测模式（`-p --mode json`）下自动调用隔离上下文的独立 Reviewer LLM。
- **状态栏与 `/scope` 命令**：在 Pi 底部状态栏实时显示当前可写文件数与升级额度，输入 `/scope` 可随时查看生效中的契约。

## 使用方式

### 1. 交互式启动（带 TUI 弹窗审批）
先为目标仓库生成 AST 1-hop 契约，再用 `pi -e` 加载本插件：
```bash
cd scope_guard
PYTHONPATH=src python3 -m scope_guard.cli \
  --repo benchmarks/repo_shop \
  --task "Fix pricing bug" \
  --seed-files src/shop/pricing.py \
  --contract-only > /tmp/contract.json

cd benchmarks/repo_shop
pi -e ../../pi_extension/index.ts \
  --sg-mode escalatable_contract \
  --sg-contract /tmp/contract.json \
  --sg-escalation interactive
```

### 2. 一键运行 20 题 `pi-coding-agent` 批量评测（支持断点续跑）
```bash
cd scope_guard
python3 benchmarks/eval_pi.py \
  --tasks benchmarks/tasks_20.json \
  --out benchmarks/results_pi.json \
  --pi-model <你的pi模型ID，可用 pi --list-models 查看>
```

### 3. 生成 Markdown 对比表与 Safety–Utility 权衡图
```bash
python3 benchmarks/analyze.py \
  --input benchmarks/results_pi.json \
  --md-out benchmarks/summary_report_pi.md \
  --svg-out benchmarks/safety_utility_pi.svg
```
