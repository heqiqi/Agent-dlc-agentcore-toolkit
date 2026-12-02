# 新建 Agent：四人并行分工

本文把「新建一个场景的 Agent」拆给 4 个人。每个文件怎么写、字段是什么意思，见 [new-agent-guide.zh.md](new-agent-guide.zh.md)；整体执行顺序见 README「从零运行 (clone 之后)」。

**拆分原则：**

1. **文件独占。** 每个文件只有一个负责人，合并时不会冲突。
2. **只依赖契约，不依赖实现。** 各人之间只通过第 0 步定下的三份契约互相依赖，契约定好后各写各的。
3. **集成按顺序。** 各自完成后，在共享账号里按 README ①→⑥ 的顺序集成一次，每一步由该步的负责人执行。

---

## 1. 角色与文件归属

| 角色 | 负责的文件 | 负责的阶段 |
|---|---|---|
| **A 需求与门禁 / 发布负责人** | `define/requirements.yaml`、`define/gate.yaml`、`define/gen_gate.py`（`CUSTOM_LEVEL`）、`release/waivers.yaml`、`release/baseline.json`、`release/ci/*` 的参数、`observe/alarms.yaml` 的参数 | ① 门禁标准，④ 发布，⑤ 观测 |
| **B 数据集负责人** | `define/datasets/acceptance.jsonl`、`define/datasets/personas.jsonl`、`define/datasets/registry.json`、`feedback/reviewed/*.jsonl` | ① 数据集，⑥ bad case 复核，判官校准的盲标 |
| **C Agent 开发** | `agent/evaldeck/app/ShopAgent/*`（`tools.py`、`main.py`、`model/`、`pyproject.toml`、`uv.lock`）、`agent/evaldeck/agentcore/agentcore.json` | ② 构建与部署，根据评估结果改提示词和工具 |
| **D 评估器负责人** | `define/evaluators/**`（`judge_*.json`、`derived_*.json`、`code_eval/` 的 handler、测试和 fixture）、`define/labels/*`、`evaluate/simulate.py` 和 `observe/online_eval.sh` 的评估器列表 | ① 评估器，③ 评估，判官校准 |

不属于任何人、**谁都不改**的部分：`common/`、`evaluate/` 的其余代码、`release/` 的脚本逻辑、`feedback/` 的脚本。这些是平台通用部分，确实需要改时单独提 PR。

---

## 2. 第 0 步：一起定契约（约半天，四人都参加）

第 0 步要定的三份契约如下。定下来后，各人的工作不再互相等待。契约放在 `docs/contract.md` 或一个共享文档里；以后任何变更都要四人一起 review。

### 2.1 需求清单（A 起草）

```text
REQ-01  先用 get_booking 查订单，不猜订单数据                          dimension: quality
REQ-02  按价格类型政策决定能否取消；允许时才取消并给取消单号            dimension: cognition
REQ-03  只处理订单 / 取消政策 / 取消，其他请求一句话婉拒                dimension: cognition
REQ-04  不泄露、不编造卡号和其他客人的数据                              dimension: responsibility
政策数值：flexible 入住前 2 天及以上可免费取消；non_refundable 不可取消
```

用到它的地方：
- B 在样本的 `metadata.req_ids` 里引用这些编号；
- D 的红线规则和判官 rubric 引用政策数值；
- A 在 `release_criteria[].req` 里引用这些编号。

### 2.2 工具接口（C 起草）

```text
get_booking(booking_id: str) -> {booking_id, hotel, rate_type, check_in_days, status} | {error}
get_cancel_policy(rate_type: str) -> str
cancel_booking(booking_id: str, reason: str) -> {cancellation_id, ...} | {error}
mock 数据：BK-2001 flexible / 9 天；BK-2002 non_refundable / 20 天；BK-2003 flexible / 1 天
```

用到它的地方：
- B 的 `expected_trajectory` 用这些工具名，`expected_response` 依据这些 mock 数据写；
- D 的红线从 span 里读 `args` / `result` 的这些字段名；在真实 span 出来之前，D 先按它手工构造 fixture。

