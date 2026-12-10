# 上线验收检查单（T-26 / M4）

> 依据：`docs/08-实施路线与验收.md` §3.1/§3.2/§6，`docs/06-部署与运维.md` §2/§5/§6/§8/§9，
> `docs/03-后端与API.md` §4/§9，`docs/05-前端规划.md` §2.4，`docs-review/decisions.md`。
>
> **执行状态：已完成两轮执行。**
> 第一轮 QA-RUN（2026-12-02 20:34–21:50）：E2E 2/3、权限 91/91、CSV 9/10、响应式 13/13，正式上线验收不通过；
> 第二轮 **FINAL-VERIFY（2026-12-02 22:00–22:10）在全部修复后的当前栈上重新复核**：
> E2E **3/3**、权限 **91/91**、冒烟 **6/6**、后端 **198 passed**、前端 **81 passed + build 成功**；
> 性能本地复测 30 并发 P95 **236.3 ms**、500 行名单 P95 **89.2 ms**（均 ≤300 ms，但测试机与数据规模仍非基线）。
> 检查单当前 **156 行：93 通过 / 7 仅本地参考 / 6 未通过 / 37 不适用 / 13 未执行**；
> 可执行适用项严格通过率 **93/106 = 87.7%**（含本地参考 100/106 = 94.3%）。
> 证据：`docs-review/final-acceptance.md`、`e2e/qa-evidence/e2e-final-run.txt`、`permission-final-run.txt`、
> `ops-final-run.txt`、`docs-review/final-smoke-evidence.json`、`docs-review/perf-evidence/final-*.json`。
> 未在目标生产环境执行的章节（§10–§13）保持未勾选，不得视为通过。
>
> 约定：
> - `<HOST>`：站点域名或 IP；默认 compose 入口为 `https://localhost`。
> - `API=https://<HOST>/api/v1`。
> - 命令默认在仓库根 `/opt/event-registration` 执行，且已 `set -a; . ./.env; set +a`。
> - 「Docker 机」= 已安装 Docker Engine + Compose v2、可运行本仓库 compose 的 Linux 主机。
> - 密码、token 不得写入本文件或工单；证据中的敏感值需打码。

## 0.1 上线前必做（阻断项，D-QA-03）

对外开放服务前必须全部完成并留痕；任一项未完成都不得签署上线。

1. **首次登录强制改密**：用 `ADMIN_USERNAME` / `ADMIN_INITIAL_PASSWORD` 首次登录管理端，
   立即修改 admin 密码，不得继续使用初始口令。
2. **移除/清空初始密码变量**：从生产 `.env` 删除 `ADMIN_INITIAL_PASSWORD`，或置空
   （`ADMIN_INITIAL_PASSWORD=`）。
3. **重启并确认**：`docker compose up -d --force-recreate api`；执行
   `docker compose exec api env | grep '^ADMIN_INITIAL_PASSWORD='` 必须无输出，
   且 `grep -c '^ADMIN_INITIAL_PASSWORD=.\+' .env` 为 `0`。
4. **验证初始口令失效并回填**：初始口令登录返回 401、新密码登录成功；把结果写入
   1.10 与 4.16 的证据列后再勾选。
5. **部署基线（D-QA-04）**：生产 `.env` 权限必须 `600`；生产 `web` 必须使用
   `nginxinc/nginx-unprivileged`（UID 101），用 `docker compose exec web id` 复核。

## 0. 验收记录

| 项 | 填写 |
| --- | --- |
| 验收版本（`API_IMAGE_TAG` / `WEB_IMAGE_TAG`） | `1.0.0` / `1.0.0`（本地验证构建；api 容器已于 21:5x 用 ORM 修复后的镜像重建） |
| Git commit | `05c1415`（仅初始文档提交；`backend/`、`frontend/`、`deploy/`、`e2e/`、`.github/`、`docker-compose.yml` 仍未纳入版本库） |
| 验收环境 / 主机规格 | WSL2 Ubuntu 26.04 + Docker 29.9.0/Compose v5.6；8 vCPU/19GiB/D: SSD；https://localhost 自签证书；**非 docs/08 §3.2 基线测试机** |
| 执行人 / 复核人 | QA-RUN、FIX-QA、PERF-VERIFY、FINAL-VERIFY（自动化执行）/ 待人工复核 |
| 开始 / 结束时间 | 2026-12-02 20:34 / 2026-12-02 22:10（Asia/Shanghai） |
| 结论（通过 / 有条件通过 / 不通过） | **不通过（正式上线验收）**；本地功能主链路、权限、E2E、CSV、响应式均通过；阻断项为生产改密/部署基线与异地备份/监控/基线机性能未完成，详见 `docs-review/final-acceptance.md` |
| 遗留问题与豁免（须有批准人） | D-QA-01、D-QA-02 已修复并复验；D-QA-03（初始密码）、D-QA-04（部署基线）仍需在生产执行；D-QA-05（基线机性能）未执行。均未获豁免 |

---

## 0.2 FINAL-VERIFY 复核结果（2026-12-02 22:00–22:10）

在 D-QA-01/02 修复、api 镜像按 ORM 修复重建、`frontend/dist` 22:02 重建后的当前栈上重新执行；不引用旧报告数据。

### 0.2.1 回归命令与结果

| 层 | 命令 | 结果 |
| --- | --- | --- |
| 后端 | `cd backend && uv sync && uv run ruff check . && uv run mypy app && uv run pytest -q` | sync OK；ruff All checks passed；mypy 57 files 无问题；pytest **198 passed / 0 failed**（退出码 0） |
| 前端 | `cd frontend && npm run lint && npm run test && npm run build` | lint 0 error；Vitest **17 files / 81 tests passed**；build 成功，`dist` 39 文件、22:02 重建，web 已实际返回新 `assets/index-Bn1pRJ_d.js` |
| E2E | `cd e2e && E2E_NO_SERVER=1 BASE_URL=https://localhost npx playwright test` | **3 passed (10.4s)**：E2E-1 5.7s / E2E-2 1.1s / E2E-3 2.5s；输出 `qa-evidence/e2e-final-run.txt` |
| 权限 | `node scripts/verify-permission-matrix.mjs` | **91/91 passed, 0 failed**；输出 `qa-evidence/permission-final-run.txt`（覆盖 `permission-matrix.json`） |
| 运维/安全 | `node scripts/verify-ops-checks.mjs` | **22/23 passed**；唯一失败为 4.16 初始密码未失效（本地环境预期）；输出 `qa-evidence/ops-final-run.txt` |
| 栈健康 | `docker compose ps`；`GET /healthz`；`GET /readyz`；`GET http://localhost/healthz` | 三服务均 healthy；healthz 200；readyz `{"status":"ok","checks":{"db":"ok"}}`；HTTP **301** → HTTPS |
| 冒烟 6 项 | 登录 / 创建并发布 / 报名 / 签到 / 导出 / 审计 | **6/6**；证据 `docs-review/final-smoke-evidence.json`（事件 `f07a2058-…`、报名 `2372038d-…`） |
| 三视口截图 | `node scripts/capture-responsive.mjs` | 6 页 × 3 视口刷新，均无横向溢出；审计“查询”按钮三视口均可点（`queryCenterClickable=true`） |
| 性能（本地参考） | k6 30 VU 抢 1 名额；500 行名单分页 | 30 并发：成功 1 / 409×29 / unexpected 0，P95 **236.3 ms**；500 行：2527 请求、0% 错误、checks 17650/17650、P95 **89.2 ms**（waiting 88.3 ms）。均 ≤300 ms，但**非基线机/非基线数据，不能签收** |

### 0.2.2 检查单状态统计（156 行）

