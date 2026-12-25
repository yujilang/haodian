# 薅点 · 每天告诉你该薅哪几件（v2.1）

「薅点」是一个只做**每日行动计划 + 打卡账本**的羊毛 App：不追全网线报，只把已选的活动按天排成 2–5 项的今日计划，每天按你设定的时间从公开渠道自动更新活动库（也可在任意 App 上点一下「更新」手动拉取），到点提醒，打完卡才算到手。

- 项目位置：`E:\WorkBuddy\haodian`（以后新项目也统一放 `E:\WorkBuddy` 下）
- 在线地址（本机）：http://localhost:8787 （同一 Wi-Fi 手机访问 `http://<本机IP>:8787`，Safari「添加到主屏幕」得到类原生入口）
- 接口文档（Swagger）：http://localhost:8787/docs

> **v2.1 新增**：①「订阅与更新」弹层里可自定义每日自动抽取时间（默认 06:00，可关）；② 每个已订阅 App 旁有独立「更新」按钮，另有「全部立即更新」；③「添加 App」支持自定义输入名称，后台先联网核验（内置目录 + App Store 搜索），核验通过才会加入订阅并立即拉取一次活动。

## 技术栈

| 层 | 技术 | 说明 |
|---|---|---|
| 前端 | **React 19.3 + TypeScript 7.1 + Vite 8.4** | 独立 SPA 工程（`frontend/`），无 UI 库依赖，沿用原移动端视觉与交互，带 PWA manifest |
| 后端 | **Python 3.13 + FastAPI 0.168 + SQLAlchemy 2.1 + PyMySQL 2.2 + Uvicorn** | 独立后端工程（`backend/`），统一 JSON 错误 `{"error": "..."}`，内置 Swagger 文档 |
| 数据库 | **MySQL 8.4.9**（InnoDB / utf8mb4） | 便携部署在 `E:\mysql`，库名 `haodian`，数据文件 `E:\mysql\data` |

前后端**源码与开发完全分离**：开发时前端 5173、后端 8787（Vite 代理 `/api`）；交付时 `npm run build` 产出 `frontend/dist`，由 FastAPI 在 8787 单端口托管，手机访问只需一个地址。

## 目录结构

```
E:\WorkBuddy\haodian
├─ backend/                         Python 后端
│  ├─ app/
│  │  ├─ main.py                    FastAPI 入口：路由装配、错误处理、静态托管、每日任务与自动更新调度循环
│  │  ├─ config.py / database.py    读取 .env、SQLAlchemy 引擎与会话
│  │  ├─ models.py                  MySQL 表模型（8 张表，含 settings）
│  │  ├─ migrations.py              启动时幂等补列（apps 的 v2.1 新列）
│  │  ├─ schemas.py                 Pydantic 请求体
│  │  ├─ routers/                   today / apps / settings / activities / plans / ledger / feedback / ingest
│  │  ├─ data/feeds/alipay.json     精选源：支付宝公开活动快照（种子与刷新共用）
│  │  └─ services/
│  │     ├─ activity.py             活动派生字段（时薪、剩余天数、是否新上架）
│  │     ├─ daily.py                每日更新：过期下架 + 生成/顺延今日计划
│  │     ├─ seed.py                 首次种子数据
│  │     ├─ feeds.py                读取本地精选源
│  │     ├─ ingest.py               活动批量入库（校验、去重、写日志）
│  │     ├─ web_extract.py          公开资讯搜索 + 页面正文启发式抽取
│  │     ├─ app_catalog.py          App 名称核验：内置目录 + App Store 搜索
│  │     ├─ refresh.py              刷新编排：三来源合并 → 入库 → 下架过期 → 写日志
│  │     └─ settings.py             自动更新时间等设置与调度计算
│  ├─ scripts/
│  │  ├─ init_db.py                 建库建表 + 首次灌种子 + 跑一次每日更新
│  │  └─ daily.py                   手动执行一次每日更新
│  ├─ run.py                        启动入口（python run.py）
│  ├─ requirements.txt
│  ├─ .env                          本地数据库连接（不进 git；模板见 .env.example）
│  └─ .venv/                        虚拟环境
├─ frontend/                        React 前端
│  ├─ src/
│  │  ├─ App.tsx                    状态、弹层、toast、数据加载
│  │  ├─ api.ts / types.ts          接口封装与类型
│  │  ├─ lib/format.ts              金额/日期/时薪/截止文案
│  │  ├─ components/                TodayView、LibraryView、LedgerView、AppsSheet（订阅与更新）、活动详情/打卡弹层、图标
│  │  └─ styles.css                 样式（支持深色模式）
│  ├─ public/                       manifest.webmanifest、icon.svg
│  ├─ index.html / vite.config.ts / tsconfig.json
│  └─ dist/                         构建产物（由 FastAPI 托管）
├─ start.bat                        一键启动：MySQL → 检查/构建前端 → 后端 → 打开浏览器
├─ .gitignore
└─ README.md
```

