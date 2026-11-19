# 2026-11 路线图：就业页升级 · Language 板块 · Agent 平台 · Donate / Contact

> 状态：负责人已批准，2026-11-13。每个 sprint 的任务书在 [briefs/](./briefs/)；Agent 平台的完整设计在 [AGENT-PLATFORM.md](./AGENT-PLATFORM.md)。

## 1. 已确认的决定

| 议题 | 决定 | 原因 |
| --- | --- | --- |
| 人物照片 | 只用 Unsplash / Pexels 授权的真实照片，登记 `photos.json`；不做 AI 人像，不改真人的脸 | CLAUDE.md「不编造、避免 AI 味、会员头像只用在代表真实会员的地方」 |
| Agent 形象 | 不做拟人形象图；每个角色用符号化细线图（圆环加点的变体） | DESIGN §8「插图」 |
| 岗位来源 | 公开 ATS 接口（Greenhouse、Lever、Ashby、SmartRecruiters、Workday）、Job Bank 开放数据、Adzuna 官方 API；LinkedIn、Indeed、Jobright 只做搜索深链 | 三家的条款禁止抓取 |
| 每周一文 | 全文对照只用可再发布的文本；《经济学人》《卫报》做「名刊导读」，只用 RSS 公开的标题、导语和链接 | 版权 |
| RL | 先做 harness 并记录轨迹与奖励，训练放第二阶段 | agentic-rl-lab 是训练算法的复现，不是运行时框架 |
| Donate | 公开的 `/donate` 落地页，不接支付，资金捐赠标「筹备中」 | 还没有收款主体 |
| 顶部导航 | 中央导航只加 Language；Donate 与 Contact us 是登录 / 注册下方的两个小按钮 | 负责人指定 |
| 语音 | 口语教练雏形用浏览器 Web Speech API，DeepSeek 负责对话与纠错 | 零额外成本 |
| 真人口语 | 30 积分一次，每周 2 个名额，先到先得，协调员手动指派伙伴 | 资源有限 |
| LLM | DeepSeek 走现有 `OpenAICompatibleLLM`，设计保持供应商无关 | 现有抽象可用 |
| 宣传语 | We're here to help you find work in Canada. / 在加拿大找工作，我们陪你。 | 原句「help you for employment」语法不自然 |
| 词光移植 | 代码 MIT、词库 CC BY 4.0，可以移植；默认不带它的 AI 插画 | 与「避免 AI 味」冲突 |

## 2. 版本与 sprint

| 版本 | Sprint | 内容 | 体量 | 依赖 |
| --- | --- | --- | --- | --- |
| **V1** | [K](./briefs/K.md) | LLM 内核：结构化输出、模型档位、真实用量 | S | — |
| | [S0](./briefs/S0.md) | 导航、页头小按钮、`/donate`、`/contact`、页脚社交图标、选片 | M | — |
| | [S1a](./briefs/S1a.md) | 岗位聚合后端 `apps/jobs` | M–L | — |
| | [S1b](./briefs/S1b.md) | 就业页改版、`/employment/jobs`、助手中心与展示页 | L | S0；S1a 的接口约定 |
| | [S2a](./briefs/S2a.md) | `apps/language`：每日表达、每周一文、真人口语预约 | L | K |
| | [S2b](./briefs/S2b.md) | `/language` 页面、阅读器、轮播、真人口语卡 | L | S0；S2a 的接口约定 |
| **V2** | [S3a–c](./briefs/S3.md) | Agent 运行内核、简历评审团、评测与配额 | L × 2 + M | K |
| **V3** | [S4](./briefs/S4-S5.md) | 口语教练雏形；词光移植 | M + M–L | K，S2b |
| **V4** | [S5](./briefs/S4-S5.md) | RL 训练线、模拟面试、写作批改、心理支持范围评审、法语 | 研究性 | S3c |

执行顺序：

- 前端的 S0、S1b、S2b 都改 `frontend/messages/*.json`，串行做。
- 后端 K 先行。S1a 与 S2a 都要改 `LOCAL_APPS`、`config/celery.py`、`Makefile`，串行或各自分支后合并。
- S1a 与 S1b、S2a 与 S2b 之间只靠本文的接口约定耦合，可以并行。

## 3. 信息架构

```
顶部导航（中央）  关于 · 论坛 · 活动 · 就业 · Language · 助手 · 结伴 · 商城 · 志愿
页头右侧          [中文/EN] [登录] [注册]
                              [Donate] [Contact us]

/employment                 改版
/employment/jobs            全部岗位
/language                   新板块
/language/weekly            往期
/language/weekly/[week]     每周一文阅读器
/language/words             背单词（V3；V1 外链到词光）
/assistant                  助手中心
/assistant/settlement       落地顾问（原 /assistant 的聊天）
/assistant/career           求职顾问（V1 展示，V2 可用）
/assistant/language         语言教练（V1 展示，V3 可用）
/assistant/how-it-works     保留
/donate                     捐赠落地页
/contact                    联系我们
```

