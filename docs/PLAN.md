# 实施计划

按“先打地基、再做纵向切片”的顺序推进；每个里程碑结束时都是可以演示的状态。

| 里程碑 | 内容 | 完成标准 |
| --- | --- | --- |
| M0 地基 | monorepo、docker-compose（Postgres/Redis/Mailpit）、Django settings 分环境、Next.js + next-intl、设计令牌、Logo、CI | `docker compose up` 后首页可访问，中英切换可用 |
| M1 账号与积分 | 自定义 User、注册/登录/邮箱验证/找回密码、BFF session、积分账本 + 规则引擎 + 签到 | 注册得 100 分，流水可查，重复请求不重复记账 |
| M2 论坛 | 版块、帖子、嵌套评论、投票、热度排序、收藏、举报、版主操作、个人主页、私信、通知 | 并发投票计数正确；删帖冲正积分 |
| M3 活动 | 官方/社区活动、审核流、报名/候补/取消、确认邮件 + ICS、24h 提醒、扫码签到、支付接口占位 | 50 并发抢 10 个名额，恰好 10 人 confirmed |
| M4 Mentorship | 双角色档案、推荐排序、申请/接受、容量控制、联系方式加密 | mentee 不会同时有两个 active mentor |
| M5 商城与捐赠 | 商品、兑换订单、库存、捐赠审核发分 | 余额/库存并发下不为负 |
| M6 AI 助手 | 检索、工具、Thompson Sampling 策略、评估器 + Reflexion、SSE 流式、反馈 → 奖励 → 在线更新、OPE 报告、DPO 导出 | 离线模式可用；单测覆盖策略与 OPE |
| M7 CMS 与打磨 | Wagtail 页面（首页文案、关于、故事）、首页聚合缓存、可访问性扫描、性能预算、部署文档 | Lighthouse a11y ≥ 95 |

## 当前交付状态

本仓库包含 M0–M7 的代码。由于编写环境无法联网安装依赖，以下项目需要在本地首次运行时完成：

1. `make migrations` 生成初始迁移（编写环境没有 Django，迁移文件未预先生成）。
2. `make seed` 写入积分规则、论坛版块、示例活动、商品与知识库文档。
3. 填入 `ANTHROPIC_API_KEY` 后 Agent 使用真实模型；不填则以离线模式运行。

## 后续扩展

- 支付：实现 `StripePaymentProvider`（Checkout Session + webhook），把 `pending_payment` 报名转为 `confirmed`。
- 实时：私信与通知从轮询升级为 Django Channels / WebSocket。
- Agent：把句子级评估器升级为 NLI 模型；用积累的偏好对做 DPO 微调小模型做路由。
- 搜索：内容量上来后引入 OpenSearch（IK 中文分词）。

## 2026-11 路线图

就业页升级、Language 板块、Agent 平台、Donate / Contact 的范围、决定和版本划分见 [ROADMAP-2026-11.md](./ROADMAP-2026-11.md)；Agent 平台的设计见 [AGENT-PLATFORM.md](./AGENT-PLATFORM.md) 与 [adr/0004-agent-orchestration.md](./adr/0004-agent-orchestration.md)；每个 sprint 的任务书在 [briefs/](./briefs/README.md)。

| 版本 | Sprint | 状态 |
| --- | --- | --- |
| V1 | K · S0 · S1a · S1b · S2a · S2b | 已完成（待选定照片；生产构建受 Google Fonts 问题阻塞，见 CLAUDE.md） |
| V2 | S3a · S3b · S3c | 未开始 |
| V3 | S4a · S4b | 只定了范围 |
| V4 | S5 | 只定了范围 |

## 待办（下次交付）

下面这条已经展开成任务书 [briefs/S1a.md](./briefs/S1a.md)（后端）与 [briefs/S1b.md](./briefs/S1b.md)（前端），以任务书为准；岗位展示位置从「社区分享的机会」改为就业页上独立的「最新岗位」模块。

- [x] **就业机会自动聚合（参考 JobRadar 一类网站）**（后端已完成，见 DESIGN.md §4.5；前端在 S1b），填充就业帮助页的「社区分享的机会」：
  - 来源优先用官方开放接口和订阅源：Job Bank 开放数据、雇主的公开招聘页 RSS/ATS 接口（Greenhouse、Lever、Workday 公开 JSON）；网页抓取只作补充，遵守 robots.txt、网站条款和频率限制，不抓需要登录的页面。
  - 后端：新建 `jobs` app，`JobPosting`（来源、外部 ID、标题、雇主、城市/省份、远程、发布时间、截止时间、原始链接、语言、标签、状态）以 `(source, external_id)` 唯一；Celery beat 定时抓取，去重、规范化地点和职位类别，过期自动下线；管理员可在后台审核、置顶或隐藏。
  - 前端：就业页列表支持按城市、行业、语言要求筛选；每条只显示标题、雇主、地点、发布日期，点击跳转到原网站投递；会员分享的机会与自动抓取的岗位分开标注来源。
  - 测试：抓取器用录制的样例响应做单元测试，去重和过期逻辑有服务层测试。
