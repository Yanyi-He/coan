# COAN 平台设计方案

> Canadian Observers and Activists Network（COAN）· 加拿大观察者与行动者网络
> 面向所有背景的加拿大新移民的资源与互助平台：落地指南、就业帮助、论坛、活动、AI 落地助手、一对一结伴、积分商城。中英文是当前界面语言，不限制服务对象的来源。

本文档是动手写代码之前的设计依据，覆盖架构、领域模型、关键一致性问题、积分规则、Agent 的强化学习设计、设计系统和安全。实施顺序见 [PLAN.md](./PLAN.md)，关键取舍记录在 [adr/](./adr/)。

### 2026-11 产品界面更新

- 业务页面通过 `PageHead` 统一为紧凑的纯色湖蓝版头、黄色主操作，底纹是标志中“观察者”双弧按等比放大的细线等高纹（`LogoEngraving`）：圆心落在版头右缘之外，弧线开口沿中线排成一道水平留白，向标题方向渐隐。首页开场动画保持原样。
- 新增就业入口，复用职业讨论区发布机会；连接简历导师、行业交流活动和外部招聘资源。
- 活动页面以真实照片、日期和简短记录展开，保留实时活动的筛选、报名和分页流程。
- 指南使用原创中英短文，呈现适用地区和整理日期；内容参考来源保留在维护文档中。人口地图独立注明普查口径，不代表平台成员数。
- 失败、无结果、无人报名分别呈现；重试保留当前 URL 筛选，通知分页失败保留已加载内容。
- 滚动动效使用 CSS 视图时间线渐进增强，尊重减少动画设置；不支持时内容正常显示。

本轮内容来源、地图再生成方法与编辑边界见 [CONTENT-SOURCES.md](./CONTENT-SOURCES.md)。

---

## 1. 目标与约束

| 维度 | 目标 |
| --- | --- |
| 访问模型 | 所有内容游客可读；发帖、回复、私信、与 Agent 对话、报名活动、报名 mentorship、兑换/捐赠需要登录 |
| 双语 | UI 文案、CMS 内容、业务数据（活动、商品、积分规则）全部中英双份；用户生成内容按原文存储，提供按需机器翻译并缓存 |
| 一致性 | 报名不超卖、不重复报名；积分不重复发放、余额不为负；一个 mentee 同时只能有一个有效 mentor；库存不超兑 |
| 可访问性 | WCAG 2.1 AA：语义化结构、键盘可达、可见焦点、对比度 ≥ 4.5:1、`prefers-reduced-motion` |
| 性能 | 首页 TTFB < 200ms（缓存命中）；CMS 内容缓存命中时 0 次 SQL；首页一次 BFF 聚合请求 |
| 安全 | 浏览器永远拿不到后端 token，只持有 HttpOnly 的 session id；CSRF、限流、审计日志 |

## 2. 系统架构

```
                        ┌───────────────────────────────────────────┐
 Browser ──HTTPS──▶     │ Next.js 15 (App Router) — BFF             │
  (only HttpOnly        │  • RSC 页面 / Server Actions               │
   coan_sid cookie)     │  • /api/bff/*  通用代理（附加 Bearer）      │
                        │  • /api/agent/stream  SSE 透传              │
                        │  • session store: Redis (sid → tokens)    │
                        └───────────────┬───────────────────────────┘
                                        │ JWT (server-side only)
                        ┌───────────────▼───────────────────────────┐
                        │ Django 5 + DRF  (gunicorn)                │
                        │  apps: accounts · points · forum ·        │
                        │        messaging · events · mentorship ·  │
                        │        shop · agent · cms(Wagtail) ·      │
                        │        notifications · core               │
                        └──┬──────────────┬───────────────┬─────────┘
                           │              │               │
                   ┌───────▼──────┐ ┌─────▼──────┐ ┌──────▼─────────┐
                   │ PostgreSQL 16│ │ Redis 7    │ │ Celery worker  │
                   │ (+pg_trgm)   │ │ cache/队列 │ │ + beat         │
                   └──────────────┘ └────────────┘ │ 邮件/提醒/      │
                                                   │ bandit 更新     │
                                                   └──────┬─────────┘
                                                          │
                                                   LLM provider（Anthropic /
                                                   OpenAI 兼容 / 离线模式）
```

**为什么是 BFF：** 浏览器只与 Next.js 同源通信。access/refresh token 存在 Redis 中，以随机 `sid` 为键；cookie 为 `HttpOnly; Secure; SameSite=Lax`。XSS 拿不到 token，token 轮换对浏览器透明。首页通过一次 `/api/v1/home/` 聚合接口拿到 CMS、论坛热帖、近期活动、商城精选，把首页请求从多次降到一次。

**为什么 Django + Wagtail：** 编辑类内容（关于我们、项目介绍、新闻故事）交给 Wagtail，享受草稿/审核/定时发布与原生多语言（`WAGTAIL_I18N_ENABLED`）；业务域交给 DRF。两者共用一套用户与权限。

**生产拓扑：** 一台固定价格的 VPS（2 vCPU / 4 GB），Docker Compose 运行 10 个服务。Cloudflare 终止 TLS，经出站隧道进入 Caddy，服务器不开放任何端口。Celery 按队列拆成三个 worker：`celery`（邮件、outbox 中继、对账）、`crawl`（岗位抓取）、`agents`（简历评审），长任务不会堵住邮件。部署、回滚与演练见 [DEPLOY.md](DEPLOY.md)，指标、告警与容量见 [OPERATIONS.md](OPERATIONS.md)。

### 2.1 后端分层

每个 app 内部统一分层，避免 “fat view / fat model”：

```
apps/<domain>/
  models.py        # 数据与约束（UniqueConstraint / CheckConstraint）
  services.py      # 写操作：事务、加锁、条件更新、发领域事件
  selectors.py     # 读操作：查询组装、select_related/prefetch、缓存
  serializers.py   # 入参校验 / 出参形状
  views.py         # 仅做 HTTP 适配
  signals.py       # 本域对外发布的领域事件
  tasks.py         # Celery 异步任务
  tests/
```

跨域协作通过 Django signal 形式的**领域事件**：forum 发布 `post_created`，points 订阅并记账。points 依赖其他域的事件，其他域不依赖 points，依赖方向单一。

### 2.2 前端分层

```
src/
  app/[locale]/...       # 路由；RSC 默认，交互组件才 'use client'
  app/api/...            # BFF route handlers
  server/                # 仅服务端：session、后端 client、server actions
  components/ui/         # 设计系统原子组件
  components/<module>/   # 业务组件
  lib/                   # 同构工具：类型、格式化、客户端 fetch
  styles/                # tokens.css / base.css / components.css
messages/en.json, zh.json
```

**页面渲染：** 构建时预渲染中英两种语言，由构建把每个页面分成三类。页头的登录状态由浏览器向 `/api/session` 读取，页面本身对所有访客相同。
- 静态：不读请求数据的页面（关于、署名、捐赠等）。构建时生成，直到下次部署都直接返回。
- ISR：只读带 `revalidate` 的后端数据（首页和就业页 60 秒，社区故事 300 秒），到期后在后台重新渲染。镜像构建时没有后端，这些页面的第一版是「暂时不可用」的快照；`deploy.sh` 上线后立即请求一遍，距构建已超过一个周期的页面随即用真实数据重新生成，不到一个周期的要等周期结束（最多在构建后 5 分钟）。
- 逐请求渲染：读会话、查询参数或未缓存数据的页面（论坛、活动、语言、账户等）。
- 服务端组件向 next-intl 要翻译时必须能拿到 locale：页面和布局先调用 `setRequestLocale`，`generateMetadata` 显式传 `locale`。`loading.tsx` 和 `not-found.tsx` 拿不到路由参数，写成客户端组件，从 `NextIntlClientProvider` 取文案。漏掉一处，next-intl 就会读请求头，相关页面退回逐请求渲染；`[locale]` 层的 `loading.tsx` 会连累其下全部页面（2026-12-09 的负载测试就是这样发现的）。
- 压缩只在 Caddy 做（`encode zstd gzip`），Next 关掉了自带的 gzip。Node 是单进程，以前缓存页的 10.2 ms CPU 里有 7.8 ms 花在 gzip 上；交给 Caddy 后由它的多个线程分担。
- 不存在的地址返回 200，页面带 `noindex`：`[locale]/loading.tsx` 让页面流式输出，`notFound()` 执行时状态码已经发出。这是 Next 流式渲染的既定行为，搜索引擎按 `noindex` 处理。
- 实测见 [OPERATIONS.md](OPERATIONS.md)「Capacity」。

## 3. 领域模型（核心表）