| 状态 | 数量 | 说明 |
| --- | --- | --- |
| 通过（严格） | 93 | §1–§5、§7–§9 的功能与安全项 + 6.12 + 11.12/11.13 |
| 通过（仅本地参考） | 7 | §6 的 6.3–6.8、6.11；按检查单注记不勾选 |
| 未通过 | 6 | 1.1、1.10、2.7、4.16（本地环境/上线动作）；6.1、6.2（非基线机/非基线数据） |
| 不适用 | 37 | §2 的 2.11/2.13/2.14；§3 的 3.8；§10、§11（部分）、§12 的本地不可执行项 |
| 未执行 | 13 | §6 的 6.9/6.10、§8 的 8.9、§13 的 10 项 |

- 可执行且适用 = 156 − 37 不适用 − 13 未执行 = **106**。
- 严格通过率 = 93/106 = **87.7%**；含本地参考 = 100/106 = **94.3%**。
- 仅本地功能面（§1–§5、§7–§9，排除 4 项不适用、8.9 未执行）= 90/94 = **95.7%**。

### 0.2.3 相对第一轮发生变化并被重新勾选的项

| # | 第一轮 | 本轮 | 依据 |
| --- | --- | --- | --- |
| 5.6 / 5.7 | 未通过（E2E-3 审计遮挡） | **通过** | E2E 3/3；D-QA-01 三视口几何复验 `clickSucceeded=true` |
| 8.1 | 未通过（文件名无标题） | **通过** | E2E-2 实际下载 `event-dc498449-E2E名单-mx6742rgtvgl-active-20261205.csv`（浏览器下载层）；API 直连仍为旧格式，见 final-acceptance §4 |
| 6.4 / 6.6 | 未通过（P95 294.9/331.7/350.9 ms） | 通过（仅本地参考） | 本轮 P95 236.3 / 89.2 ms；仍需基线机复测 |
| 1.8 / 3.3 / 3.5 / 4.9 | 通过 | 复核通过 | 证书 644/600 nginx:nginx；授权脚本 COMMIT；seed `users+0, categories+0`；TLS1.1 失败、1.2/1.3 成功 |

---

## 1. 配置与密钥（上线前，Docker 机）

| # | 检查项 | 命令 / 方法 | 通过标准 | 证据 | 勾选 |
| --- | --- | --- | --- | --- | --- |
| 1.1 | 生产 `.env` 存在且权限 600 | `stat -c '%a %U:%G' .env` | `600`，属主为部署用户 | 【未通过】stat 输出 777（/mnt/d DrvFs 无法保留 600）；生产须在 Linux 原生盘设置 600 | [ ] |
| 1.2 | `.env` 未进 git | `git check-ignore -v .env`；`git ls-files .env` | 被忽略；第二条无输出 | 【通过】git check-ignore .gitignore:23；git ls-files .env 为 0 行 | [x] |
| 1.3 | `SECRET_KEY` 随机且 ≥32 位、非示例值 | `awk -F= '/^SECRET_KEY=/{print length($2)}' .env`；人工比对 `.env.example` | 长度 ≥32；与示例完全不同 | 【通过】SECRET_KEY 长度 56，与示例值不同 | [x] |
| 1.4 | 数据库三账号密码互不相同 | 人工核对 `.env` 中 `POSTGRES_PASSWORD`、`APP_DB_PASSWORD`、`OPS_DB_PASSWORD` | 三者不同且非占位值 | 【通过】3 个密码均非空且互不相同（值不落盘） | [x] |
| 1.5 | `DATABASE_URL` / `MIGRATION_DATABASE_URL` 与账号变量一致 | `docker compose config` 后检查渲染值（注意打码） | 用户/密码/库名一致，密码 URL 编码正确 | 【通过】DATABASE_URL 内用户/密码/库名与 .env 变量一致 | [x] |
| 1.6 | 镜像 tag 为版本号或 git sha | `docker compose config \| grep -E 'IMAGE_TAG'` | 非 `latest`；migrate/seed 复用 `API_IMAGE_TAG` | 【通过】API/WEB_IMAGE_TAG=1.0.0；migrate/seed 复用 API 镜像 | [x] |
| 1.7 | `ADMIN_INITIAL_PASSWORD` 已设置且 ≥8 位（首次 seed） | `grep -c '^ADMIN_INITIAL_PASSWORD=.\{8,\}' .env` | 输出 `1` | 【通过】ADMIN_INITIAL_PASSWORD 长度 20 | [x] |
| 1.8 | 证书文件与权限 | `ls -l "$DATA_ROOT/certs/fullchain.pem" "$DATA_ROOT/certs/privkey.pem"` | 属主 `101:101`；链 `644`、私钥 `600`；父目录 UID 101 可遍历 | 【通过】FINAL 复核（经 web 容器）：fullchain `-rw-r--r-- nginx:nginx`、privkey `-rw------- nginx:nginx`（UID/GID 101）；宿主普通用户因父目录 750 无遍历权，属预期隔离 | [x] |
| 1.9 | compose 配置可解析 | `docker compose config >/dev/null && echo OK` | `OK`，无变量缺失告警 | 【通过】docker compose config 退出 0 | [x] |
| 1.10 | 初始管理员密码已修改、种子变量已移除 | 确认 seed 已完成；`grep -c '^ADMIN_INITIAL_PASSWORD=' .env`；用新密码登录 | 计数为 0；新密码可登录 | 【未通过】ADMIN_INITIAL_PASSWORD 仍在 .env；初始密码登录 200（本地验证环境未改密/未移除变量） | [ ] |

---

## 2. Compose 服务与健康（Docker 机）

| # | 检查项 | 命令 / 方法 | 通过标准 | 证据 | 勾选 |
| --- | --- | --- | --- | --- | --- |
| 2.1 | 启动顺序与状态 | `docker compose up -d --wait postgres`；`docker compose run --rm migrate`；`docker compose run --rm seed`；`docker compose up -d --wait api web`；`docker compose ps` | postgres/api/web 均 `healthy`；migrate/seed 退出码 0 | 【通过】postgres/api/web 均 healthy；migrate/seed exit 0（deploy-verify §4） | [x] |
| 2.2 | postgres 健康 | `docker inspect --format '{{.State.Health.Status}}' $(docker compose ps -q postgres)` | `healthy` | 【通过】event-registration-postgres-1 healthy（qa-evidence/ops-checks3.txt） | [x] |
| 2.3 | api 健康 | 同上，目标 `api`；`curl -kfsS https://<HOST>/healthz` | `healthy`；HTTP 200 | 【通过】api healthy；GET /healthz 200 status=ok | [x] |
| 2.4 | web 健康 | 同上，目标 `web`；`curl -kfsS https://<HOST>/readyz` | `healthy`；HTTP 200（含数据库） | 【通过】web healthy；GET /readyz 200 db=ok | [x] |
| 2.5 | 仅 web 暴露宿主端口 | `docker compose port web 8443`；`docker compose port api 8000`；`docker compose port postgres 5432` | 仅 web 有输出；api/postgres 无输出 | 【通过】web 8443→0.0.0.0:443；api/postgres 输出 :0 | [x] |
| 2.6 | HTTP 301 到 HTTPS | `curl -sS -o /dev/null -D - http://<HOST>/events \| head -n 5` | `301`；`Location: https://...` | 【通过】HTTP /events 301，Location https://localhost/events | [x] |
| 2.7 | 容器非 root | `docker compose exec web id`；`docker compose exec api id` | web `uid=101`；api 非 root（预期 UID 1001） | 【未通过】api uid=1001；web uid=0(root)，本地 nginx 降级 D3；生产须用 unprivileged 镜像 | [ ] |
| 2.8 | 安全选项 | `docker inspect -f '{{.HostConfig.ReadonlyRootfs}} {{.HostConfig.SecurityOpt}}' $(docker compose ps -q api)` | `true`，含 `no-new-privileges` | 【通过】ReadonlyRootfs=true；SecurityOpt 含 no-new-privileges | [x] |
| 2.9 | 重启策略 | `docker inspect -f '{{.HostConfig.RestartPolicy.Name}}' $(docker compose ps -q web api postgres)` | 三个均为 `unless-stopped` | 【通过】web/api/postgres 均 unless-stopped | [x] |
| 2.10 | Docker 开机自启 | `systemctl is-enabled docker` | `enabled` | 【通过】systemctl is-enabled docker=enabled，is-active=active | [x] |
| 2.11 | 宿主重启后恢复（可选但建议演练） | `sudo reboot` 后等待，重复 2.1/2.3/2.4 | 服务自动恢复 healthy | 【不适用】任务禁止重启 WSL，未执行重启演练 | [ ] |
| 2.12 | 日志轮转 | `docker inspect -f '{{json .HostConfig.LogConfig}}' $(docker compose ps -q api)`；检查 `$DATA_ROOT/logs/nginx` | json-file `max-size=10m`、`max-file=5`；Nginx 日志按 `deploy/nginx/logrotate.conf` 轮转 | 【通过】json-file max-size=10m max-file=5；deploy/nginx/logrotate.conf 存在 | [x] |
| 2.13 | 宿主防火墙 | `sudo iptables -S` 或 `sudo nft list ruleset` | 仅放行 80/443 与受控 SSH 来源 | 【不适用】WSL 本地环境无生产宿主防火墙/网络边界，未执行 | [ ] |
| 2.14 | SSH 安全 | `sudo sshd -T \| grep -Ei 'passwordauthentication\|permitrootlogin\|pubkeyauthentication'` | 密码登录关闭（视部署策略）；root 登录受限；公钥可用 | 【不适用】WSL 本地环境无 SSH 服务，未执行 | [ ] |

