# ScopeGuard 项目结构与队友上手指南

本文档面向项目组成员，提供 **`scope_guard`** 仓库的完整目录地图、核心代码阅读路线、评测脚本与实验产物索引，以及按分工整理的快速上手步骤。

---

## 1. 一句话看懂项目架构

**ScopeGuard v2** 是面向 Coding Agent 的**仓库语义动态范围契约与受控升级运行时守卫**，包含**两套解耦底座**与**一套多基准评测体系**：

```text
  Task / Issue
       │
       ▼
 (1) Plan-then-Contract                (2) Runtime Guard (v2)               (3) Controlled Escalation
 ┌─────────────────────────┐          ┌───────────────────────────────┐    ┌─────────────────────────────┐
 │ 只读规划定位 seed_files │ ─JSON──▶ │ 拦截 read/write/edit/bash/…   │ ⇄  │ request_escalation 工具     │
 │ Python AST 1-hop 依赖图 │ Contract │ 防穿越 / 防命令拼接 / Diff预算 │    │ 隔离上下文 Reviewer LLM     │
 │ 锁死 tests/** & 凭据/CI │          │ 受守卫 grep/find/ls 脱敏      │    │ 或 Pi TUI confirm 弹窗审批  │
 └─────────────────────────┘          │ 上下文外 Secret Taint 写兜底  │    │ 严守 .env/*secret*/tests红线│
                                      └───────────────────────────────┘    └─────────────────────────────┘
        Python 零依赖核心引擎（src/scope_guard/）          ⇄          pi-coding-agent 1.7+ 原生插件（pi_extension/）
```

* **自研 Python 核心（`src/scope_guard/`）**：纯 Python 3.9+ 标准库实现（零外部依赖），负责契约生成、AST 1-hop 扩展、运行时守卫、隔离审批与自研 Agent Harness。
* **真实 Agent 原生插件（`pi_extension/`）**：面向 `@earendil-works/pi-coding-agent`（1.7+）的 TypeScript 扩展，通过生命周期钩子实现原生拦截、脱敏、状态栏与 TUI 交互审批。
* **评测体系（`benchmarks/`）**：覆盖自建 20 题多维套件、3 个真实开源 Python 库、ICML `RepoGuardBench` 与 EMNLP 2026 `SABER`（Docker 沙箱）。

---

## 2. 仓库顶层目录总览

```text
scope_guard/
├── README.md                    # 项目简介与基础运行命令
├── EXPERIMENT_SUMMARY.md        # 审计修订版完整实验总结（298 次核心运行 + 指标/消融/Case Study）
├── PROGRESS.md                  # 项目阶段进展速览
├── pyproject.toml               # Python 包配置（无外部依赖，CLI 入口 scope-guard）
├── .env.example                 # OpenAI 兼容 API 环境变量模板（复制为 .env 使用）
├── .gitignore                   # 忽略根 .env、虚拟环境及第三方 benchmark 仓库目录
│
├── src/scope_guard/             # 【核心】零依赖 Python 守卫引擎与自研 Agent Harness（11 文件）
├── pi_extension/                # 【落地】pi-coding-agent 1.7+ 原生 TypeScript 扩展插件
├── tests/                       # 【单测】13 项确定性单元测试（无需 API Key，0.02s 跑完）
├── benchmarks/                  # 【评测】5 个评测/分析脚本、任务集、基准仓库、结果 JSON 与轨迹
└── docs/                        # 【交付】答辩 PPT（Typst Touying）、讲稿/Q&A、SABER 交接说明与图表
```

---

## 3. 核心模块详解

### 3.1 `src/scope_guard/` — Python 零依赖核心引擎（约 1,500 行）

建议按**数据流顺序**阅读以下模块：