## 快速开始

**方式一（推荐）**：双击 `E:\WorkBuddy\haodian\start.bat`。脚本会依次：检测 3306 并拉起 `E:\mysql` 的 MySQL → 若 `frontend\dist` 不存在则 `npm install && npm run build` → 启动 FastAPI 并打开 http://localhost:8787。

**方式二（手动）**：

```bat
:: 1. MySQL（若未运行）
E:\mysql\start-mysql.bat

:: 2. 后端
cd /d E:\WorkBuddy\haodian\backend
.venv\Scripts\python.exe run.py

:: 3. （可选）前端改动后重新构建
cd /d E:\WorkBuddy\haodian\frontend
npm run build
```

**开发模式（前后端分离热更新）**：

```bat
:: 终端 A：后端
cd /d E:\WorkBuddy\haodian\backend && .venv\Scripts\python.exe run.py
:: 终端 B：前端（http://localhost:5173，/api 自动代理到 8787）
cd /d E:\WorkBuddy\haodian\frontend && npm run dev
```

## myhost 部署与运维（当前生效）

| 项 | 值 |
|---|---|
| 服务器 | myhost（47.95.113.112），项目目录 `/root/work/haodian` |
| 服务 | `haodian.service` → `systemctl {status,restart,stop,start} haodian`，日志 `journalctl -u haodian -f` |
| 后端 | `backend/.venv/bin/python run.py`（Python 3.11） |
| 前端 | `cd frontend && npm run build` 产出 `dist/`，由 FastAPI 托管 |
| MySQL | 系统 MySQL 8.0.46（服务 `mysqld`），库 `haodian`；数据由原本地库完整导出导入 |
| 健康检查 | `curl -s http://127.0.0.1:8787/api/today` |

## MySQL 部署说明

本机原先没有 MySQL，且当前会话无管理员权限、无法注册 Windows 服务，因此采用**官方 MSI 解包的便携实例**（校验过官方 SHA256）：

| 项 | 值 |
|---|---|
| 版本 | MySQL Community Server 8.4.9（Ver 8.4.9 for Win64 on x86_64） |
| 程序目录 | `E:\mysql\server` |
| 数据目录 | `E:\mysql\data` |
| 配置 | `E:\mysql\my.ini`（127.0.0.1:3306、utf8mb4、`+08:00` 时区、关闭 X Protocol） |
| 库 / 应用账号 | `haodian` / `haodian`@`%`，密码 `haodian123`（写在 `backend\.env`，模板 `.env.example`） |
| root 凭据 | `E:\mysql\ADMIN.txt`、`E:\mysql\client-root.cnf` |
| 启动 / 停止 | `E:\mysql\start-mysql.bat` / `E:\mysql\stop-mysql.bat` |

```bat
:: 命令行进入 MySQL
E:\mysql\server\bin\mysql.exe -u haodian -phaodian123 -h 127.0.0.1 haodian
:: 或 root
E:\mysql\server\bin\mysql.exe --defaults-extra-file=E:\mysql\client-root.cnf
```