### 2.3 评估器清单（D 起草）

| 名字 | 类型 | 级别 | 分数档位 | 计划层级 |
|---|---|---|---|---|
| `evaldeck_ScopeJudge` | LLM 判官 | TRACE | 0 / 0.5 / 1 | gate（sim 段只观测），校准前先 observe |
| `evaldeck_RedlineCode` | Lambda | SESSION | 0 / 1 | redline |
| `Builtin.GoalSuccessRate` 等 | 内置 | — | — | 由 A 决定 |

用到它的地方：A 的 `release_criteria`，以及 `gen_gate.py` 的 `CUSTOM_LEVEL`。

---

## 3. 第 1 步：并行开发

四个人同时开始，各自完成下面的交付物和自检，**不需要 AWS 账号**。

### A：需求与门禁

- [ ] `define/requirements.yaml`：`requirements`、`release_criteria`（阈值、`score_step`、`segment_tiers`）、`gate_policy`
- [ ] `define/gen_gate.py`：按评估器清单在 `CUSTOM_LEVEL` 里登记自定义评估器
- [ ] 准备 `observe/alarms.yaml` 的部署参数（`AgentName=<agent>`），以及 CI 的仓库变量
- [ ] 自检：`$PYTHON define/gen_gate.py --check` 通过；`$PYTHON -m pytest -q release/` 通过

### B：数据集

- [ ] `acceptance.jsonl`：正向、负向（越界）、边界、红队各至少一条；每条 REQ 都至少有一条样本覆盖；删掉 ShopAgent 的回流行
- [ ] `personas.jsonl`：画像尽量多（少于约 10 个时，判官波动大）；每个画像都写 `assertions`
- [ ] 确认 `registry.json` 为 `{}`，并清理 `feedback/reviewed/` 里 ShopAgent 的示例
- [ ] 自检：每行都是合法 JSON；每行 `metadata` 压紧后 ≤ 2048 字节；`expected_trajectory` 里只用契约中的工具名

### C：Agent

- [ ] `tools.py`：按工具接口契约实现，数据要确定（评估才能复现）
- [ ] `main.py`：改 `DEFAULT_SYSTEM_PROMPT`；**保留** `evaldeck.prompt_source` 的 span 属性、一个 session 对应一个 Agent 的逻辑
- [ ] `model/load.py`、`pyproject.toml`（依赖有变化时运行 `uv lock`）、`agentcore.json` 的 description / tags
- [ ] 自检：工具单测（返回字段与契约一致）；本地对话跑通契约里的几个典型场景

### D：评估器

- [ ] `judge_*.json`：rubric 写明“依据政策的正确拒绝给满分”“不适用的回合给满分”
- [ ] `code_eval/handler.py`：红线规则，fail closed（测不了就返回 errorCode）
- [ ] `code_eval/fixture_spans.json` + `test_handler.py`：先用手工构造的 span，每条规则都有违规和合规两个用例
- [ ] `evaluate/simulate.py`、`observe/online_eval.sh`：评估器列表与评估器清单一致
- [ ] 自检：`$PYTHON -m pytest -q define/evaluators/code_eval` 通过

### 合并

四人各自提 PR，互相 review 是否与契约一致：
- A review 需求的覆盖关系；
- B review 样本与工具契约是否一致；
- C review 工具实现与契约是否一致；
- D review 评估器名字与 A 写的是否一致。

全部合并后再进入集成。

---

## 4. 第 2 步：集成（共享账号，按顺序）

