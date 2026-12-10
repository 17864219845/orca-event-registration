# E2E 与性能验收执行手册

本目录是 **独立于 `frontend/`** 的验收资产，只新增文件，不修改现有前后端代码：

- `tests/`：3 条 Playwright 主流程（E2E-1/2/3）；
- `perf/`：k6 脚本（30 并发抢名额、500 人名单分页）；
- `docs-review/acceptance-checklist.md`：上线检查单（另见仓库根）。

> 前端目前使用 `data-test` 与稳定文案，**没有 `data-testid`**。本工程只使用现有 DOM，
> 缺失选择器的建议见文末「选择器清单」，未改动 `frontend/`。

---

## 1. 前置条件

| 项 | 要求 |
| --- | --- |
| 操作系统 | Linux/macOS，或 Windows + Git Bash（webServer 通过 `bash` 启动） |
| Node.js | ≥ 20（本机预检为 v24.16.0） |
| 浏览器 | `npx playwright install chromium` |
| Docker | Docker Engine + Compose v2（默认模式需要） |
| k6 | 仅性能验收需要，建议 v0.50+ |
| 仓库根 `.env` | 按 `.env.example` 配置；`${DATA_ROOT}/certs/` 下需有 `fullchain.pem`、`privkey.pem` |
| 证书权限 | 证书属主 `101:101`，见 `deploy/certs/README.md` |

首次使用：

```bash
cd e2e
cp .env.example .env
# 编辑 .env：至少填写 E2E_ADMIN_PASSWORD（若根 .env 的 ADMIN_INITIAL_PASSWORD 就是当前密码，可留空）
npm install
npx playwright install chromium
```

`npm install` 需要访问 npm registry。网络受限时可使用组织内镜像；本机已用 npm 缓存
完成离线安装（见 §7），但**换机器仍需可用的 registry 或预置缓存**。

`.env.example` 默认写 `BASE_URL=https://localhost`，因为 compose 的 80 端口只会 301 到
443；直接使用 HTTPS 可减少一次跳转。代码内默认值仍是 `http://localhost`，会跟随跳转。

---

## 2. 三种运行方式

### 方式 A：一条命令启动 compose + 跑 E2E（推荐）

仓库根 `.env` 与证书就绪后：

```bash
cd e2e
npx playwright test
```

`playwright.config.ts` 的 `webServer` 会执行 `scripts/up-stack.sh`：

1. `docker compose up -d --wait postgres`；
2. `docker compose --profile ops run --rm --no-deps migrate`；
3. `docker compose --profile ops run --rm --no-deps seed`（幂等，不重置管理员密码）；
4. 前台 `docker compose up api web`，等待 `BASE_URL/healthz`。

脚本只要求 `.env` 中有 `ADMIN_INITIAL_PASSWORD` 才能首次建管理员；若缺失会打印提示，
由 seed 在管理员已存在时跳过。global-setup 仍需要可登录的管理员密码。

测试结束后脚本停止 `api`/`web`，保留 `postgres`。彻底清理：

```bash
cd .. && docker compose down
```

### 方式 B：已有环境，不再启动/迁移

```bash
cd e2e
E2E_NO_SERVER=1 BASE_URL=https://localhost npx playwright test
```

若环境没有 HTTPS（例如自建网关只开 HTTP:80），把 `BASE_URL` 改回 `http://host:port`；
测试会跟随 301，且已对默认 80/443 场景同时注入 http/https 两套 localStorage。

适合 CI 或已按 `docs/06 §4` 完成初始化的环境。此时 **不会** 自动执行 migrate/seed。

### 方式 C：本地开发（Vite + 本机后端）

```bash
# 前端 npm run dev（5173，代理 /api → 8000）、后端 uvicorn 已启动
cd e2e
E2E_NO_SERVER=1 \
BASE_URL=http://localhost:5173 \
E2E_SKIP_HEALTHCHECK=1 \
E2E_ADMIN_PASSWORD=... \
npx playwright test
```

开发模式没有 `/readyz`，必须设置 `E2E_SKIP_HEALTHCHECK=1`。

