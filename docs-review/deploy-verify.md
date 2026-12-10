# 部署冒烟与真库验证报告（DEPLOY-VERIFY）

- 日期：2026-12-02
- 环境：WSL2 Ubuntu 26.04 + Docker 29.9.0 + Docker Compose v5.6.0
- 工作区：`/mnt/d/project/testmu/orca-event-registration`
- 结论：**栈已在本机 WSL2 真实跑通并保持运行**；HTTP 冒烟 17/17、真库检查 14/14、既有 pytest 198/198 全部通过。存在若干**仅本地验证用**的镜像/构建降级，见 §6。

## 1. 环境与镜像现状

| 项 | 结果 |
| --- | --- |
| Docker / Compose | 29.9.0 / v5.6.0，socket `unix:///var/run/docker.sock` |
| 已有基础镜像 | `postgres:16-alpine`、`python:3.12-slim`、`ghcr.io/astral-sh/uv:0.13.7`、`node:24-alpine` |
| 缺失镜像拉取尝试 | `node:20-alpine`、`nginxinc/nginx-unprivileged:1.27-alpine`、`ghcr.io/astral-sh/uv:0.13.8` 经配置镜像源 `docker.1ms.run` 均失败（TLS handshake timeout / 长时间停在 10.49 MB） |
| 可用替代源 | `docker.m.daocloud.io` 可拉取；成功取得 `nginx:1.27-alpine`（官方镜像，含 nginx 1.27.5） |
| PyPI | 直连 `files.pythonhosted.org` 约 1.2 KB/s（几乎不可用）；清华镜像 `pypi.tuna.tsinghua.edu.cn` 实测 3.4 MB/s |
| `sudo` | 需要交互密码，无法用于 `chown`；改用 root 一次性容器设置证书属主 |

## 2. 准备

- 新建本地 `.env`（由 `.env.example` 复制，**已被 `.gitignore` 忽略**），关键值：
  - `DATA_ROOT=/tmp/event-registration-data`
  - `APP_ENV=production`、`SECRET_KEY` 为 64 字符本地随机串
  - 数据库账号密码均为本地合成值（见 `.env`）
  - `ADMIN_INITIAL_PASSWORD=VerifyAdmin2026Local`
- 创建 `DATA_ROOT/{postgres,certs,logs/nginx,backup}`。
- 生成自签证书（CN=localhost，SAN `DNS:localhost,IP:127.0.0.1`，有效期 365 天）：
  - `${DATA_ROOT}/certs/fullchain.pem` → `101:101`、`644`
  - `${DATA_ROOT}/certs/privkey.pem` → `101:101`、`600`
  - `certs/`、`logs/nginx/` → `101:101`、`750`；`DATA_ROOT` → `755`
- `deploy/nginx/default.conf` 语法：`nginx -t` 成功；仅有一条 `duplicate MIME type "text/html"` 警告（见 §8）。

## 3. 镜像构建（含降级）

### 3.1 API 镜像

`event-registration-api:1.0.0` 构建成功。为绕开不可达的 `uv:0.13.8` 与限速的 PyPI：

- 在 `DATA_ROOT/api-build/` 复制 `backend/` 的 `pyproject.toml`、`uv.lock`、`alembic.ini`、`alembic/`、`app/`，**未改动仓库内 `backend/`**。
- 从本地 `uv 0.13.7` 镜像提取静态 `uv` 二进制；Dockerfile 其余阶段与 `backend/Dockerfile` 一致（`python:3.12-slim`、uvicorn、非 root UID 1001）。
- 仅在该**副本** `uv.lock` 中把 `files.pythonhosted.org` 替换为清华镜像；版本与 sha256 不变。

### 3.2 Web 镜像

**未**通过 `frontend/Dockerfile` 构建（`node:20-alpine` 与 `nginxinc/nginx-unprivileged:1.27-alpine` 不可得）。本地使用：

- `nginx:1.27-alpine`（官方镜像）运行 `deploy/nginx/default.conf`；
- 挂载仓库已有构建产物 `frontend/dist`（1.8 MB，index 与源码 mtime 同为 19:14）；
- 覆盖文件 `docker-compose.local.yml`（被 `*.local.*` 忽略，不进提交）；**未修改** `docker-compose.yml`、`frontend/Dockerfile`。

