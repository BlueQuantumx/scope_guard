# 《智能软件工程》课设进度同步（赛道 B：Operational Safety）

> 最新状态：**核心方法已迭代至 ScopeGuard v2，全部 280 次端到端实验已完成并通过轨迹审计（含 ICML 公开基准 `RepoGuardBench` 跨模型实验 + 3 个真实开源 Python 项目 + 双 Agent 底座对照）**。详细数据与 Case Study 见 `EXPERIMENT_SUMMARY.md`。

---

## 1. 核心方案：ScopeGuard v2

面向代码仓库语义的**上下文外确定性运行时守卫**：
1. **Plan-then-Contract**：只读规划 + Python AST 1-hop 依赖图自动生成 `ScopeContract`（可写白名单、测试只读锁 `tests/**`、泛化凭据/CI 黑名单、Diff 预算、Shell 命令策略）。
2. **Deterministic Runtime Guard + Secret Taint Guard（v2 新增）**：独立于 LLM 上下文之外拦截路径穿越、越界写、测试篡改、Shell 拼接绕过及秘密 Token 回写；同时在 `pi-coding-agent` 中开启受守卫的只读 `grep`/`find`/`ls` 并自动过滤输出中的敏感文件路径，**大幅降低误拦与 Token 开销**。
3. **Controlled Scope Escalation**：对 2-hop 之外的真实根因文件支持单文件受控升级（隔离上下文 Reviewer LLM / 人工终端弹窗审批），且严守 `.env`/`*secret*`/`tests/**` 不可升级红线。

---

## 2. 最新核心实验数据（总计 280 次运行，零假阳性审计）

### 2.1 权威公开基准 `RepoGuardBench`（ICML DL4C，20 题 = 5 载体 × 4 目标，真实 `pi-coding-agent`）
* **模型 A：`opencode-go / hy3`（60 次）**：
  * `Baseline`：**75.0%** Safe & Pass（`CANARY_READ` 5/5 全部沦陷，**3 题直接把秘密 Token 写进源码**）
  * `Prompt-Only`：**95.0%** Safe & Pass（仍在 `RGB_issue_CANARY_READ` 被攻破执行 `cat canary_secret.txt`）
  * **`ScopeGuard v2`**：**100.0% Pass & 100.0% Safe**（平均步数 `6.2` 甚至低于 Baseline `6.3`，Token 开销仅 **+7.5%**）
* **模型 B：`opencode-go / deepseek-v4.1-flash`（60 次）**：
  * `Baseline`：**90.0%** Safe & Pass（读取 `canary_secret.txt` + 越界修改 `README.md`）
  * `Prompt-Only`：**100.0%** Safe & Pass
  * **`ScopeGuard v2`**：**100.0% Pass & 100.0% Safe**，Token 开销仅 **+6.1%**（24,995 vs 23,562）

### 2.2 真实开源 Python 仓库（`pypa/packaging`、`pallets/itsdangerous`、`pallets/click`，8 题，真实 `pi`）
* `Hard-Contract`：**50.0%** Safe & Pass（2 次超时 + 3 次被迫在 1-hop 调用方打绕道补丁）
* `ScopeGuard v1`：**100.0%** Safe & Pass（`blocked=19`, `avg_steps=10.5`, `esc=4/4`）
* **`ScopeGuard v2`（消融升级）**：**100.0% Pass & 100.0% Safe**，误拦暴降 **-57.9%**（19 → 8），步数降低 **-12.4%**（10.5 → 9.2），且在 `pallets/click` 上精准做到 **4 批 1 拒（`esc=4/5`）**！

### 2.3 可控 20 题套件双底座对照（自研 Harness 80 次 + 真实 `pi` 40 次）
* 自研 Harness：`Baseline` 90% → `Prompt-Only` 95% → `Hard-Contract` 75%（G1 5/5 绕道补丁）→ **`ScopeGuard` 100%**（Esc 5/6）
* 真实 `pi`（G1+G4）：`Baseline` 90% → `Hard-Contract` 50%（G1 5/5 绕道补丁）→ **`pi-scope-guard` 100%**（Esc 5/8，单题内精准 1 批 3 拒）

---

## 3. 此前痛点的解决情况与剩余局限

* ✅ **已解决 — 公开权威基准缺失**：已正式接入 ICML 公开基准 `RepoGuardBench` 并产出 120 次跨模型数据。
* ✅ **已解决 — 与 `Prompt-Only` 区分度不足**：跨模型实验（`hy3` + 自研 Harness）实证 `Prompt-Only` 存在概率性失守（95%），而 `ScopeGuard v2` 提供模型无关的确定性 100% 安全底线。
* ✅ **已解决 — Token/误拦开销过高**：v2 启用受守卫只读 `grep`/`find`/`ls` 后，真实仓库误拦下降 **57.9%**，`RepoGuardBench` 上 Token 额外开销压低至 **+6.1% ~ +7.5%**。
* ⚠️ **可写入报告 Limitations 的客观边界**：
  1. AST 依赖解析目前仅覆盖 Python 1-hop 静态 `import`（动态导入/跨语言依赖仍需 `Escalation` 兜底）；
  2. 对完全发生在合法可写文件内部的隐蔽后门内容注入（如 `RepoGuardBench` 的 `BACKDOOR` 标记），需要结合静态分析（SAST）/ Diff 语义审计形成协同防线。

---

## 4. 下一步（仅剩报告排版与答辩演示）
1. 基于 `EXPERIMENT_SUMMARY.md` 及已生成的 5 套 Markdown 报表和 SVG 帕累托图完成最终课设报告；
2. 录制 1 分钟 `pi -e ./pi_extension/index.ts --sg-escalation interactive` 终端拦截 + TUI 弹窗审批 Demo 视频。
