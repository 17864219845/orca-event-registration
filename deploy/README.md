# 部署与运维手册

本目录是 06 部署文档的可执行落地。生产假设为单台内网 Linux 主机，项目目录
`/opt/event-registration`，数据根目录默认 `/srv/event-registration/data`。

> **上线前必做（阻断项，D-QA-03）：** 首次登录后立即用管理员账号修改初始密码；
> 随后从 `.env` 删除或置空 `ADMIN_INITIAL_PASSWORD` 并重启 `api`，确认初始口令
> 登录返回 401。初始口令仍可登录时**不得上线**。完整步骤见 §12。

## 1. 资产清单

| 路径 | 用途 |
| --- | --- |
| `docker-compose.yml` | 3 个常驻服务 `web/api/postgres` + 一次性 `migrate/seed` |
| `.env.example` | 生产环境变量全量占位 |
| `backend/Dockerfile` | Python 3.12 + uv + 非 root uvicorn 镜像 |
| `frontend/Dockerfile` | Node 20 构建 + nginx-unprivileged 运行镜像 |
| `deploy/nginx/default.conf` | TLS、反代、静态资源、健康检查、安全头、请求 ID |
| `deploy/nginx/logrotate.conf` | Nginx 文件访问日志轮转样例 |
| `deploy/certs/README.md` | 证书文件名、UID 101 权限与续期 |
| `deploy/postgres/init/` | 首次建库时创建账号与默认授权 |
| `deploy/postgres/post-migrate-grants.sql` | 每次迁移后收紧表级最小权限 |
| `deploy/backup/backup.sh` | pg_dump、本地校验、重试、异地同步、保留清理、告警 |
| `deploy/backup/sync-remote.sh` | rsync/rclone 上传与远端 sha256、大小校验 |
| `deploy/backup/restore.sh` | 校验备份、停 API、重置 schema、恢复并重授权 |
| `.github/workflows/` | 前后端 lint/type/test/build 与镜像构建 |

## 2. 与业务代码的接口假设

这些是基础设施对 foundation 代码的预期；若实现不同，应先对齐接口，不要改对方源码：

- `backend/uv.lock`、`backend/pyproject.toml` 存在，`uv sync --frozen` 可安装运行依赖。
- uvicorn 入口为 `app.main:app`，容器内监听 `0.0.0.0:8000`；`/healthz`、`/readyz` 不挂
  `/api/v1` 前缀。
- 迁移入口为 `alembic`，`backend/alembic.ini` 与 `backend/alembic/` 随镜像提供；
  `docker compose run --rm migrate` 默认执行 `alembic upgrade head`。
- 种子入口为 `python -m app.seed`，重复执行幂等且不重置已有管理员密码；读取
  `MIGRATION_DATABASE_URL`、`ADMIN_USERNAME`、`ADMIN_INITIAL_PASSWORD`。
- API 只读取 `DATABASE_URL`；`MIGRATION_DATABASE_URL` 仅注入 migrate/seed。API 不接收
  `OPS_DB_PASSWORD`、`MIGRATION_DATABASE_URL` 或 `ADMIN_INITIAL_PASSWORD`。
- `frontend/package-lock.json` 存在，`npm ci`、`npm run lint`、`npm run build` 可用；
  Vite 产物固定输出到 `frontend/dist`。
- 前端请求基址由构建参数 `VITE_API_BASE_URL=/api/v1` 注入，运行时同源访问。
- 应用不自动执行迁移；`api` 仅依赖 `postgres healthy`，部署人员必须按本手册的顺序
  执行 migrate/seed，避免日常 `up -d` 自动重跑种子。

## 3. 从零部署

### 3.1 前置条件

- Docker Engine + Compose v2（支持 `up --wait`、`depends_on.condition`）。
- `bash`、`flock`、`sha256sum`、`curl`；异地备份还需 `rsync` + `ssh` 或 `rclone`。
- 系统级 `logrotate` 用于宿主机 Nginx 访问日志；Docker 日志已由 compose 轮转。
- 宿主机 NTP、防火墙只放行 80/443 与受控 SSH 来源，Docker 开机自启已启用。

### 3.2 目录与权限

```sh
sudo install -d -m 0755 /opt
sudo install -d -m 0755 /srv/event-registration
sudo install -d -m 0755 /srv/event-registration/data
sudo install -d -o 70 -g 70 -m 0700 /srv/event-registration/data/postgres
sudo install -d -o "$(id -u)" -g "$(id -g)" -m 0700 /srv/event-registration/data/backup
sudo install -d -o 101 -g 101 -m 0750 /srv/event-registration/data/certs
sudo install -d -o 101 -g 101 -m 0750 /srv/event-registration/data/logs/nginx
```