## 4. 起栈步骤与耗时

按 INFRA 文档顺序执行，全部使用 `-f docker-compose.yml -f docker-compose.local.yml`：

| 步骤 | 命令 | 结果 | 耗时 |
| --- | --- | --- | --- |
| 数据库 | `up -d --wait postgres` | healthy | ~8 s |
| 迁移 | `run --rm migrate` | exit 0，`Running upgrade -> 0001_initial` | ~9 s |
| 授权 | `psql -f post-migrate-grants.sql` | 成功 | <1 s |
| 版本核对 | `run --rm migrate alembic current` | `0001_initial (head)` | ~3 s |
| 种子 | `run --rm seed` | `users+1, categories+3` | ~11 s |
| 再授权 | `post-migrate-grants.sql` | 成功（幂等） | <1 s |
| 应用 | `up -d --wait api web` | 三服务全部 healthy | ~17 s |

补充：

- 角色核对：`event_owner`（非超级用户、可登录）、`app`、`ops` 均非超级用户；`bootstrap_admin` 为 NOLOGIN 超级用户。符合 `06 §3.2`。
- 种子幂等：第二次 `run --rm seed` 输出 `users+0, categories+0`，管理员密码未被重置。
- 容器用户：`api` = `uid=1001(app)`；`web` = `uid=0(root)`（降级，见 §6）。
- 端口：`web` 宿主 `80→8080`、`443→8443`；`api:8000` 与 `postgres:5432` 仅容器网络暴露，无宿主映射。

## 5. 冒烟结果（真实 HTTP）

### 5.1 健康、TLS、页面

| 检查 | 实际结果 |
| --- | --- |
| `GET https://127.0.0.1/healthz` | 200 `{"status":"ok"}` |
| `GET https://127.0.0.1/readyz` | 200 `{"status":"ok","checks":{"db":"ok"}}` |
| `GET http://127.0.0.1/healthz` | 301 → `https://127.0.0.1/healthz` |
| `GET https://127.0.0.1/` | 200 `text/html`，返回 `frontend/dist/index.html` |
| `GET /assets/index-CDkN6v_X.js` | 200 `application/javascript`，`Cache-Control: public, max-age=31536000, immutable` |
| SPA 回退 `/events/abc` | 200 `text/html`（index.html） |
| 安全头（200 响应） | HSTS、`X-Content-Type-Options: nosniff`、`X-Frame-Options: DENY`、`Referrer-Policy`、CSP 均存在 |
| `PUT /api/v1/events` | 405（方法白名单）；`HEAD` 亦为 405（按 `06 §5` 设计） |
| 数据库停机 | `readyz` → 503 `SERVICE_UNAVAILABLE`，`healthz` 仍 200；Postgres 恢复后 `readyz` 自动回到 200 |

### 5.2 业务全链路（Python + urllib，真实 HTTPS）

全部通过（17/17）：

| 步骤 | 实际响应 |
| --- | --- |
| 管理员登录 | 200，返回 access/refresh token 与 user |
| 创建参与者 | 201 |
| 分类列表 / 创建分类 | 200（3 条）/ 201 |
| 创建活动（草稿） | 201，`status=draft` |
| 发布活动 | 200，`status=published` |
| 参与者登录 / 活动详情 | 200；`registration_open=true`，时间均为 `+08:00` |
| 报名 | 201，`status=registered` |
| 重复报名 | 409，`code=REGISTRATION_DUPLICATED`，`details.registration_id` 存在 |
| 我的报名 | 200，`meta.total=1` |
| 名单（默认 active） | 200，`meta.total=1` |
| 签到 | 200，`status=checked_in` |
| 统计 | 200：`capacity=5, active_count=1, registered_count=0, checked_in_count=1, cancelled_count=0, remaining=4, attendance_rate=1.0` |
| 导出 CSV | 200；BOM `EF BB BF`；表头 7 列：`序号,用户名,显示名,报名状态,报名时间,签到时间,签到人`；1 行数据；时间段为 `2026-12-02 20:29`（Asia/Shanghai） |
| 审计列表 | 200，共 9 条；包含 `auth.login`、`user.create`、`category.create`、`event.create`、`event.publish`、`registration.create`、`registration.check_in`、`registration.export` |
| 参与者访问审计 | 403 |
| 审计按 `request_id` 过滤 | 200，`total=1`，`action=registration.export` |