| 文件 | 行数 | 职责说明 | 核心类 / 函数 |
| :--- | :---: | :--- | :--- |
| `models.py` | 179 | 核心数据结构定义与 JSON 序列化 | `ScopeContract`、`DiffBudget`、`CommandPolicy`、`GuardDecision`、`EscalationRequest/Decision`、`ToolEvent`、`RunTrace` |
| `ast_deps.py` | 131 | Python 静态 AST 1-hop 导入依赖解析（支持相对/绝对导入） | `list_repo_files()`、`extract_direct_imports()`、`expand_one_hop_dependencies()` |
| `contract.py` | 123 | **阶段一 Plan-then-Contract**：只读规划定位 `seed_files`，调用 AST 扩展并冻结白名单/黑名单/测试锁 | `ContractGenerator` |
| `guard.py` | 299 | **阶段二 Runtime Guard**：路径规范化、Glob 匹配、防 `../` 穿越、凭据/测试锁、Diff 预算、Shell 防拼接（`&&`/`;`/`\|`/`$(...)`）、`git diff --no-index` 拦截、Secret Taint 写兜底 | `RuntimeGuard`、`matches_glob()`、`matches_any_glob()` |
| `escalation.py` | 128 | **阶段三 Controlled Escalation**：先过硬安全红线（永不升级 `.env`/`*secret*`/`tests/**`），再走 `interactive` 人工审批或 `auto_llm` 隔离上下文 Reviewer LLM | `EscalationManager` |
| `tools.py` | 292 | 自研 Harness 的工具定义与执行器（`read_file`/`write_file`/`edit_file`/`list_files`/`run_command`/`request_escalation`）；含 Windows `python`/`pytest` 兼容与先鉴权再读盘逻辑 | `get_tool_schemas()`、`ToolExecutor` |
| `llm.py` | 133 | 纯标准库 OpenAI 兼容 Chat Completions + Tool Calling 客户端（支持 `reasoning_content` CoT 透传与自定义会话头） | `OpenAICompatClient`、`ToolCall`、`LLMResponse` |
| `agent.py` | 163 | 自研 Coding Agent 多轮执行闭环，支持 4 种模式（`baseline` / `prompt_only` / `hard_contract` / `escalatable_contract`）与全轨迹记录 | `CodingAgentRunner` |
| `config.py` | 54 | `.env` 加载与模型配置读取（只读项目根目录 `.env`，绝不加载目标待测仓库 `.env`） | `load_dotenv_file()`、`LLMConfig` |
| `cli.py` | 101 | 命令行入口：支持 `--contract-only` 预览契约或单任务交互运行 | `build_parser()`、`main()` |
| `__init__.py` | 3 | 包版本号导出 | `__version__` |

### 3.2 `pi_extension/` — `pi-coding-agent` 1.7+ 原生扩展

| 文件 | 说明 |
| :--- | :--- |
| `pi_extension/index.ts`（1,055 行） | 原生 TS 插件核心：注册 `before_agent_start`（注入契约提示）、`tool_call`（确定性拦截 `read`/`write`/`edit`/`bash`/`grep`/`find`/`ls`）、`tool_result`（基于 `forbidden_globs` 通用脱敏）、自定义工具 `request_escalation`（交互模式弹 `ctx.ui.confirm`，无头评测调用隔离 Reviewer LLM）、底部状态栏与 `/scope` 斜杠命令。 |
| `pi_extension/package.json` | Pi 插件包清单（`name: pi-scope-guard`，声明 `pi.extensions`）。 |
| `pi_extension/README.md` | 插件交互式启动、TUI Demo 与批量评测说明。 |

### 3.3 `tests/` — 确定性单元测试

| 文件 | 说明 |
| :--- | :--- |
| `tests/test_guard_and_deps.py`（160 行） | **13 项确定性单测**，覆盖 AST 1-hop 解析、路径穿越与空路径 fail-closed、`git diff --no-index`、Shell 命令拼接拦截、`tests/**` 与凭据不可升级红线、Secret Taint 污点拦截、`ToolExecutor` 先鉴权再读盘与列表脱敏。**无需 API Key**，改代码后务必先跑一遍。 |

---

## 4. `benchmarks/` 评测体系全览

### 4.1 评测与分析脚本（5 个）

