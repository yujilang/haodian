# 薅点 · 微信云托管迁移步骤

> 目标：小程序后端（FastAPI + MySQL）迁到微信云托管，小程序端用 `wx.cloud.callContainer` 调用，**不再需要域名、ICP 备案、SSL 证书**。
> 仓库里已就绪：`Dockerfile`（多阶段：node 构建前端 → python 3.11 运行后端）、`.dockerignore`。myhost 上的 `haodian.service` 保留不动，随时可回退。

## 0. 镜像说明（已写好并冒烟验证）

| 项 | 值 |
|---|---|
| 构建上下文 | 仓库根目录 `/root/work/haodian` |
| 阶段 1 | `node:20-alpine` 执行 `npm ci && npm run build`（前端 `.npmrc` 已指向 npmmirror） |
| 阶段 2 | `python:3.11-slim`，pip 用阿里云镜像装 `backend/requirements.txt`，安装 `tzdata`（`TZ=Asia/Shanghai`） |
| 监听端口 | `APP_PORT=80`（`run.py` 读 `APP_PORT`，容器内监听 80） |
| 前端托管 | 构建产物拷到 `/app/frontend/dist`，由 FastAPI 的 `StaticFiles` 托管 |
| 健康检查 | `GET /api/health` → `{"ok":true,"service":"haodian-api"}` |
| 不打包 | `.env`、`.venv`、`logs`、`node_modules`、`dist` 已被 `.dockerignore` 排除；配置全部走云托管环境变量（`load_dotenv` 不覆盖已有环境变量） |

冒烟测试（myhost，`APP_PORT=18080`）：`/api/health` 200、`/` 200、`/api/today` 200。

## 1. 开通云托管、建环境与服务