> 该实例以当前用户进程方式运行，**重启电脑后不会自启**，双击 `start.bat` 会自动拉起；关闭最小化的 "MySQL 8.4" 窗口或运行 `stop-mysql.bat` 即停止。以后若拿到管理员权限，可用 `mysqld --install MySQL84 --defaults-file=E:\mysql\my.ini` 注册成系统服务（可选）。

### 数据表（8 张）

| 表 | 作用 | 关键点 |
|---|---|---|
| `apps` | 用户订阅的 App | `slug` 唯一、`enabled` 控制是否进羊毛库；v2.1 新增 `source`（`builtin`/`custom`）、`aliases`、`bundle_id`、`developer`、`icon_url`、`official_url`、`feed_url`、`last_refreshed_at`、`last_refresh_note`、`last_refresh_status` |
| `activities` | 活动库 | `content_hash` 唯一（去重键：app+title+start+end）；`is_capped` 标记"最高/抽奖"不参与时薪；JSON 字段 `steps_json`；`source` 记录来源 |
| `plans` | 用户点选的活动 | `activity_id` 唯一，`state=tracking/dropped`（周期活动订阅一次长期跟踪） |
| `plan_items` | 每日计划项 | `UNIQUE(plan_id, date)`；`state=todo/done/skipped/expired` |
| `checkins` | 打卡 = 收益确认 | 账本全部由它汇总 |
| `feedbacks` | 用户反馈 | got / no_entry / ended / changed，`ended` 会同步下架活动 |
| `ingest_log` | 更新与入库流水 | 记录 kind、来源、added / updated / failed 与备注 |
| `settings` | 键值设置（v2.1） | `auto_refresh_enabled`、`auto_refresh_time`（`HH:MM`）、`auto_refresh_last_run` |

DDL 由 SQLAlchemy 在首次启动或 `python scripts/init_db.py` 时自动创建（InnoDB、utf8mb4_0900_ai_ci、外键约束开启）；旧库升级时 `app/migrations.py` 会幂等执行 `ALTER TABLE apps ADD COLUMN ...` 补齐 v2.1 新列。

### 重置为初始数据

```bat
E:\mysql\server\bin\mysql.exe --defaults-extra-file=E:\mysql\client-root.cnf -e "DROP DATABASE haodian; CREATE DATABASE haodian CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;"
cd /d E:\WorkBuddy\haodian\backend && .venv\Scripts\python.exe scripts\init_db.py
```

`init_db.py` 会重新灌入 4 个 App、7 条 2026-12-25 的支付宝公开活动快照、3 个示例计划（其中「疯狂碰友节 · 每日合成美食」当天已打卡 ¥3.2，另有 3 天演示收益 ¥1.8 / ¥2.6 / ¥3.2）。