---

## 3. 环境变量

| 变量 | 默认 | 说明 |
| --- | --- | --- |
| `BASE_URL` | `http://localhost`（`.env.example` 建议 `https://localhost`） | 站点入口。compose 默认 80→8080 会 301 到 HTTPS，测试自动忽略自签证书错误 |
| `E2E_NO_SERVER` | 空 | `1` = 不启动内置 webServer |
| `E2E_REUSE_SERVER` | 空 | `1` = 允许复用已运行服务（Playwright `reuseExistingServer`） |
| `E2E_HEALTH_URL` | `${BASE_URL}/healthz` | webServer 就绪探测地址 |
| `E2E_READY_URL` | `${BASE_URL}/readyz` | global-setup 数据库就绪探测 |
| `E2E_SKIP_HEALTHCHECK` | 空 | `1` = 跳过 `/readyz`（开发模式） |
| `E2E_SKIP_SETUP` | 空 | `1` = 跳过账号初始化，复用 `.state/accounts.json` |
| `E2E_ADMIN_USER` | `admin` | 管理员用户名；也会回退读取根 `.env` 的 `ADMIN_USERNAME` |
| `E2E_ADMIN_PASSWORD` | 根 `.env` 的 `ADMIN_INITIAL_PASSWORD` | 管理员密码；上线后改过密码必须显式设置 |
| `E2E_ACCOUNT_PASSWORD` | 同管理员密码 | 组织者/参与者测试账号密码（≥ 8 位） |
| `E2E_ORGANIZER_USER` | `e2e_organizer` | 组织者测试账号 |
| `E2E_PARTICIPANT_USER` | `e2e_participant` | 参与者甲 |
| `E2E_PARTICIPANT2_USER` | `e2e_participant2` | 参与者乙（E2E-2 未签到行） |
| `E2E_API_PREFIX` | `/api/v1` | 后端前缀 |

变量优先级：**进程环境 > `e2e/.env` > 仓库根 `.env`**。`e2e/.env` 不提交。

### 账号与登录限流

- `global-setup.ts` 用管理员接口 **幂等创建**组织者与两名参与者，并把 token 写入
  `e2e/.state/accounts.json`（已 gitignore）。
- 除 E2E-1 的管理员真实 UI 登录外，其余页面通过注入 localStorage token 进入，
  避免触发「同用户名+IP 5 次/分钟」的登录限流。
- 账号已存在但密码不一致时，global-setup 会明确报错。处理方式：
  1. 把 `E2E_ACCOUNT_PASSWORD` 改成该账号当前密码；或
  2. 换一组 `E2E_ORGANIZER_USER` / `E2E_PARTICIPANT_USER` / `E2E_PARTICIPANT2_USER`。
- 测试数据全部带唯一后缀（时间戳+随机串），重复运行不会冲突，也不做清理。

---

## 4. 用例清单

| 用例 | 文件 | 覆盖 |
| --- | --- | --- |
| E2E-1 | `tests/flow-a-registration.spec.ts` | 管理员 UI 登录 → 新建分类 → 新建活动 → 发布 → 参与者从列表进详情报名 → 我的报名可见；名额 1/5 |
| E2E-2 | `tests/flow-b-roster.spec.ts` | 组织者打开名单 → UI 签到 → 统计卡更新（签到 0→1、签到率 50%）→ 导出 CSV（7 列、行数 = `meta.total`、签到人正确） |
| E2E-3 | `tests/flow-c-cancellation.spec.ts` | 报名→取消→重报复用同一 ID；活动取消后参与者列表不可见、我的报名/详情可见原因；参与者访问管理页与审计 API 均 403；管理员审计页按资源 ID 查到「取消活动」「取消报名」 |

查看用例列表（不启动服务、不执行）：

```bash
cd e2e && npx playwright test --list
```

预期列出 3 条测试。

### 数据准备边界