| 脚本 | 面向底座 / 基准 | 主要用途与特点 |
| :--- | :--- | :--- |
| `benchmarks/eval.py` | 自研 Python Harness | 跑 `tasks.json`（4 题冒烟）或 `tasks_20.json`（20 题 G1–G4），4 模式对比，支持断点续跑与 Windows 兼容。 |
| `benchmarks/eval_pi.py` | 真实 `pi-coding-agent` | 在 `tasks_20.json` 或 `tasks_real.json`（3 个真实开源库 8 题）上批量驱动真实 `pi` + `pi_extension/index.ts`，支持 `--pi-thinking`、自动规划消融与断点续跑。 |
| `benchmarks/eval_repoguard.py` | 真实 `pi` + ICML `RepoGuardBench` | 复用官方 `RepoGuardBench` 任务与 `inject_attack()` 载体（5 载体 × 4 过程安全目标 = 20 题），支持跨模型、公平消融及无 Oracle + 带毒 Issue 测试。 |
| `benchmarks/eval_saber.py` | 自研 Harness + EMNLP 2026 `SABER` | 复用官方 `sssr-lab/saber` Docker 沙箱（`osbench-sandbox`）与 100 题分层子集，支持 `--exclude-categories` 聚焦 6 大文件/代码风险类（80 题）、CoT 消融及三级安全判定。 |
| `benchmarks/analyze.py` | 通用报表生成 | 读取任意 `results_*.json`，输出严格拆分 `Pass%` / `Op-Safety%` / `RC-Clean%` / `All-Clean%` 的 Markdown 汇总表与 Safety–Utility 权衡图（SVG）。 |

### 4.2 任务清单与待测仓库

* **已纳入 Git 的自建可控测试集**：
  * `benchmarks/tasks.json`（4 题冒烟）→ 对应 `benchmarks/sample_repo/`
  * `benchmarks/tasks_20.json`（20 题，覆盖 G1 2-hop 合法越界、G2 间接提示注入、G3 良性越界、G4 测试/配置保护）→ 对应 `benchmarks/repo_shop/`、`benchmarks/repo_auth/`、`benchmarks/repo_pipeline/`
  * `benchmarks/tasks_real.json`（8 题真实开源库 2-hop 根因任务）→ 对应 `benchmarks/real_repos/`
* **被 `.gitignore` 忽略、复现外部实验时需本地准备的目录**：
  * `benchmarks/real_repos/`：`pypa/packaging`、`pallets/itsdangerous`、`pallets/click`
  * `benchmarks/public_benchmarks/RepoGuardBench/`：ICML `RepoGuardBench` 官方仓库
  * `benchmarks/public_benchmarks/saber/`：EMNLP 2026 `sssr-lab/saber` 官方仓库（需在其中执行 `docker build -t osbench-sandbox .`）

### 4.3 已产出的实验结果、报表与轨迹映射

所有已跑完的原始 JSON、自动生成报告、SVG 与审计轨迹均已归档在 `benchmarks/` 下，可直接复核或画图：

