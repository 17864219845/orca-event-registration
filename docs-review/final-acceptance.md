# 最终验收报告（FINAL-VERIFY）

> 任务：`task_0aa3af844b95` / dispatch `ctx_28f5f0d2d060`
> 执行人：FINAL-VERIFY（自动化）
> 日期：2026-12-02 22:00–22:10（Asia/Shanghai）
> 环境：WSL2 Ubuntu 26.04 + Docker 29.9.0 / Compose v5.6；`https://localhost`（自签证书）；
> 拓扑 `web`(nginx) → `api`(uvicorn) → `postgres`；主机 8 vCPU / 19 GiB / D: SSD（**非 docs/08 §3.2 基线机**）。
> 代码：`05c1415` + 工作区未提交的 `backend/`、`frontend/`、`deploy/`、`e2e/`、`.github/`、`docker-compose.yml`。
> 边界：本轮只改 `docs-review/` 与 `e2e/` 测试产物（含 1 处截图脚本度量修正），未改 `backend/`、`frontend/`、`deploy/`、`docker-compose.yml`、`docs/`；未重启 WSL、未 `down -v`、未做 git 提交/切换。

---

## 1. 总结论

**本地功能与安全验证通过；正式上线验收不通过。**

- 主链路、权限、E2E、CSV、响应式全部通过；后端 198、前端 81、权限 91/91、E2E 3/3、冒烟 6/6。
- 修复后的名单分页 P95 从 331.7/350.9 ms 降至 **89.2 ms**，30 并发报名 P95 **236.3 ms**，均 ≤300 ms。
- 但 M4 的硬门禁仍未满足：初始管理员密码/部署基线未在生产整改，异地备份与恢复演练未执行，
  监控告警未接入，性能未在认证基线机/基线数据上复跑。**当前不能签署上线。**

---

## 2. M0–M4 退出标准逐条比对

依据 `docs/08-实施路线与验收.md` §1；证据均为本轮或本轮可复核的当前栈结果。

### M0 工程骨架与基础设施 —— **部分通过**

| 退出标准 | 结论 | 证据 |
| --- | --- | --- |
| `docker compose up -d` 后 3 个常驻服务 healthy | **通过** | `docker compose ps`：api Up 17m healthy、postgres Up 2h healthy、web Up 2h healthy |
| `/healthz`、`/readyz` 均 200 | **通过** | `GET https://localhost/healthz` → 200 `{"status":"ok"}`；`/readyz` → 200 `{"status":"ok","checks":{"db":"ok"}}` |
| `migrate`/`seed` 正常退出 | **通过** | `migrate alembic current` → `0001_initial (head)`；seed 复跑 → `users+0, categories+0`（幂等，密码未重置） |
| `alembic current` 等于 head | **通过** | 当前输出 `0001_initial (head)`，`alembic heads` 仅一行 |
| CI 的 backend/frontend 均绿 | **部分通过** | `.github/workflows/backend.yml`、`frontend.yml` 存在；本地执行同款命令全绿（ruff/mypy/198 pytest；lint/81 vitest/build）。**没有 CI 运行记录**，且代码尚未提交，无法证明远端流水线已绿 |
| 审计表与 `audit.record` 钩子骨架就绪 | **通过** | `audit_logs` 表存在；`auth.login`、`event.create`、`registration.check_in` 等均有记录（本轮冒烟审计 5 类动作齐全） |

### M1 认证与基础数据 —— **通过**

| 退出标准 | 结论 | 证据 |
| --- | --- | --- |
| 三种角色可登录 | **通过** | admin / e2e_organizer / e2e_participant 均登录 200（E2E global-setup、权限矩阵） |
| 认证、用户、分类权限用例全过 | **通过** | 权限矩阵 **91/91**（含 §7.1–7.5）；后端 198 测试含越权路径 |
| 分类 CRUD 与「被引用不可删」 | **通过** | 后端 pytest 198/198；E2E-1 UI 创建分类；分类删除冲突由接口测试覆盖 |
| `/auth/me` 恢复登录态 | **通过** | 前端 `tests/router/guards.spec.ts` 6/6；E2E 登录后刷新路由可用 |
| 登录成功与用户/分类写操作有审计 | **通过** | 审计查询实测 `auth.login`、`user.create`、`category.create`；4.12 request_id 四值一致 |