- `/assistant?q=…` 重定向到 `/assistant/settlement?q=…`。
- 导航文案键 `nav.languageLearning`（`nav.language` 已被中英切换占用）。英文标签 Language，中文标签「语言」。

## 4. 就业页

COSTI 的结构是「按人群分的服务入口、一句承诺、求助入口」。COAN 没有培训班，每个入口都指向真实存在的东西（站内功能或官方外链），不写服务承诺，不放用户评价。

页面顺序：

1. `PageHead`（不变）。
2. **职场大图带**：真实的办公室或面试场景照片（`employment-hero`），左侧压暗放宣传语，两个按钮：评审我的简历、看最新岗位。
3. **我们怎么帮你**（淡雾带，白色玻璃卡）：

   | 卡片 | 指向 |
   | --- | --- |
   | 简历与求职信 | `/assistant/career` |
   | 找岗位 | 本页岗位模块、`/employment/jobs` |
   | 面试准备 | `/stories` 里的求职指南 |
   | 人脉 | `/events?category=networking`、`/mentorship/people?role=mentor` |
   | 学历认证与桥梁项目 | 官方外链 |
   | 学生与青年 | 官方外链 |
   | 雇主 | `/forum/submit?community=careers`、`/contact` |

   官方外链由 S1b 逐条核对并写进 `CONTENT-SOURCES.md`。
4. **星空带**（保留照片）：标题与按钮改为引出评审团；原来的三个入口并入第 3 段。
5. **夜色底**：评审团示意图 → **最新岗位**（类别分段切换，每类 6 张深色玻璃卡，右上「查看全部」）→ `CareerNetwork`（不变）→「去哪里找工作」卡片（补 LinkedIn、Indeed、Jobright 的搜索深链）。
6. **浅色带**（不变）：社区分享的机会；投出下一份申请之前（简历卡改指向 `/assistant/career`）。
7. 银河收尾带（不变）。

岗位卡只显示职位、雇主、地点、发布日期、来源；整卡外链到原站；另有一个「用这个岗位评审简历」的链接（V2 生效，V1 指向展示页）。

`/employment/jobs`：`PageHead`、筛选（类别、国家、省、城市、远程、发布时间、关键词，全部同步到 URL）、卡片网格、分页；空、失败、无结果三种状态分开；页面底部注明数据来源与最近更新时间。

## 5. 岗位聚合（`backend/apps/jobs`）

**模型**

```
JobSource   key* · kind[greenhouse|lever|ashby|smartrecruiters|workday|jobbank|adzuna] · company
            config JSONB · country · is_active · verified_at · last_run_at · last_status
            consecutive_failures
JobPosting  source · external_id            UNIQUE(source, external_id)
            title · company · location_raw · city · province · country · remote[onsite|hybrid|remote]
            category[it|engineering|business|admin|other] · employment_type · posted_at
            first_seen_at · last_seen_at · missed_runs · url · description_text · content_hash
            dedupe_key · canonical(→JobPosting, 可空) · status[active|expired|hidden] · is_pinned
CrawlRun    source · started_at · finished_at · status · fetched · created · updated · expired · error
```

**适配器**：注册表加纯解析函数，写法照 engineer-radar（`radar/sources/__init__.py`、`radar/sources/base.py` 的 `get_with_retry` 与 `canonical_url`、`radar/ingest.py` 的按源隔离错误）。

**名单**：`apps/jobs/seeds/sources.yaml`。加拿大与美国的科技公司、五大行、主要金融与保险公司。每条都要实际请求确认可用并记下 `verified_at`；不可用的不收。

**规范化**：地点解析到加拿大省与美国州；类别先按职位关键词规则判定，判不出再交给模型（fast 档位，按 `content_hash` 缓存；离线模式归「其他」）。

**去重与下线**：`dedupe_key = 规范化(雇主) + 规范化(职位) + 城市`，同键的岗位只展示一条，优先雇主官网来源；连续 3 次成功抓取没再见到就置 `expired`。

**调度**：beat 每 6 小时触发 `jobs.crawl_all`，按来源扇出 `jobs.crawl_source`（队列 `crawl`，时限 300 秒）；按域名限速；User-Agent 写明 COAN 与联系页；连续失败 5 次熔断并通知管理员。

**接口**

```
GET /jobs            ?category=&q=&country=&province=&city=&remote=&posted_within=&cursor=&page_size=
                     → { results: [JobCard], next, previous }
GET /jobs/summary    → { updated_at, total, categories: [{ key, count, latest: [JobCard × 6] }] }
GET /jobs/{id}       → JobCard + description_excerpt

JobCard = { id, title, company, location, city, province, country, remote, category,
            employment_type, posted_at, url, source: { key, label } }
```

全部公开只读。`/jobs/summary` 带缓存，抓取结束后失效。

**后台**：隐藏、置顶、启停来源、查看抓取记录。

**署名**：Adzuna 与 Job Bank 按各自条款署名；条款由 S1a 核对后写进 `CONTENT-SOURCES.md`，页面按条款要求展示。

## 6. Language 板块

### 6.1 页面顺序