```
accounts
  User(id, email*, username*, display_name, avatar, avatar_preset, bio, city, province,
       preferred_language, role[member|moderator|staff], email_verified_at,
       referral_code*, referred_by→User, is_active, date_joined)
  EmailVerificationToken / PasswordReset → 使用 Django signing（无表）

points
  PointAccount(user 1:1, balance ≥ 0, lifetime_earned, level)         CHECK balance >= 0
  PointRule(code*, amount, daily_cap, lifetime_cap, is_active, title{en,zh})
  PointTransaction(user, rule_code, delta, balance_after, ref_type, ref_id,
                   idempotency_key, created_at)                         UNIQUE(user, idempotency_key)
  CheckIn(user, date)                                                   UNIQUE(user, date)

forum
  Community(slug*, name{en,zh}, description{en,zh}, icon, sort, is_archived)
  Post(community, author, title, body(markdown), kind[text|link|image], url,
       language, score, upvotes, downvotes, comment_count, hot_rank,
       is_pinned, is_locked, status[published|removed|deleted], flair, edited_at)
  Comment(post, author, parent→Comment, path, depth, body, score, status)
  Vote(user, target_type, target_id, value ±1)                          UNIQUE(user, target_type, target_id)
  SavedPost(user, post)                                                 UNIQUE
  Report(reporter, target_type, target_id, reason, status, resolved_by)

messaging
  Conversation(participants M2M via Participant(last_read_at)), Message(conversation, sender, body)

notifications
  Notification(recipient, verb, actor, target_type, target_id, data, read_at)

volunteers
  VolunteerApplication(name, email, phone, roles[], languages, availability, city, portfolio_url,
        resume (PRIVATE_MEDIA_ROOT, random name), resume_name, resume_text, lang,
        status[new|contacted|onboarded|declined|withdrawn], notes, user?)
        UNIQUE(lower(email)) WHERE status IN (new, contacted)
  开放岗位：平台运营、网站开发、摄影摄像（OPEN_ROLES）；旧岗位保留在枚举里，只用于显示历史申请。
  简历：上传文件（PDF、DOC、DOCX、RTF、TXT，≤5 MB，按文件内容校验而不只看扩展名）或直接填写（≥50 字），二选一。
  文件存在 MEDIA_ROOT 之外，没有公开 URL，只能在 Django 后台由有查看权限的工作人员下载；删除申请时文件一并删除。
  提交后：给申请人发确认邮件；给 VOLUNTEER_INBOX 发带后台链接的通知邮件；给所有有查看权限的工作人员发站内通知（volunteer_application）。

events
  Event(slug*, title{en,zh}, summary{en,zh}, body{en,zh}, cover, origin[official|community],
        status[pending|approved|rejected|cancelled|completed], starts_at, ends_at,
        timezone, venue_name, address, city, is_online, online_url,
        capacity, registered_count, price_cents, currency, organizer→User,
        contact_name, contact_email, contact_phone, approved_by, approved_at)
        CHECK registered_count <= capacity
  Registration(event, user, status[confirmed|waitlisted|pending_payment|cancelled],
               checkin_token*, checked_in_at, payment_ref)
        UNIQUE(event, user) WHERE status IN (confirmed, waitlisted, pending_payment)

mentorship
  MentorshipProfile(user, role[mentor|mentee], education, occupation, field,
        immigration_status, gender, age_range, city, languages[], offers[], needs[],
        bio, contact_method, contact_value(加密), capacity(mentor), is_open,
        public_consent_at(公开名录同意时间), is_sample)
        UNIQUE(user, role)
  MatchRequest(mentee_profile, mentor_profile, message, status[pending|accepted|declined|withdrawn])
  Match(mentor_profile, mentee_profile, status[active|completed|ended], started_at, ended_at,
        arranged_by→User(协调员牵线时))
        UNIQUE(mentee_profile) WHERE status = active

shop
  Product(slug*, name{en,zh}, description{en,zh}, category, kind[gift|service|digital|community_item],
          points_price, stock, per_user_limit, images, is_active, fulfillment[pickup|shipping|digital|booking])
  Redemption(user, product, quantity, points_spent, status[placed|fulfilled|cancelled],
             shipping_snapshot, idempotency_key)                         UNIQUE(user, idempotency_key)
  Donation(donor, title, description, category, condition, est_value_band[s|m|l],
           photos, dropoff_method, status[submitted|accepted|received|rejected], points_awarded)

agent
  AgentSession(user, title, language, created_at)
  AgentTurn(session, query, answer, arm, propensity, context_features[], citations[],
            steps[], critic_score, latency_ms, tokens_in, tokens_out, reward, policy_version)
  AgentFeedback(turn, user, rating ±1, reasons[], comment)              UNIQUE(turn, user)
  KnowledgeDocument(slug*, title{en,zh}, body{en,zh}, topic, source_url, reviewed_at)
  BanditState(policy_name*, version, params JSON)

contact
  ContactMessage(name, email, topic[general|employment|language|volunteer|partnership|media|other],
        message(10–4000), lang, status[new|replied|closed], notes, user?)
  匿名可提交，限流 5 次 / 小时，蜜罐字段 website 非空时返回 201 但不落库。

jobs
  JobSource(key*, kind[greenhouse|lever|ashby|workday|adzuna], company, config JSON, country,
        is_active, verified_at, last_run_at, last_status, consecutive_failures)
  JobPosting(source, external_id, title, company, location_raw, city, province, country,
        remote[onsite|hybrid|remote|unknown], category[it|engineering|business|admin|other],
        category_source[rule|model|pending|default|staff], employment_type, posted_at,
        first_seen_at, last_seen_at, missed_runs, url, description_text, content_hash,
        dedupe_key, canonical→JobPosting?, status[active|expired|hidden], is_pinned)
        UNIQUE(source, external_id)；title、company 上有 pg_trgm 索引
  CrawlRun(source, started_at, finished_at, status[running|ok|error|skipped|blocked],
        fetched, kept, created, updated, expired, error)
  见 §4.5。

language
  DailyExpression(phrase*(不区分大小写), category[idiom|slang|workplace|canadianism|culture],
        register[casual|neutral|formal|coarse], meaning_en/zh, example_en/zh, origin_en/zh,
        origin_source_name, origin_source_url, origin_certainty[attested|probable|disputed], reviewed, is_active)
  ReadingSource(key*, name, feed_url, mode[full_text|guided], license, license_url, attribution, is_active, verified_at)
  WeeklyRead(week(周一), mode, source, title, author, url, published_at, license,
        status[draft|published|rejected], source_text, payload JSON, checks JSON, model, prompt_version,
        input_tokens, output_tokens, published_on)                     UNIQUE(week, mode)
  SpeakingWeek(week*, capacity, taken)                                  CHECK taken <= capacity
  SpeakingRequest(user, week, topic, level, availability, status[requested|matched|completed|cancelled|expired],
        partner_name, partner_user?, scheduled_for, notes, points_txn)
        UNIQUE(user, week) WHERE status IN (requested, matched, completed)
  见 §4.6。

cms (Wagtail, TranslatableMixin)
  HomePage, StandardPage, StoryIndexPage, StoryPage
```

`{en,zh}` 表示 `I18nField`（PostgreSQL JSONB `{"en": "...", "zh": "..."}`）。

**一种界面只显示一种语言。** 英文界面不出现汉字，中文界面的界面文字全是中文（专有名词和人名标 `translate="no"` 的除外）。

- `I18nField` 序列化时只取请求语言（`I18nTextField` / `fields.tr_strict`），缺了返回空；列表只取该语言有内容的条目（`fields.has_text_in`），详情页返回 404 `not_in_language`。带兜底的 `tr()` 只用于邮件、日历文件和积分说明这些界面以外的地方。
- 会员写的内容（帖子、评论、结伴档案、会员简介）继承 `core.translation.Translatable`：`langs` 是可以显示的语言，`translations` 存机器或人工译文和源文哈希（`content_hash`，含提示词版本）。源文改了，旧译文作废，`langs` 退回源语言。
- 选择器先过滤 `available_in(lang) | Q(author=user)` 再分页；作者和版主总能看到自己的内容。评论在当前语言没有译文时只占位（`pending_translation`），回复树不变；帖子详情返回 404 `not_in_language`，前端显示本语言的提示并 noindex。
- 机器翻译（`core.translate`）：保存时在同一事务里经 outbox 发出 `core.translate_item`，跑在 `crawl` 队列。
  - 幂等：哈希没变就跳过；每个对象和目标语言一把 Redis 锁；模型调用在事务外，写回前 `select_for_update` 重算哈希，源文变了就丢弃；用 `.update()` 写回，不动 `updated_at`。
  - 发给模型前，代码、链接、邮箱和电话换成 `⟦n⟧` 占位符，译完换回；长正文按段落分块，被截断算失败。
  - 校验：目标语言正确（英文译文不能含汉字）、占位符一个不少、长度比合理。连续 3 次不过，`state=failed`，留给后台人工处理。
  - 费用：翻译有自己的每日额度（`TRANSLATE_DAILY_SPEND_LIMIT`），全站余量低于给简历评审留的底线（`TRANSLATE_RESERVE_FOR_REVIEWS`）时暂停，留在待译；beat 每两小时补一次（`core.translate_backlog`），也可以手动运行 `manage.py translate_backlog`。指标 `coan_translation_pending`。
  - 人工译文（后台并排编辑）只按源文哈希校验，换提示词不作废，机器翻译不覆盖。
- 岗位标题（`jobs.titles`）：每次抓取后，先从共享的术语缓存 `core.TermTranslation` 复制，再把没缓存的标题每 50 个一批译成中文，存进 `JobPosting.title_zh`。中文界面只列有中文标题的岗位；公司名照原文，标 `translate="no"`；地点用 `core.places` 的对照表。
- 落地顾问的工具（活动、论坛、导师）由宿主传入读者语言，模型不能指定；知识库检索只取读者语言的那一节。
- 通知的标题在读取时按读者语言解析；还没有译文时用不带标题的通用文案。简历评审和对话按发起时的语言保存，在另一种界面里只提示切换语言。
- sitemap 里每条会员内容只列在它能读的语言下（`/api/v1/sitemap`）。

## 4. 关键一致性设计

### 4.1 活动报名（防超卖、防重复、防重试）

```python
with transaction.atomic():
    reg = Registration.objects.create(event=e, user=u, status=PENDING)   # 部分唯一索引挡住重复
    got_seat = Event.objects.filter(pk=e.pk, registered_count__lt=F("capacity"))
                            .update(registered_count=F("registered_count") + 1)  # 原子条件更新
    reg.status = CONFIRMED if got_seat else WAITLISTED
    reg.save(update_fields=["status"])
    transaction.on_commit(lambda: send_registration_email.delay(reg.pk))
```