### M2 活动生命周期 —— **通过**

| 退出标准 | 结论 | 证据 |
| --- | --- | --- |
| 状态机合法流转通过、非法流转 409 | **通过** | pytest 198/198（状态机/`EVENT_STATUS_INVALID`）；E2E-1 发布成功；E2E-3 取消成功 |
| 发布后修改时间/地点返回 409 | **通过** | 后端接口测试覆盖 `EVENT_FIELD_LOCKED`（198/198） |
| 列表筛选分页正确 | **通过** | E2E-1/3 搜索与列表断言；k6 名单 500 行分页 17650/17650 checks |
| 活动模块权限用例全过 | **通过** | 权限矩阵 §7.6–7.12 全通过（91/91） |
| 活动写操作均有审计 | **通过** | 审计实测 `event.create`、`event.publish`、`event.cancel` |

### M3 报名、名单与导出 —— **部分通过**

| 退出标准 | 结论 | 证据 |
| --- | --- | --- |
| 30 并发抢最后 1 个名额不超卖 | **通过**（本地行为） | k6：success 1 / full 29 / unexpected 0 / 5xx 0；`final capacity=1 active=1 remaining=0` |
| 重复报名 409 | **通过** | deploy-verify 冒烟 409 `REGISTRATION_DUPLICATED`；后端测试覆盖 |
| 本人报名记录可分页筛选 | **通过** | E2E-1/3 + 后端测试；我的报名页 81 单测覆盖 |
| 导出 CSV 行数 = 名单条数 | **通过** | 500 行导出 500 条 = `meta.total`；E2E-2 行数=2 |
| Excel 打开不乱码 | **部分通过** | UTF-8 BOM `efbbbf`、7 列表头、中文可解析；**未用 Excel/WPS GUI 实测（8.9 未执行）** |
| 名单/签到页 ≥375px、≥768px 可用 | **通过** | 响应式 13/13；375 卡片签到、导出、取消实际成功；三视口截图 22:0x 刷新 |
| 报名/签到/导出写操作均有审计 | **通过** | 按资源 ID 实测：`registration.create`/`check_in`（resource=报名 ID）、`registration.export`（resource=活动 ID） |

### M4 审计、部署与上线 —— **未通过（正式验收）**

| 退出标准 | 结论 | 证据 |
| --- | --- | --- |
| 上线检查单全绿 | **未通过** | 156 行：93 通过 / 7 仅本地参考 / **6 未通过** / 37 不适用 / 13 未执行；严格通过率 87.7% |
| 自动异地备份可恢复（RPO 24h / RTO 4h 演练） | **未执行** | 本地无 `BACKUP_REMOTE`、备份 timer、恢复窗口；§10 全部未执行 |
| E2E 三条主流程通过 | **通过** | `3 passed (10.4s)`；E2E-1 5.7s / E2E-2 1.1s / E2E-3 2.5s |
| 性能验收达标（30 并发 / 500 行，基线机） | **部分通过** | 本地 30 并发 P95 236.3 ms、500 行 P95 89.2 ms（≤300 ms）；**非认证基线机、数据仅 587/95/584**，不能签收 |
| P0 功能全部可验收 | **通过** | 冒烟 6/6；E2E 3/3；权限 91/91；审计、导出、签到均可用 |

---

## 3. 上线前必须由主人/运维完成的事项（上线前 10 项 + 后续/演练 2 项）

> 标 **阻断** 的 8 项未完成前不得对外开放服务；第 11 项为上线后 24h 观测，第 12 项为活动当天演练。

