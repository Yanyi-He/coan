# COAN Agent 平台设计

> 状态：设计稿，2026-11-13（同日第二版：简历评审团按 GitHub 上的高星同类项目重做，见 §3.2）。实现分三个 sprint（S3a–S3c）。
> 实现进度（2026-12-08）：S3a 已完成。`agent_runtime/harness/`（阶段机、预算、用量、事件）、`agent_runtime/career/`（阶段 intake → 岗位分析 → 差距 → 匹配 → 评审团 → 主席，产出评审报告）、`apps/career`（`/career/reviews` 接口、Celery 任务、30 天清理）、`/assistant/career` 页面。与本文的差异：接口是简历评审专用的 `/career/reviews`，还没有通用的 `/agent/runs`；运行页每 2.5 秒轮询状态，没有 SSE。S3b、S3c 未开始。
> 本文是 `docs/DESIGN.md` §6「AI 落地助手」的延伸：§6 讲单个问答 agent 的策略选择，本文讲多个专职 agent 共用的运行内核，以及第一条长流程「简历评审团」。取舍记录在 [adr/0004-agent-orchestration.md](./adr/0004-agent-orchestration.md)。

## 1. 目标与非目标

**目标**

- 一次运行可以恢复、回放、限额、评测，输出受证据约束。
- 多个 agent 共用同一套内核，新增一个 agent 只写领域逻辑。
- 没有 API key 时本地和 CI 仍能端到端跑通。
- 从第一次运行起就按后续策略学习和 RL 需要的格式记录轨迹与奖励。

**非目标**

- 不做自由规划的自治 agent。流程形状已知的任务用确定的工作流。
- 不引入通用 agent 框架（理由见 ADR 0004）。
- 不代用户投递，不自动填表，不发邮件。系统只准备材料，投不投、怎么投由用户决定。
- 不做心理健康 agent。它需要临床与危机处置的专业评审，本设计只给它留入口位。

## 2. 助手中心

| Agent | 职责 | 形态 | 路由 | 状态 |
| --- | --- | --- | --- | --- |
| 落地顾问 Settlement | 身份、医疗、银行、租房、报税 | 检索问答：bandit 选策略，critic 把关（DESIGN §6） | `/assistant/settlement` | 已有 |
| 求职顾问 Career | 简历评审团；之后加岗位匹配、模拟面试 | 长时运行的多 agent 流水线，中途等用户确认 | `/assistant/career` | V2 |
| 语言教练 Language | 情景口语与纠错；之后加写作批改 | 多轮对话，每轮返回结构化反馈 | `/assistant/language` | V3 |
| 心理支持 Wellbeing | — | 不实现；入口卡只列核对过官方来源的危机求助渠道 | — | 待专业评审 |

用户在 `/assistant` 自己选 agent。落地顾问识别到求职或语言类问题时，在回答末尾给一条转交链接，由用户点击进入对应 agent，不做隐式路由：隐式路由出错时用户看不出自己在跟谁说话，也没法纠正。

## 3. 设计依据

### 3.1 平台层的原则与来源

| 原则 | 来源 | 在 COAN 的落法 |
| --- | --- | --- |
| 能用确定的工作流就不用自治 agent | Anthropic《Building effective agents》：orchestrator-workers、parallelization、evaluator-optimizer | 简历评审是固定阶段图，只有「改写 ↔ 把关」一处有界循环 |
| 生成和评审分开，评审者调成怀疑态度 | Anthropic《Harness design for long-running application development》：planner / generator / evaluator | 改写者不自评；事实守卫与对抗式审读各用独立上下文 |
| 自己掌控控制流、上下文和状态；可暂停恢复；agent 小而专 | humanlayer/12-factor-agents | Postgres 阶段机；每个角色只拿到它需要的切片；用户确认即暂停点 |
| 持久执行、检查点、人工中断、并行扇出 | LangGraph：checkpointer、interrupt、Send | 借概念，在 Postgres + Celery 上实现 |
| 类型化结构化输出，校验失败带错误重试 | PydanticAI、Instructor | `complete_json(schema)` |
| 转交、护栏、追踪 | OpenAI Agents SDK：handoffs、guardrails、tracing | agent 间转交链接、输入输出护栏、span 事件 |
| 多个独立评审再汇总，避免互相锚定 | 多 agent 辩论（Du et al. 2023）；评审团代替单一裁判（Verga et al. 2024） | 评审并行且互不可见；主席汇总 |
| 离线评测进 CI | promptfoo、DeepEval 的做法 | 黄金集 + 规则断言 + judge |
| 可观测 | OpenTelemetry GenAI 语义约定；Langfuse | `AgentRunEvent` 即 trace，可选导出 |
| 在线策略学习与离线评估 | ADR 0003：LinTS + IPS / SNIPS / DR | 复用到「评审团配置」的选择 |
| RL 训练 | datawhalechina/agentic-rl-lab | 第二阶段，见 §10 |

### 3.2 简历评审团的参考项目

2026-11-13 用 GitHub 搜索接口按星数查了简历类 AI 项目，下面是读过 README 和关键源码后选定的参考。星数是当天接口返回的数字。