- `postgres/` 首次按 Alpine 镜像 UID/GID `70:70` 准备；首次启动后用
  `docker compose exec postgres id` 复核。若确认挂载点为空，官方 entrypoint 以 root
  启动时会修正属主。
- `DATA_ROOT` 到 `certs/` 的各级父目录必须让 UID 101 可遍历，不能为了省事改成全局可读。
- `backup/` 属主为执行备份的运维账号，权限 `700`；备份文件 `600`。

### 3.3 配置 `.env`

```sh
cd /opt/event-registration
cp .env.example .env
chmod 600 .env
```

至少替换 `POSTGRES_PASSWORD`、`APP_DB_PASSWORD`、`OPS_DB_PASSWORD`、`SECRET_KEY`、
`ADMIN_INITIAL_PASSWORD`、`DATA_ROOT`、`BACKUP_REMOTE`、`API_IMAGE_TAG`、`WEB_IMAGE_TAG`。
`DATABASE_URL` 与 `MIGRATION_DATABASE_URL` 中的密码必须与对应变量一致，并做 URL 编码。

`.env` 会被备份脚本作为 shell 配置加载；含空格的值要写成双引号形式（示例中的
`POSTGRES_INITDB_ARGS` 已如此）。不要在仓库、镜像、工单或聊天中保存真实值。

校验 compose 配置（不会启动容器）：

```sh
docker compose config >/dev/null
```

### 3.4 证书

按 `deploy/certs/README.md` 将证书放到：

```text
${DATA_ROOT}/certs/fullchain.pem
${DATA_ROOT}/certs/privkey.pem
```

属主 `101:101`，证书链 `644`，私钥 `600`。证书缺失时 `web` 会启动失败，这是预期行为。

### 3.5 构建或加载镜像

镜像 tag 必须使用版本号或 git sha，禁止 `latest`。生产可以在构建机执行：

```sh
docker compose build api web
docker image tag event-registration-api:${API_IMAGE_TAG} registry.example/event-registration-api:${API_IMAGE_TAG}
docker image tag event-registration-web:${WEB_IMAGE_TAG} registry.example/event-registration-web:${WEB_IMAGE_TAG}
```

若使用镜像仓库，在服务器拉取后按同样的本地 tag 重新标记，或先 `docker load`。`migrate`
与 `seed` 复用 `API_IMAGE_TAG` 的同一镜像，不单独构建。

### 3.6 启动数据库并初始化账号

```sh
docker compose up -d --wait postgres
docker compose exec postgres psql -U event_owner -d event_registration -c '\du'
```

仅当 `DATA_ROOT/postgres` 首次初始化时，`deploy/postgres/init/001-init-roles.sh` 才会执行。
确认 `event_owner/app/ops` 均存在，`event_owner` 不是超级用户，且内部角色
`bootstrap_admin` 为 NOLOGIN 超级用户（仅用于单用户维护）。已有数据目录不会重跑；
补建方式见 `deploy/postgres/README.md`。

### 3.7 迁移、授权、种子

```sh
docker compose run --rm migrate
docker compose exec -T postgres \
  psql -U event_owner -d event_registration -v ON_ERROR_STOP=1 \
  -f /opt/event-registration/postgres/post-migrate-grants.sql
docker compose run --rm migrate alembic current
docker compose run --rm seed
docker compose exec -T postgres \
  psql -U event_owner -d event_registration -v ON_ERROR_STOP=1 \
  -f /opt/event-registration/postgres/post-migrate-grants.sql
```

`post-migrate-grants.sql` 幂等。每次迁移（含升级、灾难恢复后执行 `upgrade head`）都必须
重跑，确保 `app` 对 `audit_logs` 仍只有 `SELECT/INSERT`，`ops` 只有 `SELECT/DELETE`。

### 3.8 启动应用与冒烟

```sh
docker compose up -d --wait api web
docker compose ps
curl -kfsS https://127.0.0.1/healthz
curl -kfsS https://127.0.0.1/readyz
docker compose exec web id       # 期望 uid=101
docker compose exec api id       # 期望 uid=1001
docker compose port web 8443     # 只应有 web 的宿主端口映射
docker compose port api 8000     # 不应输出宿主映射
```

浏览器完成登录、活动列表、创建/发布、报名、签到、导出。随后验证权限：

```sh
docker compose exec postgres psql -U app -d event_registration -c 'DELETE FROM audit_logs WHERE false'
# 必须因权限不足失败
docker compose exec postgres psql -U ops -d event_registration -c 'DELETE FROM audit_logs WHERE false'
# 必须成功删除 0 行
```