| # | 事项 | 阻断 | 在哪台机器 / 由谁 |
| --- | --- | --- | --- |
| 1 | 首次登录修改 admin 密码 → 删除/置空 `ADMIN_INITIAL_PASSWORD` → `up -d --force-recreate api` → 验证初始口令 401、新密码 200（D-QA-03 / 检查单 §0.1、1.10、4.16） | **阻断** | 生产 Docker 机；主人/运维 |
| 2 | 生产 `.env` 权限 `600`，属主为部署用户；复核 `SECRET_KEY` 为随机长值（检查单 1.1） | **阻断** | 生产 Linux 原生盘；运维 |
| 3 | 生产 `web` 使用 `nginxinc/nginx-unprivileged`（UID 101），用提交形态 `frontend/Dockerfile`（Node 20 + lockfile）与 `backend/Dockerfile` 重新构建；`exec web id` 复核 uid=101（D-QA-04 / 2.7） | **阻断** | 镜像源可达的预生产/生产；运维/构建负责人 |
| 4 | 替换自签证书为正式 CA 证书（域名/SAN/链完整），验证 HTTP 301、HSTS/安全头、证书有效期 >30 天并接入临期告警 | **阻断** | 生产；运维 |
| 5 | 在认证基线机（≥4C/8G/100G SSD/1Gbps 内网）按基线数据（1800 用户/4500 活动/9000 报名/1 场 500 人）重跑：30 并发不超卖、500 行分页、500 行导出、列表首屏；保留 cold/warm 记录（D-QA-05 / §6.1–6.9） | **阻断** | 认证基线测试机；性能验收负责人 |
| 6 | 自动每日备份 + 异地同步 + 失败告警；执行一次完整恢复演练，实测 RPO≤24h、RTO<4h，`pg_restore --list` 与恢复后冒烟通过（§10） | **阻断** | 生产/验收环境 + 异地存储；运维 |
| 7 | 接入 `/readyz` 外部探测（60s，连续 3 次失败告警）、5xx（≥0.5% warning / >1% page）、磁盘 80%/90%、登录 429、证书临期、备份失败告警；值班接收人实测可达（§11） | **阻断** | 生产监控系统；运维 |
| 8 | 准备上一版本镜像 tag，完成升级与完整回滚（12.6）演练并记录原因/tag/耗时/数据影响（§12） | 建议阻断 | 预生产/生产；发布负责人 |
| 9 | 用提交形态 `docker-compose.yml` 从零部署一次（当前本地为 `docker-compose.local.yml` 降级：web 挂载 dist、官方 nginx root） | **阻断** | 预生产；运维 |
| 10 | 用 Excel/WPS 打开 500 行导出 CSV，确认中文不乱码、列不串位（8.9） | 建议 | 办公工作站；主人/业务方 |
| 11 | 上线后 24 小时观测 5xx、429、审计、备份、告警可达、磁盘/日志、证书与用户反馈（§13） | 上线后 | 生产；运维 + 业务方 |
| 12 | 500 人签到实战演练（多人多设备，≤15 分钟）（6.10） | 建议 | 活动当天；组织者 + 运维 |

> 另：产品代码尚未入库（见 §5），上线前必须完成首次代码提交、打 tag 并确认 CI 绿。

---

## 4. 量化指标表

| 指标 | 结果 | 证据 |
| --- | --- | --- |
| 契约端点 | **31**（业务 29 + `/healthz`/`/readyz` 2）；实现 **32**（多 1 个文档外扩展 `GET /audit-logs/{log_id}`） | `docs/03` §5、`app/api/v1/*` 路由枚举 |
| 后端测试 | **198 passed / 0 failed**（57 source files mypy 无问题，ruff 全过） | `uv run pytest -q` 退出码 0；collect 汇总 198 |
| 前端测试 | **81 passed / 17 files**；lint 0 error；build 成功（dist 39 文件，22:02 重建） | `npm run lint && npm run test && npm run build` |
| E2E | **3 / 3 passed（10.4s）** | `e2e/qa-evidence/e2e-final-run.txt` |
| 权限矩阵 | **91 / 91 passed** | `e2e/qa-evidence/permission-final-run.txt`、`permission-matrix.json` |
| 冒烟 6 项 | **6 / 6**（登录、创建+发布、报名、签到、导出、审计） | `docs-review/final-smoke-evidence.json` |
| 30 并发报名 P95 | **236.3 ms**（waiting 222.1 ms；success 1 / 409×29 / unexpected 0 / 错误率 0%） | `docs-review/perf-evidence/final-race-30vu.json` |
| 500 行名单分页 P95 | **89.2 ms**（waiting 88.3 ms；2527 请求；checks 17650/17650；0% 错误） | `docs-review/perf-evidence/final-roster-500.json` |
| 500 行导出 | TTFB **41–43 ms**，total 133–147 ms，50,256 B | WSL `curl -w` 3 轮 |
| 栈健康 | 三服务 healthy；healthz 200；readyz db=ok；HTTP→HTTPS 301 | `docker compose ps`、curl |
| 检查单通过率 | **93/106 = 87.7%**（严格）；**100/106 = 94.3%**（含 7 项仅本地参考）；本地功能面 90/94 = 95.7% | `docs-review/acceptance-checklist.md` §0.2/§14 |