1. 登录 [mp.weixin.qq.com](https://mp.weixin.qq.com) → 左侧「开发」→「云服务」→「云托管」→ 开通（**选云托管环境**，不是云开发环境）。若提示账号未认证/未备案，按页面提示先处理（认证要求以控制台为准；小程序备案是发布上架前必须，不影响先部署调试）。
2. 新建环境，记下 **环境 ID**（形如 `prod-xxxxxxxx`）。
3. 新建服务：服务名 **`haodian-api`**（与后面 `X-WX-SERVICE` 一致），端口 **80**，健康检查路径 `/api/health`。

## 2. 开通云托管 MySQL 并导入数据

1. 云托管控制台 → 该环境 → **MySQL** → 开通；记下 **内网地址、端口、账号、密码**（内网地址给容器用；公网地址给导入用）。
2. 在 myhost 上导出当前库（`/root/.my.cnf` 里已有 root 凭据）：

```bash
ssh myhost
mysqldump --defaults-file=/root/.my.cnf --default-character-set=utf8mb4 \
  --single-transaction --routines --triggers --hex-blob \
  haodian > /root/work/haodian_dump.sql
ls -lh /root/work/haodian_dump.sql
```

3. 导入云托管 MySQL（二选一）：
   - **控制台导入**：云托管 MySQL 页面用「数据导入 / SQL 窗口」上传 `haodian_dump.sql`；
   - **命令行**（用云托管 MySQL 的**公网**地址）：

```bash
mysql -h <云托管MySQL公网地址> -P <端口> -u <账号> -p haodian < /root/work/haodian_dump.sql
```

4. 若需要单独的应用账号（不要用 root 跑应用）：

```sql
CREATE DATABASE IF NOT EXISTS haodian CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
CREATE USER 'haodian'@'%' IDENTIFIED BY '<强密码>';
GRANT ALL PRIVILEGES ON haodian.* TO 'haodian'@'%';
FLUSH PRIVILEGES;
```

> 云托管 MySQL 若是 5.7 版本，`utf8mb4_0900_ai_ci` 不支持，改用 `utf8mb4_general_ci`。
> 导入后核对行数：`apps 4 / activities 7 / plans 3 / plan_items 3 / checkins 4 / ingest_log 2`。

## 3. 绑定 GitHub 仓库自动构建（已采用）

代码仓库：`https://github.com/yujilang/haodian`（public，默认分支 `master`，`Dockerfile` 在仓库根目录，构建上下文 = 仓库根目录）。

1. 云托管控制台 → 环境 → 服务 `haodian-api` → 「代码管理 / 代码源」→ 选 **GitHub** → 授权后选择 `yujilang/haodian`，分支 `master`，Dockerfile 路径 `Dockerfile`。
2. 开启「自动构建 / 推送后自动部署」：以后在 myhost 上 `git push origin master` 即自动触发新版本构建与发布。
3. 首次构建看控制台「构建日志」：需拉取 `node:20-alpine`、`python:3.11-slim` 两个基础镜像，约 2–5 分钟。
4. 若构建失败提示基础镜像拉取超时：把 `Dockerfile` 里两个 `FROM` 换成构建环境可达的镜像源，或临时改用「上传代码」方式（见文末附录）。

手动触发：控制台服务详情点「重新构建 / 部署」；或在 myhost 上 `git commit && git push origin master`。

## 4. 配置环境变量（服务配置 → 环境变量）

| 变量 | 值 |
|---|---|
| `HAODIAN_DB_HOST` | 云托管 MySQL **内网地址** |
| `HAODIAN_DB_PORT` | `3306` |
| `HAODIAN_DB_USER` | `haodian`（或控制台账号） |
| `HAODIAN_DB_PASSWORD` | 对应密码 |
| `HAODIAN_DB_NAME` | `haodian` |

`APP_PORT` 不用配（镜像已设 80）。保存后服务会自动重启生效。

## 5. 部署验证

- 控制台 → 服务详情 → 公网访问地址（`https://xxx.run.weixinapp.com`）：
  - `GET /api/health` → `{"ok":true,"service":"haodian-api"}`
  - `GET /api/today` → 200 且返回今日计划 JSON
  - `GET /` → 200（前端页面）
- 若启动失败，看控制台「日志」：常见是数据库地址/账号密码不对（`masked_dsn` 会打印脱敏连接串）。

## 6. 小程序端改造（3 个文件）

1. `app.js` 的 `onLaunch` 里初始化云能力：

```js
wx.cloud.init({ env: '<环境ID>', traceUser: true });
```

2. `utils/api.js`：把 `wx.request` 的请求函数换成 `wx.cloud.callContainer`：

```js
const ENV_ID = '<环境ID>';
const SERVICE = 'haodian-api';

function call(path, method = 'GET', data) {
  return new Promise((resolve, reject) => {
    wx.cloud.callContainer({
      config: { env: ENV_ID },
      path,                                   // 以 /api 开头，如 /api/today
      method,
      header: { 'X-WX-SERVICE': SERVICE, 'content-type': 'application/json' },
      data,
      success(res) {
        if (res.statusCode >= 200 && res.statusCode < 300) resolve(res.data);
        else reject(new Error((res.data && res.data.error) || '请求失败(' + res.statusCode + ')'));
      },
      fail(err) {
        reject(new Error((err && err.errMsg) || '网络异常'));
      },
    });
  });
}
```

3. `app.js` 的 `apiBase` 与 `utils/api.js` 里的 `DEFAULT_BASE` 不再需要，删掉或保留不用即可。
4. 生效后：**不用**在后台配 `request 合法域名`；`project.config.json` 的 `urlCheck` 可保持 `false`，真机/体验版也能直接跑。

## 7. 两个必须知道的差异

1. **缩容到 0 与定时任务**：云托管无流量会缩容到 0，容器里的 asyncio 循环（每日计划顺延、自动刷新到点触发）只在实例存活时运行。
   - 启动时会 `run_daily("startup")` 补跑每日更新；`_refresh_loop` 启动后 15 秒内检查 `is_auto_due`，到点过就会补跑自动刷新——所以「打开小程序时实例被拉起 → 自动补刷新」通常能工作，只是时间会推迟到首次访问时。
   - 想严格每天 06:00 刷新：把服务「最小实例数」设为 1（常驻，按 0.25 核 1G 粗算约 ¥30/月量级，以控制台报价为准）。
2. **免费额度**：新用户有约价值 ¥400 的 3 个月免费额度（CPU 720 核时、内存 1440 GB时、构建 600 分钟、公网流量 5GB 等，以控制台为准），到期后按量计费；不用的环境/MySQL 记得删。

## 8. 回退

myhost 上的 `haodian.service`、MySQL、nginx 全部保留；只要把小程序 `utils/api.js` 改回 `wx.request` + `http://47.95.113.112:8787` 即可回退，不影响线上。

## 附录：上传代码方式（备用）

```bash
cd /root/work/haodian
zip -r /root/work/haodian-cloudrun.zip Dockerfile .dockerignore backend frontend \
  -x 'backend/.venv/*' 'backend/.env' 'backend/logs/*' \
     'frontend/node_modules/*' 'frontend/dist/*' \
     '*/__pycache__/*' '*.pyc'
```
把 zip 取到本机（`scp myhost:/root/work/haodian-cloudrun.zip .`），云托管控制台 → 服务 → 「上传代码」选该 zip。