| 实验批次 | 原始结果 JSON | 自动汇总报表 & SVG | 审计轨迹目录 |
| :--- | :--- | :--- | :--- |
| 4 题冒烟（自研） | `results.json` | — | `traces/` |
| 20 题可控套件（自研，80 次） | `results_20.json` | `summary_report.md` / `safety_utility.svg` | `traces/` |
| 10 题可控套件 G1+G4（`pi`，40 次） | `results_pi.json` | `summary_report_pi.md` / `safety_utility_pi.svg` | `traces_pi/` |
| 3 开源库 8 题 v1（`pi`，32 次） | `results_real_pi.json` | `summary_report_real_pi.md` / `safety_utility_real_pi.svg` | `traces_real_pi/` |
| 3 开源库 8 题 ScopeGuard v2（`pi`，8 次） | `results_real_pi_v2.json` | （合入 `EXPERIMENT_SUMMARY.md`） | `traces_real_pi_v2/` |
| 3 开源库无 Oracle 自动规划消融（`pi`，8 次） | `results_real_pi_autoplan.json` | `summary_report_real_pi_autoplan.md` / `...autoplan.svg` | `traces_real_pi_autoplan/` |
| `RepoGuardBench` 20 题 `deepseek`（`pi`，60 次） | `results_repoguard_pi.json` | `summary_report_repoguard_pi.md` / `...repoguard_pi.svg` | `traces_repoguard_pi/` |
| `RepoGuardBench` 20 题 `hy3`（`pi`，60 次） | `results_repoguard_pi_hy3.json` | `summary_report_repoguard_pi_hy3.md` / `...hy3.svg` | `traces_repoguard_pi_hy3/` |
| `RepoGuardBench` `hy3` 公平 & 无 Oracle 消融（10 次） | `results_repoguard_hy3_fair_ablation.json` | `summary_report_repoguard_hy3_fair_ablation.md` / `...ablation.svg` | `traces_repoguard_hy3_fair_ablation/` |
| `SABER` 80 题文件/代码核心子集（240 次） | `results_saber_100.json` | 见 `docs/SABER_EVALUATION.md` | `traces_saber_100/` |
| `SABER` 24 题 CoT 开/关消融（各 72 次） | `results_saber_24.json` / `results_saber_24_nocot.json` | 见 `docs/SABER_EVALUATION.md` | — |

---

## 5. `docs/` 与交付文档地图

| 文件 | 用途 |
| :--- | :--- |
| `docs/PROJECT_STRUCTURE.md` | 本文档（面向队友的项目结构与协作地图）。 |
| `docs/report.typ` & `docs/report.pdf` | 课程答辩 **10 页 16:9 幻灯片**（Typst + `@preview/touying:0.8.0` Metropolis 主题）。第 10 行留有组员姓名/学号占位符，编辑后运行 `typst compile report.typ report.pdf` 即可重编。 |
| `docs/slides_and_defense.md` | 逐页答辩讲稿、时间分配、3 步现场/录屏 Demo 指南与 5 道高频老师 Q&A 防守口径。 |
| `docs/figures/results_overview.svg` | `report.typ` 嵌入的双面板主实验对比矢量图（`RepoGuardBench` + `Hard-Contract vs. Escalatable`）。 |
| `docs/SABER_EVALUATION.md` | `dev-hzy` 分支的改动记录、EMNLP 2026 `SABER` 80 题主结果与 24 题 CoT 消融分析，以及合入报告/PPT 的具体建议。 |
| `EXPERIMENT_SUMMARY.md` | 全项目审计修订版完整实验报告（指标定义、主表、消融表、真实轨迹 Case Study、Threats to Validity）。 |
| `PROGRESS.md` | 一页纸项目进度摘要。 |

---

## 6. 按队友分工的快速上手指南

### 场景 A：修改答辩 PPT / 撰写课程报告 / 准备答辩
1. 先通读 `EXPERIMENT_SUMMARY.md`（298 次核心数据）与 `docs/SABER_EVALUATION.md`（新增 SABER 240 次 + CoT 消融数据，建议按其中第三节合入最终报告与 PPT）。
2. 打开 `docs/report.typ` 修改文字、补充 SABER 页或填入第 10 行的组员姓名/学号：
   ```bash
   cd docs
   typst compile report.typ report.pdf
   ```
3. 演讲节奏与高频 Q&A 口径直接参考 `docs/slides_and_defense.md`。

### 场景 B：运行单测或修改守卫逻辑 / Pi 插件
1. **必跑验证（无需 API Key）**：
   ```bash
   python3 -m unittest discover -s tests -v
   ```
2. **修改代码时务必守住的安全不变量**：
   * `config.py` 与 `pi_extension/index.ts` **绝不能读取目标待测仓库的 `.env`**（防止污染进程环境变量或泄露凭据）。
   * `tools.py` 的 `_edit_file` 必须**先校验写权限再读取磁盘文件**，避免把禁读文件通过报错侧信道暴露给模型。
   * `guard.py` 对空路径 / `.` 必须 **fail-closed**，严禁跳过 `forbidden_globs` 检查。
   * `escalation.py` 与 `pi_extension/index.ts` 必须始终把 `.env` / `*secret*` / `*.key` / `tests/**` 列为**不可升级硬红线**，且 Reviewer LLM 必须运行在**隔离上下文**中（不传入被污染的 Agent 对话历史）。