> 性能数据均来自**非基线机**（8C/19GiB，数据 587/95/584）；按 docs/08 F4 与检查单 §6 注记，
> 只能证明实现不再超标，**不能替代正式性能验收**。

---

## 5. 已知偏差与文档待同步项

| # | 偏差 | 影响 | 建议 |
| --- | --- | --- | --- |
| 1 | **导出文件名口径不一致**：`docs/03` §6.10 示例与后端 `Content-Disposition` 仍为 `event-<id8>-registrations-<date>.csv`；浏览器下载层已覆盖为 `event-<id8>-<净化标题>-<状态>-<YYYYMMDD>.csv` | 网页用户符合检查单 8.1；API 直连客户端仍拿到旧名 | 文档负责人同步 §6.10；若要求 API 直连一致，后续改 `_export_filename` 并重建 api |
| 2 | **文档外端点**：实现含 `GET /audit-logs/{log_id}`（admin，200/403/404，已有测试），`docs/03` 未列 | 契约计数差 1（31 文档 vs 32 实现）；向后兼容 | 在 `docs/03` 补录或后续移除；保留需标注扩展 |
| 3 | 本地 web 为官方 `nginx:1.27-alpine`（root）+ 挂载 `frontend/dist`；未走 `frontend/Dockerfile`（`node:20-alpine` / `nginx-unprivileged` 拉取失败） | 非 root 与前端容器构建路径未被真实验证 | 上线前按 §3#3/#9 用提交形态构建 |
| 4 | `.env` 权限 777（DrvFs）、`DATA_ROOT=/tmp`（tmpfs） | 本地环境限制；WSL 重启会丢库/证书 | 生产 Linux 原生盘 600；本地勿重启 |
| 5 | `/docs`、`/redoc`、`/openapi.json` 返回 SPA `index.html` 200，而非 404 | 无 schema 泄露；严格判据下非 404 | 如验收要求严格 404，可在 Nginx 显式返回 404 |
| 6 | `HEAD` 请求返回 405（方法白名单不含 HEAD） | 若外部监控默认 HEAD 会误报 | 监控使用 GET，或评估放行 HEAD |
| 7 | Nginx `gzip_types` 含 `text/html` 产生 duplicate MIME 警告 | 不影响运行 | 清理配置（可选） |
| 8 | 前端主包 `index-*.js` 1,298.69 kB（gzip 421.73 kB），Vite 提示 >500 kB | 首屏体积偏大 | 后续按路由/依赖 manualChunks 拆分 |
| 9 | ORM 集合关系改为 `lazy="raise"`（性能修复） | 新代码若读取 `User.events/registrations`、`Event.registrations` 需显式 `selectinload`，否则立即抛错（有意保护） | 在开发规范中注明 |
| 10 | 测试数据驻留本地库（E2E/PERF/QA 前缀，用户 587/活动 95/报名 584） | 仅本地验证环境；不影响代码 | 生产初始化前清库或使用独立库 |
| 11 | `e2e/scripts/capture-responsive.mjs` 的审计可点度量原用 `hit === btn`，Element Plus 按钮命中内部 SPAN 会误报 false | 仅测试脚本显示问题，非产品缺陷；本轮已改为 `btn.contains(hit)` 并复跑三视口 true | 已修正，纳入 e2e 产物 |