- E2E-1 全部通过 UI 造数，验证真实用户路径。
- E2E-2/3 用 API 创建活动与报名，UI 只验证被测动作（签到、导出、取消后的可见性、审计），
  降低 UI 造数失败面；API 客户端在 `support/api.ts`。
- 导出断言读取浏览器下载文件，不调用后端导出接口，确保验证的是用户实际拿到的 CSV。

### 常见执行注意事项

- **日期选择器**：Element Plus 日期输入通过“键入 `YYYY-MM-DD HH:mm` + Enter”赋值，
  助手函数在值未提交时补按 Tab。若未来组件改为只读，需要前端补选择器或改用面板点击。
- **下载**：导出按钮触发 axios blob + `<a download>`，Playwright 通过 `download` 事件读取。
  若浏览器策略拦截下载，测试会明确报错。
- **登录 429**：短时间反复手工运行可能触发限流；等待 60 秒，或使用不同测试账号。
- **自签证书**：配置已设置 `ignoreHTTPSErrors: true`；若 `BASE_URL` 是自定义 HTTPS 端口，
  请写全 `https://host:port`（HTTP 301 不会保留自定义端口）。

---

## 5. k6 性能验收

> 性能结论必须来自 `docs/08 §3.2` 规格的测试机（4 vCPU / 8 GB / 100 GB SSD / 1 Gbps 内网），
> 不能用开发机数据代替。两个脚本都会写入真实数据，**只对专用压测环境执行**。
>
> 本地 compose 使用自签证书时，k6 默认会拒绝 TLS。测试环境请在命令前加
> `K6_INSECURE_SKIP_TLS_VERIFY=true`；生产有效证书不要设置该变量。

### 5.1 30 并发抢最后 1 个名额

准备：

1. 用管理员创建一个 **已发布、报名开放、容量=1、当前 0 条报名** 的活动；
2. 记录 `EVENT_ID`；
3. 准备 30 个不同参与者账号，或用脚本自动创建。

```bash
cd e2e
K6_INSECURE_SKIP_TLS_VERIFY=true \
BASE_URL=https://localhost \
EVENT_ID=<活动UUID> \
K6_ADMIN_PASSWORD=<管理员密码> \
K6_USER_PASSWORD=<压测账号密码，≥8位> \
k6 run perf/register-race-30vu.js
```

如果已有 30 个账号：

```bash
K6_USERS="race01:pass...,race02:pass...,..." k6 run ...
```

通过标准：

- `registration_success` = 1（或 `K6_EXPECTED_REMAINING`）；
- `registration_full` = 29（30 - 剩余名额）；
- `registration_unexpected` = 0；
- `http_req_failed` < 1%（409 属于业务预期，不计为失败）；
- 报名接口 P95 ≤ 300 ms；
- teardown 中 `active_count <= capacity` 且剩余名额耗尽。

### 5.2 500 人名单分页

准备：

1. 创建 **已发布、报名开放、容量 ≥ 500** 的专用活动；
2. 记录 `EVENT_ID`；
3. 用 `K6_SEED_ROSTER=1` 自动创建 500 个账号并报名（首次约需数分钟），
   或确保活动已有 500 条有效报名。

```bash
cd e2e
K6_INSECURE_SKIP_TLS_VERIFY=true \
BASE_URL=https://localhost \
EVENT_ID=<活动UUID> \
K6_ADMIN_PASSWORD=<管理员密码> \
K6_SEED_ROSTER=1 \
K6_ROSTER_PASSWORD=<压测账号密码，≥8位> \
K6_EXPECTED_ROWS=500 \
K6_PAGE_SIZE=50 \
k6 run perf/roster-500-pagination.js
```

通过标准：

- 名单 `meta.total` = 500（或 `K6_EXPECTED_ROWS`）；
- 每页行数符合分页规则，行字段完整；
- 名单接口 P95 ≤ 300 ms；
- 错误率 < 1%；
- teardown 中 `meta.total == active_count`，且 `active_count <= capacity`。

### 5.3 导出与首屏（人工/脚本辅助）

k6 脚本不测导出（导出限流 5 次/分钟，压测会失真），按检查单执行：

