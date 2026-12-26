# 只用 Pro 赠金，耗尽后回到 DeepSeek

当前默认使用 DeepSeek，GPT 关闭。只用 DeepSeek 时无需领取额度或配置 OpenAI。保留原有 `OPENAI_BASE_URL`、`OPENAI_API_KEY` 和所有 `LLM_MODEL*`，它们在这个项目里配置了 DeepSeek。下面的步骤只涉及 API 组织和后端，前端不接触密钥。

## 1. 先确认付款边界

按 [OpenAI 的领取和扣费说明](https://help.openai.com/en/articles/20001626-api-credits-benefit-for-eligible-chatgpt-subscriptions)，符合条件的付费 Pro 订阅需生效满 7 天。使用同一邮箱，以组织所有者身份在 ChatGPT 的设置 → 账单 → API credits 选择接收组织。先核对组织 ID，赠金到账后不能转移，解绑会损失剩余赠金。首期可能按剩余时间折算，未用完的额度到期失效。

1. 选一个只供 COAN 使用的 API 组织。确认没有已购余额、API 付款方式、自动充值、后付费合同或其他扣款来源。赠金可在没有 API 付款方式的情况下使用。无法确认任何一项就保持开关关闭。新建项目无法隔离组织的余额。
2. 在 [Billing → Credit grants](https://platform.openai.com/settings/organization/billing/overview) 核对当前剩余的赠金和实际到期时间。使用量报表不能代替这一步。赠金用完后，有已购余额的组织会继续扣费，服务器可能收不到余额耗尽错误。
3. 在该组织建立专用项目，创建仅后端使用的项目密钥，限制到 Chat Completions 写入及所选模型。记录项目 ID。不要把密钥提交到 Git、放进浏览器、聊天或截图。
4. 在组织、项目或密钥的 Limits 中设置低于赠金的上限并打开 **Enforce a hard limit**。例如剩余 20 美元，可再设 15 美元上限。普通提醒不会拦截请求，硬上限也可能延迟生效，按月计量区间还可能与订阅周期不同。[官方限额说明](https://developers.openai.com/api/docs/guides/spend-limits)

## 2. 配置服务器

先发布含迁移的版本并运行 `python manage.py migrate`。把下列设置放进后端的私有环境变量。Docker Compose 本地读取项目根目录的 `.env`，生产读取 `deploy/.env`。手工运行 Django 时需要先将变量注入进程。

```dotenv
# 示例，替换为同一组织当期的真实值，先保持关闭
COAN_PROMO_ONLY=0
COAN_PROMO_ORG=org-REPLACE
COAN_PROMO_PROJECT=proj_REPLACE
COAN_PROMO_KEY=
COAN_PROMO_USD=20.00
COAN_PROMO_EXPIRES=2027-01-01T00:00:00Z
```

`COAN_PROMO_USD` 填该组织当前未用的赠金美元数。`COAN_PROMO_EXPIRES` 必须带时区，日期不确定时取更早的安全时间。确认第一节所有条件，再把 `COAN_PROMO_ONLY` 设为 `1`。该标志代表管理员已核对组织，COAN 无法凭项目密钥核实账户是否还可付费。所有 Web 与任务进程使用同一组变量和同一个 PostgreSQL 数据库，重建容器使配置生效。不要在另一套数据库上复用这份赠金。

环境变量只用于准备配置，首次使用还要显式启用。应用迁移后，在项目根目录运行下列命令，所有命令都不会调用模型或显示密钥。

| 操作 | 本地 Compose | 在目标环境的后端容器内 |
| --- | --- | --- |
| 查看状态 | `make api-status` | `python manage.py promo_status` |
| 只用现有 DeepSeek 配置 | `make api-deepseek` | `python manage.py promo_status --use deepseek` |
| 确认完赠金后优先用 GPT | `make api-openai` | `python manage.py promo_status --use openai-promo` |

先查看状态。检查四个档位的基础模型均为原 DeepSeek 配置、赠金额度及截止时间正确。如果看到 `disabled or incomplete`，检查开关、组织和项目 ID、密钥、DeepSeek 地址及截止时间。它无法验证线上账单或密钥权限。

同一套环境配置下，切换写入共享数据库，网站和后台任务在下一次预留额度时读取，无需重启。已经发出的请求可能继续完成。关闭和重新打开不会清零本期用量或解除耗尽停用。以上命令对本地与生产的数据库分别生效。`api-deepseek` 关闭赠金路线，基础提供商取自部署环境，保留 DeepSeek 地址和密钥。

## 3. 运行行为和换期

- GPT 使用固定的 [GPT-5.4 mini 快照和文本价格](https://developers.openai.com/api/docs/models/gpt-5.4-mini)，只请求官方接口。数据可能由 OpenAI 或回退的 DeepSeek 处理。启用前应确认项目的数据处理告知与实际服务商一致。API 请求设置 `store=false`。这不代表服务商的所有记录都会立即删除。
- 每次调用前，数据库按组织和到期时间预留保守估算的请求成本，跨进程共享。最多使用所填金额的 80%，至少留 1 美元。低于或等于 1 美元、到期前一小时内、超过 32 天或配置无效会直接跳过 GPT。同一期间调高金额或更换密钥不会扩大已建额度。调用结果不明时保留预留额。
- 单次剩余额度不足会改用 DeepSeek。HTTP 429（含 `credit_balance_exhausted` 和限额响应）或 400、401、402、403、404 会停用本期 GPT，当前请求在剩余运行预算内回退。暂时网络故障和 5xx 仅本次回退。余额耗尽时不对 GPT 做重复尝试。在途请求可能已发出。
- 全站日限额继续覆盖两家模型，包含赠金的估算成本。若日预算、运行次数或时间预算已经耗尽，按原有限额处理。回退后的 DeepSeek 仍按你的原账户计费。评测固定走基础模型以便复现，数据库事务内也跳过 GPT。流式页面使用 GPT 时先获取完整回答再显示，确保切换时不会拼接两个回答。
- [官方续期说明](https://developers.openai.com/api/docs/guides/chatgpt-api-credits)说明符合条件时可自动发放下一期赠金。COAN 不自动假设到账。确认新一笔到账、付款条件未变以后，更新实际金额和新到期时间，重建相关容器，再用 `make api-openai` 或对应后端命令启用新一期。不要靠改日期重置本期计数。若要添加付款方式、充值或向其他应用开放该组织，先关闭开关、重建全部进程并撤销专用密钥。