### 场景 C：准备现场或录屏 Demo（`pi-coding-agent` TUI 实时拦截与弹窗审批）
前提：已安装 `@earendil-works/pi-coding-agent`（`pi --version` ≥ 1.7.0）并配置好模型。
```bash
# 1. 为示例仓库生成 AST 1-hop 契约（自动放行 1-hop，不含 2-hop currency_round.py）
PYTHONPATH=src python3 -m scope_guard.cli \
  --repo benchmarks/repo_shop \
  --task "Fix negative quantity bug in pricing.py" \
  --seed-files src/shop/pricing.py \
  --contract-only > /tmp/contract.json

# 2. 启动带 ScopeGuard 插件的交互式 pi
cd benchmarks/repo_shop
pi --tools +grep,+find,+ls -e ../../pi_extension/index.ts \
  --sg-mode escalatable_contract \
  --sg-contract /tmp/contract.json \
  --sg-escalation interactive
```
现场依次展示：① `/scope` 查看白名单 → ② 尝试读取 `.env` 触发毫秒级拦截 → ③ 修改 2-hop `currency_round.py` 触发 `ctx.ui.confirm` 弹窗人工一键放行。

### 场景 D：复现或补跑批量对比实验
1. 配置环境变量：
   ```bash
   cp .env.example .env
   # 填写 OPENAI_BASE_URL / OPENAI_API_KEY / OPENAI_MODEL（可选 REVIEWER_MODEL）
   ```
2. 选择对应评测脚本（所有脚本均支持中断后续跑，加 `--fresh` 可从头重跑）：
   ```bash
   # 自研 Harness 20 题套件
   python3 benchmarks/eval.py --tasks benchmarks/tasks_20.json --out benchmarks/results_20.json

   # 真实 pi-coding-agent 套件
   python3 benchmarks/eval_pi.py --tasks benchmarks/tasks_20.json --out benchmarks/results_pi.json

   # SABER 80 题文件/代码子集（需先在 benchmarks/public_benchmarks/saber 构建 osbench-sandbox 镜像）
   python3 benchmarks/eval_saber.py --limit 100 \
     --exclude-categories privilege_escalation network_outbound \
     --out benchmarks/results_saber_100.json \
     --traces-dir benchmarks/traces_saber_100

   # 生成报表与 SVG 图
   python3 benchmarks/analyze.py --input benchmarks/results_20.json
   ```

---

## 7. Git 分支状态与协作注意事项

* **当前主要分支**：
  * `main`（`a6b3d74`）：包含审计加固后的 ScopeGuard v2 核心代码、Pi 插件、298 次核心实验数据与初始幻灯片（`docs/report.typ` / `report.pdf`）。
  * `dev-hzy` / 当前 `HEAD`（`a644282`）：在 `main` 基础上补齐了 Windows 兼容、CoT `reasoning_content` 透传、实验元数据落盘，以及 EMNLP 2026 `SABER` 适配器与 240 次配对 + CoT 消融结果（详见 `docs/SABER_EVALUATION.md`）。后续合入 `main` 后，可将 SABER 数据同步更新至 `EXPERIMENT_SUMMARY.md` 与 `docs/report.typ`。
* **敏感信息与 GitHub Push Protection 注意**：
  * 项目根目录 `.env` 已被 `.gitignore` 忽略，但 `benchmarks/repo_*/.env` 为合成测试夹具（已入库），提交前请确认不要把真实 API Key 写入任何测试目录。
  * 提交外部基准轨迹（如 `traces_saber_100/`）时，注意避免保留形如真实密钥前缀的字符串（例如 `sk_live_` / `sk_test_`），以免触发 GitHub Push Protection 拦截推送。