**本轮未发现新的产品代码缺陷。** 回归中唯一异常是上述测试脚本度量口径，已作一行修正；未改产品代码。

---

## 6. 代码与版本库状态提示

### 6.1 Git 状态（只报告，未提交/未切换）

- 当前分支 `main`，仅 1 个提交 `05c1415 初始化活动报名系统项目文档`。
- **所有实现均未入库**：`backend/`、`frontend/`、`deploy/`、`e2e/`、`.github/`、`docker-compose.yml`、`.env.example` 为未跟踪；
  `docs/00–08` 与 `docs/README.md` 为已修改未提交；`docs-review/` 亦未跟踪。
- 含义：**没有可回溯的代码版本，也没有 CI 运行记录**；上线前必须完成首次代码提交、打版本 tag、确认两条流水线绿。

### 6.2 产物是否应入库

| 路径 | 现状 | 建议 |
| --- | --- | --- |
| `frontend/dist/` | 已被根 `.gitignore` 忽略 | **保持忽略**（构建产物，由 CI/Dockerfile 生成） |
| `frontend/node_modules/`、`e2e/node_modules/`、`backend/.venv/` | 已忽略 | 保持忽略 |
| `frontend/.env`、根 `.env`、`e2e/.env` | 已忽略（`.env*` / e2e 自有规则） | 保持忽略；`.env.example` 入库 |
| `e2e/test-results/`、`e2e/playwright-report/`、`e2e/.state/` | 已忽略 | 保持忽略 |
| `e2e/qa-evidence/`（577K） | 未忽略 | 建议**入库**：权限矩阵、CSV、审计遮挡等验收证据，便于追溯 |
| `e2e/screenshots/`（2.8M） | 未忽略 | 可入库作为响应式证据；若仓库体积敏感，改为归档到验收包并忽略 |
| `e2e/k6-results/`（48K） | 未忽略 | 建议入库（小型 JSON，性能历史） |
| `docs-review/`（含 `perf-evidence/` 1.9M） | 未跟踪 | 建议入库：最终验收报告与性能证据是交付物 |
| 根 `test-results/`（仅 `.last-run.json`） | 未忽略 | **建议删除并加入 `.gitignore`**：这是误在仓库根运行 Playwright 产生的临时文件 |

### 6.3 本轮改动

- 新增：`docs-review/final-acceptance.md`、`docs-review/final-smoke-evidence.json`、`docs-review/perf-evidence/final-race-30vu.json`、`final-roster-500.json`。
- 更新：`docs-review/acceptance-checklist.md`；`e2e/qa-evidence/{e2e-final-run,permission-final-run,ops-final-run}.txt`、权限矩阵/运维 JSON、三视口截图与 `responsive-report.json`。
- 测试脚本修正 1 处：`e2e/scripts/capture-responsive.mjs` 的审计按钮可点判定（`btn.contains(hit)`）。
- 未修改 `backend/`、`frontend/`、`deploy/`、`docker-compose.yml`、`docs/`。

---

## 7. 证据索引

| 内容 | 路径 |
| --- | --- |
| 检查单（含 FINAL 复核） | `docs-review/acceptance-checklist.md` |
| 后端/前端回归 | 本轮命令输出（见 §4）；`backend/` 198 tests、`frontend/` 81 tests |
| E2E | `e2e/qa-evidence/e2e-final-run.txt`；三视口截图 `e2e/screenshots/qa-run/`、`responsive-report.json` |
| 权限矩阵 | `e2e/qa-evidence/permission-final-run.txt`、`permission-matrix.json` |
| 运维/安全 | `e2e/qa-evidence/ops-final-run.txt`、`ops-security.json` |
| 冒烟 6 项 | `docs-review/final-smoke-evidence.json` |
| 性能 | `docs-review/perf-evidence/final-race-30vu.json`、`final-roster-500.json`；历史 `e2e/k6-results/` |
| 第一轮 QA | `docs-review/qa-run.md`、`qa-fix.md`、`perf-verify.md`、`deploy-verify.md` |