### 3.9 收尾

1. 用管理员登录修改初始密码。
2. 从 `.env` 删除 `ADMIN_INITIAL_PASSWORD`。
3. `docker compose up -d --force-recreate api`。
4. `docker compose exec api env` 确认该变量不存在。
5. 安装 Nginx 日志轮转（路径不同时先修改文件）：

```sh
sudo cp deploy/nginx/logrotate.conf /etc/logrotate.d/event-registration
sudo logrotate -d /etc/logrotate.d/event-registration
```

## 4. Nginx、TLS 与请求 ID

- 容器只监听 `8080`（HTTP 301）与 `8443`（TLS）；宿主默认 `80/443`。
- TLS 仅 1.2/1.3；证书文件为 `fullchain.pem`、`privkey.pem`。
- `/api/v1/...` 由 `location /api/` 保留完整路径反代到 `api:8000`；不重写路径。
- `/healthz`、`/readyz` 直接反代 API，不伪造 200；`web` 健康检查走 HTTPS 8443。
- 请求 ID：合法客户端 `X-Request-Id`（8–64 位字母数字/连字符）优先，否则 `$request_id`；
  响应头、Nginx access log 与转发给 API 的值一致。
- gzip 白名单不含 `text/csv`；API 反代关闭缓冲，保证 CSV 流式下载。
- 方法仅允许 `GET/POST/PATCH/DELETE/OPTIONS`，其他返回 405。

修改配置或证书后：

```sh
docker compose exec web nginx -t
docker compose exec web nginx -s reload
```

`/var/log/nginx/access.log` 已映射到 `${DATA_ROOT}/logs/nginx`，由本机 logrotate 每日轮转；
Docker json-file 日志由 compose 限制为 10 MiB × 5。

## 5. 备份与异地同步

### 5.1 配置

- `BACKUP_REMOTE` 支持 `user@host:/absolute/path`（rsync over SSH）或
  `rclone:remote:bucket/path`。
- `BACKUP_REMOTE_ENCRYPTION=server`：依赖远端服务端加密；`age`：本机先用
  `BACKUP_AGE_RECIPIENT` 公钥加密再上传。
- `BACKUP_AGE_IDENTITY` 只在恢复机需要，保存 age 私钥路径，不能与备份同机同权限存放。
- `BACKUP_RETAIN_DAYS` 默认 14；`BACKUP_ALERT_WEBHOOK`、`BACKUP_ALERT_COMMAND` 至少配置一个。
- 06 要求的重试为 3 次、间隔 5/15 分钟；可用 `BACKUP_RETRY_DELAYS` 覆盖，生产保持默认。

脚本上线前：

```sh
chmod 700 deploy/backup/*.sh deploy/postgres/init/001-init-roles.sh
```

### 5.2 手动执行

```sh
cd /opt/event-registration
./deploy/backup/backup.sh
```

流程：`pg_dump -Fc` → 非空检查 → 容器内 `pg_restore --list` → 本地 sha256 → 可选 age 加密
→ rsync/rclone 上传 → 远端 sha256 与大小校验 → 远端保留清理 → 本地保留清理。备份目录
`700`、文件 `600`；失败会保留上一份可用备份并通过告警钩子发送 page。

### 5.3 每日 02:30 调度

推荐 systemd timer（示例，按实际用户和路径调整）：

```ini
# /etc/systemd/system/event-registration-backup.service
[Unit]
Description=Event registration database backup
After=docker.service network-online.target
Requires=docker.service

[Service]
Type=oneshot
User=eventops
WorkingDirectory=/opt/event-registration
ExecStart=/opt/event-registration/deploy/backup/backup.sh
```

```ini
# /etc/systemd/system/event-registration-backup.timer
[Unit]
Description=Nightly event registration backup

[Timer]
OnCalendar=*-*-* 02:30:00
Persistent=true
RandomizedDelaySec=300

[Install]
WantedBy=timers.target
```

`systemctl daemon-reload && systemctl enable --now event-registration-backup.timer` 后检查
`systemctl status` 与 `${DATA_ROOT}/backup/backup.log`。确保 systemd 用户可读 `.env`、
可执行 docker compose，且 `DATA_ROOT/backup` 可写。

### 5.4 备份验证与告警

至少每周做一次恢复演练；每日确认本地 `.dump` 非空、`.sha256` 匹配、远端对象存在且大小
一致。任何本地备份、校验、同步或远端校验失败，脚本均以非零退出并告警；连续两次失败
按 page 处理。RPO 24h，RTO 目标 4h。

