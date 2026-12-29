# COAN 岗位抓取与排查

## 抓取如何运行

1. [来源配置](../backend/apps/jobs/seeds/sources.yaml)记录公司的招聘系统及公开接口标识。[初始化程序](../backend/apps/jobs/seeding.py)将配置写到 `JobSource`，保留管理员设置的启用状态。每天读取数据库里的启用项，不会重新导入 YAML。
2. [Celery Beat](../backend/config/celery.py) 每小时的 05、20、35、50 分发出一次检查。[调度任务](../backend/apps/jobs/tasks.py)按多伦多日历和最近一次抓取记录，只派发到期来源。Redis 传递任务，消费岗位队列的 worker 负责网络请求。只开网站进程不会抓取。
3. [来源适配器](../backend/apps/jobs/adapters/)把返回值转成统一的 `RawJob`。例如 Greenhouse 通过 `GET https://boards-api.greenhouse.io/v1/boards/{board_token}/jobs?content=true` 取回职位。参考 [Greenhouse](https://docs.greenhouse.io/job-board.html)、[Lever](https://github.com/lever/postings-api) 和 [Ashby](https://developers.ashbyhq.com/docs/public-job-posting-api) 的接口说明。Workday 要先检查站点与搜索路径是否允许访问，任务按 120 秒错开。Adzuna 需要单独的账号和配额，缺少凭据会跳过。各来源的访问条件见[来源说明](CONTENT-SOURCES.md#job-postings-appsjobs)。
4. [清洗](../backend/apps/jobs/normalize.py)把地点拆成国家、省市及办公方式，清理描述 HTML，并用岗位名规则分类。[写入](../backend/apps/jobs/services.py)先用来源与外部岗位 ID 匹配，内容相同则更新最后见到的时间，有变化才重写内容。跨来源按规范化的公司、职称和城市去重，优先雇主官网。规则未命中的岗位可复用已有分类，否则归入其他。
5. 中文站优先使用已有中文标题。[术语缓存](../backend/apps/jobs/titles.py)可复用相同岗位的译文。没有译文时，[序列化器](../backend/apps/jobs/serializers.py)返回英文原题和 `title_lang=en`。自动抓取默认不调用分类或翻译模型。人工执行 `translate_job_titles` 仍可能产生模型费用。
6. 每个来源独立记一条 `CrawlRun`。接口必须明确返回岗位列表，字段缺失或格式错误会记录失败。写入失败时整批回滚。抓取成功才更新岗位并统计缺失，连续三次成功抓取都找不到的岗位才下架。超时、限流和跳过均不增加岗位缺失次数。会话级 PostgreSQL 锁避免同一来源并发写入。锁随数据库会话结束释放，下载期间不持有写事务。
7. 岗位、译文与完成时间一起提交，再清除中英文摘要缓存。首页和就业页读取 `/api/v1/jobs/summary`，岗位列表读取 `/api/v1/jobs`。页面上的更新时间取任一来源最近一次成功时间。卡片日期优先来自发布方，缺失时使用首次发现时间。要看所有来源是否完成，请查 `jobs_status`。

## 更改频率

在项目根目录的 `.env` 设置以下两项，然后让调度进程和岗位 worker 重新加载配置。

```dotenv
JOBS_CRAWL_SCHEDULE=daily
JOBS_MODEL_ENRICHMENT=0
```

| 值 | 多伦多时间 |
| --- | --- |
| `daily` | 每天 00:20 |
| `weekly` | 每周一 00:20 |
| `six_hourly` | 每天 00:20、06:20、12:20 和 18:20 |
| `off` | 停止自动抓取，仍允许手动触发 |

机器休眠或停服时没有网络请求。恢复运行后，在下个检查周期补抓当前时段，不按停机天数追跑。断网等传输错误在本时段至少两小时后可补抓一次。限流和计量来源不做这次额外补抓。来源自己的最短间隔仍生效，例如 Adzuna 发起抓取后至少等 20 小时，即使中途失败也不会立即再次消耗配额。

## 查看结果

使用全 Docker 部署时，在仓库根目录执行以下命令。

```bash
docker compose ps backend beat worker-crawl redis postgres
docker compose exec backend python manage.py jobs_status
docker compose logs --tail 60 beat worker-crawl
```

Mac 混合部署可用以下命令。路径适用于已保存本机运行包的电脑。使用新脚本启停时会一并管理岗位 worker。

```bash
~/.local/share/coan-local/coan status
~/.local/share/coan-local/coan jobs
```

如果当天数据迟迟不更新，先核对 `beat` 和 `crawl` 是否都在运行，以及调度端与消费端的 `JOBS_QUEUE` 是否一致。标准部署默认队列是 `crawl`，本机使用单独的 `coan-jobs` 以隔离其他翻译任务。

如需手动补查当天到期的来源，可在本机项目根目录执行以下命令。它只派发到期任务，执行完后用 `jobs_status` 观察进度。

```bash
backend/.venv/bin/python ~/.local/share/coan-local/local.py manage shell -c \
  'from apps.jobs.tasks import crawl_all; print(crawl_all(scheduled=True))'
```

## 扩充来源

已有平台可在 Django 后台「Job sources」新增公司，先核对雇主公开招聘地址、允许抓取的路径和请求频率。新平台需要在 `adapters/` 实现 `fetch(client, source)`、注册到 `ADAPTERS` 并扩展 `JobSource.Kind`。用脱敏的返回样本测试解析、地点、链接、重复记录、空响应和失败行为。遇到拒绝访问或限流应保留已有数据，并检查下一轮结果。