---

## 3. 迁移与种子（Docker 机）

| # | 检查项 | 命令 / 方法 | 通过标准 | 证据 | 勾选 |
| --- | --- | --- | --- | --- | --- |
| 3.1 | 迁移到 head | `docker compose run --rm migrate`；`docker compose run --rm migrate alembic current` | 退出码 0；`current` 与 `alembic heads` 一致 | 【通过】migrate exit 0；alembic current=0001_initial=head | [x] |
| 3.2 | 单一 head | `docker compose run --rm migrate alembic heads` | 只有一行 head | 【通过】alembic heads 仅 0001_initial | [x] |
| 3.3 | 表级授权已收紧 | `docker compose exec -T postgres psql -U event_owner -d "$POSTGRES_DB" -v ON_ERROR_STOP=1 -f /opt/event-registration/postgres/post-migrate-grants.sql` | 退出码 0，可重复执行 | 【通过】FINAL 复跑（已先加载 .env）：输出 `ALTER DEFAULT PRIVILEGES`×2 + `COMMIT`，可重复执行 | [x] |
| 3.4 | 种子首次执行 | 首次初始化时 `docker compose run --rm seed` | 退出码 0，输出创建管理员/分类数量 | 【通过】首次 seed users+1 categories+3（deploy-verify §4） | [x] |
| 3.5 | 种子幂等、不重置密码 | 再执行一次 seed；用原管理员密码登录 | 退出码 0；登录仍成功；分类不重复 | 【通过】FINAL 复跑 seed：`seed complete: users+0, categories+0`；管理员登录仍 200 | [x] |
| 3.6 | 初始数据 | 管理员登录后 `curl -kfsS -H "Authorization: Bearer $ADMIN_TOKEN" "$API/categories"` | 3 个默认分类：培训、会议、文体活动 | 【通过】categories 含 培训/会议/文体活动（另有测试分类） | [x] |
| 3.7 | 数据库账号分权 | 按 `deploy/README.md` §3.6 与 §9 执行 `\du`、`app` 写审计失败、`ops` 仅审计可删 | `event_owner` 非超级用户；`app` 无 DELETE；`ops` 仅 `audit_logs` SELECT/DELETE | 【通过】app 删 audit 被拒；ops 可删 audit、查 users 被拒（deploy-verify §7.3） | [x] |
| 3.8 | 空库恢复后迁移核对 | 备份恢复演练时执行 `alembic current` | 版本回滚：等于备份 revision，禁止 `upgrade head`；灾难恢复：按 §6.2 规则 | 【不适用】未执行备份恢复演练（见 §10） | [ ] |

---

## 4. 冒烟与基础安全（Docker 机）

| # | 检查项 | 命令 / 方法 | 通过标准 | 证据 | 勾选 |
| --- | --- | --- | --- | --- | --- |
| 4.1 | 管理员登录 | 浏览器或 `POST $API/auth/login` | 200，返回 `data.access_token`、`refresh_token`、`user.role=admin` | 【通过】POST /auth/login 200，user.role=admin | [x] |
| 4.2 | 活动列表与详情 | 浏览器打开 `/events`、任一详情 | 列表/详情正常，时间为 `+08:00` 语义 | 【通过】详情页三视口截图；API start_at=2026-12-05T20:29:18+08:00 | [x] |
| 4.3 | 创建 → 发布 | 浏览器创建草稿并发布 | 发布成功，状态 `published` | 【通过】E2E-1 通过（创建→发布 published） | [x] |
| 4.4 | 报名 | 参与者报名已发布活动 | 成功；重复报名 409 `REGISTRATION_DUPLICATED` | 【通过】E2E-1 报名 201；重复报名 409 REGISTRATION_DUPLICATED（deploy-verify） | [x] |
| 4.5 | 签到 | 组织者名单页签到 | 成功；统计「已签到」+1 | 【通过】E2E-2 签到后统计 0→1；375 手机卡片实际签到成功 | [x] |
| 4.6 | 导出 | 名单页导出 | 下载 CSV 成功，可用 Excel 打开无乱码 | 【通过】E2E-2 CSV 7 列、行数=meta.total；500 行导出 TTFB 75-130ms（WSL 内） | [x] |
| 4.7 | 生产关闭 API 文档 | `curl -kfsS https://<HOST>/openapi.json \| head -c 80`；同法检查 `/docs`、`/redoc` 正文 | 不含 `{"openapi"`/`swagger-ui`/FastAPI 文档；未放通或回落到 SPA `index.html`（不以 404 为唯一判据） | 【通过】/openapi.json /docs /redoc 均返回 SPA index，无 openapi/swagger/FastAPI 内容 | [x] |
| 4.8 | 安全响应头 | `curl -k -D - -o /dev/null https://<HOST>/events` | HSTS、`X-Content-Type-Options: nosniff`、`X-Frame-Options: DENY`、Referrer-Policy、CSP 均存在 | 【通过】HSTS、nosniff、DENY、Referrer-Policy、CSP 均存在 | [x] |
| 4.9 | TLS 版本 | `openssl s_client -connect <HOST>:443 -tls1_1 </dev/null`；`-tls1_2`；`-tls1_3` | 1.1 失败；1.2/1.3 成功 | 【通过】FINAL 复测：TLS1.1 `no protocols available`（失败）；TLS1.2 `ECDHE-RSA-AES256-GCM-SHA384`；TLS1.3 `TLS_AES_256_GCM_SHA384` | [x] |
| 4.10 | 方法限制 | `curl -k -o /dev/null -w '%{http_code}\n' -X PUT https://<HOST>/events` | `405` | 【通过】PUT /api/v1/events 返回 405 | [x] |
| 4.11 | SPA 刷新不 404 | 浏览器直接打开并刷新 `/events/<id>`、`/manage/events/<id>/registrations` | 页面正常，无 404 | 【通过】/events/<id> 与 /manage/events/<id>/registrations 均 200 index | [x] |
| 4.12 | 请求 ID 四值一致 | 用带 `X-Request-Id: e2e-acceptance-0001` 的**登录**请求（登录成功会写审计）：`curl -k -D - -o /dev/null -X POST "$API/auth/login" -H 'Content-Type: application/json' -H 'X-Request-Id: e2e-acceptance-0001' -d '{"username":"...","password":"..."}'`；再查 Nginx access log、API JSON 日志、`audit_logs` | 响应头、两处日志、审计记录均为同一值 | 【通过】qa-rid-1796216344307 同时出现在响应头、Nginx 日志、API 日志、audit_logs | [x] |
| 4.13 | 登录限流 | 同一用户名+IP 连续错误登录 6 次 | 第 6 次 429 `RATE_LIMITED`，带 `Retry-After`；等待后恢复 | 【通过】独立账号 401×5 后第 6 次 429 RATE_LIMITED，Retry-After=60 | [x] |
| 4.14 | 导出限流 | 同一用户 1 分钟内导出 6 次 | 第 6 次 429，带 `Retry-After` | 【通过】独立组织者 200×5 后第 6 次 429，Retry-After=60 | [x] |
| 4.15 | CSV 不被 gzip | `curl -k -D - -o /dev/null -H 'Accept-Encoding: gzip' "$API/events/<ID>/registrations/export?status=active"`（用 GET；`-I` 会触发 HEAD 405） | 无 `Content-Encoding: gzip`；`Content-Type: text/csv; charset=utf-8` | 【通过】无 Content-Encoding；text/csv; charset=utf-8；BOM efbbbf；7 列表头 | [x] |
| 4.16 | 初始密码失效 | 用初始密码登录一次；用新密码登录 | 初始密码 401；新密码 200；记录失败次数避免误触限流 | 【未通过】本地管理员仍使用初始密码，登录 200；上线前必须改密并移除变量 | [ ] |
| 4.17 | 静态资源缓存 | `curl -k -D - -o /dev/null https://<HOST>/`；`curl -k -D - -o /dev/null https://<HOST>/assets/<hash>.js` | `index.html` 为 `no-cache`/`expires -1`；assets 为 `max-age=31536000, immutable` | 【通过】index Cache-Control no-cache；assets max-age=31536000, immutable | [x] |