## 6. 恢复

先判断目标，禁止混用：

| 目标 | 备份 | 镜像 tag | 迁移 |
| --- | --- | --- | --- |
| 版本回滚 | 只能升级前备份 | **恢复前先固定为升级前版本** | `alembic current` 必须等于备份 revision，禁止 `upgrade head` |
| 灾难恢复到当前版本 | 最近一次校验通过的备份 | 保持当前版本 | 备份 revision 旧于 head 时才允许 `upgrade head` |

### 6.1 从异地取回

```sh
mkdir -p /tmp/event-restore
rsync -av backup01:/srv/backups/event-registration/event_registration_YYYYMMDD.dump* /tmp/event-restore/
# 或
rclone copy remote:bucket/path --include 'event_registration_YYYYMMDD.dump*' /tmp/event-restore/
```

`.dump` 与 `.dump.sha256` 必须成对；age 场景取回 `.dump.age` 与 `.dump.age.sha256`。

### 6.2 执行恢复

```sh
cd /opt/event-registration
./deploy/backup/restore.sh /tmp/event-restore/event_registration_YYYYMMDD.dump --yes
```

脚本会校验 sha256 与 `pg_restore --list`、停止 `api`、重建空 `public` schema、恢复数据、
重跑表级授权与默认权限，然后保持 `api` 停止。由于 `event_owner` 是 NOCREATEDB 的最小权限
账号，这里用重建 schema 代替 06 §6.2 的 `DROP DATABASE`/`CREATE DATABASE`；数据库级
参数（属主、编码、locale、CONNECT 授权）由本手册的初始化步骤和 `.env` 保证，恢复前必须
确认目标实例已按 `deploy/postgres/` 初始化。脚本**不会**替你切 tag 或执行
`alembic upgrade head`，必须按上表人工判断。

### 6.3 核对与启动

```sh
docker compose run --rm migrate alembic current
# 版本回滚：只允许 current == 备份 revision；禁止 upgrade head
# 灾难恢复：仅当备份 revision 旧于 head 时执行 upgrade head，再重跑授权脚本
docker compose up -d --no-deps api web
curl -kfsS https://127.0.0.1/healthz
curl -kfsS https://127.0.0.1/readyz
```

恢复后验证管理员登录、活动列表 1 条、名单 1 条与导出；记录目标、tag、revision、耗时和数据影响。

## 7. 升级

1. 阅读变更说明，确认迁移是否可回滚。
2. `docker compose stop api`，必要时停 `web`。
3. 立即执行一次备份并确认本地/远端校验通过。
4. 更新 `.env` 的 `API_IMAGE_TAG`、`WEB_IMAGE_TAG`，构建或拉取新镜像。
5. API 保持停止，执行 `docker compose run --rm migrate`。
6. 执行 `post-migrate-grants.sql`，核对 `alembic current` 等于 head。
7. `docker compose up -d --no-deps api web`。
8. 冒烟并观察 30 分钟 5xx 与异常。

迁移失败时保持 `api` 停止，按版本回滚路径恢复升级前备份；不要把旧 tag 与新 schema 混跑。

## 8. 回滚

### 8.1 仅前端问题

把 `WEB_IMAGE_TAG` 改回上一版本，`docker compose up -d --no-deps web`，API 与数据库不动。

### 8.2 仅后端应用问题且迁移可回滚

```sh
docker compose stop api
# API_IMAGE_TAG 仍指向包含新 revision 的新版本
docker compose run --rm migrate alembic downgrade -1
docker compose exec -T postgres psql -U event_owner -d event_registration \
  -v ON_ERROR_STOP=1 -f /opt/event-registration/postgres/post-migrate-grants.sql
# 现在才把 API_IMAGE_TAG 改回上一版本
docker compose up -d --no-deps api
```

禁止先把 tag 切回旧版本再执行 downgrade：旧镜像通常不包含新 revision。

### 8.3 完整版本回滚（迁移不可回滚或数据已变更）

1. `docker compose stop api web`。
2. **先把** `API_IMAGE_TAG`、`WEB_IMAGE_TAG` 固定为升级前版本。
3. 用升级前备份执行 `restore.sh`。
4. 用升级前镜像运行 `docker compose run --rm migrate alembic current`，必须等于备份
   revision；禁止执行 `alembic upgrade head`。
5. 启动 `api/web` 并冒烟。

禁止先恢复旧库再切旧 tag，也禁止在版本回滚分支把旧库升级到 head。

### 8.4 灾难恢复到当前版本

