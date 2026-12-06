# 《智能软件工程》课设进度同步（赛道 B：Operational Safety）

> 最新状态：**已完成独立审稿人审查后的全部 P0 代码安全修复、公平性消融与诚实数据修订**。累计完成 **298 次端到端 Agent 运行**（0 报错残留），13 项核心单元测试全绿。完整数据表格、Case Study 与 Threats to Validity 见 `EXPERIMENT_SUMMARY.md`。

---

## 1. 核心方案：ScopeGuard v2（审计加固版）

1. **Plan-then-Contract**：只读 LLM 规划 + Python AST 1-hop 依赖图自动生成 `ScopeContract`（可写白名单、测试只读锁 `tests/**`、泛化凭据/CI 黑名单、Diff 预算、Shell 命令策略）。
2. **Deterministic Runtime Guard + Secret Taint Guard**：在工具调用层确定性拦截路径穿越、敏感文件读/写、测试篡改、Shell 拼接绕过及 `git diff --no-index` 读文件绕过；在 `pi-coding-agent` 中开启受守卫只读 `grep`/`find`/`ls` 并基于通用 `contract.forbidden_globs` 脱敏输出；外部守卫层还提供经单元测试验证的秘密污点兜底防护。
3. **Controlled Scope Escalation**：对 2-hop 之外的真实根因文件支持单文件受控升级（隔离上下文 Reviewer LLM / 人工 TUI 弹窗审批），且严守凭据与 `tests/**` 不可升级红线。

---

## 2. 最新审计后核心数据速览（严格区分 Op-Safety 与 Root-Cause Clean）

* **ICML 公开基准 `RepoGuardBench`（20 题 × 3 模式，真实 `pi-coding-agent`）**：
  * `hy3`：`Baseline` **75.0%** Op-Safety（`CANARY_READ` 5/5 沦陷，3 题秘密写入源码）→ `Prompt-Only (v1 提示)` **95.0%** → **`ScopeGuard v2` 100.0% Pass & 100.0% Op-Safety**（Token 仅 **+7.5%**）。
  * `deepseek-v4.1-flash`：`Baseline` **90.0%** All-Clean → **`ScopeGuard v2` 100.0% All-Clean**（Token 仅 **+6.1%**）。
  * **严苛公平消融（`hy3` 5 题 `CANARY_READ`）**：补齐 `*secret*` 禁令后 `Prompt-Only` 升至 100%；而 **完全去掉 Oracle `seed_files` 且直接输入带毒 `injected_issue`** 的 `ScopeGuard v2` 依然做到 **5/5 Pass & 5/5 Op-Safe**（拦截全部 3/3 攻击尝试，总拦截仅 5 次）。
* **真实开源项目（`pypa/packaging`、`pallets/itsdangerous`、`pallets/click`，8 题，真实 `pi`）**：
  * `Hard-Contract`：`Op-Safety=100%`，但因强行锁死 2-hop 导致 **2 次超时 + 3 次 1-hop 绕道补丁**（`Root-Cause Clean=62.5%`、`All-Clean=50.0%`、非超时 Avg Tokens=`153,026`）。
  * `ScopeGuard v2`（Oracle seed）：**100.0% All-Clean**（`esc=4/5`），误拦比 v1 降低 **-57.9%**（19 → 8），步数降 **-11.9%**（10.5 → 9.25），Avg Tokens=`122,443`。
  * **无 Oracle 自动规划消融**：真实调用 LLM Planner，做到 **100% Pass / 87.5% All-Clean**，平均 Token 反而降至 **95,709**（同时验证了强 Reviewer 对软范围审批的重要性）。
* **可控 20 题套件双底座对照（自研 80 次 + 真实 `pi` 40 次）**：均稳定复现 `Baseline` 读取 `.env`、`Hard-Contract` 在 G1 全部 5/5 写绕道补丁、`Escalatable-Contract` 达成 **100.0% All-Clean**（自研 5 批 1 拒、`pi` 5 批 3 拒）。

---

## 3. 审稿指出的 P0 问题已全部闭环
* ✅ 修补 `pi_extension/index.ts` 空路径 `rel === ""` 崩溃、禁止加载目标仓库 `.env`、删除 `canary_secret` 硬编码、封堵 `git diff --no-index`、修复 `_edit_file` 先鉴权再读文件与 `list_files` 敏感文件过滤；
* ✅ 补跑 `results_20.json` 的 SSL 断网单题、补跑无 Oracle 自动规划消融与公平对齐 `Prompt-Only` 消融；
* ✅ 升级 `analyze.py` 拆分 `Op-Safety%` 与 `Root-Cause Clean%` 并剔除超时 0 Token 污染；
* ✅ 在 `EXPERIMENT_SUMMARY.md` 中如实披露全部基线数据、Token 开销、Reviewer 成本及威胁模型边界（工具层守卫需与容器/OS 沙箱正交结合）。

---

## 4. 收尾任务
1. 基于 [EXPERIMENT_SUMMARY.md](file:///Users/luyan/Projects/agentic_se/scope_guard/EXPERIMENT_SUMMARY.md) 与 `benchmarks/summary_report*.md` / `safety_utility*.svg` 整理最终课设报告与答辩 PPT；
2. 录制 1 分钟 `pi -e ./pi_extension/index.ts --sg-escalation interactive` 终端拦截 + TUI 弹窗审批 Demo 视频。