- 不需要行锁，条件 UPDATE 本身就是原子的；`CHECK registered_count <= capacity` 兜底。
- 重复请求命中部分唯一索引 → `IntegrityError` → 整个事务回滚 → 返回 409 + 现有报名。
- 取消时：在同一事务里扣减名额并用 `select_for_update(skip_locked=True)` 取最早的候补者转正，邮件在 `on_commit` 后发送。
- 付费活动：`price_cents > 0` 时状态为 `pending_payment`，`PaymentProvider` 接口目前为 `NullPaymentProvider`，后续接入 Stripe 只需实现 `create_checkout()` 与 webhook。

### 4.2 积分账本

- 只追加的流水表 + 账户余额快照；`balance_after` 记录每笔之后的余额，便于对账。
- **幂等**：每笔发放的 `idempotency_key = f"{rule}:{ref_type}:{ref_id}"`，`UNIQUE(user, idempotency_key)` 保证重试与重复信号不会重复记账。
- **扣减**：`UPDATE ... SET balance = balance - n WHERE user_id = ? AND balance >= n`，影响 0 行即余额不足；配合 `CHECK balance >= 0`。
- **每日上限**：在 `select_for_update()` 锁住账户行后统计当日同规则笔数，串行化同一用户的并发发放。
- **撤销**：内容被管理员删除时发一笔负向冲正（`reversal:` 前缀幂等键），账本永不改写历史。

### 4.3 Mentorship 匹配

- 一个 mentee 同时只能有一个 active 的 Match：部分唯一索引 `UNIQUE(mentee_profile) WHERE status='active'`。
- Mentor 容量：在事务内 `select_for_update()` 锁 mentor profile，再数 active matches 与 `capacity` 比较。
- 联系方式只在匹配成功后对双方可见，数据库中以 Fernet 加密存储。
- 公开名录：报名表最后一步预览公开卡片并勾选同意（`public_consent_at` 记录时间），未同意的档案不进入 `GET /mentorship/people`。公开字段只有昵称、头像、一句话介绍、自我介绍、可提供／希望获得的帮助、职业、城市、语言、来加年数；联系方式、注册邮箱、年龄段、性别、学历和在加身份一律不返回（`PublicProfileSerializer`、`MentorCardSerializer` 同一口径）。已结伴的学员自动从名录移除。
- 两种结伴方式：学员向导师发申请、导师接受；或协调员在 Django admin 选中一位导师和一位学员执行「Match the selected mentor and mentee」（`services.staff_match`，记录 `arranged_by`）。两条路径共用 `_create_match`：锁导师行、检查容量、撤回学员其他申请，事务提交后给双方注册邮箱各发一封 `mentorship_matched` 邮件，内含对方的昵称和联系方式。
- 名录为空时，前端在 `DEMO_DATA=1` 下显示 12 张示例卡片，每张都标「示例 / Sample」，页面另有说明条；一旦有真实会员公开，对应角色立即改用真实数据。`manage.py seed` 写入数据库的同一批示例档案带 `is_sample` 标记：接口返回 `demo: true`，同样显示「示例」，不进推荐列表，也不接受申请。
- 推荐排序：`score = 0.35·needs↔offers Jaccard + 0.2·同城 + 0.15·语言重合 + 0.15·领域相同 + 0.15·剩余容量比例`，结果可解释（返回每项得分）。

### 4.4 商城兑换

同一事务内：条件扣库存（`stock >= qty`）→ 条件扣积分 → 写订单。任意一步失败整体回滚；`UNIQUE(user, idempotency_key)` 防止双击。取消订单时退回库存与积分（冲正流水）。

### 4.5 岗位聚合

- **来源**：只读雇主公开的招聘接口（Greenhouse、Lever、Ashby、Workday 招聘站）和 Adzuna 官方 API。不抓 LinkedIn、Indeed、Jobright，不请求需要登录的页面。名单在 `apps/jobs/seeds/sources.yaml`，每条都人工请求过并记下 `verified_at`；被排除的来源和原因写在文件开头。
- **礼貌**：`PoliteClient` 每个主机读一次 robots.txt（RFC 9309：4xx 视为无限制；429、5xx、网络错误视为暂时不可读，本次运行失败、不抓取）；同一主机请求间隔 ≥1 秒；429 / 5xx 带抖动指数退避并遵守 Retry-After；User-Agent 写明站点和联系页。robots.txt 不允许时来源自动停用并通知管理员。
- **只留加拿大和美国**：`parse_location` 把地点解析成城市、省 / 州代码、国家和远程方式，解析不出国家的不收（不猜）。来源可用 `config.countries` 收窄。
- **幂等写入**：`(source, external_id)` 唯一；内容哈希没变只更新 `last_seen_at`。本次没见到的岗位 `missed_runs + 1`，连续 3 次成功抓取都没见到才下线；抓取失败不计入。
- **去重**：`dedupe_key = 规范化雇主 + 规范化职位 + 城市`。同一键只展示一条：雇主自己的招聘系统优先于聚合站，其次是最早见到的；其余指向它（`canonical`），主条目下线后由下一条接替。
- **分类**：先用职位关键词规则（销售类 engineer → IT → 传统工程 → 文员 → 商务，按序匹配；只有 "Engineer"、"Associate" 这类说不清的不判）。判不出的标为 `pending`，由 `jobs.classify_pending` 用 fast 档位模型补判，按内容哈希复用结果；没有模型时记为「其他」。管理员手动改的类别（`staff`）不会被抓取覆盖。
- **熔断**：连续失败 5 次自动停用并通知有权限的管理员；后台可一键恢复。
- **调度**：beat 每 6 小时触发 `jobs.crawl_all`，按来源扇出 `jobs.crawl_source`（`crawl` 队列，单任务 300 秒），由独立的 `worker-crawl` 消费。
- **缓存**：`/jobs/summary` 的序列化结果缓存 30 分钟，抓取写入或后台改动后立即清除。

### 4.6 语言学习

- **每日表达**：只展示已审核、启用的条目；以多伦多日期为种子对全部条目做确定性洗牌，取前 8 条，同一天所有人看到同一组。接口结果缓存到当天午夜，后台改动立即清除。首批 60 条的词源都概括自所注明的 Wiktionary 词条，`origin_certainty` 按来源原文的措辞（"possibly""uncertain"）设定，说法不一的前端加「一说」。
- **每周一文**（`apps/language/pipeline/`）：beat 每周一 06:00（`crawl` 队列）运行 `language.weekly_read`。
  1. 读取启用来源的 RSS（`PoliteClient`，间隔 10 秒，遵守 Global Voices 的 crawl-delay），标准库解析。
  2. 打分：正文 350–1300 词可用、500–900 最佳；用 Flesch–Kincaid 年级粗估 CEFR，B1–C1 优先；26 周内用过的不用；标题或分类命中 `data/topics.yaml`（选举、战争、宗教争议等）的跳过。
  3. **先由代码把文章切成编号的段落和句子**，模型只按句子编号补译文和注释，因此阅读器里每一句都是原文的一段。
  4. 三次 `complete_json`（strong 档位）：逐句翻译（每批 30 句，缺的编号再要一次）→ 语言点（长难句分块、词汇、习语、雅思写作和口语表达）→ 摘要、讨论题、小测。
  5. 校验（全部硬性）：句子按顺序出自原文且覆盖 95% 以上；每句有译文；长难句的分块连起来等于原句；词汇和习语出现在所引用的句子里；编号都存在；数量在范围内；小测答案在选项内。
  6. 不过则只把相关问题反馈给对应的那次调用重做，至多 2 轮；全部通过才发布，否则存为草稿并通知有权限的管理员。后台编辑草稿时重新校验，不过不能发布。
  - 「名刊导读」（`guided`）流程已实现：只用订阅源里的标题和导语，产出背景、读前词汇和留意的表达，不含正文与译文。目前没有启用的来源（原因见 CONTENT-SOURCES.md）。
  - 离线模式下 `pipeline/offline.py` 根据文章本身生成确定的注释，整条流水线（含校验）不需要密钥也能跑通。
- **真人口语**：每周名额默认 2（`LANGUAGE_SPEAKING_WEEKLY_SLOTS`，后台可按周改）。申请在一个事务里完成：条件更新占名额（`taken < capacity`）→ 扣 30 积分（`speaking_session`）→ 建申请；余额不足整体回滚、名额不被占；同一会员每周一条（部分唯一索引），`Idempotency-Key` 重放返回同一条。等待指派时会员可取消；7 天未指派自动过期。取消和过期都释放名额并退分（`speaking_refund`，不计入累计获得积分）。协调员在后台填伙伴即视为指派，系统发邮件和站内通知。

### 4.7 任务投递：事务性 outbox

业务写入和「要发的任务」在同一个事务里落库（`OutboxMessage`），提交后立即发送。Redis 不可用、或进程在提交后崩溃时，消息留在表里，由每 30 秒一次的中继用 `SELECT … FOR UPDATE SKIP LOCKED` 补发，指数退避，10 次后记为 dead（指标 `coan_outbox_dead`，后台可「Send again」）。投递是至少一次，消费者都是幂等的：评审只能从 `queued` 领取一次，邮件按 outbox id 去重，助手奖励按全部信号重算。详见 ADR 0005。

### 4.8 长任务：租约、心跳与恢复