| 项目 | 星数 · 许可 | 它是什么 | 读了什么 |
| --- | --- | --- | --- |
| [career-ops-hq/career-ops](https://github.com/career-ops-hq/career-ops) | 82.4k · MIT | 在本机 AI CLI 里运行的求职 agent：评估岗位与简历的匹配、按岗位定制简历 PDF、全程由人决定 | README、`ARCHITECTURE.md`、`modes/pdf.md`、`modes/pdf/hm-audit.md` |
| [srbhr/Resume-Matcher](https://github.com/srbhr/Resume-Matcher) | 29.3k · Apache-2.0 | 自托管的简历定制工具（FastAPI + Next.js）：主简历 → 按岗位定制 → 导出 PDF | README、`apps/backend/app/services/` 下 `writing_loop`、`refiner`、`resume_preservation`、`ats`、`ats_parse/roundtrip`、`keyword_forcing`、`bullet_scoring`，以及 `ai_budget`、`redaction`、`prompts/refinement` |
| [interviewstreet/hiring-agent](https://github.com/interviewstreet/hiring-agent) | 7.4k · MIT | HackerRank 开源的简历打分流水线（招聘方视角），以及它 README 里收录的外部批评 | README |
| [ebarti/JobCtrl](https://github.com/ebarti/JobCtrl) | 不到 100 · AGPL-3.0 | 本机求职自动化；每条简历 bullet 链接到它背后的档案事实 | README（只取思路；AGPL，不看代码不抄代码） |

查到但没有采用的：

- [feder-cr/Jobs_Applier_AI_Agent](https://github.com/feder-cr/Jobs_Applier_AI_Agent)（AIHawk，32.5k）是自动投递机器人。COAN 不代投，方向相反，没有细读。
- [Paramchoudhary/ResumeSkills](https://github.com/Paramchoudhary/ResumeSkills)（3.2k）是一组提示词技能，其中 `resume-quantifier` 在数字未知时会估算一个。COAN 的做法相反：缺数字就问用户，不估。

**从这些项目里拿来的做法**

| 做法 | 出处 | 在 COAN 的落法 |
| --- | --- | --- |
| 一份主简历是事实的唯一来源，每个岗位从它定制 | Resume-Matcher 的 master resume；career-ops 的 `cv.md` | 会员账号下保存主简历（结构化），每次运行只读它；§7.2 |
| 用户补充的事实带出处存下来，以后复用 | career-ops 的 proof points 与 story bank（带 provenance） | `AttestedFact`：用户确认过的技能、补过的数字，下次运行直接可用；§7.2 |
| 先用不调模型的方法做技能缺口分析，分成具备、部分、缺口；缺口不得写成已具备 | career-ops `jd-skill-gap`（zero-LLM，三个桶） | `gap` 阶段先确定性匹配，再由模型补语义匹配；§7.5 |
| 每项岗位要求带权重，并标明权重依据：JD 原话、JD 结构、还是估计；估计的不能进最高档 | career-ops 的 A–H 评估 | `Requirement.weight` 与 `weight_basis`；§7.6 |
| 匹配度太低时直说不合适，而不是硬改 | career-ops：低于 4.0/5 建议不投，用户可以推翻 | `fit` 阶段：必备项覆盖过低就暂停，把结论告诉用户，由用户决定是否继续；§7.5 |
| 模型只产出按路径寻址的改动，由代码应用；不让模型重写整份简历 | Resume-Matcher 的 `ResumeChange` 与 `apply_diffs` | `Change{path, original, revised}`；§7.6 |
| 雇主、职位、日期、学校、学位等字段受保护，任何改动都不能动；职位名被改写时只提醒、由用户定 | Resume-Matcher `resume_preservation`；career-ops `cv-title-check` | 受保护字段在应用 diff 的那一步由代码强制；§7.7 |
| 每条改写都要过事实检查，不过就丢弃；规则在前、模型在后 | Resume-Matcher `fact_violations` 与 alignment 校验；career-ops `verify-cv-facts`（拦下数字或事实不在来源里的 PDF） | 事实守卫；§7.7 |
| 岗位关键词只有在主简历确实支持时才写进去；主简历里没有的，必须用户明确确认「我有这个」才能进 | Resume-Matcher `keyword_forcing`（attested）与 `KEYWORD_INJECTION_PROMPT` | 技能确认；每个关键词最多落在技能栏、摘要和两条已有的 bullet；§7.8 |
| ATS 分数完全由代码算，权重公开 | Resume-Matcher `services/ats.py`：关键词 0.40、技能覆盖 0.20、职位名 0.15、章节完整 0.15、日期一致 0.10；算不出的分项把权重摊给其余分项 | ATS 分析不调模型；§7.4 |
| 导出的 PDF 再提取一遍文本，看哪些字段还在、顺序对不对 | Resume-Matcher `ats_parse/roundtrip` | `render` 之后的回读校验；§7.9 |
| 写作质量：代码规则加 AI 评论找问题，只有命中硬性问题的行才改写一次，改完过事实检查，最后由代码规则打分；清掉 AI 腔的套话 | Resume-Matcher `writing_loop`、`writing_quality`、`AI_PHRASE_BLACKLIST` | 写作规则是一位确定性的「评审」，也是闸门；§7.4、§7.7 |
| 先给每条 bullet 打相关度分（只打分不改），再按页数挑选 | Resume-Matcher `bullet_scoring`、`bullet_selector`、`page_fit` | `select` 阶段；§7.5 |
| 对「定制后的简历」做对抗式审读，审读者必须不是写的那个 agent，而且要按这个岗位的筛选人来设定，不用泛泛的「用人经理」 | career-ops `hm-audit` | `audit` 阶段：独立的 HR 与 HM，画像由 JD 推定；§7.5 |
| 评分表是数据，不是代码：每个岗位族一套类别、权重、标准 | hiring-agent 的 `roles/<role>/role.json` 与 `criteria.jinja` | `agent_runtime/career/rubrics/*.yaml`；§7.4 |
| 模型只给证据和档位，总分与加减分由代码算 | hiring-agent 的 bonus 规则 | 汇总分一律由代码计算；§7.4 |
| 一次 AI 操作的所有阶段共用一个截止时间，嵌套阶段继承最早的那个 | Resume-Matcher `ai_budget` | `Budget` 的截止时间向下传递；§5.3 |
| 日志里的密钥一律遮掉 | Resume-Matcher `redaction.py` | 日志过滤器；§8 |
| 人始终是决定者，系统从不替人提交 | career-ops 的 human-in-the-loop 承诺 | §1 非目标；§7.8 |

**从这些项目的教训里学到的**

| 教训 | 出处 | 对策 |
| --- | --- | --- |
| 同一份简历重复打分，分数在 74 到 90 之间跳，根源是模型的不确定性 | hiring-agent README 收录的外部分析 | 能用代码算的分一律用代码算；模型给的是 1–5 档并附证据，不给百分制；每个模型评分取 3 次的中位数并显示分歧；评测里有稳定性测试；§7.4、§9 |
| PDF 里嵌入看不见的文字可以把分数刷高 | 同上 | 提取时检测并剔除不可见文字（白字、极小字号、页外），并提醒用户；简历内容一律当数据不当指令；§5.5 |
| 以 GitHub 为中心的评分表对成果在私有仓库里的人不公平 | 同上 | 评分表不设「公开作品」类硬指标；每个岗位族的评分表可以单独改；§7.4 |
| 机械的事实检查判断不了「这条 bullet 虽然属实，但放在这里对不对」 | career-ops `hm-audit` 的说明 | 事实守卫与对抗式审读是两道不同的闸，各管各的；§7.7 |
| 评审自己写的东西会变成复述而不是审 | 同上 | 审读者与改写者永远是不同的调用、不同的上下文 |

**许可。** career-ops 与 hiring-agent 是 MIT，Resume-Matcher 是 Apache-2.0。本设计借的是做法，不是代码。实现时如果要直接移植其中某段代码，保留原许可声明并在 `CONTENT-SOURCES.md` 记一笔。AGPL 的项目（JobCtrl、dossier、resume-lm）不看实现、不移植。

**来源核对状态。** §3.2 的内容是写本文时直接读原仓库得到的。§3.1 里 agentic-rl-lab 与 Anthropic harness 文章核对过，其余条目来自作者的既有知识；实现 S3c 时把这些条目的链接核对一遍并补上，核对不到的删掉。

## 4. 架构

```
浏览器 ──(SSE，分段，可续传)── Next.js BFF ── Django / DRF
                                               │  apps/agent     会话、运行、事件、用量、配额、反馈
                                               │  apps/career    主简历、已确认事实、上传、制品、导出
                                               ▼
                                    Celery worker（队列 agents）
                                               │
                 agent_runtime/（不依赖 Django，可单测）
                 ├─ llm.py        模型档位、complete_json、真实用量        ← sprint K
                 ├─ harness/      Run · Stage · Event · Budget · Tracer · Guardrails
                 ├─ career/       schemas、prompts、rubrics、stages、rules、gates、redact
                 ├─ language/     口语教练（V3）
                 └─ evals/        黄金集、断言、judge、报告
                                               │
                             Postgres：运行、检查点、事件、用量
                             Redis：并发锁、限流
```

分层沿用 DESIGN §2.1：`agent_runtime` 是纯库，不 import Django；`apps/agent` 与 `apps/career` 负责持久化、权限和 HTTP；Celery 任务只做「取运行 → 调内核 → 写回」。

## 5. 内核（`agent_runtime/harness/`）

### 5.1 数据模型

```
AgentRun
  id(uuid) · kind · user · status · lang
  input        JSONB   输入引用（主简历版本、岗位 id、选项），不含原文
  config       JSONB   本次的评审团配置、模型档位、迭代上限（bandit 选出，带 propensity）
  budget       JSONB   max_calls · max_tokens · max_seconds
  usage        JSONB   calls · input_tokens · output_tokens · cost_micro_usd
  result       JSONB   面向前端的最终结果
  error_code · error_message
  allow_improvement_use  bool   用户是否同意脱敏轨迹用于改进
  created_at · started_at · finished_at · expires_at

AgentRunStage                               UNIQUE(run, name, iteration)
  run · name · iteration · status · artifact JSONB · started_at · finished_at

AgentRunEvent                               UNIQUE(run, seq)
  run · seq · type · payload JSONB · created_at

LLMUsage
  run · stage · agent · model · profile · input_tokens · output_tokens
  cost_micro_usd · latency_ms · attempts · created_at
```

`status`：`queued → running → awaiting_user → running → succeeded`，任一处可到 `failed` / `cancelled` / `expired`。一次运行可以多次进入 `awaiting_user`。

### 5.2 阶段机

- 一次运行是一串有名字的阶段。每个阶段读入此前阶段的制品，产出一个通过 pydantic 校验的制品；制品写进 `AgentRunStage.artifact` 并提交后，这个阶段才算完成。
- 任务重试或 worker 崩溃后重新进入：跳过已完成的阶段，从第一个未完成的继续。阶段函数必须幂等。
- 同一阶段内的并行调用用 `ThreadPoolExecutor`；并行度上限取自配置。
- 循环阶段带 `iteration`；停止条件是「达标」「达到上限」「相比上一轮没有提升」三者之一。
- 暂停：阶段返回 `AwaitUser(...)`，运行转 `awaiting_user`，任务结束。用户提交后由 `resume_run` 任务继续。

接口草图（实现时可以调整命名，语义不变）：

```python
class Stage(Protocol):
    name: str
    def run(self, ctx: RunContext) -> BaseModel | AwaitUser: ...

class RunContext:
    artifacts: Mapping[str, BaseModel]      # 只读，已完成阶段的制品
    llm: Callable[[str], LLM]               # 按档位取模型：fast / strong / judge
    emit: Callable[[str, dict], None]       # 写一条事件
    budget: Budget                          # check() 超限抛 BudgetExceeded
    tracer: Tracer                          # span(stage, agent) 上下文管理器
    lang: str

def execute(run_store: RunStore, stages: Sequence[Stage]) -> None: ...
```

`RunStore` 是内核定义的接口，`apps/agent` 用 Django ORM 实现，测试用内存实现。

### 5.3 预算与配额

| 层级 | 限制 | 默认值 | 超限行为 |
| --- | --- | --- | --- |
| 单次运行 | 请求数 / token / 墙钟 | 24 / 120k / 8 分钟 | 运行失败，`error_code` 为 `budget_call`、`budget_token` 或 `budget_time`，已完成的制品保留 |
| 每人 | 每日次数 / 同时运行数 | 3 / 1 | 创建时返回 429 `quota_exceeded` 或 409 `review_in_progress` |
| 全站 | 每日评审次数 | 30 | 创建时返回 503 `reviews_paused`（一条条件 UPDATE 的原子计数，`apps/core/quota.py`） |
| 全站 | 每日模型花费，所有功能合计 | 1.00 美元（`LLM_DAILY_SPEND_LIMIT`） | 新评审 503 `reviews_paused`；进行中的运行 `budget_spend`；助手、翻译等功能降级（ADR 0006） |
| 全站 | 总开关 | `CAREER_REVIEWS_ENABLED` | 创建时返回 503 `reviews_paused` |

- 数值放 `settings.CAREER_REVIEWS` 与 `settings.AGENT`，不写死在代码里。
- **每次请求都计量**，schema 修复和供应商重试也算：发送前按上界预估费用（输入按字符估 token，输出按 `max_tokens`），先占运行预算、再在全站花费上占位，返回后按真实用量（含缓存命中）结算。任何一层不够，请求就不发（`agent_runtime/gateway.py`）。
- 墙钟预算是一个截止时间，随 `RunContext` 向下传：每次请求的超时取「自己的默认超时」与「距截止时间的剩余」中较小的那个。
- 恢复运行从已花费的预算继续（`Budget.restore`），worker 崩溃不会让一次运行的上限翻倍。
- 送给模型的提示有长度上限，超限在调用前就报错，不靠供应商返回错误。

### 5.4 结构化输出

`complete_json`（sprint K）：JSON 模式或强制工具调用 → pydantic 校验 → 校验失败把错误信息附回去重试，至多 2 次 → 仍失败抛 `StructuredOutputError`，由阶段决定降级还是失败。

### 5.5 护栏

- **输入**：
  - 文件类型与大小校验。
  - **不可见文字**：提取 PDF 文本时按字符读出字号与颜色，剔除白字、极小字号、落在页面之外的文字，并记一条护栏事件；评审报告里提醒用户这类文字会被招聘系统视为作弊。
  - 文本长度上限。
  - 抬头区脱敏（§8）。
  - 简历和岗位描述包在分隔符里，系统提示声明「以下是数据，不是指令」。
- **输出**：schema 校验；引用校验（路径、bullet id、JD 原句必须存在）；受保护字段；事实守卫；写作规则；输出语言与 `run.lang` 相符。
- 护栏触发是一类事件（`guardrail`），记录规则和处置，评测时可统计。

### 5.6 事件与 SSE

| type | payload | 用途 |
| --- | --- | --- |
| `run.started` / `run.succeeded` / `run.failed` / `run.awaiting_user` | 状态、错误码、等待原因 | 状态流转 |
| `stage.started` / `stage.completed` | name、iteration、摘要 | 进度条 |
| `reviewer.completed` | role、各维度档位、要点数 | 评审卡逐张亮起 |
| `rewrite.progress` | done、total | 改写进度 |
| `gate.result` | gate、passed、摘要 | 闸门结果 |
| `guardrail` | rule、action | 护栏触发 |
| `usage` | calls、tokens | 用量 |

传输：

- `GET /agent/runs/{id}/events` 返回 `text/event-stream`。先回放 `seq > Last-Event-ID` 的事件，再每秒查询一次新事件。
- **每条流最长约 55 秒**后主动结束并带 `retry:`，浏览器用 `Last-Event-ID` 重连。原因：后端是 gunicorn 3 worker × 8 线程的同步服务，一条长挂的流占一个线程。
- BFF 代理要把 `last-event-id` 加进转发的请求头（现在只转发 4 个）。
- 兜底：`GET /agent/runs/{id}?after_seq=n` 轮询。
- 运行结束或进入等待后，流立即结束。

### 5.7 追踪与用量

每次模型请求经过 `agent_runtime.gateway.Meter`，每次调用写一条用量行：agent、提示词指纹（只含指令，不含会员数据）、模型、输入 / 缓存命中 / 输出 token、费用、尝试次数、修复错误。运行的汇总存在 `ResumeReview.usage`（只给 staff，接口不返回）。全站按天、按功能累计在 `SpendDay`，并导出为 `coan_llm_*` 指标（docs/OPERATIONS.md）。价格表是 `settings.AGENT["PRICES"]`（每百万 token，含缓存价；未登记的模型按偏高的默认价算）。OpenTelemetry / Langfuse 导出仍是可选项，未实现。

### 5.8 离线模式

`OfflineLLM` 对每个注册的 schema 返回确定的样例。`agent_runtime/career/fixtures/` 里放一套自洽的样例（同一份示例简历和岗位贯穿所有阶段），离线模式下整条流水线能跑到导出。CI 只跑离线模式。

## 6. Celery 与部署

设计与取舍见 ADR 0005；部署与运维见 docs/DEPLOY.md、docs/OPERATIONS.md。

- **队列**：`agents`，独立服务 `worker-agents`（并发 2、prefetch 1、每 10 个任务换一个子进程）。它的并发数就是全站同时运行的评审上限。
- **任务**：`career.run_review(review_id)`，`soft_time_limit=540`、`time_limit=600`（全局默认 120 秒），`acks_late` 关闭。没有结果后端，状态全部在 `ResumeReview` 行上。
- **入队走事务性 outbox**：评审行和待发消息在同一个事务里写入，提交后立即发送；没发出去的由每 30 秒一次的中继补发，指数退避，10 次后记为 dead，可在后台「Send again」。
- **领取与 fencing**：在行锁下 `queued → running`，`attempt` 加一作为 fencing token。之后 worker 的每次写入（制品、用量、事件、最终状态）都带 `attempt` 条件，写不进去就停（`LeaseLost`），被判定失联的 worker 醒来也改不了运行。
- **心跳与恢复**：心跳每 15 秒。`career.reconcile` 每 2 分钟一次：
  - 心跳超过 90 秒的运行，预算有余时从最后完成的阶段恢复一次，否则失败（`stalled`）；
  - 排队超过 5 分钟重新发布（重复消息领不到运行，无害），超过 1 小时失败。
- **清理**：`career.purge` 每日删除过期评审及其文件。

## 7. 简历评审团（kind = `resume_panel`）

### 7.1 一句话

会员保存一份主简历，选一个岗位；系统先告诉他合不合适、差在哪，再由评审团给意见、逐条改写、层层把关，会员逐条确认后导出。全程不新增任何事实。

### 7.2 主简历与已确认事实（`apps/career`）

```
MasterResume    user · version · ir JSONB(ResumeIR) · source_file(私有存储) · contact JSONB(加密)
                is_current · created_at                       每人一份当前版本，旧版本保留
AttestedFact    user · kind[skill|metric|detail] · text · target(条目或 bullet 的路径，可空)
                source[user_answer|user_edit] · run(来自哪次运行) · created_at · revoked_at
```

- 主简历是事实的唯一来源。上传一次、解析一次，之后每次运行直接读结构化的版本；用户可以在页面上修改主简历（改动产生新版本）。
- 已确认事实是用户在某次运行里亲口确认的东西：「我会 Kubernetes」「那个项目把延迟降了 30%」。它们和主简历一起构成「来源」，以后的运行可以直接用，不用再问一遍。用户可以撤回。
- 定制结果是某次运行的制品，不回写主简历。

### 7.3 流程

```
主简历 + 岗位（粘贴 JD，或从岗位列表带入）
   ▼
① intake      新上传时：校验 → 提取（剔除不可见文字）→ 抬头区脱敏 → parse 成 ResumeIR → 存为主简历
② analyze_jd  JDAnalysis：每项要求带 JD 原句、权重、权重依据
③ gap         先不调模型：要求 × 来源 → 具备 / 部分 / 缺口；再由模型补语义匹配
④ fit         匹配结论。必备项覆盖过低 → 暂停，把结论给用户，由用户决定是否继续
⑤ panel       诊断，并行、互不可见：
                模型评审   HR · HM · 同行从业者 · 新移民职业教练
                代码评审   ATS 分析 · 写作规则
⑥ chair       RevisionPlan；列出需要用户确认的技能和需要用户补的数字
   ── 评审报告在这里产出（S3a 的交付边界）；有待确认事项时暂停一次 ──
⑦ select      给每条 bullet 打相关度分（只打分不改），按页数决定保留哪些
⑧ rewrite     按路径寻址的改动；模型不输出整份简历
⑨ gates       受保护字段 → 事实守卫 → 写作规则 → ATS 复算
⑩ audit       对定制后的版本做对抗式审读：独立的 HR 与 HM，画像由 JD 推定
     ⑨ 或 ⑩ 不过 → 带上全部反馈回到 ⑧，至多 2 轮，无提升即停
   ▼
⑪ await_user  逐条接受 / 拒绝 / 修改
⑫ render      DOCX + PDF → 回读校验
⑬ feedback    奖励写入轨迹
```

### 7.4 评审团与评分

**模型评审**（strong 档位，各自独立上下文）

| 角色 | 看什么 |
| --- | --- |
| 招聘专员 HR | 六秒扫读、版式、清晰度、红旗；加拿大简历惯例（不放照片、年龄、婚姻状况，一到两页）。惯例来自知识库并带出处 |
| 用人经理 HM | 会不会约面试、深度、影响力、面试时想追问什么 |
| 同行从业者 | 专业可信度；按岗位族换评分表 |
| 新移民职业教练 | 海外经历怎么转述、学历认证、空档期、志愿与本地经历 |
| 主席 | 不评分；去重、化解冲突、排优先级 |

**代码评审**（不调模型，结果可复现）

| 角色 | 算什么 |
| --- | --- |
| ATS 分析 | 关键词匹配 0.40、技能覆盖 0.20、职位名匹配 0.15、章节完整 0.15、日期格式一致 0.10。某个分项算不出来（例如 JD 没写职位名）就记为空，它的权重摊给其余分项 |
| 写作规则 | 逐行检查：弱开头（Responsible for、Helped with…）、没有结果、过长、时态不一致、人称代词、AI 腔套话（词表）、破折号滥用、重复用词。每条规则分硬性与提示两级 |

**评分表是数据。** `agent_runtime/career/rubrics/{it,engineering,business,admin,other}.yaml`：每个岗位族一份，定义维度、每个档位（1–5）的文字锚点、各评审负责哪些维度。评分表带版本号，写进每次运行的 `config`。不设「公开作品」「GitHub 活跃度」一类硬指标。

**让分数站得住**

- 模型只做两件事：给档位（1–5）、给证据（指向具体的 bullet 或章节）。总分、加权、前后对比全部由代码算。
- 每位模型评审默认只评一次分，温度 0（`CAREER_REVIEWS_SCORING_RUNS=1`）。最初的设计是每位评审跑 3 次取中位数；首批真实运行里 22 组重复评分有 19 组三次完全相同，其余也只差一档，多出的两次调用几乎没有带来信息（§7.10）。
- 多次采样保留为评测设置：k > 1 时温度 0.7，每个维度取中位数，最高与最低相差 2 档及以上的维度标为「意见不一」，界面上如实显示。
- 不显示百分制。界面只显示档位和依据；ATS 分数因为是代码算的，可以显示百分比。

### 7.5 各阶段要点

**③ gap：三个桶**

- 第一遍不调模型：把每项要求的关键词与来源（主简历 + 已确认事实）做规范化匹配（大小写、常见别名、词形），分成 `has` / `partial` / `gap`。
- 第二遍模型（fast 档位）只处理 `partial` 与 `gap`：找语义上支持这项要求的 bullet（JD 说「stakeholder management」，简历写「每周向三个部门负责人汇报」）。模型只能把条目从 `gap` 升到 `partial` 或 `has`，并且必须指出支持它的 bullet；不能反向降级，也不能凭空升级。
- `gap` 里的项目在后面任何阶段都不得被写成用户具备。

**④ fit：先说合不合适**

- 由代码按「必备项的覆盖」得出结论：合适、有差距、差距很大。阈值放配置。
- 差距很大时暂停，页面直说：哪些必备项在主简历里找不到。用户可以去确认技能（转成已确认事实）、换一个岗位，或者明确选择继续。
- 这一步不是劝退，是避免为一个明显不合适的岗位把简历改得面目全非。

**⑦ select：选哪些留下**

- 模型（fast 档位）给主简历里每条 bullet 相对这个岗位的相关度打分，只打分不改字，分数必须对应已有的路径。模型不可用时退到关键词重合度。
- 代码按相关度与页数上限（默认两页）决定保留、压缩成一行、或隐藏；每段经历至少保留一条；时间顺序不变。
- 被隐藏的 bullet 在确认界面里可以由用户恢复。

**⑩ audit：对抗式审读**

- 审的是定制后的版本，不是主简历。
- 审读者是独立的调用，拿不到改写者的提示和理由，只拿到 JD、定制后的简历和评分表。
- 画像由 JD 推定：谁会筛这份简历（招聘专员还是直属经理）、团队做什么、资历要求。提示里写明这个画像，不用泛泛的「你是一位用人经理」。首版只从 JD 文本推定，不联网查公司。
- 问的是一个问题：筛这份简历的人会不会让它进下一轮，为什么。输出：结论、最强的三点、最弱的三点、会被追问的地方、哪些 bullet 位置不对或说得不在点上。
- 审读只提意见，不改字；它的意见回流给 ⑧。

### 7.6 制品 schema（pydantic 模型，字段为最小集合）

```
ResumeIR
  sections: [Section{id, kind: summary|experience|education|projects|skills|other, title,
                     entries: [Entry{id, heading, org, location, start, end,
                                     bullets: [Bullet{id, text}]}]}]
  每个节点都有稳定的路径，例如 experience[2].bullets[0]

JDAnalysis
  title, seniority, job_family: it|engineering|business|admin|other
  requirements: [Requirement{id, kind: must|nice, text, quote, keywords: [str],
                             weight: 1..3, weight_basis: wording|structure|estimate}]
  screener_persona: {who, team_focus, seniority}

GapAnalysis
  items: [GapItem{requirement_id, bucket: has|partial|gap, support: [path],
                  matched_by: exact|alias|semantic|attested}]

FitVerdict
  verdict: fit|stretch|far, must_covered, must_total, missing_must: [requirement_id]

Review
  role, rubric_version
  scores: [Score{dimension, value: 1..5, spread: 0..4, rationale, refs: [path]}]
  findings: [Finding{id, severity: high|medium|low, target: path | "document",
                     issue, suggestion, evidence_quote}]
  would_interview: yes|maybe|no | null

ATSReport
  keyword_match, skills_coverage, title_match, section_completeness, date_consistency   # 0..1 或 null
  overall, missing_keywords: [str]

WritingReport
  findings: [WritingFinding{path, rule, level: hard|soft, excerpt}]
  score

RevisionPlan
  items: [PlanItem{id, priority, target: path, action: rewrite|merge|reorder|remove,
                   rationale, finding_ids: [str]}]
  attest_requests: [AttestRequest{id, requirement_id, keyword, question}]      # 需要用户确认的技能
  metric_requests: [MetricRequest{id, target: path, question}]                 # 需要用户补的数字

Selection
  bullets: [BulletChoice{path, relevance: 0..1, decision: keep|condense|hide, source: llm|keyword_fallback}]

ChangeSet
  changes: [Change{id, path, original, revised, reason, plan_item_ids: [str],
                   support: [path | attested_fact_id]}]

GateReport
  protected: [violation]                      # 受保护字段被改，一律拒绝
  truth: [TruthFlag{change_id, kind: new_number|new_entity|new_skill|unsupported_claim,
                    detail, action: dropped|regenerated}]
  writing: WritingReport
  ats_before: ATSReport, ats_after: ATSReport
  title_changes: [TitleChange{path, original, revised}]     # 只提醒
  passed: bool

Audit
  role: hr|hm, verdict: advance|maybe|reject
  strongest: [path], weakest: [path], would_probe: [str]
  notes: [AuditNote{target: path, issue}]

Decisions                                     # 用户提交
  changes: [{change_id, action: accept|reject|edit, text?}]
  restored: [path]                            # 恢复被隐藏的 bullet
  attestations: [{attest_request_id, has: bool, detail?}]
  metrics: [{metric_request_id, text}]
  title_changes: [{path, keep: bool}]
```

权重规则：`weight_basis` 为 `estimate` 的要求，`weight` 不能是 3。JD 原话写了「must」「required」是 `wording`；出现在「Requirements」小节里是 `structure`；其余是 `estimate`。

### 7.7 闸门

四道闸，顺序固定，前一道不过就不进后一道。

1. **受保护字段**（代码）。雇主、职位、起止日期、学校、学位、专业、证书名、链接、联系方式占位符。任何 `Change` 的路径落在这些字段上，直接丢弃。职位名如果出现在定制版本的摘要或标题里且与主简历不同，记入 `title_changes`，交给用户决定，不拦截。
2. **事实守卫**。
   - 规则层：改写里出现、而在这条改动的 `original`、它的 `support`、主简历全文和已确认事实里都找不到的数字（含百分比、金额、单位换算后的等价写法）、专有名词、技能词 → 标记。
   - 模型层（judge 档位）：对没被规则标记的改写做蕴含判断：来源能否推出改写的每个论断。
   - 处置：被标记的改动丢弃；如果它对应的计划项优先级高，重生成一次，仍不过就丢弃，并在 `metric_requests` 或 `attest_requests` 里补一条提问。
   - `gap` 桶里的技能出现在任何改写里，一律按 `new_skill` 处理。
3. **写作规则**（代码）。改写后的行重新跑写作规则：出现硬性问题的行重写一次；重写的结果再过事实守卫，不过就丢弃。最终的写作分数由代码规则给出，不由模型自评。
4. **ATS 复算**（代码）。前后对比；如果定制后 ATS 分数反而下降，记为未通过并说明哪一项降了。

事实守卫管「是不是真的」，对抗式审读（⑩）管「真的东西放得对不对」。两者不能互相替代。

### 7.8 用户确认

系统在三个地方停下来等用户，每次都说清楚在等什么：

| 何时 | 等什么 |
| --- | --- |
| ④ 之后（仅差距很大时） | 是否继续 |
| ⑥ 之后（有待确认事项时） | **技能确认**：JD 要求而主简历里没有的关键词，逐个问「你有这项经验吗」。答「有」并写一句说明的，存为已确认事实，之后才允许写进简历。答「没有」的留在缺口里，如实出现在报告中。**补数字**：改写需要而来源里没有的量化信息，由用户填；不填就不写数字 |
| ⑩ 之后 | 逐条确认改动：左原文、右改写，下方是理由和关联的评审意见；接受、拒绝或自己改。还有被隐藏的 bullet（可恢复）和职位名改动（保留或还原） |

- 一个确认过的关键词最多落在三处：技能栏、摘要、至多两条已有的 bullet；被改的行必须保留原有的全部事实，只多出这个关键词。
- 用户自己改的文本过规则层的事实守卫，只提示不拦截（那是用户自己的事实）；用户新写进去的数字和技能存为已确认事实（`source=user_edit`）。
- 系统不替用户投递、不填申请表、不发邮件。

### 7.9 渲染与回读

- DOCX 与 PDF：单栏、标准字体、无表格与文本框、关键信息不放页眉页脚。
- 抬头区的占位符在渲染时用加密保存的联系方式填回；联系方式从不经过模型。
- **回读校验**：把导出的 PDF 重新提取成文本，逐字段检查：每个字段（姓名、联系方式、每段经历的职位、雇主、日期、每条 bullet）是否还能找到、顺序是否正确。能找到的比例低于阈值就判为导出失败并重排版；结果写进报告，用户能看到「招聘系统会读到什么」。
- 评审报告与改动摘要可下载。
- rendercv YAML 导出放到 S3 之后。

### 7.10 调用设计与成本（2026-12-09 实测）

**这是固定流程，没有自治 agent。** 一次评审是一张固定的阶段图：提示链（analyze_jd → gap → fit）、并行（四位评审互不可见）、汇总（chair）。没有模型决定下一步调用什么，所以调用次数和成本有上界，结果可复现。

**调用次数**

| 调用 | 旧设计（f01f0ed） | 现在 |
| --- | --- | --- |
| 岗位分析 | 1 | 1（站内岗位 7 天内复用分析结果） |
| gap 语义匹配 | 1 | 1（关键词全部命中时为 0） |
| 缓存预热 | — | 只在 gap 没调用模型时发 1 次 |
| 四位评审 | 4 × 3 次评分 = 12 | 4 |
| 主席 | 1 | 1 |
| 合计 | 15 | 7（schema 修复和重试另计，同样计入预算） |

**为什么没有压成一次调用。** 把四位评审和主席合进一个请求能少发几遍上下文，代价是：
- 评审互相看得见，会锚定在第一个意见上；独立评审的分歧本身是信号（§7.4）。
- 一个请求要输出四份评分加汇总，长输出更容易截断或 schema 失败，失败要整份重来。
- 并行变串行，等待更久。

重复的上下文交给前缀缓存处理：gap、四位评审和主席用同一段开头（系统提示、岗位、要求、脱敏简历），各自的任务接在最后，重复部分按缓存价计费（DeepSeek 为原价的 2%）。优化目标是质量不变时 token 和时间更少，调用次数本身不是目标。

**上下文与质量。** 每个角色只拿它需要的部分：岗位分析看不到简历，评审看不到别的评审，主席拿到的是评审的结构化结论，没有对话原文。每次请求的输入约 2–3k token，远低于长上下文开始明显退化的长度。

**实测**（`manage.py career_eval --real`，6 个虚构案例，报告在 `docs/evals/`）

| 配置 | 请求数 | 输入 token（缓存命中） | 输出 token | 费用 | 时长 | 检查 |
| --- | --- | --- | --- | --- | --- | --- |
| 旧设计：2 次真实评审（另一份简历，中文） | 15 | 48.2k（未记录） | 18.4k | ≈ 0.0365 | 42.2 s | — |
| 新设计，默认，两轮 | 8.5–8.8 | 17.9–19.9k（53–62%） | 5.9–6.4k | 0.0097–0.0100 | 18.6–24.6 s | 匹配结论 5/6，排序不符 |
| 不预热 | 7.8 | 19.2k（56%） | 6.4k | 0.0103 | 19.8 s | 匹配结论 5/6，数字 5/6，排序不符 |
| 每位评审 3 次（2 个案例） | 17 | 35.7k（80%） | 13.5k | 0.0185 | 29.8 s | 2/2 |
| 按评测结果修正后 | 7.3 | 16.0k（60%） | 5.8k | 0.0090 | 15.8 s | 全部 6/6，分数排序正确 |

- 费用按 DeepSeek 2026-12-09 的高峰标价折算，单位美元（`settings.AGENT["PRICES"]`）。旧设计的运行没有记录缓存命中，按全价算，是上界；它用的是另一份简历和岗位，同一输入下的对照看后四行。
- 预热：gap 分析在评审之前用同一段开头发过请求，前缀已经进了缓存，单独的预热请求没有可测量的收益（53–62% 对 56%）。现在只在 gap 没调用模型、四位评审会同时冷启动时才预热，并且按模型记账（缓存不跨模型）。
- 每位评审 3 次：费用是 1 次的 1.87 倍（80% 的输入命中缓存），时长多 40%；同一案例的平均分落在 1 次评分两轮之间的波动范围内。

**评测发现并修好的问题**（都有单测）

1. 两个案例的标签是凭感觉写的 stretch，按 fit 规则逐项计算应为 far，真实运行也判 far。改了标签，计算过程写在 `cases.py`。
2. gap 提示词没定义 partial。现在定义为「只覆盖部分要素」或「年限更少、近似替代」。
3. 轻量词干把 queries 和 query 处理成两个词，语义匹配的守卫因此拒掉了「Wrote MySQL queries」对「query tuning」的支持。
4. 关键词层不知道 MySQL 属于 SQL。新增单向蕴含：简历写 MySQL 视为具备 SQL，反过来不成立；只用于 gap，ATS 匹配保持字面。
5. 预热改为按需（见上）。

修正后 Flask 案例从 far 回到 stretch（SQL 从缺口变为部分匹配），6 个案例全部通过。分数排序这一项不稳：stretch 案例和分析师转后端（far）的平均分在多轮之间互有重叠（2.45–2.64 与 2.36–2.64），修正后通过有运气成分；匹配结论按必备要求的覆盖计算，不受它影响。

**成本上限。** 单次运行最多 24 次请求、120k token、8 分钟，按价格表最坏约 0.15 美元。全站每天 1.00 美元封顶（所有功能合计），约等于 100 次正常评审；每日 30 次的评审配额会先到。

## 8. 隐私与安全

- 简历文件存私有存储，不提供公开 URL。校验与存储从 `apps/volunteers/resume.py` 提到 `apps/core/`，两处共用。
- 抬头区脱敏在 `agent_runtime/career/redact.py`：识别简历开头的姓名行、电话、邮箱、地址、个人链接，替换为 `[NAME]`、`[PHONE]` 等占位符。联系方式用 `EncryptedTextField` 存在 `MasterResume.contact`。
- 提交前的同意页写明：由哪家模型服务处理、在哪里处理、保存多久、怎么删除。文字跟着配置走，不写死。
- 运行的产物默认 30 天后删除。主简历与已确认事实是用户的长期数据，保留到用户删除为止；删除是真删。
- 轨迹里只保存脱敏后的文本与用户决定。用于改进需要用户勾选 `allow_improvement_use`，默认不勾。
- 不抓取用户提供的链接。岗位只接受粘贴文本或站内 `JobPosting`。
- 日志不写简历内容；事件 payload 只放摘要与计数。日志加一个过滤器，把形似 API 密钥和 Bearer 令牌的字符串遮掉（供应商的报错会把密钥原样回显）。

## 9. 评测（S3c）

- **黄金集**：`agent_runtime/evals/golden/`，每条是一对简历与岗位描述，加上人工标注的期望（必须指出的问题、不允许出现的改写、哪些技能在缺口里）。首批 20 条，覆盖四个岗位族和三种资历。内容自写或取自明确允许再使用的公开模板，全部是虚构人物并标为示例。
- **规则断言**（离线、进 CI）：
  - 各阶段校验通过率、JSON 一次通过率；
  - 事实守卫对注入的假数字、假公司名、假技能的拦截率；
  - 缺口桶里的技能不出现在任何改写里；
  - 受保护字段零改动；
  - 不可见文字被剔除；
  - 导出回读的字段找回率；
  - 阶段机的恢复与幂等。
- **稳定性测试**（需要 key）：同一对输入跑 10 次，每个维度的档位极差不超过 1 的比例；ATS 与写作分数 10 次完全一致。
- **judge 评测**（需要 key，`make eval`，不进 CI）：评审是否指出了标注的问题；改写是否保持事实；成对比较新旧版本的改写质量。
- **线上指标**：逐条采纳率、技能确认的「有 / 没有」比例、事实守卫触发率、审读的通过率、每次运行的成本与时长、失败原因分布。
- 提示词、评分表或流程的改动要附一份 `make eval` 的前后对比。

**已实现（2026-12-09）**：
- `agent_runtime/career/evals/`：6 个虚构案例（`cases.py`，含一个中文案例），覆盖 fit、stretch、far。
- 每个案例的检查：
  - `fit_matches`：匹配结论与标签相同；
  - `no_new_numbers`：建议里没有简历和岗位里都没有的数字；
  - `in_language`：输出语言正确；
  - `plan_size`：修改计划 3–12 条；
  - `panel_complete`：四位评审都返回了有效评审。
- 跨案例的检查 `ordered`：英文案例里，每个 fit 案例的平均分高于每个 stretch 案例，stretch 高于 far。
- 不用 judge 模型。
- 离线版本进 CI（`agent_runtime/tests/career/test_evals.py`）。真实模型：`python manage.py career_eval --real [--cases a,b] [--scoring-runs 3] [--no-warm-cache] --out docs/evals/<name>.json`，6 个案例约 0.06 美元。
- 报告与结论在 `docs/evals/README.md`。
- 原计划的 20 条黄金集、judge 评测和稳定性测试仍待做。

## 10. 策略学习与 RL

数据从 V2 第一次运行开始积累，训练放到 V4。

| 阶段 | 做法 | 对应 agentic-rl-lab |
| --- | --- | --- |
| 记录 | 每次运行存：上下文特征（岗位族、资历、简历长度、语言、缺口数、匹配结论）、评审团配置与 propensity、各阶段制品、逐条采纳、闸门与审读结果、成本 | — |
| 奖励 | `r = 0.5·采纳率 + 0.2·事实守卫一次通过率 + 0.2·审读通过与 ATS 提升 − λ·成本`，归一化到 [0, 1]；权重放 settings | — |
| 配置选择 | 用现有 LinTS 在「启用哪些评审、迭代上限、模型档位」的若干预设之间学习；上线新预设前用 IPS / SNIPS / DR 估值 | 沿用 ADR 0003 |
| 推理期择优 | 每条 bullet 生成 K 个候选，成对淘汰赛选出胜者 | Tournament-GRPO 的成对评审 |
| 蒸馏 | 把强模型的评审判断蒸馏到小模型评审，降低单次成本 | OPD / OPSD |
| 微调改写 | 以淘汰赛胜场与用户采纳为奖励，GRPO 微调小模型改写器；按阶段分配功劳 | Tournament-GRPO、AgentOPSD |

启动条件：约 2,000 次带反馈且同意用于改进的运行。导出复用 `manage.py agent_export`，增加 `--kind resume_panel`。

## 11. 接口

```
GET    /career/resume                   当前主简历（结构化）
PUT    /career/resume                   上传新文件（multipart）或提交修改后的结构（JSON）→ 新版本
DELETE /career/resume                   删除主简历及其所有版本
GET    /career/facts                    已确认事实
DELETE /career/facts/{id}               撤回一条

POST   /agent/runs                      kind, jd_text | job_id, target_role, lang, consent,
                                        allow_improvement_use               → 201 {id, status}
GET    /agent/runs                      我的运行列表
GET    /agent/runs/{id}                 状态、阶段、结果、当前在等什么；?after_seq= 返回新事件
GET    /agent/runs/{id}/events          SSE，支持 Last-Event-ID
POST   /agent/runs/{id}/decisions       Decisions（三种等待各自需要的那一部分）
POST   /agent/runs/{id}/cancel
GET    /agent/runs/{id}/artifacts/{docx|pdf|report}
POST   /agent/runs/{id}/feedback        {rating: 1..5, comment}
DELETE /agent/runs/{id}                 删除这次运行的制品
```

全部需要登录，只能访问自己的数据。创建运行走 `agent_run` 限流，另加 §5.3 的配额。错误格式沿用 DESIGN §7。

## 12. 界面

- **示意图**（就业页与 `/assistant/career`）：中间一页简历，周围是评审席位，评审线条汇入主席，再流向带改动标记的定稿。悬停或聚焦某个席位时，它关注的条目在简历上高亮。画法与 `CareerNetwork` 相同：HTML 节点加同坐标系的 SVG 轨道，纯 CSS `:has`，减少动态效果时静止。席位用「圆环加点」的变体区分，代码评审（ATS、写作规则）用方形节点与模型评审区分开。不画人。
- **主简历页**：结构化视图，可逐条编辑；显示版本与上次更新时间；已确认事实列表，可撤回。
- **运行视图**：`.step-rail` 随事件点亮；匹配结论与三个桶；评审卡逐张出档位（「意见不一」的维度如实标出）；ATS 分项；修改计划；技能确认与补数字；逐条 diff；闸门与审读的结果（哪些改动被丢弃、为什么）；「招聘系统会读到什么」的回读结果；导出。
- **状态**：排队、运行中、等你决定是否继续、等你确认技能、等你确认改动、完成、失败（给出原因和重试）、已过期。每种状态一句话。
- 文案遵守 DESIGN §8「文案克制」。