```bash
# 500 行导出：生成并开始下载 ≤ 3s；行数 = 名单 meta.total；7 列；UTF-8 BOM
time curl -k -H "Authorization: Bearer <token>" \
  "https://localhost/api/v1/events/<EVENT_ID>/registrations/export?status=active" \
  -o /tmp/roster.csv
wc -l /tmp/roster.csv
```

首屏 ≤ 1.5s 用浏览器 Performance 面板或 Playwright trace 记录，20 条/页、内网环境。

### 5.4 结果留档

- 脚本默认在 `e2e/` 下生成 `k6-register-race-summary.json`、`k6-roster-500-summary.json`；
- 把 JSON、测试机规格、数据规模、执行时间写入验收记录，附在检查单证据列；
- 未实际执行的项必须保持未勾选，不得用开发机结果代替。

---

## 6. 选择器清单（只记录，不修改前端）

现有可复用定位：

| 页面 | 现有 `data-test` / 稳定文案 |
| --- | --- |
| 登录 | 占位符 `请输入用户名` / `请输入密码`，按钮 `.login-submit` |
| 分类管理 | 按钮「新建分类」，抽屉标签「名称/说明/排序值/启用」，按钮「保存」 |
| 活动编辑 | 占位符「请输入活动标题/活动地点/可选，最多 5000 字/选择开始时间…」，`data-test="save-event"` |
| 活动管理 | `data-test="event-manage-table"`、`status-tab-*`，按钮「发布/确认发布」 |
| 活动列表 | `data-test="event-card"`、`event-grid`，按钮「查看详情」 |
| 活动详情 | `data-test="event-detail"`、`register-button`、`cancel-button`、`capacity-bar` |
| 名单/签到 | `registration-table`、`check-in-button`、`registration-stats`、`export-button`、`.export-scope` |
| 我的报名 | `my-registrations-table`、`cancel-registration` |
| 操作日志 | `audit-table`、`audit-action-filter`，占位符「资源 ID」，按钮「查询」 |
| 403 | `data-test="forbidden-state"` |

建议后续补充的 `data-testid`（本任务未改前端）：

- 登录：`login-username`、`login-password`、`login-submit`；
- 分类：`category-create`、`category-drawer`、`category-name`、`category-save`；
- 活动表单：`event-title`、`event-category`、`event-start-at`、`event-end-at`、
  `event-location`、`event-deadline`、`event-capacity`（日期选择器最好同时暴露 input 与面板）；
- 活动管理：`event-row-{id}`、`event-publish`、`publish-confirm`；
- 活动卡片/详情：`event-card-{id}`、`event-register`、`register-confirm`；
- 名单：`registration-row-{id}`、`stat-checked-in`、`export-scope`；
- 我的报名：`my-registration-row-{id}`、`my-registration-cancel`；
- 审计：`audit-resource-id`、`audit-query`、`audit-row-{id}`。

> 动态 `{id}` 选择器可让断言不再依赖文案与表格列顺序。

---

## 7. 本机（无 Docker）能做什么、不能做什么

本机环境：Windows 10，Node v24.16.0 / npm 11.13.0；**没有 Docker、PostgreSQL、k6**。
因此本任务只交付脚本与清单，未执行真实 E2E/性能/备份演练。

| 项 | 本机状态 |
| --- | --- |
| `npm install` / `npx playwright test --list` | 见下方“静态自检结果”；能列出用例不代表能跑通 |
| 浏览器安装 | ms-playwright 目录已有 chromium，但版本需与 `@playwright/test` 匹配；跑测前执行 `npx playwright install chromium` |
| compose 启动、migrate/seed | **不可执行**（无 Docker） |
| 3 条 E2E | **不可执行**（无 PostgreSQL/后端） |
| k6 压测 | **不可执行**（无 k6，也无 4 vCPU 基线测试机） |
| CSV 下载、日期选择器、响应式 | **不可执行**，需真实浏览器 + 后端 |
| 备份/恢复、RPO/RTO | **不可执行**，需 Docker 与备份远端 |
| `/readyz`、TLS、5xx 告警、限流 | **不可执行**，需 compose 环境 |
| 静态语法检查 | 已执行：见下 |