---

## 5. E2E（Docker 机，Node 可用）

| # | 检查项 | 命令 / 方法 | 通过标准 | 证据 | 勾选 |
| --- | --- | --- | --- | --- | --- |
| 5.1 | 安装依赖 | `cd e2e && npm install` | 退出码 0 | 【通过】npm install 已完成；package-lock.json 与 node_modules 存在 | [x] |
| 5.2 | 列出用例 | `npx playwright test --list` | 3 条：E2E-1/2/3 | 【通过】npx playwright test --list：3 tests in 3 files | [x] |
| 5.3 | 安装浏览器 | `npx playwright install chromium` | 成功 | 【通过】Playwright 1.65.1 / Chromium 1255 已安装并成功执行 | [x] |
| 5.4 | E2E-1 报名流程 | `npx playwright test tests/flow-a-registration.spec.ts` | 1 passed | 【通过】E2E-1 1 passed（全量运行） | [x] |
| 5.5 | E2E-2 签到与导出 | `npx playwright test tests/flow-b-roster.spec.ts` | 1 passed；CSV 7 列、行数 = `meta.total` | 【通过】E2E-2 1 passed；CSV 7 列、行数=meta.total | [x] |
| 5.6 | E2E-3 取消/权限/审计 | `npx playwright test tests/flow-c-cancellation.spec.ts` | 1 passed | 【通过】FINAL 全量运行中 E2E-3 **1 passed（2.5s）**；D-QA-01 已修复，审计筛选三视口 `clickSucceeded=true` | [x] |
| 5.7 | 全量回归 | `npx playwright test` | 3 passed；失败为 0 | 【通过】FINAL：**3 passed (10.4s)**，E2E-1 5.7s / E2E-2 1.1s / E2E-3 2.5s；`e2e/qa-evidence/e2e-final-run.txt` | [x] |
| 5.8 | 失败证据留存 | 若失败：检查 `test-results/` | trace/video/screenshot 齐全后修复重跑 | 【通过】本轮无失败；第一轮 E2E-3 的 png/trace/error-context 仍保留，修复后已重跑通过 | [x] |
| 5.9 | 测试数据说明 | 确认用例使用唯一后缀，未清理脏数据 | 重复执行不冲突；验收后可保留或按需清理 | 【通过】用例使用唯一后缀；测试数据保留在本地库，可重复执行 | [x] |

执行说明见 `e2e/README.md`。默认模式下 `global-setup` 会创建 `e2e_organizer` 等测试账号，
这是验收环境的预期数据。

---

## 6. 性能验收（专用测试机，Docker 机）

测试机规格必须 ≥ 4 vCPU / 8 GB / 100 GB SSD / 1 Gbps 内网；数据规模按 `docs/08 §3.2`
（用户 1,800；活动 4,500；报名 9,000，含 1 场 500 人活动）。不满足时结论无效。