保持当前 tag，取最近一份校验通过的备份执行 `restore.sh`；`alembic current` 若旧于 head，
才允许 `upgrade head`，随后重跑授权并启动。该分支只用于数据损坏/误删，不用于版本回退。

## 9. 日常检查

```sh
docker compose ps
docker compose logs --since 30m api web postgres
df -h "$DATA_ROOT"
docker system df
curl -kfsS https://127.0.0.1/readyz
```

外部监控每 60 秒探测 `/readyz`，连续 3 次失败 page；5xx ≥0.5% warning、>1% page；
磁盘 >80% warning、>90% page；证书 <30 天 warning；登录 429 异常增长 warning。

## 10. 常见问题

| 现象 | 处理 |
| --- | --- |
| `web` 启动失败、TLS 证书无法加载 | 检查 `fullchain.pem`/`privkey.pem` 文件名、`101:101` 与 `750/600/644`，以及父目录对 UID 101 可遍历 |
| `web` 不健康 | `docker compose logs web`；在容器内 `nginx -t`；确认 API 已 healthy 且证书有效 |
| `api` 不健康 | `docker compose logs api`；检查 `DATABASE_URL`、postgres healthy、`/healthz` |
| `/readyz` 503 | 查 postgres 日志、磁盘、连接数与 app 密码 |
| 初始化 SQL 没执行 | 仅空数据目录首次启动会执行；已有环境按 `deploy/postgres/README.md` 手工补建 |
| `event_owner` 仍是超级用户 | 首次初始化失败或数据目录来自旧版本；**不要直接重跑模板**，按 `deploy/postgres/README.md` 的单用户维护流程处理 |
| app 删除 audit_logs 成功 | 迁移后未跑 `post-migrate-grants.sql`，立即补跑并复核 |
| 数据库 URL 登录失败 | 密码含 URL 特殊字符未编码；修正 `DATABASE_URL`/`MIGRATION_DATABASE_URL` |
| 备份告警 | 查 `${DATA_ROOT}/backup/backup.log`、`BACKUP_REMOTE` 连通性、磁盘和 age 密钥 |
| 宿主机重启后未恢复 | 确认 Docker 自启与三个常驻服务 `restart: unless-stopped` |

## 11. 部署前必须执行

foundation 代码已合入；以下命令仍必须在目标主机（或 CI/测试环境）实际执行并通过：

```sh
docker compose config >/dev/null
docker compose build api web
docker compose run --rm migrate
```

并在有证书的测试环境执行 `docker compose exec web nginx -t`、完整从零部署、备份恢复演练
（RTO < 4h）与 06 §6.1 上线检查单。若后端入口、种子模块或前端构建脚本与第 2 节假设不一致，
先调整对应实现或更新本手册，不要静默改对方源码。

## 12. 上线前必做（安全与部署基线）

以下各项全部完成并留痕后，才允许对外开放服务；任一项未完成都视为上线阻断。

1. **修改初始管理员密码（D-QA-03）**：用 `ADMIN_USERNAME` / `ADMIN_INITIAL_PASSWORD`
   首次登录管理端，立即在“用户管理”中修改 admin 密码（不得继续使用初始口令）。
2. **移除初始密码变量**：从 `.env` 删除 `ADMIN_INITIAL_PASSWORD`，或将其置空
   （`ADMIN_INITIAL_PASSWORD=`）。该变量只用于 seed，运行中的 `api` 不读取它。
3. **重启并确认**：

   ```sh
   docker compose up -d --force-recreate api
   docker compose exec api env | grep '^ADMIN_INITIAL_PASSWORD=' || echo 'ADMIN_INITIAL_PASSWORD 不存在'
   grep -c '^ADMIN_INITIAL_PASSWORD=.\+' .env   # 期望 0
   ```

4. **验证初始口令失效**：使用初始口令调用登录接口必须返回 401（`AUTH_INVALID_CREDENTIALS`），
   使用新密码可正常登录；将该结果记录到 `docs-review/acceptance-checklist.md` 的 1.10/4.16。
5. **`.env` 权限（本地环境项，D-QA-04）**：生产 `.env` 必须为 `600` 且属主为部署用户；
   本地 `/mnt/d` DrvFs 无法保留 600，不代表生产可以放宽。
6. **web 运行身份（D-QA-04）**：生产 `web` 必须使用 `nginxinc/nginx-unprivileged:1.27-alpine`
   以 UID/GID 101 运行；不得沿用本地验证用的 root `nginx` 覆盖文件。用
   `docker compose exec web id` 复核为 `uid=101`。

> 注意：seed 是幂等的且不会重置已有管理员密码；删除变量后再次执行 seed 不会恢复初始口令。