简历评审要 15–30 秒并且花钱，走单独的 `agents` 队列。领取时 `attempt` 加一，作为 fencing token，worker 之后的每次写入都带这个条件，失联后再醒来的 worker 写不进去。心跳每 15 秒；对账任务每 2 分钟把失联超过 90 秒的运行从最后完成的阶段恢复一次（预算从已花费的继续），预算不够就判失败。详见 ADR 0005。

### 4.9 模型费用上限

所有功能的模型请求都经过同一个计量网关：发送前按上界在运行预算和全站每日花费上占位（Postgres 里一条条件 UPDATE，并发下也不会超），返回后按真实用量结算。到上限时各功能降级：助手改用知识库回答，翻译显示原文，新评审被拒绝并给出明确提示。每日评审次数等站内配额同样用条件 UPDATE 做原子计数。详见 ADR 0006。

## 5. 积分规则

| code | 触发 | 积分 | 限制 | 说明 |
| --- | --- | --- | --- | --- |
| `signup` | 注册 | +100 | 一次 | |
| `email_verified` | 验证邮箱 | +10 | 一次 | 鼓励真实账号 |
| `profile_completed` | 首次补全头像、城市、简介 | +20 | 一次 | |
| `profile_updated` | 修改头像/资料 | +2 | 每日 1 次 | 原规则基础上加日上限防刷 |
| `daily_checkin` | 每日签到 | +1 | 每日 1 次 | |
| `checkin_streak_7` | 连续签到 7 天 | +10 | 每 7 天 | |
| `post_created` | 发帖 | +5 | 每日 10 次 | 被删帖冲正 |
| `comment_created` | 回帖 | +2 | 每日 20 次 | 被删冲正 |
| `post_popular` | 帖子净赞达到 10 | +10 | 每帖一次 | 奖励优质内容而非数量 |
| `answer_accepted` | 回答被楼主标为“已解决” | +15 | 每帖一次 | |
| `report_confirmed` | 举报被版主确认 | +5 | 每日 5 次 | |
| `event_attended` | 活动签到（扫码） | +20 | 每活动一次 | 以到场为准，防止只报名不来 |
| `event_proposed` | 发起活动 | +40 | 每日 2 次 | 被管理员删除则冲正 |
| `event_approved` | 发起的活动被官方批准 | +30 | 每活动一次 | 官方背书奖励 |
| `event_hosted` | 发起的活动成功举办（≥3 人签到） | +100 | 每活动一次 | |
| `mentor_registered` | 报名 mentor | +50 | 一次 | |
| `mentee_registered` | 报名 mentee | +20 | 一次 | |
| `mentorship_matched` | 匹配成功（双方） | +50 | 每段关系一次 | |
| `mentorship_completed` | 结伴满 3 个月并双方确认 | +80 / +30 | 每段关系一次 | mentor / mentee |
| `donation_small/medium/large` | 捐赠被接收 | +20 / +50 / +100 | 每件一次 | 按估值区间 |
| `agent_feedback` | 给 Agent 回答打分 | +1 | 每日 5 次 | 同时为 RL 提供奖励信号 |
| `referral` | 邀请的好友完成邮箱验证 | +30 | 每月 10 次 | |
| `content_violation` | 内容因违规被删除 | −20 | — | 惩罚 |
| `speaking_session` | 申请真人口语练习 | −30 | 每周 1 次 | 名额有限，先到先得 |
| `speaking_refund` | 口语练习取消或过期 | +30 | 每次申请一次 | 退回，不计入累计获得 |

等级（按累计获得积分，不因消费下降）：新来者 0 · 定居者 300 · 邻里 1,000 · 引路人 3,000 · 枫叶大使 8,000。

## 6. AI 落地助手：RL Agentic 设计

### 6.1 问题定义

同一个问题可以有多种回答策略：直接回答、检索后回答、拆解成子问题多跳检索、先追问澄清。不同类型的问题（“SIN 怎么办” vs “我是留学生，毕业后想申请 PR 同时买车，保险怎么选”）最优策略不同；用错策略会更慢更贵，或者答得不准。我们把**策略选择**建模为 **上下文多臂老虎机（Contextual Bandit）**，用用户反馈与自动评估合成奖励，在线学习策略；同时记录**行为策略的倾向分（propensity）**，用离线策略评估（OPE）在上线新策略前估计其效果。

### 6.2 运行时流程

```
query ─▶ featurize(context) ─▶ policy.select(x) ─▶ arm, propensity
                                     │
            ┌────────────────────────┴───────────────────────────┐
            │ executor（按 arm 的配置执行 agent loop）            │
            │   direct     : LLM only                            │
            │   rag        : hybrid retrieve(k=4) → answer       │
            │   rag_deep   : retrieve(k=8) + 站内工具调用        │
            │   decompose  : LLM 规划子问题 → 逐个检索 → 汇总   │
            │   clarify    : 生成澄清问题                        │
            └────────────────────────┬───────────────────────────┘
                                     ▼
                  critic(groundedness, citation coverage)
                     └─ score < τ → reflexion 修订一次
                                     ▼
              stream tokens + trace ──▶ 用户 ──▶ 👍/👎、追问、点击引用
                                                    │
                       reward = 0.6·explicit + 0.25·critic + 0.15·implicit − λ·cost
                                                    ▼
                         Celery: policy.update(x, arm, reward)  （Bayesian 线性回归后验更新）
```

### 6.3 组件

| 组件 | 实现 | 说明 |
| --- | --- | --- |
| 特征 | 意图词典（身份/医疗/银行/住房/工作/税务/教育/驾照/日常 9 类，中英双语）、语言、长度、是否含多个问句、是否首轮、用户是否填写省份 → 16 维向量 | 可解释、无需训练 |
| 策略 | **Linear Thompson Sampling**（每臂一个 Bayesian 线性回归，后验 `N(μ, v²A⁻¹)`），对比基线 LinUCB / ε-greedy | 探索-利用平衡；冷启动对每个意图有先验偏好 |
| 倾向分 | 对后验采样 M=256 次估计 `P(arm | x)`，下限截断 0.01 | OPE 需要 |
| 检索 | BM25（中英双语分词：英文词干 + 中文字二元组）+ 可选稠密向量检索（注入 embedding 函数，规模变大后可换 pgvector），**Reciprocal Rank Fusion** 融合 | 离线可用，向量检索可插拔 |
| 工具 | `search_knowledge`、`search_events`、`search_forum`、`find_mentors`、`landing_checklist` | 站内工具让 Agent 推荐真实活动与帖子 |
| 评估器 | 句子级支持度：答案句子与引用段落 token 重叠 ≥ θ 视为有支撑；引用覆盖率；可选 LLM-as-judge | 低分触发 Reflexion 修订 |
| 奖励 | 显式反馈、评估器分数、隐式信号（是否紧接着改写同一问题 → 负、是否点击引用 → 正）、成本惩罚 | 归一化到 [0,1] |
| OPE | **IPS / SNIPS / Doubly Robust** | 新策略上线前用历史日志估计价值 |
| 数据飞轮 | 轨迹导出 JSONL；同一问题簇下高/低奖励回答构成偏好对，供 DPO/奖励模型训练 | `manage.py agent_export --format dpo` |

LLM 提供方可替换：`AnthropicProvider`、`OpenAICompatibleProvider`、`OfflineProvider`（无 API key 时基于检索结果做抽取式回答，保证开发与测试可离线运行）。

### 6.4 安全与合规

- 系统提示要求只依据引用作答、给出官方链接、对移民/法律/医疗问题提示“非专业意见”。
- 输入长度与频率限制；PII（电话、证件号）在写入轨迹前做脱敏。
- 知识库文档带 `reviewed_at`，过期 180 天自动在后台标黄提醒人工复核。

### 6.5 Chat now 入口

全站右下角的深色按钮（`components/concierge/ChatLauncher.tsx`），带河狸头像。每个会话第一次访问 6 秒后弹出一次提示小卡。落地顾问聊天页和登录、注册、找回密码、验证邮箱页不显示。

- **面板：** 非模态对话区（`ChatPanel.tsx`，桌面 400×600，520px 以下全屏）。打开时焦点移进输入框，Esc 关闭并把焦点还给按钮，回复在 `aria-live` 区域播报，等待时显示思考的河狸。面板代码在指针移上按钮或获得焦点时才加载。快捷按钮是普通链接，不调用模型。
- **回答：** 输入的问题发给 `POST /agent/concierge`（`apps/agent/concierge.py`），访客不用登录。模型返回一到三句话、最多三个入口 key，以及是否转给落地顾问。
  - key 是枚举，地址只在前端的路由表里（`content/concierge.ts`，后端测试核对两边一致），回复不可能把人带到站外。回复里的链接、邮箱和电话会被去掉，语言不对的回复作废。
  - 签证、报税、医保、租房、法律这类问题不在这里回答，给「问落地顾问」按钮。问题经 `sessionStorage` 带过去，不放进 URL，登录回来后自动提问。
  - 客户端只能带自己之前的三个问题，不能伪造助手说过的话。发送前用 `redact_pii` 去掉联系方式。
- **防刷关口（按成本从低到高，全部通过才调用模型）：**
  1. 每个网络每小时 20 次，登录会员按账号算。IPv6 按 /64 计：一户 IPv6 宽带有 2^64 个地址，按地址限流等于不限（`apps/core/throttling.py`，全站的匿名限流都用这个规则）。
  2. 未登录访客过一次隐形 Turnstile，通过后拿到一小时有效的签名凭证，凭证绑定所在网络，后面的问题不再重复验证。
  3. 自己的每日费用份额 `CONCIERGE_DAILY_SPEND_LIMIT`，并给简历评审留底线。
  4. 全站每日次数 `CONCIERGE_SITE_PER_DAY`。