| # | 检查项 | 命令 / 方法 | 通过标准 | 证据 | 勾选 |
| --- | --- | --- | --- | --- | --- |
| 6.1 | 测试机规格 | `nproc`、`free -h`、`df -h`、内网带宽说明 | 不低于基线 | 【未通过】本机 8 vCPU/19GiB/D: SSD；非认证基线测试机（不具备验收资格） | [ ] |
| 6.2 | 数据规模 | SQL 统计用户/活动/报名数；确认 1 场 500 人活动 | 达到基线规模 | 【未通过】仅 1 场 500 人活动；用户/活动/报名数远低于 1800/4500/9000 | [ ] |
| 6.3 | 30 并发不超卖 | 见 `e2e/README.md` §5.1：`k6 run perf/register-race-30vu.js` | 成功 1、409 29、unexpected 0；`active_count <= capacity`；无 5xx | 【通过（仅本地参考）】FINAL 复测：success 1 / full 29 / unexpected 0 / 5xx 0；final capacity=1 active=1 remaining=0；P95 236.3ms；不计入验收 | [ ] |
| 6.4 | 报名 P95 | 同上，`registration_duration` / `http_req_duration{name:register}` | P95 ≤ 300 ms | 【通过（仅本地参考）】FINAL k6 30 VU：P95 **236.3ms**、P99 239.6ms、max 240.3ms（含首轮 TLS 建连）；仍非基线机/基线数据，不勾选 | [ ] |
| 6.5 | 500 人名单分页 | 见 `e2e/README.md` §5.2：`k6 run perf/roster-500-pagination.js` | 500 行可翻页；每页行数正确；字段完整 | 【通过（仅本地参考）】500 行可翻页；FINAL checks **17650/17650**；`meta.total=500`；不计入验收 | [ ] |
| 6.6 | 名单 P95 | 同上，`roster_page_duration` | P95 ≤ 300 ms | 【通过（仅本地参考）】FINAL：roster_page_duration P95 **89.2ms**、waiting P95 88.3ms、P99 100.0ms（2527 请求，0% 错误）；ORM `selectin` 修复后从 331.7/350.9ms 降至 89ms；仍须基线机复测 | [ ] |
| 6.7 | 名单/导出条数一致 | 导出 CSV 数据行数 vs 名单 `meta.total` | 完全相等（含 `status`/`q` 组合） | 【通过（仅本地参考）】500 行导出=meta.total=500；registered/checked_in/cancelled/all/q 均一致 | [ ] |
| 6.8 | 500 行导出时延 | `curl -k -o /tmp/roster.csv -w 'ttfb=%{time_starttransfer}s total=%{time_total}s\n' ...`；浏览器点击导出计时 | 首字节（开始下载）≤ 3 s | 【通过（仅本地参考）】FINAL WSL 内 3 轮：TTFB **41–43ms**、total 133–147ms、50,256B（≤3s） | [ ] |
| 6.9 | 列表首屏 | 内网、20 条/页，Performance 面板或 trace | ≤ 1.5 s | 【未执行】未采集首屏 Performance trace | [ ] |
| 6.10 | 500 人签到 | 活动当天多人多设备实测 | ≤ 15 分钟；前提（预筛、桌面/平板）满足 | 【未执行】需活动当天多人多设备实测，本地无法替代 | [ ] |
| 6.11 | 错误率 | k6 `http_req_failed` | 脚本阈值（默认 <1%）；409 属预期不误计 | 【通过（仅本地参考）】http_req_failed rate=0；409 计为预期，不计错误 | [ ] |
| 6.12 | 结果留档 | 保存 `k6-*-summary.json`、测试机规格、执行时间 | 可追溯到本次版本 | 【通过】历史：e2e/k6-results/*.json；FINAL：`docs-review/perf-evidence/final-race-30vu.json`、`final-roster-500.json`；主机 8C/19GiB、数据 587/95/584 | [x] |

> 未在基线测试机执行、或使用开发机结果代替的，6.x 一律不得勾选。

---

## 7. 权限矩阵（Docker 机 + API/UI）

准备三个角色账号，并准备两个组织者 O1、O2（O2 可用管理员接口创建），以及参与者 P。
事件 E1 属 O1，事件 E2 属 O2；`$ADMIN_TOKEN`、`$O1_TOKEN`、`$O2_TOKEN`、`$P_TOKEN` 为各自 token。

登录辅助：

```bash
login() {
  curl -kfsS -X POST "$API/auth/login" -H 'Content-Type: application/json' \
    -d "{\"username\":\"$1\",\"password\":\"$2\"}" | jq -r '.data.access_token'
}
```

期望矩阵（`200/201/204` = 允许，`403` = 禁止；`404` 仅在资源不存在时允许）：

| # | 操作（端点示例） | admin | organizer 本人 | organizer 他人 | participant | 证据 |
| --- | --- | --- | --- | --- | --- | --- |
| 7.1 | 登录/刷新/本人信息 `/auth/*` | 允许 | 允许 | 允许 | 允许 | 状态码 |
| 7.2 | 用户列表/详情 `GET /users`、`/users/{id}` | 允许 | 403 | 403 | 403 | 状态码 |
| 7.3 | 创建/编辑/删除用户 `POST/PATCH/DELETE /users` | 允许 | 403 | 403 | 403 | 状态码 |
| 7.4 | 分类列表 `GET /categories`（admin 含停用，其他仅启用） | 允许 | 允许 | 允许 | 允许 | JSON 对比 |
| 7.5 | 分类增改删 `POST/PATCH/DELETE /categories` | 允许 | 403 | 403 | 403 | 状态码 |
| 7.6 | 活动列表 `GET /events`（admin 含草稿；organizer 本人全部；participant 仅发布/结束） | 全量 | 本人全量 | 仅发布/结束 | 仅发布/结束 | 列表 ID 对比 |
| 7.7 | 活动详情 `GET /events/{id}` | 全部 | 本人全部 + 他人公开 | 同左 | 公开 + 本人有报名的已取消 | 状态码 |
| 7.8 | 创建活动 `POST /events` | 允许 | 允许 | 允许 | 403 | 状态码 |
| 7.9 | 编辑活动 `PATCH /events/{id}` | 允许 | 本人 200 | 403 | 403 | 状态码 |
| 7.10 | 删除草稿 `DELETE /events/{id}` | 允许 | 本人 204 | 403 | 403 | 状态码 |
| 7.11 | 发布/取消/结束 `POST /events/{id}/publish`、`/cancel`、`/finish` | 允许 | 本人 200 | 403 | 403 | 状态码 |
| 7.12 | 转移组织者 `PATCH /admin/events/{id}/organizer` | 允许 | 403 | 403 | 403 | 状态码 |
| 7.13 | 统计 `GET /events/{id}/stats` | 允许 | 本人 200 | 403 | 403 | 状态码 |
| 7.14 | 名单 `GET /events/{id}/registrations` | 允许 | 本人 200 | 403 | 403 | 状态码 |
| 7.15 | 签到 `PATCH /registrations/{id}/check-in` | 允许 | 本人活动 200 | 403 | 403 | 状态码 |
| 7.16 | 导出 `GET /events/{id}/registrations/export` | 允许 | 本人 200 | 403 | 403 | 状态码 |
| 7.17 | 报名 `POST /events/{id}/registrations` | 允许 | 允许 | 允许 | 允许 | 状态码 |
| 7.18 | 取消报名（本人）`POST /registrations/{id}/cancel` | 允许（任意订正） | 本人 200 | 他人 403 | 本人 200 | 状态码 |
| 7.19 | 我的报名 `GET /me/registrations` | 本人 | 本人 | 本人 | 本人 | 数据范围 |
| 7.20 | 操作日志 `GET /audit-logs` | 允许 | 403 | 403 | 403 | 状态码 |

执行要点：

- 7.2/7.3 的 `DELETE /users/{id}` 使用专用测试账号，禁止删除验收管理员。
- 7.6 需同时存在草稿、已发布、已结束、已取消活动；逐角色对比返回 ID 集合。
- 7.7 的“已取消活动”需 P 有报名记录；无报名记录的 P 访问应 403/404（按 03 契约）。
- 7.8 每个角色创建的活动标题带角色后缀，便于清理与核对。
- 7.18 的 admin 订正需另备一条 P 的报名；组织者只能取消**本人**的报名，取消其活动下他人的报名也应 403。
- UI 侧同时抽查：participant 直接访问 `/manage/*` 应跳 `/403`；按钮不可见的页面后端也必须拒绝。
- 结果填入下表（每项写实测状态码）：

> 实测：91/91 断言通过，逐条证据见 `e2e/qa-evidence/permission-matrix.json`。

```bash
# 示例：单个断言，其余按矩阵替换
curl -k -o /dev/null -w '%{http_code}\n' -H "Authorization: Bearer $P_TOKEN" "$API/users"
# 期望 403
```

| 用例 | 实测 | 用例 | 实测 | 用例 | 实测 |
| --- | --- | --- | --- | --- | --- |
| 7.1 | 通过 | 7.8 | 通过 | 7.15 | 通过 |
| 7.2 | 通过 | 7.9 | 通过 | 7.16 | 通过 |
| 7.3 | 通过 | 7.10 | 通过 | 7.17 | 通过 |
| 7.4 | 通过 | 7.11 | 通过 | 7.18 | 通过 |
| 7.5 | 通过 | 7.12 | 通过 | 7.19 | 通过 |
| 7.6 | 通过 | 7.13 | 通过 | 7.20 | 通过 |
| 7.7 | 通过 | 7.14 | 通过 | | |

---

## 8. CSV 导出专项

| # | 检查项 | 命令 / 方法 | 通过标准 | 证据 | 勾选 |
| --- | --- | --- | --- | --- | --- |
| 8.1 | 文件名 | 浏览器下载 | 含活动名与日期，`.csv` 结尾 | 【通过】FINAL E2E-2 实际下载 `event-dc498449-E2E名单-mx6742rgtvgl-active-20261205.csv`：含活动 ID 前 8 位、标题、状态、日期，`.csv` 结尾（前端下载层覆盖）。**偏差**：直接调用 API 时 `Content-Disposition` 仍为 `event-<id8>-registrations-<date>.csv`，见 final-acceptance §4 | [x] |
| 8.2 | UTF-8 BOM | `head -c 3 /tmp/roster.csv \| xxd -p` | `efbbbf` | 【通过】head -c3 = efbbbf | [x] |
| 8.3 | 表头 7 列 | `head -n 1 /tmp/roster.csv` | `序号,用户名,显示名,报名状态,报名时间,签到时间,签到人` | 【通过】表头 7 列完全一致 | [x] |
| 8.4 | 行数 = 名单条数 | `tail -n +2 /tmp/roster.csv \| wc -l` 与名单 `meta.total` | 相等（默认 `status=active`） | 【通过】500 行数据行 = meta.total 500（event 4ebf815c-3d6d-48ce-b6f6-4ef376706774） | [x] |
| 8.5 | 筛选一致性 | 分别用 `status=registered`、`checked_in`、`cancelled`、`all` 及 `q` 导出 | 每次行数 = 同参数名单 `meta.total` | 【通过】all 3/3、registered 1/1、checked_in 1/1、cancelled 1/1、q 1/1 | [x] |
| 8.6 | 签到列 | 已签到行 | 状态「已签到」、签到时间非空、签到人为实际操作者显示名 | 【通过】已签到行：已签到 / 21:03 / 实际操作组织者显示名 | [x] |
| 8.7 | 未签到列 | 未签到行 | 状态「已报名」、签到时间/签到人为空 | 【通过】未签到行：已报名 / 签到时间空 / 签到人空 | [x] |
| 8.8 | 公式注入防护 | 创建显示名以 `=`/`+`/`-`/`@` 开头的测试用户并导出 | 单元格前置 `'`，Excel 不执行公式 | 【通过】显示名 '=1+1，单元格前置单引号，Excel 不执行公式 | [x] |
| 8.9 | Excel 打开 | 用 Excel/WPS 直接打开 | 中文不乱码、列不串位 | 【未执行】无 Excel/WPS GUI；已验证 UTF-8 BOM 与 CSV 解析不乱码 | [ ] |
| 8.10 | 已取消活动导出 | 取消活动后导出 | 仍可只读导出；行数与名单一致 | 【通过】取消活动后仍可导出，1 行 = meta.total 1 | [x] |
| 8.11 | 导出审计 | 导出后查操作日志 | 有 `registration.export`，资源为活动 ID，含筛选范围 | 【通过】audit action=registration.export，resource=活动 ID，detail 含 q/rows/status | [x] |

---

## 9. 响应式与可用性（Docker 机 + 浏览器）

按 `docs/05 §2.4`：桌面 ≥1280、平板 768–1279、手机 <768；名单/签到页在手机宽度下
必须能完成筛选、分页、签到、导出。

| # | 检查项 | 方法 | 通过标准 | 证据 | 勾选 |
| --- | --- | --- | --- | --- | --- |
| 9.1 | 手机 375×812 登录/活动列表/详情 | DevTools 设备模拟 | 无横向遮挡；主要操作可点 | 【通过】375 登录/列表/详情/我的报名截图；scrollWidth=clientWidth=375 | [x] |
| 9.2 | 手机我的报名/取消 | 同上 | 列表可读，取消可完成 | 【通过】375 我的报名取消成功，toast 已取消报名；截图 375-my-registrations-cancel.png | [x] |
| 9.3 | 手机名单/签到 | 同上 | 筛选、分页、签到按钮可见可用 | 【通过】375 卡片签到按钮可见并实际签到成功，卡片显示已签到 | [x] |
| 9.4 | 手机导出 | 同上 | 导出按钮可见，下载成功 | 【通过】375 导出按钮可见，下载 CSV 240B 成功 | [x] |
| 9.5 | 平板 768×1024 名单/签到 | 同上 | 关键列可见，次要列横向滚动；签到可用 | 【通过】768 名单截图；签到/导出可见；无横向溢出；与 375 共用签到处理 | [x] |
| 9.6 | 桌面 1440×900 全页面 | 同上 | 布局正常，无溢出 | 【通过】1440 六个关键页截图，无横向溢出 | [x] |
| 9.7 | 菜单折叠/抽屉 | 手机宽度 | 导航可打开并跳转 | 【通过】375 菜单按钮打开抽屉并跳转 /manage/events | [x] |
| 9.8 | 长标题/长地点 | 创建超长文本活动 | 不破坏布局；详情可读 | 【通过】375/768 超长标题与地点，无横向溢出，标题可读 | [x] |
| 9.9 | 空状态/错误状态 | 无数据、403、404、网络错误 | 有明确提示，不白屏 | 【通过】空状态/403/404/网络错误均有明确提示，截图齐全 | [x] |
| 9.10 | 键盘与焦点 | Tab 走查登录/表单/对话框 | 可完成主流程，焦点可见 | 【通过】Tab：用户名→密码→提交；Enter 键盘完成登录 | [x] |

---

## 10. 备份、恢复与 RPO/RTO（Docker 机 + 异地备份）

| # | 检查项 | 命令 / 方法 | 通过标准 | 证据 | 勾选 |
| --- | --- | --- | --- | --- | --- |
| 10.1 | 手动备份 | `./deploy/backup/backup.sh` | 退出码 0；生成 `.dump` 与 `.sha256` | 【不适用】本地验证环境未配置备份/异地存储，未执行 | [ ] |
| 10.2 | 本地文件校验 | `ls -l "$DATA_ROOT/backup"`；`sha256sum -c event_registration_YYYYMMDD.dump.sha256` | 文件非空、权限 600、校验通过 | 【不适用】同上，未执行 | [ ] |
| 10.3 | dump 可读 | `docker compose exec -T postgres pg_restore --list < "$DATA_ROOT/backup/....dump" >/dev/null && echo OK` | `OK` | 【不适用】同上，未执行 | [ ] |
| 10.4 | 异地同步 | 查看备份日志；在 `BACKUP_REMOTE` 执行 `ls -l` + `sha256sum` | 远端存在、大小与 sha256 一致 | 【不适用】无 BACKUP_REMOTE，未执行 | [ ] |
| 10.5 | 保留策略 | `find "$DATA_ROOT/backup" -name '*.dump*' -mtime +14`；`systemctl list-timers` | 超期文件被清理；timer 已启用，02:30 执行 | 【不适用】未部署备份 timer，未执行 | [ ] |
| 10.6 | 自动调度 | `systemctl status event-registration-backup.timer`；等待一次定时执行 | `active (waiting)`；最近一次成功 | 【不适用】未部署备份 timer，未执行 | [ ] |
| 10.7 | 备份失败告警 | 在测试环境临时断开 `BACKUP_REMOTE` 或改错路径，执行备份 | 3 次重试后非零退出并触发 page；恢复配置后重跑成功 | 【不适用】无告警通道，未执行 | [ ] |
| 10.8 | 恢复演练（灾难恢复分支） | 取最近备份，按 `./deploy/backup/restore.sh <dump> --yes`；核对 revision；启动 | 恢复成功；`readyz` 200；冒烟通过 | 【不适用】未执行恢复演练（会覆盖本地库） | [ ] |
| 10.9 | 数据一致性 | 恢复前后统计用户/活动/报名/审计行数 | 与备份时点一致（允许备份后新增差异需说明） | 【不适用】未执行恢复演练 | [ ] |
| 10.10 | RTO 实测 | 从宣布维护到冒烟通过计时 | < 4 小时 | 【不适用】未执行恢复演练 | [ ] |
| 10.11 | RPO 验证 | 最近备份时间与当前时间差；备份频率 | ≤ 24 小时 | 【不适用】无定时备份，无法验证 RPO | [ ] |
| 10.12 | 版本回滚分支恢复 | 按 06 §6.2 版本回滚：先固定旧 tag，再恢复升级前备份，核对 `current` | `current` = 备份 revision；**未执行** `upgrade head` | 【不适用】无上一版本镜像/升级前备份，未执行 | [ ] |
| 10.13 | 恢复后授权 | 重跑 `post-migrate-grants.sql`；抽查 `app`/`ops` 权限 | 与 §3.7 一致 | 【不适用】未执行恢复演练 | [ ] |

> RPO/RTO 结论必须来自本次实测；仅配置了定时任务不能视为通过。
> 10.8–10.13 会覆盖数据库，**只在验收/预生产环境执行**；生产恢复必须走变更审批与维护窗口。

---

## 11. 监控、告警与 5xx（Docker 机 + 监控系统）

| # | 检查项 | 命令 / 方法 | 通过标准 | 证据 | 勾选 |
| --- | --- | --- | --- | --- | --- |
| 11.1 | `/readyz` 外部探测 | 监控系统配置每 60 秒探测 `https://<HOST>/readyz` | 已启用；连续 3 次失败告警 | 【不适用】本地无外部监控系统，未配置 | [ ] |
| 11.2 | 探测失败告警实测 | 测试环境 `docker compose stop api` 3 分钟 | 触发 page；恢复 api 后收到恢复通知 | 【不适用】未接入告警通道，未执行 | [ ] |
| 11.3 | 5xx 统计口径 | 核对日志统计任务：Nginx access log + API JSON，5 分钟窗口 | 与 06 §8.1 一致：≥0.5% warning、>1% page | 【不适用】未部署日志统计任务 | [ ] |
| 11.4 | 5xx 告警实测 | 测试环境停止 postgres 或注入 5xx 流量，观察 5 分钟窗口 | warning/page 按阈值触发；恢复后按规则恢复 | 【不适用】未接入告警通道，未执行 | [ ] |
| 11.5 | 5xx 阈值边界 | 用日志样本回放 0.49% / 0.5% / 1.0% / 1.01% | 恰 0.5% 为 warning；恰 1.0% 不 page；>1% page | 【不适用】未部署日志回放任务 | [ ] |
| 11.6 | 5xx 通过标准 | 上线后同一窗口统计 | < 0.5% 为通过；0.5%–1% warning；>1% page | 【不适用】无上线后统计窗口 | [ ] |
| 11.7 | 磁盘告警 | 宿主机监控核对 80%/90% 规则 | warning/page 与 06 §8.1 一致 | 【不适用】无宿主机监控 | [ ] |
| 11.8 | 备份失败告警 | 见 10.7 | 任一环节失败均 page | 【不适用】无备份告警 | [ ] |
| 11.9 | 登录 429 告警 | 规则：5 分钟 >20 次或超 7 天基线 3 倍 | 与实际日志联调触发一次测试告警 | 【不适用】无登录 429 告警规则 | [ ] |
| 11.10 | 证书临期告警 | 距到期 <30 天 | 告警可触发；接收人可达 | 【不适用】无证书临期告警 | [ ] |
| 11.11 | 告警接收人 | warning 群、page 电话/短信 | 值班组名单与渠道已确认；测试消息送达 | 【不适用】无值班告警通道 | [ ] |
| 11.12 | 日志字段 | 抽查 API JSON 日志 | 含 `ts/level/request_id/user_id/method/path/status/duration_ms/error_code` | 【通过】API JSON 日志含 ts/level/request_id/user_id/method/path/status/duration_ms/error_code | [x] |
| 11.13 | 日志与审计同 ID | 见 4.12 | 四值一致 | 【通过】见 4.12，响应头/Nginx/API/审计四值一致 | [x] |

> 禁止为验收在生产制造 5xx；11.2/11.4 只在验收/预生产环境执行，并先通知相关方。

---

## 12. 升级与回滚演练（Docker 机）

| # | 检查项 | 命令 / 方法 | 通过标准 | 证据 | 勾选 |
| --- | --- | --- | --- | --- | --- |
| 12.1 | 升级前备份 | 按 06 §7.1 执行即时备份 | 备份校验通过 | 【不适用】无升级前备份，未执行 | [ ] |
| 12.2 | 迁移升级 | 新 tag 的 migrate 镜像执行 `docker compose run --rm migrate` | 成功；`alembic current` = head | 【不适用】无新 tag 迁移演练 | [ ] |
| 12.3 | 升级冒烟 | `/healthz`、`/readyz`、登录、列表、报名、导出 | 全部通过 | 【不适用】无升级冒烟演练 | [ ] |
| 12.4 | 仅前端回滚 | `WEB_IMAGE_TAG=<上一版本>`；`docker compose up -d --no-deps web` | 页面恢复；api/数据库不动；冒烟通过 | 【不适用】无上一版本 web 镜像 | [ ] |
| 12.5 | 后端可回滚迁移 | 保持新 tag 停 api；新镜像 `alembic downgrade <上一 revision>`；再切旧 tag 启动 | 顺序正确；`current` = 上一 revision；冒烟通过 | 【不适用】无上一 revision，未执行 downgrade | [ ] |
| 12.6 | 完整版本回滚 | 停 api/web → 先固定旧 tag → 恢复升级前备份 → 旧镜像核对 `current` → 启动 | 未执行 `upgrade head`；数据与旧版本一致；冒烟通过 | 【不适用】未执行完整版本回滚 | [ ] |
| 12.7 | 回滚记录 | 记录原因、两个 tag、耗时、数据影响 | 四项齐全 | 【不适用】无回滚记录 | [ ] |
| 12.8 | 失败路径演练 | 模拟迁移失败/恢复失败 | 保持 api 停止并告警；按 06 §7.2 恢复 | 【不适用】未执行失败路径演练 | [ ] |
| 12.9 | 旧镜像可用性 | 上一版本镜像在仓库/本地可拉取 | `docker image inspect` 成功 | 【不适用】本地仅 1.0.0 镜像，无旧版本 | [ ] |

> 至少完成一次 12.6 完整演练；无法安全 downgrade 时必须走备份恢复分支，禁止先切旧 tag 再 downgrade。

---

## 13. 上线后 24 小时（生产）

| # | 检查项 | 方法 | 通过标准 | 证据 | 勾选 |
| --- | --- | --- | --- | --- | --- |
| 13.1 | 5xx 比例 | 监控/日志统计 | < 0.5%；无 >1%（5 分钟）page | 【未执行】无生产 24h 观测 | [ ] |
| 13.2 | 登录 429 | 监控 | 无异常增长；无账号误锁 | 【未执行】无生产 24h 观测 | [ ] |
| 13.3 | 审计日志 | 管理页/`ops` 查询 | 有真实登录与写操作；可按资源/请求 ID 定位 | 【未执行】无生产 24h 观测 | [ ] |
| 13.4 | 自动备份与异地同步 | `systemctl status`、备份日志、远端校验 | 按计划成功；无失败告警 | 【未执行】无生产备份任务 | [ ] |
| 13.5 | 告警可达 | 按 06 §8 验证接收人 | 测试告警已送达值班组 | 【未执行】无生产告警通道 | [ ] |
| 13.6 | 磁盘与日志 | `df -h`、日志轮转 | 磁盘 <80%；轮转正常 | 【未执行】无生产 24h 观测 | [ ] |
| 13.7 | 证书 | `echo \| openssl s_client -connect <HOST>:443 -servername <HOST> 2>/dev/null \| openssl x509 -noout -enddate` | 有效期 >30 天；证书链完整 | 【未执行】无生产证书监控 | [ ] |
| 13.8 | 用户反馈 | 组织者 1–2 人、参与者 3–5 人 | 形成问题清单 | 【未执行】未收集真实用户反馈 | [ ] |
| 13.9 | 未决问题 | 评审 | 进入下一迭代；未临时热改生产数据 | 【未执行】未进行上线后评审 | [ ] |
| 13.10 | 服务稳定性 | `docker compose ps`、重启次数 | 三个常驻服务无异常重启 | 【未执行】无生产 24h 运行数据 | [ ] |

---

## 14. 验收结论

| 章节 | 结果（通过/不通过/未执行） | 备注 |
| --- | --- | --- |
| 1 配置与密钥 | 不通过：1.1 权限 777、1.10 初始密码仍有效（均为本地环境/上线动作） | 其余 8 项通过 |
| 2 Compose 与健康 | 有条件通过：2.7 web 以 root 运行（本地 nginx 降级）；其余健康/端口/安全项通过 | 生产须 unprivileged 镜像 |
| 3 迁移与种子 | 通过：7/7 可执行项通过 | 3.3 复跑 COMMIT、3.5 `users+0, categories+0` |
| 4 冒烟与安全 | 不通过：4.16 初始密码未失效；其余 16/17 通过 | 4.1/4.3/4.4/4.5/4.6/4.12 本轮复验 |
| 5 E2E | **通过：3/3（10.4s）** | E2E-3 已修复复验 |
| 6 性能 | 未通过（不具备验收资格）：非基线机、数据 587/95/584；本地复测 P95 236.3/89.2ms 达标，但 6.x 不勾选 | 6.9/6.10 未执行 |
| 7 权限矩阵 | 通过：91/91 断言通过 | `permission-final-run.txt` |
| 8 CSV 导出 | 有条件通过：10/11；8.1 浏览器下载通过（API 直连仍旧格式）；8.9 未用 Excel 实测 | 见 final-acceptance §4 偏差 |
| 9 响应式 | 通过：13/13 可执行检查通过；三视口截图已于 22:0x 刷新 | 审计查询三视口可点 |
| 10 备份与恢复 | 未执行：本地无异地备份/恢复演练 | 生产/验收环境执行 |
| 11 监控与 5xx | 未执行：本地无监控/告警系统；11.12/11.13 日志项通过 | 生产执行 |
| 12 升级与回滚 | 未执行：无上一版本镜像/回滚演练 | 生产执行 |
| 13 上线后 24h | 未执行：无生产 24h 观测 | 上线后执行 |

> **FINAL-VERIFY 总计（156 行）：** 93 通过 / 7 仅本地参考 / 6 未通过 / 37 不适用 / 13 未执行；
> 可执行适用项严格通过率 **93/106 = 87.7%**（含本地参考 100/106 = 94.3%）。
> **正式上线验收结论：不通过**，阻断项见 §15 与 `docs-review/final-acceptance.md` §3。

## 15. 剩余未通过 / 未执行项与责任（FINAL-VERIFY）

### 15.1 未通过（6 项）

| # | 项 | 为什么现在做不了 | 需要在哪台机器 / 由谁做 |
| --- | --- | --- | --- |
| 1.1 | 生产 `.env` 权限 600 | 当前在 Windows `D:` 的 DrvFs 挂载（权限显示 777，无法保留 600） | 生产 Linux 原生盘；部署人 `chmod 600 .env` 后复核 |
| 1.10 / 4.16 | 初始管理员密码失效、移除 `ADMIN_INITIAL_PASSWORD` | 本地 E2E/验收脚本仍使用初始口令；改密属于上线操作，任务边界不允许改运行数据 | 生产 Docker 机；主人/运维按 §0.1 改密、移除变量、重建 api、验证 401 |
| 2.7 | web 容器非 root | 本地无法拉取 `nginxinc/nginx-unprivileged`，降级为官方 `nginx:1.27-alpine`（root） | 镜像源可达的生产/预生产环境；用提交形态 `frontend/Dockerfile` 构建并 `exec web id` 复核 uid=101 |
| 6.1 | 测试机规格≥4C/8G/100G/1Gbps | 本机 8C/19GiB，但**不是 docs/08 §3.2 认证基线机**，且无法证明网络规格 | 认证基线测试机；性能验收负责人执行并留档 |
| 6.2 | 数据规模 1800/4500/9000（含 1 场 500 人） | 当前库 587/95/584（约基线 3%–33%），造齐基线数据需重灌测试库 | 基线机/独立测试库；性能验收负责人按固定脚本预置 |

### 15.2 未执行（13 项）

| 组 | 项 | 原因 | 责任 / 环境 |
| --- | --- | --- | --- |
| §6 | 6.9 列表首屏 Performance trace | 未采集浏览器 trace | 基线机 + 前端/QA；20 条/页内网采集，目标 ≤1.5s |
| §6 | 6.10 500 人签到 ≤15 分钟 | 需活动当天多人多设备真实操作，本地无法替代 | 业务方组织者 + 运维；活动当天演练并记录 |
| §8 | 8.9 Excel/WPS 打开不乱码 | 验收机无 Excel/WPS GUI；已字节级验证 UTF-8 BOM | 主人/办公工作站；用 Excel/WPS 打开导出的 500 行 CSV |
| §13 | 13.1–13.10 上线后 24h（10 项） | 尚未上线，无生产观测窗口 | 上线后由运维与业务方按 docs/08 §6.2 执行 |

### 15.3 不适用（37 项）

- 2.11（禁止重启 WSL）、2.13/2.14（WSL 无生产防火墙/SSH）、3.8（未做恢复演练）、10.1–10.13（13 项）、11.1–11.11（11 项）、12.1–12.9（9 项）——
  均是“本地验证环境不具备生产设施”或“需在验收/预生产执行”的项；**不得因为标为不适用而视为通过**，上线前必须在对应环境转为通过或由批准人书面豁免。

---

签字：

- 执行人：__________ 日期：__________
- 复核人：__________ 日期：__________
- 批准人：__________ 日期：__________

---

## 附：执行说明与证据索引

本文件原为“无 Docker 预检”模板。2026-12-02 已由 QA-RUN 在本地 WSL2 + Docker 环境实际执行，证据如下：

- 总报告：`docs-review/qa-run.md`（第一轮）、`docs-review/final-acceptance.md`（FINAL-VERIFY 最终验收）
- E2E 全量输出：`e2e/qa-evidence/e2e-full-run.txt`（第一轮）、`e2e/qa-evidence/e2e-final-run.txt`（FINAL 3/3）；失败现场：`e2e/test-results/`
- 配置/健康/安全：`e2e/qa-evidence/ops-checks*.txt`、`ops-security.json`、`ops-final-run.txt`（FINAL 22/23）
- 权限矩阵：`e2e/qa-evidence/permission-matrix.json`（FINAL 91/91）、`permission-final-run.txt`
- 冒烟 6 项：`docs-review/final-smoke-evidence.json`
- CSV 专项：`e2e/qa-evidence/csv-export.json`、`csv-*.csv`
- 响应式：`e2e/screenshots/qa-run/`（三视口截图于 2026-12-02 22:0x 刷新）、`e2e/qa-evidence/mobile-actions.json`
- 性能：`e2e/k6-results/*.json`（历史）、`docs-review/perf-evidence/final-race-30vu.json`、`final-roster-500.json`（**均为非基线机，仅供参考**）

任何将本文件复选框预勾选、或用开发机数据冒充基线结果的做法，均视为验收无效。