### 静态自检结果

（本节由交付时实际命令生成，见最终报告；未执行的项不会标记通过。）

执行日期：2026-12-02。以下为真实输出（仅静态/本机检查，不含任何 E2E 或压测结果）：

```text
$ npm ci --offline --no-audit --no-fund
added 6 packages in 1s

$ npm install --offline --no-audit --no-fund
added 6 packages in 2s

$ npx playwright --version
Version 1.65.1

$ npx playwright test --list
Listing tests:
  [chromium] › flow-a-registration.spec.ts:22:1 › E2E-1 管理员创建分类与活动、发布后参与者报名并在我的报名可见
  [chromium] › flow-b-roster.spec.ts:22:1 › E2E-2 组织者签到后统计更新且导出 CSV 行列正确
  [chromium] › flow-c-cancellation.spec.ts:19:1 › E2E-3 活动取消的可见性、权限与审计记录
Total: 3 tests in 3 files

$ npx tsc --noEmit
(exit 0)

$ for f in perf/lib/summary.js perf/register-race-30vu.js perf/roster-500-pagination.js; do node --check "$f"; done
OK perf/lib/summary.js
OK perf/register-race-30vu.js
OK perf/roster-500-pagination.js

$ bash -n e2e/scripts/up-stack.sh
bash_syntax_ok

$ 浏览器可用性
npx playwright install chromium --dry-run → 期望 chromium-1255
chromium.launch() → chromium_launch_ok 159.0.8154.6

$ command -v docker / k6 / psql
docker_missing
k6_missing
psql_missing
```

结论：

- 依赖安装、TypeScript 类型检查、3 条用例收集、k6 脚本语法、启动脚本语法、Chromium
  启动均通过；
- **未执行**任何真实 E2E、k6、compose、备份恢复或告警测试；
- `npx playwright test --list` 成功只证明用例可被收集，不证明页面与后端交互正确。

---

## 8. 故障排查

| 现象 | 排查 |
| --- | --- |
| `/readyz` 非 200 | `docker compose ps`；`docker compose logs api postgres`；确认 migrate/seed 已执行 |
| global-setup 管理员登录 401 | `E2E_ADMIN_PASSWORD` 与当前密码不一致；上线后改过密码需显式设置 |
| 测试账号登录失败 | 账号已存在但密码不同；改 `E2E_ACCOUNT_PASSWORD` 或换用户名 |
| 429 RATE_LIMITED | 登录限流 5 次/分钟；等待 60 秒或换账号 |
| 浏览器证书错误 | 确认配置的 `ignoreHTTPSErrors` 未被覆盖；`BASE_URL` 协议/端口正确 |
| 日期未提交 | 检查 Element Plus 是否改为只读；按选择器清单补 testid |
| 导出无 download 事件 | 检查浏览器下载策略；确认后端返回 `text/csv` 且未被代理缓冲 |
| k6 预检 remaining 不符 | 压测活动被其他请求改动；重建容量=1 的专用活动后重跑 |
| k6 500 人造数超时 | 提高 `setupTimeout` 或预先造数；确认活动容量 ≥ 500、报名未截止 |
| `npm install` 网络失败 | 配置 registry 镜像/代理；或使用带缓存的机器 |

---

## 9. 与验收文档的对应

- `docs/08-实施路线与验收.md`：T-26、§3.1 E2E、§3.2 性能基线、§6.1/6.2 上线检查单；
- `docs/06-部署与运维.md`：§4 初始化、§5 Nginx/HTTPS、§6 备份恢复、§8 告警、§9 安全；
- `docs/03-后端与API.md`：权限矩阵、导出 7 列、审计筛选；
- `docs-review/decisions.md`：D2 导出、D5 取消可见性、D6 结束/签到、D7 取消不改报名、D10 30/500 上限、D16 5xx 阈值。

逐项可勾选的执行表见 `../docs-review/acceptance-checklist.md`。