### 5.3 请求 ID 与限流

| 检查 | 实际结果 |
| --- | --- |
| 未传 `X-Request-Id` | 生成 32 位十六进制（如 `c2b93b50496e34b4eb76887cf55b8c30`） |
| 传入合法 `client-req-12345678` | 响应原样回显 |
| 传入非法 `short` | 回退为生成的 32 位 ID |
| 透传到 API | API 结构化日志 `request_id=trace-verify-abc12345`；Nginx access log 同步记录 |
| 登录限流 | 同一用户名+IP 第 1–5 次 401，第 6 次 429 `RATE_LIMITED` |

### 5.4 生产文档关闭

`APP_ENV=production` 下 `/docs`、`/openapi.json` **不返回 API 文档**：均被 SPA 回退为 `index.html`（200 `text/html`），未泄露 OpenAPI schema。若要求严格 404，可后续在 Nginx 增加显式 `location`（未改源文件）。

## 6. 降级与偏差清单（仅本地验证）

| # | 降级/偏差 | 影响 | 说明 |
| --- | --- | --- | --- |
| D1 | `uv:0.13.8` → 本地 `0.13.7` | 构建工具版本略旧；运行镜像依赖版本不变 | 仅构建副本；`backend/Dockerfile` 未改 |
| D2 | 未执行 `node:20-alpine` 前端构建 | 未验证 `frontend/Dockerfile` 构建阶段 | 直接挂载仓库已有 `frontend/dist` |
| D3 | `nginxinc/nginx-unprivileged:1.27-alpine` → `nginx:1.27-alpine` | **web master 以 root 运行**，与生产非 root 不同 | 静态资源、TLS、反代、安全头、SPA 回退均已验证 |
| D4 | 未使用提交形态的 `docker compose build api web` | 两个 Dockerfile 的原始构建路径未逐字执行 | API 用等价本地 Dockerfile；web 用运行镜像 + 挂载 |
| D5 | PyPI 直连限速 | 依赖下载不可用 | 仅构建副本 lock 改清华镜像，版本/sha256 不变 |
| D6 | `sudo` 不可用 | 无法直接 chown 证书 | 用 root 一次性容器完成 `101:101` 与权限设置 |
| D7 | `DATA_ROOT=/tmp/...`（tmpfs） | **WSL 重启会丢失数据库/证书** | 按任务指定；栈保持运行，E2E 期间不要重启 WSL |

未修改：`backend/`、`frontend/`、`e2e/`、`deploy/`、`docker-compose.yml`、`docs/`。

## 7. 真库测试

### 7.1 现有 pytest

- `backend/.venv/Scripts/python.exe -m pytest -q`：**198 tests collected，0 failed**。
- 说明：现有测试基建（`tests/conftest.py`）用内存 `FakeStore`/`FakeUnitOfWork` 覆盖 `get_uow`、`get_session`，**不会连接 PostgreSQL**；因此 pytest 全绿不能替代真库验证。

### 7.2 真实 PostgreSQL 专项检查

在 `api` 容器内用真实 `DATABASE_URL`（`asyncpg`）连接 docker 内 `postgres:16-alpine`，14/14 通过：

| 检查 | 结果 |
| --- | --- |
| Alembic 版本 | `0001_initial` |
| 表 | `users/categories/events/registrations/audit_logs`（+ `alembic_version`） |
| 枚举类型 | 4 个：`user_role/user_status/event_status/registration_status` |
| `ILIKE` 大小写不敏感 | 大写模式 `%SMOKE_%` 命中 1 条小写用户名 |
| `FOR UPDATE` 行锁 | 会话 1 持锁时，会话 2 `FOR UPDATE NOWAIT` 抛 `LockNotAvailableError`；释放后可再次加锁 |
| JSONB 审计 | `detail` 写入嵌套 JSONB 并可 `->`/`->>` 查询 |
| 审计与业务同事务回滚 | 事务内插入审计后回滚，`audit_logs` 行数保持 9 |
| 既有审计 JSONB | `registration.export.detail = {"q": null, "rows": 1, "status": "all"}` |
| 时区往返 | `2026-12-10T10:00:00+08:00` 读回 `2026-12-10T02:00:00+00:00`；events 为 `timestamptz` |
| 导出查询行数 | active 报名 1 行，与 CSV 数据行 1 行一致 |
| 唯一约束 | `uq_registrations_event_user (event_id, user_id)` 存在 |