- **退路：** 额度用完、超过频率、模型故障、验证没过或 15 秒没有回复时，前端按关键词表匹配（英文按整词，含复数和 -ing；中文按子串，按长度加权），照样给出入口。
- **隐私：** 对话不保存，日志只有入口 key、耗时和 token 数，不含提问内容。

### 简历与英语练习

[Agent 平台](AGENT-PLATFORM.md#11-已实现的接口)记录了简历评审与定制、英语情景对话、账号复习进度的接口。口语练习一侧为对话，另一侧为纠错与小结，手机按同一顺序纵向排列。语音按需启用。背单词支持看义选词、拼写、英美录音和记忆难度自评。两页沿用湖蓝页头、浅色背景和白色操作区，练习期间收起悬浮咨询按钮。练习不产生积分。

## 7. API 约定

- 前缀 `/api/v1/`；OpenAPI 由 drf-spectacular 生成在 `/api/schema/`，Swagger 在 `/api/docs/`。
- 语言：`Accept-Language: zh` 或 `?lang=zh`。
- 分页：游标分页（论坛 feed、消息），页码分页（后台列表）。
- 错误格式统一：`{"error": {"code": "event_full", "message": "...", "fields": {...}}}`。
- 幂等：所有创建型写接口接受 `Idempotency-Key` 头。
- 限流：匿名 60/min，登录用户 240/min，登录接口 10/min，落地顾问 20/min，Chat now 20/hour。匿名按网络计：IPv4 按地址，IPv6 按 /64。

主要资源：

```
POST   /auth/register  /auth/login  /auth/refresh  /auth/logout  /auth/verify-email  /auth/password/*
GET    /me   PATCH /me   GET /me/dashboard
GET    /home/                                  首页聚合
GET    /points/rules  /points/ledger  POST /points/checkin
GET    /forum/communities  /forum/posts?community=&sort=hot|new|top&t=week
POST   /forum/posts   /forum/posts/{id}/vote   /forum/posts/{id}/save   /forum/posts/{id}/accept
GET    /forum/posts/{id}/comments  POST /forum/comments  /forum/comments/{id}/vote  /forum/reports
GET    /users/{username}   /users/{username}/posts
GET    /messages/conversations  POST /messages/conversations  GET/POST /messages/conversations/{id}/messages
GET    /notifications   POST /notifications/read
GET    /events?origin=&when=upcoming  GET /events/{slug}  POST /events (用户发起)
POST   /events/{slug}/register  /events/{slug}/cancel  /events/checkin
POST   /events/{slug}/approve  /events/{slug}/reject   (staff)
GET/PUT /mentorship/profile/{role}  GET /mentorship/mentors?recommended=1
GET    /mentorship/people?role=mentor|mentee&topic=&language=&q=   公开名录（不含联系方式）
POST   /mentorship/requests  /mentorship/requests/{id}/accept|decline  GET /mentorship/matches
GET    /shop/products  /shop/products/{slug}  POST /shop/redemptions  GET /shop/redemptions
POST   /shop/donations  GET /shop/donations
POST   /agent/sessions  GET /agent/sessions  POST /agent/sessions/{id}/ask (SSE)  POST /agent/turns/{id}/feedback
POST   /contact/messages                       联系表单（匿名，限流）
GET    /jobs?category=&q=&country=&province=&city=&remote=&posted_within=&page=&page_size=
GET    /jobs/summary                           各类数量与最新 6 条（就业页）
GET    /jobs/{id}                              岗位卡片 + 描述摘录
GET    /language/expressions/today             今日 8 条表达
GET    /language/weekly                        本周阅读（full_text / guided 各一）
GET    /language/weekly/{YYYY-MM-DD}?mode=     完整内容
GET    /language/weekly/archive                往期
GET    /language/speaking/slots                本周名额、价格、我的申请
POST   /language/speaking/requests             申请（需登录、Idempotency-Key）
DELETE /language/speaking/requests/{id}        取消（仅等待指派时）
POST   /translate                              UGC 按需翻译
GET    /cms/api/v2/pages/?type=cms.StoryPage&locale=zh   (Wagtail)
```

## 8. 设计系统

**方向（2026-11 改版）：** 以 Hempel Foundation 为主要视觉参考，招募区块参考 The Ocean Cleanup。做法上沿用参考站的设计语言，内容和素材用 COAN 自己的：
- 全出血 12 栏栅格；
- 常规字重的大号标题；
- 50px 宣言段落与大量留白；
- 2:3 比例的彩色卡片和照片卡片混排；
- 细线分隔的链接列表；
- 整屏彩色页脚。

主色是哑光漆红（中国红与枫叶红的折中），用冷色的石板蓝和湖蓝轮流缓冲，避免大面积红色带来压迫感。

| Token | 值 | 用途 |
| --- | --- | --- |
| `--red` | `#9B3139` | 品牌红：页脚、页头、红色卡片 |
| `--red-deep` | `#7E262D` | 悬停、按压 |
| `--blush` | `#F6D8D1` | 深色底和照片上的标题强调、提示卡 |
| `--ink` | `#14262D` | 正文、深色卡片 |
| `--ink-2` | `#1D343C` | 次级深色卡片 |
| `--lake` | `#2F5F6F` | 冷色区块：「加入我们」、志愿招募页、收尾横幅 |
| `--paper` | `#F2F5F5` | 页面底色（白色只给卡片和输入框） |
| `--line-strong` | `#B7C4C9` | 细分隔线 |

- **字体：** 拉丁文用 Albert Sans。它是几何无衬线，和 Hempel 的定制字体最接近；大标题用 400 字重。中文正文和小标题用 Noto Sans SC（回退苹方、冬青黑、微软雅黑）；中文大标题（首屏标语、宣言、h1、h2、使命词）用 Noto Serif SC（思源宋体，500–600 字重），让大小标题不再是同一种字体。字体变量为 `--font-display`。标签和按钮一律句首大写，不用全大写。
  - 中文不转大写、不加负字距。
  - 中文标题行高 1.14–1.38，正文行高 1.78。
- **字号（1440 宽）：**

  | 层级 | 字号 / 行高 |
  | --- | --- |
  | 首屏标语 | 96px / 1.0 |
  | 宣言 | 50px / 55px |
  | 小标题 | 32px |
  | 卡片标题 | 20px |
  | 正文 | 16px |
  | 标签 | 14px / 600，英文大写 |

  手机端（390 宽）标语 44px，宣言 28px。
- **栅格：** 12 栏。底色和照片满屏，内容对齐 1280px 的版心：`.g-wrap` 和顶栏用 `--inset`（页边距与 (100% − 1280px) / 2 取大），和 `.l-container` 落在同一条左边线上，宽屏上顶栏标志、页头标题、首页各区块和页脚对齐。页边距和栏间距都是 20px，手机端 16px。区块间距 96px，手机端 64px。文字最宽占 9 栏。
- **按钮：** `.c-btn--primary` 在任何底色上都是黄色（`--sun` 底、`--action-ink` 字），一个视图里只有一个；其余用默认或描边按钮。危险操作用 `.c-btn--danger`。
- **标题层级：** 页面上最大的字是 `PageHead` 的 h1。区块里借用 `.t-h1` 样式的 h2 / h3（照片带、表单标题、职场大图带）自动降到 `--fs-3xl`。中文页面上纯拉丁文的页头标题（岗位名、文章标题）自动标 `lang="en"`，用 Albert Sans 而不是思源宋体里的拉丁字形。
- **出错页：** 未知地址（`[locale]/[...rest]`）和出错页都用 `PageHead` 版头加一句说明和一个黄色主按钮；短页面的 `main` 至少占满一屏，页脚不会浮到首屏里。
- **形状（2026-12 起参考 Stripe）：** 圆角小而硬，组件只用语义 token：按钮和按钮式链接 `--r-button`、输入框 `--r-control`（都是 6px），选项芯片和导航悬停 `--r-chip`（6px），卡片 `--r-card` 8px，产品框和大面板 `--r-frame` / `--r-sheet` 12px，玻璃卡 `--r-glass` 12px，照片大卡 `--r-tile` 16px；胶囊（`--r-pill`）只给头像、徽标和分段切换。阴影两档：卡片 `--shadow-card`（1px 细环加偏移软影，悬停换 `--shadow-card-hover` 并上移 2–3px），产品框 `--shadow-frame`（两层大投影）；浮层用 `--shadow-pop`。卡片里嵌的面板与外框同心。主按钮链接（`a.c-btn--primary`、`.c-btn--arrow`）末尾带箭头，悬停右移 3px；按钮悬停只加一层同色软影，不再外扩光圈。
- **玻璃卡（参考苹果官网）：** 只用在背后有纹理或色光的深色带上（湖蓝 `.lake-field`、就业页夜色）：半透明材质加 `backdrop-filter: blur(24px) saturate(170%)`，1px 边缘左上亮、右下暗，指针附近再亮一点，悬停放大 1%。浅色底上的 `.glass--light` 自 2026-12 起渲染成白色实色卡（白底、`--shadow-card`、无模糊、悬停上移 2px）：浅色场景上的磨砂白只会发灰。就业页的玻璃大卡是 `.night-card`、`.day-card`；`.glass` 加 `--light` / `--dark`，通向别处的卡片再加 `--lift`。湖蓝带上的玻璃卡共用 `.lake-field` 底（标志等高线 + 三团色光，第四团光滑到指针下的卡片后面）。
- **Stripe 式组件（2026-12）：**
  - 两段色标题 `.t-duo`（`--lg` 用于宣言）：首句正文色，续句是同一颜色 56% 透明度，所以深色、浅色和随滚动切换的场景都成立。英文 Albert Sans 300、字距 -0.02em；中文思源宋体 500、不加负字距。英文的 `.t-statement`、`.t-h1`、`.t-h2` 也改为 300 字重。
  - 三栏说明 `.tri`：每栏一个 `.icon-tile`（44px 描边方块里的线性图标，图标在 `components/ui/Icon.tsx`）、一句 `.t-duo-sm`（粗体开头 + 灰色续句）和一个 `.c-link-arrow`（悬停时尖角右移）。
  - 辅助线 `.guides`：版心两侧 1px 竖线和中间的虚线，颜色取当前文字色 9%，窄屏去掉中线。
  - 滚动渐显 `[data-rise]`（`RiseOnScroll`）：脚本运行后才隐藏首屏以下的元素，透明度加 12px 位移，`--i` 逐个延迟 60ms；首屏里的元素不参与，减少动态效果时不动。
  - 简历评审动态面板 `ReviewDemo`（`components/career/ReviewDemo.tsx`、`styles/demo.css`）：白色应用窗口，左侧是和真实流水线一一对应的六个阶段（读简历、分析岗位、逐条对照、匹配判断、评审团打分、汇总建议），右侧四屏依次交叉淡入：上传与联系方式换成 `[NAME]` `[PHONE]` `[EMAIL]` 占位符 → 引自岗位原文的必备条件逐条标「已具备 / 部分具备 / 欠缺」并给出匹配判断 → 四位评审同时转圈、先后给出是否约面试和一句意见，旁边是 ATS 关键词与写作规范两项检查 → 修改计划三条（改写、补充细节、调整顺序）和「评审完成 · 21 秒」。三张深色注释卡在对应阶段浮在窗口边缘。一轮约 18 秒，时间轴在 `PHASES`；离开视口暂停，标题栏右上有暂停 / 播放按钮（WCAG 2.2.2）；减少动态效果时停在最后一帧。动画部分 `aria-hidden`，读屏读一份等价的步骤列表。只出现界面和占位符，没有姓名、成果数字或评价。用在首页「我们做什么」和求职顾问页。
- **动效：**
  - 首页开场约 3 秒，每个会话只播一次：眨眼 → 左右看 → 回头 → 黑幕滑入 → 揭开首页。按任意键、点击或滚动都会跳过；系统开启「减少动态效果」时不播。
  - 首屏照片每 7 秒交叉淡入，带暂停按钮（WCAG 2.2.2）。
  - 悬停：项目卡片按玻璃卡的规格放大 1%、投影加深，从指针位置打光（`PointerGlow` 写入 `--mx`/`--my`），边缘在指针附近变亮，缩略图微微抬起；按钮和链接悬停时「点亮」：主按钮外圈出现同色光晕，描边按钮点亮边框，跟随指针的高光扫过按钮。触屏不做悬停位移。
  - 场景：首页各区块声明 `data-scene`（dark / light / mist），`ScrollScene` 按视口 55% 处的区块切换整页背景色和文字色，900ms 交叉淡入；首屏照片随滚动沉入深色场景。区块内的文字、分隔线都由当前文字色派生，所以任何时刻都对比清楚。顶栏颜色跟随场景。
  - 招牌图形「夜晚地图」（`EarthLights`，Canvas 2D）：世界地图平铺展开、以太平洋为中心（亚洲在左，美洲在右），四周渐隐，没有球体外框。陆地是 5px 间距的点阵，人口超过 5 万的城市按人口亮起暖色灯光；28 座常见来源城市与加拿大 8 座城市之间、以及各地之间有一张航线网，光点不断沿航线飞行，主要飞向加拿大，到达时城市闪亮并泛起涟漪，多伦多有呼吸光。指针所到之处点亮周围陆地的灯火（余光慢慢熄灭），附近航线变亮并不时发射光点；点击城市会沿它的全部航线发光，点击其他地方会从那里连出三条到加拿大的新航线。陆地、灯光和航线底网每次尺寸变化时只画一次到离屏图层，每帧只叠加运动的部分。数据由 `frontend/scripts/earth-lights.py` 生成并压缩进 `src/content/earth-lights.ts`（约 4.5KB），来源在 `/credits` 署名。离开视口时停止绘制；「减少动态效果」时只显示静态图层。
  - 折叠面板展开用时 280ms。
- **照片：**
  - 所有图片登记在 `frontend/src/content/photos.json`，包括来源、作者、许可、焦点位置（`object-position`）和加载前显示的三段色调。
  - 目前是安省风景占位图，来自 Wikimedia Commons（CC BY / CC BY-SA 4.0）和 Unsplash（Unsplash 许可），由 `npm run photos` 下载到 `public/images/ontario/`。`/credits` 页面列出全部署名，并注明图片经过裁切和缩放。不再使用 CC 2.0 / 3.0 的图片：这两个版本一旦署名出错授权即自动终止，没有 4.0 的 30 天补正期。
  - 换成组织活动照片时只需修改这个 JSON，见同目录的 README。
- **插图（重要）：** 不用卡通人物头像、拟人插画或「AI 风」的示意图来装饰页面。需要配图时用真实的高清照片；需要示意时用符号化的细线图（点、圆环、线条、简单几何），颜色取自品牌色。会员头像只出现在代表真实会员的地方（个人主页、结伴名录）。唯一的例外是 AI 助手的河狸形象（负责人 2026-12 提供，登记在 `CONTENT-SOURCES.md`）：只当助手的头像和状态图，最大 160px，不进首屏、大幅版面或装饰位置。四个专职助手的卡片继续用细线符号。
- **文案克制（重要）：** 不给每个标题配一行小字说明。页头、区块标题、卡片标题、链接列表、招聘平台、指南卡片下面都不放解释性副标题或地区标签。标题本身要写到不需要解释；确实必要的信息（日期、价格、名额、状态）写成数据，而不是一句说明。这类「标题 + 一行小字」的排法是典型的 AI 模板痕迹。例外只有：法律或隐私必须说明的事项、表单字段的填写提示、照片署名。就业帮助页已经按此清理，新页面一律遵守。
- **页面骨架：**
  - 首页：首屏 → 两段色宣言与「夜晚地图」（深色场景）→ 使命三栏（信息、参与、连结）→ 「我们做什么」（`ReviewDemo` + 三栏）→ 在招岗位滚动条 → 项目与服务白卡（活动、就业帮助、落地助手、结伴计划、论坛、志愿招募）→ 社区（三栏 + 植树故事引文）→ 论坛动态列表 → 「加入我们」三卡 → 本月推荐书目 → 页脚。
  - 首页卡片：首屏右下固定是「我们是谁」小卡，深色玻璃，配五人植树合影的 160px 缩略图，链接到 `/about`。「我们做什么」是两段色标题、湖蓝渐变舞台（点阵向中心淡出）上的 `ReviewDemo`，下面三栏通向求职顾问、全部岗位和结伴计划。之后是在招岗位滚动条（`JobTicker`）：读 `/jobs/summary` 的真实总数、抓取时间和各类别最新岗位（交错排列，最多 24 条），整条缓慢平移，悬停、聚焦或按暂停键停下，减少动态效果时改为可横向滚动的一行；岗位卡整卡外链到雇主原帖，公司名标 `translate="no"`。项目与服务是白色照片卡（照片在上，标签和标题在下，末尾尖角悬停右移）：活动卡占 8 栏，最后的志愿招募卡占满一行、照片在左；手机上第一张之后都改成带方形缩略图的紧凑横条。社区区块（`StoryBand`）是两段色标题、三栏（活动、志愿日、社区故事）和一张白卡：左边植树合影，右边一句摘自我们自己发布的植树故事的原文，加出处和「阅读全文」。「加入我们」是湖蓝 `.lake-field` 上的三张深色玻璃卡，照片放在同心内嵌面板里，链接行末的箭头悬停时点亮。
  - 本月推荐书目（参考 Stripe 的 Book of the week）：暖纸色场景（`sand`，`#EFE9DD`），湖蓝的「加入我们」和红色页脚之间的过渡。大卡片左侧是取自封面颜色的底色，封面像放在桌上的书一样微微后仰，有书脊阴影和书页边，悬停时摆正；右侧是书名、作者、中文版信息、荣誉（有出处时才写）、简介、推荐理由和「去哪里读」（多伦多公共图书馆、出版社）。右上角是 COAN 书架印章：标志居中，外圈文字缓慢转动。数据在 `src/content/books.ts`（含封面像素尺寸和出版社名称），文案在 `home.book`，封面登记在 `photos.json`；每月更换的步骤写在 `books.ts` 顶部注释里，来源记在 `CONTENT-SOURCES.md`。
  - 图片：版式性的大图与缩略图只用 `photos.json` 里登记的照片，其中风景照宽度不低于 2048px；活动现场照片只出现在对应的活动与社区故事里。关于我们页的加拿大雁由 COAN 拍摄，发布前已去除 EXIF 与定位信息。
  - 顶栏：中央导航九项（关于、论坛、活动、就业、语言、助手、结伴、商城、志愿）。宽屏（≥1281px）顶栏高 72px，右侧两行：上一行是中英切换、登录、注册（登录后是积分、消息、通知、头像）；下一行是两个小号描边胶囊「捐赠」「联系我们」，不用黄色，颜色跟随顶栏深浅。1280px 及以下导航收进菜单，顶栏回到 56px，「捐赠」「联系我们」放在菜单面板的「COAN」一组里。高度只经由 `--header-h` 变化，所有依赖它的版式自动跟随。
  - 捐赠（`/donate`）：湖蓝页头 → 浅色带上三张白色玻璃卡：捐物品（通向 `/shop/donate`）、捐时间（通向 `/volunteer`）、资金捐赠（状态「筹备中」，无链接、不收集任何信息）。卡片顶部是同心内嵌面板里的符号线图。页面不出现金额、人数或成果数字。
  - 联系我们（`/contact`）：湖蓝页头 → 浅色带，版式同志愿申请：左侧标题（配置了 `CONTACT_EMAIL` 时下面列出邮箱），右侧白色玻璃上的表单：称呼、邮箱、主题、留言、同意条款，另有对人隐藏的防机器人字段。`?topic=` 可预选主题。后端 `apps/contact`：匿名可提交，限流 5 次 / 小时，通知有权限的管理员并发信到 `CONTACT_INBOX`（未配置时用 `VOLUNTEER_INBOX`），同时给留言人发确认信。
  - 页脚：「组织」一栏的联系方式改为链接到 `/contact`，并加「捐赠」；订阅栏下方一排社交图标（X、Instagram、小红书、LinkedIn），单色、随页脚文字色。账号未开通时图标不是链接、不进入 Tab 顺序，读屏念出「尚未开通」；开通后只改 `src/content/social.ts`。
  - 语言学习（`/language`）：湖蓝页头 → 学习场景大图带（宣传语「学在这里用得上的英语。」，「读本周文章」「练口语」两个按钮；选定照片前用已登记的照片，见 `src/content/language.ts`）→ 浅色带上的四个入口（背单词 → `/language/words`、口语教练、每周一文、每日表达；每张卡是「圆环加点」符号和一行状态数据）→ 夜色底：口语教练的流程线（说 → 转写 → 纠正 → 更地道，进入 `/assistant/language`）→ 暖纸色的每周一文（版式同首页本月推荐书目：左侧是画出来的报纸，后仰、悬停摆正，不用照片冒充版面；右侧标题、作者与来源、难度 / 词数 / 时长、摘要、「开始阅读」和往期；右上角转动的周印章）→ 浅色带上的每日表达（白色玻璃卡横排、可滑动吸附，每 7 秒前进一张，悬停或焦点在内时停，有暂停按钮，减少动态效果时不自动播放；卡上是表达、类别和语域标签、中英释义、例句，折叠的词源附出处，说法不一的前面写「一说」）→ 湖蓝带上的「和本地人练口语」深色玻璃卡（本周剩余名额、30 积分；未登录、可申请、已满、已申请、积分不足五种状态；申请表在卡内展开，提交带 `Idempotency-Key`）→ 浅色带上的免费课程与考试（官方外链，只列名称）→ 照片收尾带。三个实时区块（阅读、表达、名额）各自失败。
  - 每周一文阅读器（`/language/weekly/[week]`）：湖蓝页头（标题、作者与来源，面包屑回语言学习）→ 暖纸色底。正文用衬线字体；英文 / 中文 / 对照三种视图（对照在宽屏左右两栏逐段对齐，窄屏上下排）；每个句子可点选或用 Tab + 回车选中，英文视图下在句后展开译文；词汇是湖蓝细下划线，俚语习语是红色点状下划线，长难句前有小菱形。右侧白色玻璃侧栏随页面停留：选中句子时显示原句、译文和这句里的词条按钮；下方六个页签（长难句分块着色并标注成分、词汇、俚语习语、雅思写作与口语表达、讨论、小测，方向键可切），小测选完即判并计分，不提交后端。页面顶部一条随滚动推进的细进度线（CSS 滚动时间线，不支持时不显示）。正文末尾是原作者署名、原文链接和许可。名刊导读模式只有原文链接、背景、读前词汇和留意的表达。往期在 `/language/weekly`。
  - 关于我们：红色页头 → 我们是谁 → 价值观 → 使命图文 → 组织架构折叠列表 → 政策 → 收尾横幅。
  - 志愿招募：湖蓝带（标志的等高线和三团色光，供玻璃磨砂）上的三张深色玻璃岗位卡（平台运营、网站开发、摄影摄像）：物品照片放在同心的内嵌面板里，悬停时照片缓慢放大、箭头点亮，带里的一团光滑到指针下的那张卡后面；整张卡都是「申请这个岗位」的链接。→ 淡雾带：左侧是标题、说明和竖排的「参与方式」步骤（随表单滚动停留），右侧是白色玻璃上的申请表。申请表参考 Greenhouse 等招聘系统，只要必要的信息，不让人再写一段自我介绍：姓名、邮箱、电话、城市 → 岗位 → 简历（「上传文件 / 直接填写」切换，拖放或点击选择，选中后显示文件名和大小）→ 工作语言与时间 → 作品链接 → 同意条款。
  - 步骤条（`.step-rail`）：编号圆点连一条细线。指向某一步时，它和之前的步骤点亮，细线填到它为止；志愿招募页填写表单时第一步亮起。宽屏横排，`--down` 或手机上竖排。
  - 就业帮助（2026-11 改版）：湖蓝页头 → 职场大图带（`EmploymentHero`：真实职场照片铺底、左侧压暗，宣传语「在加拿大找工作，我们陪你。」，黄色主按钮「评审我的简历」和描边按钮「看最新岗位」；选定照片前暂用金融区照片，见 `EMPLOYMENT_HERO_PHOTO`）→ 浅色带上的「我们怎么帮你」七张白色玻璃卡（`HelpLanes`：简历 → 求职顾问，找岗位 → 全部岗位，面试 → 提供面试辅导的导师，人脉 → 行业交流活动，桥梁项目和青年就业 → 安省和联邦政府官方页面，雇主 → 联系我们；每张卡只有标题和去向）→ 星空带（引出评审团）→ 夜色底：评审团示意图（`ReviewPanelDiagram`）→ 最新岗位（`JobsModule`：五个类别的分段切换，带数量，方向键可切；每类 6 张深色玻璃岗位卡，整卡外链到雇主原帖，卡上另有「用这个岗位评审简历」；右上是更新时间和「查看全部岗位」）→ 职业网络图 → 去哪里找工作（加了 LinkedIn、Indeed、Jobright 的搜索链接，这三家只链出、不抓取）→ 浅色带：社区分享的机会、投出下一份申请之前 → 银河收尾带。岗位、论坛两个实时区块各自失败，页面其余部分照常显示。
  - 全部岗位（`/employment/jobs`）：湖蓝页头（面包屑回就业帮助）→ 浅色带：左侧白色玻璃上的筛选表单（关键词、类别、国家、省 / 州、城市、工作方式、发布时间），是普通 GET 表单，不依赖脚本，每组结果都有可分享的 URL；右侧白色玻璃岗位卡网格和上一页 / 下一页；接口失败、没有岗位、筛选无结果分别呈现；底部注明岗位来源。
  - 评审团示意图（`ReviewPanelDiagram`）：画法同职业网络图（HTML 节点 + 同坐标系 SVG 轨道，宽窄两套坐标）。中间一页简历，左右六个席位：四位 AI 评审是圆环加点，两项规则检查（ATS、写作规则）是方块加点（黄色），轨道汇入简历，再经主席流向修改稿。悬停或聚焦席位时它的轨道变亮、其他变暗，简历上它读的那几行亮黄（纯 CSS `:has`）；减少动态效果时光点不流动；读屏有等价列表。
  - 助手中心（`/assistant`）：湖蓝页头 → 湖蓝 `.lake-field` 带上四张深色玻璃卡：落地顾问（`/assistant/settlement`，原来的聊天页）、求职顾问（`/assistant/career`）、语言教练（`/assistant/language`）、心理支持（不开放，不可点击，卡内列出 9-8-8 自杀危机求助热线和 9-1-1）。每张卡的符号都是 COAN 标志「圆环加点」的变体，不画人。`/assistant?q=…` 重定向到落地顾问。求职顾问和语言教练目前是展示页：示意图、流程、标注「示例 / Sample」的评审结果和禁用的入口按钮。
  - 就业帮助的职业网络图（参考 Stripe 的集成示意图）：夜色底上的点阵，顶部是行业方向托盘，中间是 COAN 标志，四周是落地助手、行业交流活动、招聘平台（字母标方块，空位用虚线框表示还会增加）、职业讨论区（通向「同行经验」）和结伴计划（导师、学员）。节点之间是虚线轨道，光点沿轨道依次流动；悬停或聚焦一个节点时，它所在的轨道变亮，其他轨道变暗（纯 CSS `:has`）。宽屏和窄屏各有一套坐标，节点是 HTML 链接，轨道是同一坐标系里的一张 SVG。「减少动态效果」时不流动。
  - 照片收尾带（`PhotoBand`）：活动、论坛、结伴计划、社区故事、积分商城页面底部，各一张高清照片，做成内嵌大卡片，一句标题，必要时一个黄色主按钮，右下角署名。结伴计划和活动用人物场景（两人交谈、社区分享会），其余用风景或物品。
  - 人物照片（2026-12）：Unsplash 图库照，只用在说明服务形态的位置：首页项目卡里的就业、助手、结伴三张，语言页首屏和口语卡，商城四项志愿服务的封面（`src/content/services.ts`，上传了封面就用上传的）。配文只写场景，不写或暗示是 COAN 会员、志愿者或导师。
  - 登录与注册：左侧栏铺班夫赫伯特湖的日出照片，上下压暗，文字不变。
  - 业务页面版头：在湖蓝底和观察者等高线之间加一层缓慢漂移的湖光（几团低透明度的径向渐变，26 秒往返），让版头有颜色变化但不抢标题。
  - 结伴计划：湖蓝页头 → 淡雾带上的已报名的人（导师／学员是分段切换，6 张白色玻璃卡，右上角透出导师的湖蓝或学员的枫红，悬停时头像外圈亮起）→ 人口地图（20px 圆角）→ 暖色淡雾带：哪些信息会公开（一块玻璃分三栏：公开的打勾、不公开的划短线、结伴之后是同心内嵌面板）→ 结伴怎么进行（玻璃上的步骤条）→ 两种加入方式（两张玻璃卡，角上分别是湖蓝和腮红色光，整张卡是链接）。完整名录在 `/mentorship/people`，可按方向、语言和关键词筛选。
- **头像：** 分「人物」和「小动物」两组，`npm run avatars` 生成静态 SVG 到 `public/avatars/`。人物是 24 个 Open Peeps 卡通头像（Pablo Stanley，CC0），用 DiceBear 生成，参数固定、表情友好，覆盖不同年龄、肤色、发型和头巾。小动物是 16 个为 COAN 绘制的头像（`scripts/animal-avatars.mjs`）：小猫、小狗、小兔子、小熊、熊猫、小狐狸、小象、小河马、小恐龙、小狮子、考拉、浣熊、河狸、驼鹿、企鹅、小青蛙，按 Open Peeps 的样子画：同一组淡色底、黑色描边、穿着同色系的上衣，所以两组放在一起像一套。注册、设置和结伴报名表都可以选，读屏会念出动物名字。卡通头像自 2026-12 起是可选项：注册页把头像库折叠在「选择头像（可选）」里，没选的会员显示昵称首字母的圆章（湖蓝渐变底、白字、1px 浅色内环），后端 `avatar_url` 返回空。后端白名单在 `apps/accounts/avatars.py`。选中态是红色描边加对勾，不只靠颜色区分。

### Logo

枫叶外形 + 中心一个抽象的“观察”符号：上下两道留有开口的圆弧加一个圆点，代表“看见、留意”，而不是描绘一只真实的眼睛。叶片为几何化直线造型，拐角做了圆角处理；符号线条为圆头，开口让它读起来更轻松友好。主标志为枫叶红叶片 + 白色符号，浅色与深色背景通用；单色版（`mark-current.svg` / `mark-white.svg`，符号为镂空）用于单色印刷和图章。见 `frontend/public/brand/` 与 `components/brand/Logo.tsx`。

## 9. 安全清单

- Cookie：`coan_sid` HttpOnly / Secure / SameSite=Lax；Server Actions 自带 Origin 校验；BFF 代理对非 GET 请求校验 `Origin` 与站点一致。
- 密码：Django PBKDF2 + `AUTH_PASSWORD_VALIDATORS`；登录失败限流。
- JWT：access 10 分钟、refresh 14 天、轮换 + 黑名单（simplejwt token_blacklist）。
- 权限：`IsAuthenticatedOrReadOnly` 默认；对象级 `IsAuthorOrModerator`；staff 操作写审计日志。
- 内容：Markdown 渲染在前端使用白名单（不渲染原始 HTML）；上传文件校验 MIME 与尺寸。
- 隐私：mentorship 联系方式加密存储、匹配后才可见；Agent 轨迹 PII 脱敏。
- 访客地址：只信任 Caddy 从 cloudflared 收到的 `CF-Connecting-IP`。Caddy 覆盖 `X-Forwarded-For` 等请求头，BFF 转发给 Django，DRF 只数一层代理（`TRUSTED_PROXY_COUNT=1`），限流按真实访客计算。
- 上传：Caddy 在 8 MB 处截断请求体，BFF 按上限读取（超出返回 413），Django 再校验类型和大小。
- 后台：`/django-admin`、`/cms` 和指标只在 admin 域名上开放，由 Cloudflare Access 限定负责人；指标另需 bearer token。
- 容器：只读根文件系统、去掉全部 capabilities、不发布端口。数据网络是 internal，Postgres 与 Redis 访问不了外网。镜像构建上下文排除 `.env`、虚拟环境和上传目录。
- 加密字段支持密钥轮换（MultiFernet，`rotate_field_key`）；解不开的值原样保留，不会被空字符串覆盖。
- BFF 刷新 token 用带随机 owner token 的 Redis 锁，只有持锁者能释放。

### 9.1 上线安全（2026-12）

- **验证邮箱门槛：** `apps.core.permissions.ensure_verified` 挡住未验证邮箱的账号：发帖和评论、私信、发起和报名活动、结伴档案和申请、口语预约、积分兑换、捐赠、落地顾问提问（403 `email_unverified`）。工作人员不受限。
- **落地顾问每人每日上限：** `ASSISTANT_USER_DAILY_LIMIT`（默认 20）。超过后这一轮只依据站内指南作答，界面提示「今天的在线回答次数已经用完」，和全站费用上限的提示分开。
- **Turnstile：** 注册、联系表单、志愿者申请、捐赠必须带令牌；登录在同一地址 15 分钟内失败 3 次（`LOGIN_CHALLENGE_AFTER`）后才要求。站点密钥由 `/api/turnstile` 在运行时下发（镜像在 CI 里构建，不带环境变量）；组件用 `interaction-only`，大多数访客看不到。Cloudflare 不可达时拒绝（fail closed）。没配 `TURNSTILE_SECRET_KEY` 时开发环境放行；生产缺密钥直接启动失败，除非显式设 `TURNSTILE_DISABLED=1`。
- **图片清洗：** 头像和捐赠照片经 `apps.core.images.clean_image`：Pillow 按内容判断格式（只收 JPEG、PNG、WebP，不看扩展名），限 4000 万像素，按 EXIF 方向摆正后缩放（头像 512px、捐赠 2048px），重新编码成 WebP，丢掉 EXIF、XMP 和 ICC，文件名换成随机 UUID。
- **数据导出：** `GET /me/export` 返回账号的全部数据（JSON 附件，`no-store`，每小时 5 次），包括用同一邮箱提交的表单和订阅。私信只导出本人发出的。
- **注销账号：** `POST /me/delete`（要密码，工作人员账号不能自助注销），在一个事务里（`apps/accounts/lifecycle.py`）：
  - 撤回进行中的事：未完成兑换取消并退分，未开始的活动报名取消，等候中的口语预约释放，进行中的结伴结束、待处理申请撤回。
  - 删除：头像、结伴联系方式和档案、助手对话和反馈、简历评审、本人发出的私信、通知、屏蔽、收藏、表单、订阅。文件在提交后删除。
  - 保留但去掉姓名：积分流水、兑换和捐赠记录（清空收货信息和备注）、帖子和评论（清空并标为已删除，讨论串结构不变）。账号改名 `deleted-<id>`，邮箱释放，显示为「已注销用户」，refresh token 全部拉黑。
- **Sentry：** `max_request_body_size="never"`，请求体（表单、提问）不进错误报告。
- **法律页面：** `/privacy`（按 PIPEDA 十项原则）、`/terms`、`/accessibility`，正文在 `frontend/src/content/legal.ts`，每句话都对应代码里的实际行为，改代码时同步改。服务商只写类别。联系邮箱取 `CONTACT_EMAIL`，没配时链接到联系页；通信地址只在配了 `ORG_MAILING_ADDRESS` 时显示。
- **最后一道错误页：** `app/global-error.tsx` 在语言布局本身出错时接管，自带 `<html>` 和内联样式，按地址选中文或英文。
- **依赖更新：** Dependabot 每周一按生态各开一个合并的次版本 PR（npm、pip、Docker 基础镜像、生产服务镜像、GitHub Actions）；Postgres 大版本不自动升。

## 10. 测试策略

| 层 | 工具 | 重点 |
| --- | --- | --- |
| 纯逻辑 | pytest | Bandit 后验、倾向分、OPE 无偏性、BM25/RRF、积分规则、热度排序 |
| 服务层 | pytest-django（PostgreSQL） | 并发报名（多线程 + `transaction=True`）、积分幂等、mentee 唯一约束、兑换回滚 |
| API | DRF APIClient | 权限、限流、错误格式 |
| 前端 | Vitest + Testing Library（14 个测试文件） | 组件（通知、岗位、评审报告、语言、地图）、BFF 代理的超时与大小上限、流式解析、Markdown 白名单、Chat now 关键词路由 |
| 浏览器 | Playwright（`frontend/e2e/`，对本地整套服务） | 流程：注册验证、登录退出、导出与注销、商城、登录前提问、语言记忆、Chat now；布局扫描（五个宽度 × 两种语言：横向溢出、遮挡、点击目标、文字重叠）；单语纯度扫描。axe 扫描尚未实现 |
| 并发与恢复 | pytest-django | 全站花费上限在 40 个线程并发下恰好放行 16 个；评审只能领取一次；丢失租约后写不进；恢复从最后完成的阶段继续并沿用预算 |
| 模型评测 | `manage.py career_eval` | 6 个虚构案例：匹配结论、不新增数字、输出语言、计划条数、评审齐全、分数排序（[docs/evals](evals/README.md)） |
| 整栈 | `deploy/rehearse.sh`、`smoke.sh`、`restore-drill.sh`（CI job `stack`，两核约束） | 生产镜像用生产脚本部署，然后从外部检查：页面状态码与缓存、响应头与上限、后台隔离、指标、按访客限流、一次评审走完 outbox 和队列；迁移前的转储可以恢复 |
| 容量 | `deploy/loadtest.py` + `compose.two-cpus.yml` | 两核约束下各类请求的吞吐与延迟（[OPERATIONS.md](OPERATIONS.md)） |
| 文案 | `scripts/check-i18n.mjs` | en/zh key 完全一致，源码中用到的 key 都存在 |
