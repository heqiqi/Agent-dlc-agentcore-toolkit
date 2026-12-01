# Agent-DLC 方法论开发工具

这是 Amazon Bedrock AgentCore 上自我改进循环的可运行参考脚本，循环包括 ① 定义（Define）② 构建（Build）③ 评估（Evaluate）
④ 发布（Release）⑤ 观测（Observe）⑥ 反馈（Feedback）六个阶段。下列每个脚本都在测试账号中针对一个真实的
AgentCore Runtime 智能体完成了端到端运行（us-east-1，AgentCore CLI 1.0.1，bedrock-agentcore SDK 1.25.3）。生产发布路径，内容包括：STAGING / PROD 端点、每个请求一个 Config bundle、门禁 -> SSM 记录 -> 发布 -> 回滚、
默认拒绝（DEFAULT Deny）、豁免（waivers）、Gateway 上线 / 金丝雀规则、Policy 从 LOG_ONLY 切换到 ENFORCE。


## Setup

```bash
npm i -g @aws/agentcore@1.0.1                            # AgentCore CLI 1.0.1 (same pin as CI), Node >= 20.12
uv venv --python 3.12 .venv && uv pip install -p .venv -r requirements.txt   # or: python3.12 -m venv .venv && .venv/bin/pip install -r requirements.txt
(cd agent/evaldeck/agentcore/cdk && npm ci)              # CDK app dependencies (node_modules is not committed)
export AWS_PROFILE=<profile> AWS_REGION=us-east-1        # nothing in the kit hard-codes an account, profile or region
export PYTHON=.venv/bin/python                           # used by the .sh scripts
```
Tools: Node.js >= 20.12, [uv](https://docs.astral.sh/uv/) (local venv; `agentcore create` also checks for it), AWS CLI v2, `zip`.
Keep `NAME_PREFIX` at `evaldeck` unless you also rename the project in `agent/evaldeck` and the evaluator names in
`define/requirements.yaml` / `define/gen_gate.py`.
Prerequisites in the account: Bedrock model access (the kit uses Claude Haiku 4.5 for agent, judges and the simulated
user), CloudWatch Transaction Search (`agentcore deploy` enables it). Optional env: `AGENT_RUNTIME_ARN` (else read
from `agentcore status`), `AGENT_ENDPOINT` (`DEFAULT` | `STAGING` | `PROD`, default `STAGING`; also `--endpoint`),
`BUNDLE_ID` + `BUNDLE_VERSION` (Config bundle version sent as baggage; also `--bundle` / `--bundle-version`),
`GATEWAY_ID`, `NAME_PREFIX` (default `evaldeck`), `EVAL_OUT` (`out/`), `EVAL_CONCURRENCY` (macOS: `1`, see below).
Every script writes its results to `out/` in one normalized format (`evaldeck.results/v1`) that `release/gate.py` and
`feedback/mine_badcases.py` read.

## 从零运行 (clone 之后)

一个干净的 clone 不带任何账号状态: `define/datasets/registry.json` 是 `{}`, 没有 `release/baseline.json`,
`release/waivers.yaml` 为空; 这些都由下面的命令在你的账号里生成。参考运行留下的同名文件在
`examples/reference-run-20261106/`, 只供阅读。以下顺序在 2026-11-07 用一个全新的 clone 在另一个区域 (us-west-2)
从头跑过一遍 (先完成上面的 Setup):

```bash
# ① 定义: 门禁配置、数据集 v1、三个自定义评估器
$PYTHON define/gen_gate.py --check
$PYTHON define/datasets/publish_dataset.py                 # -> registry.json (dataset id + version 1)
$PYTHON define/evaluators/register_evaluators.py           # ScopeJudge (LLM judge) + TaskCompletionOwnModel (derived)
bash define/evaluators/code_eval/deploy.sh                 # RedlineCode (Lambda)
git add define/datasets/registry.json && git commit -m "dataset v1"

# ② 构建: 部署 Agent (首次部署建 STAGING / PROD 两个端点, 都在 version 1, 和前门 Gateway)
(cd agent/evaldeck && agentcore deploy)

# ③ 评估 (on-demand 需要会话结束 5 分钟后再评)
$PYTHON evaluate/send_traffic.py --tag acc --endpoint STAGING
$PYTHON evaluate/run_dataset.py --mode ondemand --segment acceptance --endpoint STAGING
$PYTHON evaluate/simulate.py --endpoint STAGING
$PYTHON evaluate/run_ondemand.py --sessions "$(ls -t out/sessions-acc-*.json | head -1)"
$PYTHON evaluate/run_dataset.py --mode batch --evaluators Builtin.GoalSuccessRate Builtin.FailureAnalysis

# ④ 发布: 先在 PROD (已发布版本) 上测基线并提交, 再部署候选、跑门禁、记录、发布
$PYTHON evaluate/run_dataset.py --mode ondemand --segment acceptance --endpoint PROD
$PYTHON evaluate/simulate.py --endpoint PROD
$PYTHON release/gate.py --results "$(ls -t out/dataset-ondemand-*.results.json | head -1)" \
    --results "$(ls -t out/simulate-*.results.json | head -1)" --write-baseline
git add release/baseline.json && git commit -m "baseline on PROD"
bash release/deploy_staging.sh                             # -> out/staging.json (gate_key)
bash release/ci/gate_step.sh                               # PASS / BLOCKED, 与 CI 跑的是同一个脚本
$PYTHON release/record.py                                  # SSM /evaldeck/gate/<gate_key>
APPROVED_BY=<you@example.com> PIN_BUNDLE=0 bash release/release.sh   # 有 Config bundle 时设 GATEWAY_ID 并去掉 PIN_BUNDLE=0
bash release/harden_default.sh                             # DEFAULT 端点拒绝直接调用
DRY_RUN=1 bash release/protect_prod.sh                     # 先看 stack policy, 确认后去掉 DRY_RUN 执行一次

# ⑤ 观测: PROD 上挂 Online 评估和告警
SAMPLING_RATE=100 ENDPOINT=PROD bash observe/online_eval.sh     # 演示用 100 %, 生产按流量调低
aws cloudformation deploy --stack-name evaldeck-alarms --template-file observe/alarms.yaml \
    --parameter-overrides ServiceName=<runtime-name>.PROD OnlineEvalConfigId=<config-id> \
    RuntimeArn=<runtime-arn> RuntimeMetricName=<runtime-name>::PROD
$PYTHON evaluate/send_traffic.py --tag prod --endpoint PROD      # Online 结果约 15 分钟后到

# ⑥ 回流: 低分 -> bad case 候选 -> 复核 -> 新数据集版本; 根因与提示词建议
$PYTHON feedback/mine_badcases.py --results "$(ls -t out/simulate-*.results.json | head -1)"
$PYTHON feedback/mine_badcases.py --online-config <config-id> --hours 3      # Online 结果 (PROD)
$PYTHON feedback/promote.py --reviewed feedback/reviewed/badcases-20261106-r1.jsonl   # 示例复核记录, 已在数据集里: 不发新版本
ENDPOINT=STAGING SESSION_IDS="<sid> ..." bash feedback/failure_analysis.sh   # ENDPOINT = 这些会话所在的端点 (默认 PROD)
HOURS=6 REWARD=evaldeck_ScopeJudge bash feedback/recommend.sh
```

要点:

- `gate_key` 绑定 git commit, 所以 `registry.json` 和 `baseline.json` 要在 `deploy_staging.sh` 之前提交;
  之后再提交会让 `release.sh` 的 `gate_key` 校验失败 (需要重跑 `deploy_staging.sh` + 门禁)。
- 数据集发了新版本 (例如 `promote.py` 晋级了新的 bad case) 之后, 门禁会因为基线测在旧版本上而 BLOCKED,
  按上面 ④ 的前三行在 PROD 上重测基线。
- clone 测试里还做了一次带代码改动的发布: 新 runtime version 2 -> STAGING -> 门禁 PASS -> PROD 1 -> 2, PROD 在部署过程中保持不变。
- 门禁的 sim 段里 `evaldeck_ScopeJudge` 只观测不拦截 (`requirements.yaml` 的 `segment_tiers: {sim: observe}`):
  模拟用户会故意反复追问, 判官把这些追问轮打 0.5, 4 轮的均值稳定在 0.75。GoalSuccessRate 和红线在 sim 段照常拦截。

### 可选: A/B、金丝雀、AgentCore Policy、流水线 (在同一个 clone 里都跑过)

```bash
# A/B: 当前提示词 (control) vs Recommendations 的候选 (treatment), 走前门 Gateway, Online 评估打分
HOURS=6 REWARD=evaldeck_ScopeJudge bash feedback/recommend.sh            # -> out/recommended_prompt.txt
TREATMENT_PROMPT_FILE=out/recommended_prompt.txt ONLINE_EVAL=<config-id> SESSIONS=12 bash release/ab_test.sh start
AB_TEST=<ab-test-id> bash release/ab_test.sh results                     # 约 30 分钟后两组都有结果
AB_TEST=<ab-test-id> bash release/ab_test.sh stop
AB_TEST=<ab-test-id> bash release/ab_ship.sh ship                        # 样本不够 / 不显著 -> 保持 control, 不建规则
bash release/ab_ship.sh show                                             # 演练可用 VARIANT=T1 强制钉住 treatment

# 金丝雀: 前门 90 / 10 分给 PROD / STAGING 两个 target
aws cloudformation deploy --stack-name evaldeck-canary --template-file release/canary_rule.yaml \
    --parameter-overrides GatewayId=<gateway-id> Split=90/10              # 撤回: delete-stack

# 自动回滚: 告警 -> EventBridge -> Lambda -> PROD 回到 /<prefix>/release/previous (每次发布最多一次)
DRY_RUN=true bash release/deploy_rollback.sh                     # 先只记录判定
aws cloudwatch set-alarm-state --alarm-name evaldeck-shopagent-redline --state-value ALARM --state-reason drill
aws logs tail /aws/lambda/evaldeck-rollback --since 10m          # {"event": "rollback-decision", ...}
DRY_RUN=false bash release/deploy_rollback.sh                    # 确认判定正确后再打开

# AgentCore Policy: 引擎先 LOG_ONLY 观测, 审计无误伤再 ENFORCE
bash release/policy.sh setup && bash release/policy.sh observe
# ... 走前门发一些流量, 等 5-10 分钟指标
HOURS=1 bash release/policy.sh audit && bash release/policy.sh enforce

```

## 新建Agent的操作流程

换成你自己的业务场景时，要编辑哪些文件、每个文件的字段示例和含义、自定义评估器（LLM 判官 / CustomDerived / Lambda）的创建与接入，以及每次评估的结果数据怎么查看，见 [docs/new-agent-guide.zh.md](docs/new-agent-guide.zh.md)。

## License

This library is licensed under the MIT-0 License. See the LICENSE file.