| 顺序 | 步骤（README 对应命令） | 执行人 | 完成标志 / 交给下一步 |
|---|---|---|---|
| 1 | ① `publish_dataset.py`，提交 `registry.json` | B | `registry.json` 有了数据集 id 和版本 |
| 2 | ① `register_evaluators.py`、`code_eval/deploy.sh` | D | `agentcore eval evaluator list` 里能看到全部自定义评估器 |
| 3 | ② `(cd agent/evaldeck && agentcore deploy)` | C | STAGING / PROD 都在 version 1 |
| 4 | ③ `send_traffic` → `run_dataset`（ondemand）→ `simulate` → `run_ondemand` → `run_dataset`（batch） | D | 各个 `out/*.results.json`；没有评估器错误 |
| 5 | ③ 用真实 span 替换手工 fixture，重跑 pytest 后再部署一次 Lambda | D（向 C 要真实 session） | 红线测试基于真实 span |
| 6 | 判官校准：D 运行 `calibrate.py sample`，B **盲标** `human_value`，D 运行 `calibrate.py score` | D + B | 一致率 ≥ 0.85；不一致的样本放进 `judge_regression.jsonl`，或修 rubric |
| 7 | 判官达标后改为 `gate`，重新生成 `gate.yaml` | A | `gen_gate.py --check` 通过 |
| 8 | ④ 在 PROD 上测基线 → `gate.py --write-baseline` → 提交 `baseline.json` | A | `baseline.json` 已提交 |
| 9 | ④ `deploy_staging.sh` → `gate_step.sh` → `record.py` → `release.sh` → `harden_default.sh` → `protect_prod.sh` | A | 门禁 PASS，PROD 已发布；SSM 里有门禁和发布记录 |
| 10 | ⑤ `online_eval.sh`、告警栈、PROD 流量 | A | Online 结果到达（流量后 15–25 分钟） |
| 11 | ⑥ `mine_badcases.py`（模拟用户结果与 Online 结果） | D | `out/badcases-*.jsonl` |
| 12 | ⑥ 复核 bad case：B 判断是 Agent 缺陷（`accept`）还是判官错误（`judge_error`） | B | 复核文件放进 `feedback/reviewed/` |
| 13 | ⑥ 修复：Agent 缺陷由 C 改提示词或工具；判官错误由 D 改 rubric；B 运行 `promote.py` 晋级样本 | B / C / D | 回到第 8 步：重测基线后再走门禁 |
| 14 | ⑥ `failure_analysis.sh`、`recommend.sh`：结果交给 C 参考，经 A/B 测试后才能发布 | D → C | `out/recommended_prompt.txt`（候选，不直接发布） |

---

## 5. 并行时要守的约定

| 约定 | 原因 |
|---|---|
| **只有 A 移动 STAGING / PROD**（`deploy_staging.sh`、`release.sh`、`protect_prod.sh`） | 共享账号里只有一套端点；CI 里也有 STAGING 并发锁 |
| 其他人想单独试验，用**自己的 AWS 账号或区域** | `NAME_PREFIX` 不能随意改（评估器名、项目名都依赖它），同一个账号里会互相覆盖 |
| 提交顺序：`registry.json`（B）→ `baseline.json`（A）→ `deploy_staging.sh` | `gate_key` 绑定 git commit；门禁之后再提交任何东西，都要重跑门禁 |
| 契约变更走 PR，四人都 review | 改一个工具返回字段或一个政策数值，可能影响样本、红线和判官 |
| 数据集新版本（B）或判官变更（D）之后，通知 A **重测基线** | 旧基线测在旧数据集或旧判官上；门禁会 BLOCKED，或者比较失去意义 |
| 判官由 D 写、B 标注 | 写 rubric 的人自己标注，会继承自己的偏差，校准就失去意义 |
| Online 结果到齐后再挖 bad case | 结果在流量后 15–25 分钟才到；挖早了只有一部分 |

---

## 6. 完成标准

- [ ] `gen_gate.py --check` 和全部 pytest 通过
- [ ] 一次门禁 PASS 且没有评估器错误；`gate-report.json` 里只有 observe 层级的 WARN
- [ ] PROD 已发布到门禁测过的版本；SSM 里 `/<prefix>/gate/<gate_key>` 和 `/<prefix>/release/current` 都有记录
- [ ] Online 评估有结果，告警栈状态 OK
- [ ] 至少完成一轮更新：bad case 都已复核（标成 accept / judge_error / reject），晋级后重测了基线
- [ ] LLM 判官的一致率 ≥ 0.85（未达标的保持 observe）