## 接口一览（前缀 `/api`）

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/today` | 今日计划：hero 汇总、must（时薪前 3）/ extra / done、今日更新数 |
| GET | `/apps` | App 列表（含 `source`、`bundle_id`、`last_refreshed_at`、`last_refresh_status/note`）与各 App 进行中活动数 |
| PATCH | `/apps/{id}` | 开关订阅（`{"enabled": true}`） |
| POST | `/apps/validate` | 核验 App 名称（`{"name": "盒马"}`）→ `valid`、`best`、`candidates`、`checked`、`existing`、`note` |
| POST | `/apps` | 添加并订阅自定义 App（`{"name": "星巴克", "candidate": {...}}`；不传 candidate 时取核验结果第一名）；重复启用中 → 409，已存在但关闭 → 重新开启 |
| POST | `/apps/{id}/refresh` | 立即刷新单个 App 的活动（手动更新） |
| POST | `/apps/refresh` | 立即刷新全部已启用 App（手动更新） |
| GET | `/settings` | 读取自动更新设置：`auto_refresh_enabled`、`auto_refresh_time`、`last_auto_refresh_at`、`next_refresh_at` |
| PUT | `/settings` | 修改自动更新设置（时间需 `HH:MM` 24 小时制，否则 422） |
| GET | `/activities?filter=all\|new\|ending\|free` | 羊毛库列表 + 各筛选计数（支持 `&app_id=` 按 App 过滤） |
| GET | `/activities/{id}` | 活动详情（步骤、反馈统计、上次反馈） |
| POST | `/plans` | 加入今日计划（限时活动今天没做完会自动顺延） |
| POST | `/plans/remove` | 移出计划（停止后续提醒） |
| POST | `/plan-items/{id}/checkin` | 打卡（金额有区间时传 `{"amount": 3.5}`，否则可空，默认取奖励上限） |
| POST | `/plan-items/{id}/skip` | 今天先跳过 |
| POST | `/feedback` | 反馈：`got / no_entry / ended / changed` |
| GET | `/ledger` | 账本：累计到手、本周、平均时薪、近 7 天、打卡明细 |
| POST | `/ingest` | 批量入库公开活动（校验 + 按 `content_hash` 去重更新 + 写日志） |
| GET | `/health` | 健康检查 |
| GET | `/docs` | Swagger UI |

### 每日更新流水线（`app/services/daily.py`）

服务启动时、每 30 分钟、以及关键读接口（today / activities / ledger）会幂等执行 `run_daily`：

1. `end_at < 今天` 的活动自动置为 `ended`；
2. 按 `plans` 的节奏生成当天 `plan_items`：`daily` 每天生成、`weekly` 到对应星期生成、`once` 未完成则把最近的 `todo` 顺延到今天；
3. 早于今天仍未做的 `todo`、以及活动已下架的 `todo` 标记为 `expired`；
4. 写入 `ingest_log`。

### 自动更新与手动更新（v2.1）

- **自动更新**：设置存于 `settings` 表。后端 `_refresh_loop` 每 15 秒检查一次：到达 `auto_refresh_time` 且今天尚未自动跑过 → `refresh_all("auto")` → 记录 `auto_refresh_last_run`。`next_refresh_at` 的计算规则：未到点则今天，已过点（或今天已跑）则顺延到明天；关闭开关后为 `null`。首次灌种子会把 `last_auto_refresh_at` 记为当前时间，因此不会在启动瞬间误触发。
- **手动更新**：前端「羊毛库 → 订阅 App」或「今日羊毛 → 订阅与更新」打开 `AppsSheet`，每个已订阅 App 右侧有独立「更新」（`POST /apps/{id}/refresh`），列表右上角有「全部立即更新」（`POST /apps/refresh`，只刷新已启用的 App）。
- 刷新结果写回 `apps.last_refreshed_at / last_refresh_status / last_refresh_note`，同时写一条 `ingest_log`；列表行展示「N 个进行中 · HH:MM 已更新」。

### 刷新流水线（`app/services/refresh.py`）

`refresh_app()` 按顺序合并三个来源，再统一入库：

1. **本地精选源** `app/data/feeds/<slug>.json`（当前有 `alipay.json`，种子与刷新共用）；
2. **远程精选源** `apps.feed_url`（JSON 同结构，单次最多 100 条 / 300KB）；
3. **公开资讯抽取**（best-effort，`app/services/web_extract.py`）：360 资讯搜索 → 抓取正文 → 启发式抽取，**宁缺毋滥**：必须提到 App 名或别名、含福利关键词、正文写明活动起止/截止日期且截止日不早于今天，并排除「警惕/骗局/招聘/处罚」等负面条目；抽不到就返回 0 条，不会编造。

合并后 → `ingest_activities()` 按 `content_hash` 新增/更新 → 把 `end_at < 今天` 的活动置为 `ended` → 更新 App 刷新状态 → 写日志。单条超时/失败不影响整批，`sources` 字段会返回每个来源的 `accepted / failed / note` 供排查。

### 添加自定义 App 与名称核验（`app/services/app_catalog.py`）

- 输入名称经 `POST /apps/validate` 核验：先查**内置中文 App 目录**（约 31 个常见 App，含别名、开发者、`bundle_id`），再用 **iTunes Search API**（中国大陆区，`entity=software`，10 分钟内存缓存）搜索，按规范化名称打分（完全一致 100 / 前缀 88 / 包含 78，阈值 70），返回最多 4 个候选与核验来源；iTunes 不可用时自动降级为仅内置目录。
- 前端展示核验结果卡与候选单选，用户确认后 `POST /apps`：后端会**重新核验**并核对所选候选，然后按名称/别名/`bundle_id` 查重——已在订阅且启用 → 409；已存在但被关闭 → 重新启用；否则创建（命中内置目录 `source="builtin"`，仅 App Store 命中 `source="custom"`，前端列表显示「自定义」标签）并立即刷新一次。
- 纯数字/空/超长名称直接 422；核验不通过（找不到真实 App）不会加入。
- 想让自定义 App 持续有活动：在 `apps.feed_url` 配一个同结构的 JSON 地址，或把 JSON 放到 `backend/app/data/feeds/<slug>.json`。

### 入库格式示例（`POST /api/ingest`）

```json
{
  "source": "weibo-crawler",
  "activities": [{
    "app": "alipay",
    "title": "示例活动",
    "category": "cash",
    "cadence": "daily",
    "summary": "一句话说明",
    "steps": ["第一步", "第二步"],
    "reward_desc": "至高 ¥2 红包",
    "reward_max": 2,
    "est_minutes": 1,
    "requires_spend": false,
    "start_at": "2026-12-25",
    "end_at": "2026-12-31",
    "source_name": "支付宝官方微博",
    "source_url": "https://..."
  }]
}
```

`app` 必须是 `apps.slug`；日期需 `YYYY-MM-DD` 且 `end_at >= start_at`；单条失败不影响整批，失败原因在返回的 `errors` 里。重复入库同一活动（同 app + title + 起止日）会更新而不是新增。

## 设计规则（写进了代码）

- **按时薪排序**：`hourly = round(reward_max / (est_minutes / 60))`；`is_capped=1`（官方只写"最高/抽奖"上限）不参与时薪与预计，今日"必做"取时薪前 3。
- **劝退卡**：`requires_spend=1` 的活动详情强制显示"先算一下值不值"提示；`min_spend` 用于回本门槛文案。
- **打卡才入账**：`checkins` 是账本唯一来源；金额有区间的活动打卡时先问实际到手，其余一键打卡。
- **反馈修正数据**：`no_entry` 等反馈留痕并在详情显示；`ended` 直接下架活动。
- **公开信息边界**：不做登录态抓取、不模拟点击、不代领；每条活动保留 `source_name` / `source_url`。

## 已知边界

- 这是可在 iPhone Safari「添加到主屏幕」的 **PWA**，不是原生 SwiftUI 上架包；本地通知、锁屏小组件需要 Mac + Xcode 才能实现，本机（Windows）无法编译。当前提醒在打开 App 时可见。
- **公开资讯抽取是 best-effort**：第三方 App 没有公开活动 API，360 资讯里符合「写明活动期限 + 非负面」的条目极少，实测当前自动抽取新增多为 0 条（不会编造活动）。因此持续有活动的兜底靠 **本地精选源**（`app/data/feeds/*.json`）、**远程精选源**（`apps.feed_url`）与 `POST /api/ingest` 人工/脚本入库。想增强自动抽取，可接入合规数据源后往 `web_extract.py` 增加提取器。
- 每日自动更新依赖后端进程常驻（`python run.py` 不退出）；电脑关机/休眠期间不会执行，下次启动后按设置时间继续。
- 名称核验依赖 iTunes Search API 与内置目录：App Store 搜不到的小众/下架 App 即使真实存在也可能核验不通过（宁可不加）；内置目录与 App Store 均不保证覆盖全部 App。
- 本机 MySQL 是便携实例，非 Windows 服务；开机后由 `start.bat` 自动拉起。