1. `PageHead`。
2. 学习场景大图带：宣传语与两个按钮（读本周文章、练口语）。
3. 四个入口（玻璃卡）：背单词、口语教练、每周一文、每日表达；未开放的用状态数据标明。
4. 口语教练展示（深色带，细线示意：说 → 转写 → 纠正 → 更地道的说法）。
5. 每周一文（暖纸色场景，版式参照 `BookOfMonth`）。
6. 每日表达轮播。
7. 真人口语（湖蓝带上的玻璃卡）：本周剩余名额、30 积分、申请。
8. 免费课程与考试：细线链接列表，全部是官方外链。COAN 不开班，这里只指路。
9. 照片收尾带。

### 6.2 每周一文

流水线（beat 每周一 06:00，多伦多时间）：

```
取候选 → 打分（500–900 词、B1–C1、未用过、避开争议性话题）→ 选一篇
→ 三次 complete_json：逐段对照翻译 · 语言点分析 · 摘要与小测
→ 校验：引文是原文子串；词在文中出现；每段有译文；数量在范围内
→ 不过则带错误重做，至多 2 次
→ 全部通过自动发布；否则存草稿并通知管理员
```

名刊导读是简化版：输入只有 RSS 的标题、导语、链接，输出话题背景、读前词汇、读时留意的表达，不含正文与译文。

固定 JSON：

```jsonc
{
  "meta": { "title", "source", "author", "url", "published_at", "license", "word_count", "cefr", "read_minutes", "topics": [] },
  "summary": { "en", "zh" },
  "paragraphs": [ { "id", "sentences": [ { "id", "en", "zh" } ] } ],
  "long_sentences": [ { "sentence_id", "chunks": [ { "text", "role", "zh" } ], "explanation_zh" } ],
  "vocabulary": [ { "word", "lemma", "pos", "ipa", "cefr", "meaning_zh", "meaning_en", "sentence_id", "collocations": [], "example": { "en", "zh" } } ],
  "idioms": [ { "phrase", "meaning_zh", "meaning_en", "register", "sentence_id", "note_zh" } ],
  "ielts": { "writing": [ { "expression", "function", "example", "zh" } ], "speaking": [ { "expression", "topic", "example", "zh" } ] },
  "discussion": [ { "en", "zh" } ],
  "quiz": [ { "question", "options": [], "answer_index", "explanation_zh" } ]
}
```

接口：

```
GET /language/weekly              最新一期的卡片数据（meta + summary + week + mode）
GET /language/weekly/{week}       完整 payload
GET /language/weekly/archive      往期列表，游标分页
```

### 6.3 每日表达

`DailyExpression`：表达、中英释义、中英例句、语域、类别（习语、俚语、职场、加拿大用语、文化）、中英词源、词源出处链接、可信度（有据、较可信、说法不一）、已审核。只展示已审核的条目，卡片上显示出处。按日期做种子每天取 8 条。

```
GET /language/expressions/today   → { date, items: [Expression × 8] }
```

### 6.4 真人口语

`SpeakingWeek`（周一日期唯一、名额、已用）与 `SpeakingRequest`（会员、周、话题、水平、可约时间、状态、伙伴、积分流水）。申请在一个事务里：条件更新占名额 → `points.spend` 30 → 建申请。每人每周一次。取消或 7 天未指派自动退分并释放名额。

```
GET    /language/speaking/slots           → { week, capacity, remaining, mine }
POST   /language/speaking/requests        { topic, level, availability }  Idempotency-Key
                                          201 | 402 insufficient_points | 409 slots_full | 409 already_requested
DELETE /language/speaking/requests/{id}
```

### 6.5 后续

- V3：词光移植进 `/language/words`，进度随账号同步；口语教练做情景对话。
- 备选：按 CLB 的水平自测与学习路径；写作批改（复用评审团内核）；场景短语手册；学习连续天数接入积分。

## 7. Donate、Contact、页头与页脚

- **页头**：桌面端 `.header-actions` 变两行，第二行是两个小号描边胶囊按钮；`--header-h` 相应加高。不用黄色。手机端收进菜单底部。
- **`/donate`**：三张卡：捐物品（`/shop/donate`）、捐时间（`/volunteer`）、资金捐赠（筹备中）。不出现金额、人数或成果数字。
- **`/contact`**：表单加后端 `apps/contact`。页面邮箱来自 `CONTACT_EMAIL`，未配置则不显示。
- **页脚社交图标**：X、Instagram、小红书、LinkedIn，配置在 `frontend/src/content/social.ts`；链接为空时不可点击。
- **用图位**：`employment-hero`、`language-hero`、`language-weekly`、`language-speaking`、`language-closing`、`donate`。每个位置 2–3 张候选，负责人选定后登记。

## 8. 整体验收（V1）

- 未登录访客能看完就业页、全部岗位、Language、每周一文、每日表达、Donate、Contact。
- 登录会员能提交联系表单、申请真人口语并在积分流水里看到扣分。
- 关掉后端时各页面给出明确的不可用状态。
- 手动触发一次岗位抓取与一次每周一文，后台记录、去重、发布或转草稿的分支都符合预期。
- 中英文各走一遍。