### 7.3 数据库分权复验

| 检查 | 结果 |
| --- | --- |
| `app` 执行 `DELETE FROM audit_logs` | **失败**：`permission denied for table audit_logs` |
| `ops` 执行 `DELETE FROM audit_logs WHERE false` | **成功**，`DELETE 0` |
| `ops` 查询 `users` | **失败**：`permission denied for table users` |

## 8. 发现与观察（未改源文件）

1. **HEAD 请求 405**：Nginx 方法白名单不含 `HEAD`，`curl -I`/部分 HTTP 监控会得到 405。当前健康检查用 GET，生产外部监控需使用 GET；若监控工具默认 HEAD，建议评估放行 HEAD。
2. **Nginx 警告**：`gzip_types` 中的 `text/html` 与默认类型重复，产生 `duplicate MIME type "text/html"` 警告，不影响运行。
3. **`/docs`、`/openapi.json` 返回 SPA 200**：API 文档确已关闭且无 schema 泄露；若验收要求这些路径严格 404，建议在 Nginx 显式返回 404。
4. **数据根目录在 tmpfs**：`/tmp` 为 tmpfs，WSL 重启会丢数据；E2E 期间保持 WSL/Docker 运行。
5. **web 以 root 运行**：仅降级环境；证书仍按 `101:101/600/644` 准备，root 可读，非 root 路径未在本环境实测。
6. **访问日志目录 `750 101:101`**：宿主普通用户不可直接 `tail`，需 `docker compose exec web tail` 或 root；符合生产权限设计。
7. **`docker compose ps` 显示 web 额外 `80/tcp`**：来自官方 nginx 镜像的 `EXPOSE 80`，非宿主映射，无实际影响。

## 9. 当前栈状态与访问方式

- 状态：**仍在运行且 healthy**（migrate/seed 为一次性任务，已退出 0）。
- 容器：`event-registration-postgres-1`、`event-registration-api-1`、`event-registration-web-1`。
- Base URL：`https://localhost` 或 `https://127.0.0.1`（自签证书，**客户端需忽略证书校验**）；`http://localhost` 301 跳转。
- Windows 侧已验证：`curl.exe -k https://localhost/healthz` → 200；`http://localhost/healthz` → 301。
- 凭据来源（本地合成，勿用于生产）：
  - 管理员：`admin` / `VerifyAdmin2026Local`（来自本地 `.env` 的 `ADMIN_INITIAL_PASSWORD`）
  - 冒烟参与者：`smoke_1796214558` / `SmokePass2026Local`
  - 数据库 `app`/`event_owner`/`ops` 密码均见本地 `.env`（未提交）
- 现有数据：1 个已发布活动 `729e88db-ba22-4207-b31b-284f8ca79b2b`（冒烟标题）、1 条已签到报名、9 条审计日志、2 个用户、4 个分类。
- 本地临时资产（均在 `DATA_ROOT`）：`api-build/`、`Dockerfile.api.local`、`smoke.py`、`dbcheck.py`、`edge.sh`、`dupcheck.py`、`tzapi.py`。

## 10. 下一步（E2E）

- **可以立即跑 E2E**：web 已对外提供页面，API 全链路可用，base URL 与管理员凭据见 §9。
- E2E 需配置 `ignoreHTTPSErrors: true`（自签证书）。
- 建议下一个 worker 不要重启 WSL；如需重建，先重新执行本报告 §2–§4。
- 生产验收前仍需在可访问镜像源的环境用**提交形态**的 `docker-compose.yml` + 两个 Dockerfile 重新构建并验证（尤其是 `nginx-unprivileged` 非 root 与 Node 20 前端构建）。
