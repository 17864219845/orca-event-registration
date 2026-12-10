# QA-RUN 执行报告（T-26 / M4 验收）

> 任务：`task_d96ff379796c` / dispatch `ctx_db8adfadeff0`
> 执行人：QA-RUN（自动化）
> 执行日期：2026-12-02（Asia/Shanghai）
> 环境：WSL2 Ubuntu + Docker 29.9.0 / Compose v5.6；`https://localhost`（自签证书，忽略 TLS 校验）
> 代码版本：`05c1415` + 工作区未提交的 `e2e/`、`backend/`、`frontend/`、`deploy/`
> 边界：仅修改 `e2e/` 与 `docs-review/acceptance-checklist.md`；未改 `backend/`、`frontend/`、`deploy/`、`docker-compose.yml`、`docs/`；未重启 WSL、未执行 `docker compose down -v`、未做 git 提交/切换。

---

## 1. 结论摘要

| 项目 | 结果 | 说明 |
| --- | --- | --- |
| Playwright E2E | **2 / 3 通过** | E2E-1、E2E-2 通过；E2E-3 在审计页“查询”点击处被日期控件遮挡（D-QA-01），此前业务断言均通过 |
| 30 并发抢名额 | **行为通过（仅本地参考）** | 成功 1、409×29、unexpected 0；warm P95 294.9 ms、P99 301.2 ms；cold 观察约 350 ms（未归档） |
| 500 行名单分页 | **功能通过，P95 未达标** | 两轮 P95 331.7 / 350.9 ms（阈值 300 ms）；0 错误、分页字段校验全通过 |
| 500 行导出 | **通过** | 500/500 行、7 列、UTF-8 BOM、无 gzip；WSL 内 TTFB 75–130 ms，总耗时 173–232 ms（≤3 s） |
| 权限矩阵 | **91 / 91** | admin / organizer / organizer（非本人）/ participant 四角色逐接口断言 |
| CSV 专项 | **9 / 10** | 仅 8.1 文件名不含活动标题（D-QA-02） |
| 响应式与可用性 | **13 / 13** | 375 / 768 / 1440 三视口，手机签到、导出、取消、抽屉、键盘登录、空/403/404/网络错误 |
| 配置/健康/安全 | **22 / 23** | 仅 4.16 初始密码未失效（上线前必须整改，D-QA-03） |
| 检查单 | **本地 87.2%（75/86）；严格 81.4%（70/86）** | 136 项：70 通过、5 仅本地参考、11 未通过、37 不适用、13 未执行 |
| 功能性阻断缺陷 | **无** | 登录、报名、签到、导出、权限均可用 |
| 正式上线验收 | **不通过** | 性能未按基线机执行；初始密码/部署配置未关闭；E2E-3 自动化受阻 |

**一句话结论：** 本地功能主链路与权限、CSV、响应式行为可用；但 M4 的“三条 E2E 全过 + 基线机性能达标 + 检查单全绿”未满足，当前不能签署正式上线验收。

---

## 2. 环境与执行方式

| 项 | 值 |
| --- | --- |
| 站点入口 | `https://localhost`；`http://localhost` 301 → HTTPS |
| 拓扑 | `web` 发布 80/443；`api`、`postgres` 仅内网；`web` 挂载已构建的 `frontend/dist` |
| 数据库规模（执行后） | 用户 551、活动 50、报名 544（基线要求 1800 / 4500 / 9000，**远低于基线**） |
| 500 人活动 | `4ebf815c-3d6d-48ce-b6f6-4ef376706774`，标题 `PERF-ROSTER-mx644f8sncuk`，500 条已签到 |
| 主机 | 8 vCPU / 19 GiB / D: SSD；**非 docs/08 §3.2 认证基线机** |
| Playwright | 1.65.1，Chromium 1255；`workers: 1`、`fullyParallel: false` |
| k6 | v0.54.0（WSL 内执行，`K6_INSECURE_SKIP_TLS_VERIFY=true`） |

关键命令：

```bash
# E2E（复用已运行栈）
cd e2e && E2E_NO_SERVER=1 BASE_URL=https://localhost npx playwright test

# 权限矩阵 / 运维安全 / CSV / 响应式
node scripts/verify-permission-matrix.mjs
node scripts/verify-ops-checks.mjs
node scripts/verify-csv-export.mjs
node scripts/capture-responsive.mjs
node scripts/verify-mobile-actions.mjs

# k6：30 并发抢 1 个名额
K6_INSECURE_SKIP_TLS_VERIFY=true BASE_URL=https://localhost \
  EVENT_ID=<capacity=1 的新活动> K6_ADMIN_PASSWORD=... K6_USER_PASSWORD=... \
  k6 run perf/register-race-30vu.js

# k6：500 行名单分页
K6_INSECURE_SKIP_TLS_VERIFY=true BASE_URL=https://localhost \
  EVENT_ID=4ebf815c-3d6d-48ce-b6f6-4ef376706774 K6_ADMIN_PASSWORD=... \
  K6_EXPECTED_ROWS=500 K6_PAGE_SIZE=50 \
  k6 run perf/roster-500-pagination.js
```

---

## 3. Playwright E2E（逐用例）

全量输出：`e2e/qa-evidence/e2e-full-run.txt`。
结果：`2 passed / 1 failed (25.9s)`。

| 用例 | 场景 | 结果 | 耗时 | 关键断言 |
| --- | --- | --- | --- | --- |
| E2E-1 | 管理员 UI 登录 → 新建分类 → 新建活动 → 发布 → 参与者列表进详情报名 → 我的报名可见 | **PASS** | 6.0 s | 分类/活动创建成功；发布后状态“已发布”；报名成功 toast；“已报名”；名额 `1 / 5`；我的报名可检索 |
| E2E-2 | 组织者打开名单 → UI 签到 → 统计更新 → 导出 CSV | **PASS** | 1.2 s | 有效报名 2、签到 0→1、签到率 50.0%；CSV 7 列、2 行、BOM、已签到/未签到字段与签到人正确 |
| E2E-3 | 取消可见性、重报、403、审计 | **FAIL** | 17.2 s | 前 8 组业务断言通过；审计页“查询”按钮中心点击被 `.filter-bar__range` 拦截（D-QA-01） |

### 3.1 E2E-1（通过）

步骤与断言：

1. admin 真实 UI 登录。
2. `/manage/categories` 新建分类，toast“分类已创建”，列表出现该分类。
3. `/manage/events/new` 创建容量 5 的草稿活动，保存后回到管理列表。
4. 搜索并“发布”，确认后 toast“活动已发布”，行状态“已发布”。
5. 参与者从 `/events` 搜索进入详情，报名确认，toast“报名成功”，按钮变“已报名”，名额条 `1 / 5`。
6. `/my/registrations` 可见该活动，状态“已报名”，存在取消入口。

### 3.2 E2E-2（通过）

步骤与断言：

1. API 准备 1 场已发布活动 + 2 条有效报名，UI 打开名单页。
2. 统计卡初始值：有效报名 2、已签到 0、签到率 0.0%。
3. UI 对 `e2e_participant` 签到，toast“签到成功”。
4. 统计卡更新：已签到 1、签到率 50.0%；该行显示“已签到”。
5. 导出 CSV：文件名 `event-<id8>-registrations-YYYYMMDD.csv`，UTF-8 BOM，表头 7 列，行数 = `meta.total` = 2。
6. 已签到行：状态“已签到”、报名/签到时间非空、签到人 = 组织者显示名；未签到行：状态“已报名”、签到时间/签到人为空。

### 3.3 E2E-3（失败，阻塞点已定位）

失败位置：`e2e/tests/flow-c-cancellation.spec.ts:121`

```text
TimeoutError: locator.click: Timeout 15000ms exceeded.
  <div class="el-date-editor ... filter-bar__range ..."> intercepts pointer events
```

失败前已通过的业务断言：

1. 报名 → 取消 → 重新报名复用同一报名 ID（`secondRegistration.id === firstRegistration.id`）。
2. 组织者取消活动，API 返回 `status=cancelled`；参与者详情仍可读，`cancel_reason` 正确。
3. 公共列表 `q=<title>` 的 `meta.total = 0`。
4. UI 活动列表搜索为空状态“暂无活动”，无活动卡片。
5. 我的报名仍显示该活动，含“已取消”和取消原因，且无取消按钮。
6. 详情页显示“活动已取消”和原因，无报名/取消按钮。
7. 参与者访问 `/manage/audit-logs` 与名单管理页均被路由守卫跳 `/403`，`forbidden-state` 含 403。
8. 参与者直接调用 `GET /audit-logs` 返回 403 `FORBIDDEN`。

未完成：管理员审计页按资源 ID 筛选“取消活动/取消报名”。这是 UI 点击遮挡，不是接口或数据缺陷（审计写入与查询已在 4.12、8.11 独立验证）。详见 §9 D-QA-01。

失败现场：

- `e2e/test-results/flow-c-cancellation-E2E-3-活动取消的可见性、权限与审计记录-chromium/test-failed-1.png`
- `.../test-failed-2.png`
- `.../trace.zip`
- `.../error-context.md`

---

## 4. 三视口截图

基线截图位于 `e2e/screenshots/qa-run/`，覆盖 1440×900、768×1024、375×812：

| 页面 | 1440 | 768 | 375 |
| --- | --- | --- | --- |
| 登录 | `1440-login.png` | `768-login.png` | `375-login.png` |
| 活动列表 | `1440-events.png` | `768-events.png` | `375-events.png` |
| 活动详情 | `1440-event-detail.png` | `768-event-detail.png` | `375-event-detail.png` |
| 我的报名 | `1440-my-registrations.png` | `768-my-registrations.png` | `375-my-registrations.png` |
| 名单/签到 | `1440-roster.png` | `768-roster.png` | `375-roster.png` |
| 审计日志 | `1440-audit.png` | `768-audit.png` | `375-audit.png` |

补充交互截图（`e2e/screenshots/qa-run/mobile/`）：

- 手机卡片签到：`375-roster-checked-in.png`
- 手机导出：`375-roster-export.png`
- 手机菜单抽屉：`375-menu-drawer.png`
- 手机取消报名：`375-my-registrations-cancel.png`
- 超长标题/地点：`375-long-text.png`、`768-long-text.png`
- 状态页：`375-empty.png`、`375-403.png`、`375-404.png`、`375-network-error.png`
- 键盘登录：`1440-login-tab.png`

结构数据：`e2e/screenshots/qa-run/responsive-report.json`。6 个页面 × 3 视口均无横向溢出（`scrollWidth <= clientWidth`）；375 名单页使用卡片布局，`check-in` 在 `mobile/375-roster-checked-in.png` 中验证。

---

## 5. k6 性能结果

> **资格声明：** 本机 CPU/内存高于基线，但数据规模仅为基线的约 6%–31%，且不是 docs/08 §3.2 认证测试机。按 docs/08 F4 与检查单 §6 注记，以下数据**只能作为本地参考，不能替代正式性能验收**，§6 不得据此勾选通过。

### 5.1 30 并发抢最后 1 个名额

归档：`e2e/k6-results/register-race-run2-warm.json`（与 `e2e/k6-register-race-summary.json` 同一轮）。

| 指标 | 值 |
| --- | --- |
| 执行时长 / 迭代 | 2.68 s / 30 |
| HTTP 请求 | 93，34.68 req/s |
| `registration_success` | 1 |
| `registration_full`（409） | 29 |
| `registration_unexpected` | 0 |
| `http_req_failed` | 0.00% |
| `registration_duration` avg / med | 201.1 / 208.9 ms |
| P90 / **P95** / **P99** | 285.4 / **294.9** / **301.2 ms** |
| max | 302.6 ms |
| checks | 63/63 通过 |
| 阈值 | `p(95)<300`、success=1、full=29、unexpected=0、失败率<1% **全部通过** |
| 收尾校验 | `active_count=1 <= capacity=1`，剩余名额 0 |

补充：首轮冷缓存运行观察到 P95 约 350 ms（该轮未落盘，不作为正式数据），说明本机该指标在 300 ms 边界附近有明显波动；归档 warm 轮通过。

### 5.2 500 行名单分页

| 指标 | Run 1 | Run 2 |
| --- | --- | --- |
| 结果文件 | `e2e/k6-results/roster-500-run1.json` | `e2e/k6-results/roster-500-run2.json` |
| 时长 / 请求 | 30.53 s / 546 | 30.50 s / 543 |
| 吞吐 | 17.89 req/s | 17.81 req/s |
| `roster_page_duration` avg | 278.6 ms | 279.9 ms |
| P90 | 313.2 ms | 316.3 ms |
| **P95** | **331.7 ms（失败）** | **350.9 ms（失败）** |
| **P99** | **367.0 ms** | **392.0 ms** |
| max | 542.1 ms | 479.2 ms |
| `http_req_failed` | 0.00% | 0.00% |
| checks | 3783/3783 | 3762/3762 |
| 分页/字段校验 | 每页行数、`meta.total`、`meta.page`、末页数量、字段完整均通过 | 同左 |
| 阈值 `p(95)<300` | **失败** | **失败** |

功能结论：500 行可稳定分页，每页行数与字段正确，零错误；性能阈值未达标。

### 5.3 500 行导出时延

证据：`e2e/qa-evidence/export-timing-wsl.txt`（WSL 内 curl，与 k6 同网络路径）。

| 轮次 | TTFB | 总耗时 | 大小 |
| --- | --- | --- | --- |
| 1 | 0.0749 s | 0.1750 s | 50,256 B |
| 2 | 0.0764 s | 0.1733 s | 50,256 B |
| 3 | 0.1305 s | 0.2317 s | 50,256 B |

- 行数 501 行（含表头）= 500 数据行；`Content-Type: text/csv; charset=utf-8`；无 `Content-Encoding`；BOM `efbbbf`。
- Windows 侧 Python 测得 TTFB 约 2.1 s，系 WSL 端口转发开销，不作为结论；WSL 原生测量 75–130 ms，远低于 3 s。

### 5.4 与 docs/08 §3.2 基线对比

| 验收项 | 基线 | 本机结果 | 判定 |
| --- | --- | --- | --- |
| 测试机 4C/8G/100G SSD/1Gbps | 必须 | 8C/19GiB/D: SSD，非认证机 | **不具备验收资格** |
| 数据 1800 用户 / 4500 活动 / 9000 报名 / 1 场 500 人 | 必须 | 551 / 50 / 544，含 1 场 500 人 | **不满足** |
| 30 并发不超卖 | 成功 1、409×29、有效报名≤容量 | 完全一致 | 行为通过，仅本地参考 |
| 报名 P95 ≤300 ms | 是 | warm 294.9 ms；cold 约 350 ms | 边界通过但不稳定 |
| 500 行名单 P95 ≤300 ms | 检查单 6.6 | 331.7 / 350.9 ms | **未通过** |
| 500 行导出开始 ≤3 s | 是 | 0.075–0.130 s TTFB | 通过（仅本地参考） |
| 列表首屏 ≤1.5 s | 是 | 未采集 Performance trace | **未执行** |
| 500 人签到 ≤15 min | 活动当天多人多设备 | 本地无法替代 | **未执行** |

**性能结论：未达标 / 未认证。** 需在基线规格测试机、按基线数据规模重跑；名单 P95 在本机已两次超过 300 ms，是上线前需重点复测的风险项。

---

## 6. 权限矩阵（7.x）

证据：`e2e/qa-evidence/permission-matrix.json`。

- 总计 **91 条断言，91 通过，0 失败**。
- 覆盖 admin / organizer（本人活动）/ organizer（他人活动）/ participant 四角色。
- 覆盖登录与个人信息、用户管理、分类管理、活动 CRUD/发布/取消/结束/转组织者/统计、报名/取消/签到/名单/导出、我的报名、审计日志、403 返回体。

关键结果：participant 访问管理接口均 403；organizer 不能编辑/查看他人活动资源；admin 全通；取消本人报名 200、取消他人报名 403；审计接口仅 admin 可读。

---

## 7. CSV 导出专项

证据：`e2e/qa-evidence/csv-export.json`、`e2e/qa-evidence/csv-*.csv`。

| 项 | 结果 | 证据 |
| --- | --- | --- |
| 8.1 文件名含活动标识与日期、`.csv` 结尾 | **失败** | `event-446c6579-registrations-20261211.csv`：含活动 ID 前 8 位，但**不含活动标题** |
| 8.2 UTF-8 BOM | 通过 | `efbbbf` |
| 8.3 表头 7 列 | 通过 | 序号/用户名/显示名/报名状态/报名时间/签到时间/签到人 |
| 8.4 500 行导出行数 = `meta.total` | 通过 | 500 = 500 |
| 8.5 各筛选行数 = `meta.total` | 通过 | all 3、registered 1、checked_in 1、cancelled 1、q 1 |
| 8.6 已签到状态/时间/签到人 | 通过 | “已签到”、报名/签到时间非空、签到人=组织者 |
| 8.7 未签到状态/签到时间/签到人为空 | 通过 | “已报名”、两列为空 |
| 8.8 公式注入防护 | 通过 | 显示名 `=1+1` 导出为 `'=1+1` |
| 8.9 Excel 打开实测 | 未执行 | 本地未安装 Excel；BOM/编码已由字节校验 |
| 8.10 已取消活动仍可导出 | 通过 | 1 行 = `meta.total` 1 |
| 8.11 导出写审计 | 通过 | 审计明细 `{"q":null,"rows":3,"status":"all"}`，含 request_id |

---

## 8. 响应式与可用性（9.x）

证据：`e2e/qa-evidence/mobile-actions.json`（13/13）、`e2e/screenshots/qa-run/responsive-report.json`。

| 检查 | 结果 | 细节 |
| --- | --- | --- |
| 375 名单筛选/卡片/签到 | 通过 | 卡片布局；点击签到后出现“已签到”；无横向溢出 |
| 375 我的报名取消 | 通过 | 确认框 → “已取消报名” toast |
| 375 导出 | 通过 | 下载 `.csv`，大小 >0 |
| 375 菜单抽屉 | 通过 | 打开并跳转 `/manage/events` |
| 375 关键页无横向溢出 | 通过 | 登录/列表/详情/我的报名 |
| 768 关键页无横向溢出 | 通过 | 同上 |
| 1440 关键页无横向溢出 | 通过 | 6 页全部 |
| 超长标题/地点 | 通过 | 375、768 均不破坏布局 |
| 空状态 | 通过 | “还没有报名任何活动” |
| 403 | 通过 | participant 访问管理页跳 `/403` |
| 404 | 通过 | 不存在活动有明确提示 |
| 网络错误 | 通过 | 有失败/重试提示 |
| 登录 Tab 顺序 | 通过 | 用户名 → 密码 → 提交；Enter 可完成登录 |

审计页三视口均复现“查询按钮中心不可点击”（`queryCenterClickable=false`），归入 D-QA-01。

---

## 9. 缺陷与风险

### 9.1 D-QA-01（中）审计日志筛选栏“查询”按钮被日期范围控件遮挡

- **页面**：`/manage/audit-logs`
- **复现**：
  1. admin 登录，打开审计日志。
  2. “资源 ID”填入任意活动 ID。
  3. 点击“查询”按钮中心。
- **实际**：点击命中 `.filter-bar__range`（日期时间范围），筛选不执行。
- **期望**：点击“查询”立即按资源 ID 筛选。
- **几何证据**（1440）：按钮 `x=639,w=60`（中心 669）；日期控件 `x=257,w=420`（右边界 677）；重叠 38 px；`elementFromPoint` 返回日期控件。
- **影响**：审计页鼠标操作受阻；可用键盘 Enter 或点击按钮最右侧约 22 px 规避。后端筛选与审计数据正常。
- **定级理由**：非登录/报名/签到/导出/权限主功能，且存在规避路径，故为中；但它使 E2E-3 自动化无法完成，并影响审计自查体验。
- **建议**：前端修正筛选栏网格/日期控件宽度（`.filter-bar__range` 作为 `el-date-editor` 自身需 `width:100%` 或调整列跨度），并补 `data-testid="audit-query"`。
- **证据**：`e2e/qa-evidence/audit-overlap.txt`；`e2e/test-results/flow-c-.../test-failed-1.png`、`trace.zip`；三视口 `*-audit.png`。

### 9.2 D-QA-02（低）CSV 文件名不含活动标题

- **现象**：`event-446c6579-registrations-20261211.csv`，只有活动 ID 前 8 位与日期。
- **影响**：多活动批量下载时难以凭文件名辨认；不影响内容与行数。
- **建议**：文件名加入净化后的活动标题（去路径/控制字符，限长），保留 ID 前缀与日期。
- **证据**：`e2e/qa-evidence/csv-export.json` 8.1；`e2e/qa-evidence/csv-event-x-all.csv`。

### 9.3 D-QA-03（高，上线阻断的配置项）初始管理员密码仍有效

- **现象**：`ADMIN_INITIAL_PASSWORD` 仍在本地 `.env`，用初始密码登录返回 200（检查单 4.16/1.10）。
- **影响**：若原样上线，公开可猜测/已泄露的初始口令可获取 admin 权限。
- **要求**：上线前修改 admin 密码、从运行环境移除 `ADMIN_INITIAL_PASSWORD`，并验证初始口令登录 401；该项关闭前不得上线。
- **证据**：`e2e/qa-evidence/ops-security.json`（4.16 fail）、`e2e/qa-evidence/ops-checks*.txt`。

### 9.4 D-QA-04（中，部署基线）本地部署与生产基线存在偏差

- `.env` 权限 777（`/mnt/d` DrvFs 无法保留 600）——生产 Linux 原生盘须 `600`。
- `web` 容器以 root 运行（本地 nginx 镜像降级），生产须使用 unprivileged 镜像。
- 这些是本地环境限制/部署配置项，不是本次产品代码缺陷；但不能带入生产。
- **证据**：检查单 1.1、2.7；`e2e/qa-evidence/ops-checks*.txt`。

### 9.5 D-QA-05（中，性能验收）未在基线机执行且名单 P95 超标

- 本机数据规模 551/50/544，远低于 1800/4500/9000；不是认证测试机。
- 名单分页两轮 P95 331.7 / 350.9 ms，超过 300 ms 阈值；30 并发 warm 通过但 cold 波动。
- **要求**：在基线规格机器、按基线数据重跑；若名单 P95 仍超标，需优化查询/索引后再验收。
- **证据**：`e2e/k6-results/*.json`、§5。

### 9.6 非阻断观察

- `HEAD /api/v1/...` 返回 405（GET 正常）；未列为缺陷，仅记录。
- `/docs`、`/redoc`、`/openapi.json` 返回 SPA index（不是 404）；符合检查单 4.7 的“不以 404 为唯一判据”，当前无文档泄露。
- 375 视口名单页使用卡片布局，DOM 无表格签到按钮；属响应式设计，不是缺失。

**功能性阻断缺陷：无。** 未发现登录、报名、签到、导出、权限任一主功能不可用。

---

## 10. 上线检查单结论

文件：`docs-review/acceptance-checklist.md`（已逐项填写状态、证据与命令）。

| 状态 | 数量 |
| --- | --- |
| 通过 | 70 |
| 通过（仅本地参考，§6 性能） | 5 |
| 未通过 | 11 |
| 不适用 | 37 |
| 未执行 | 13 |
| **合计** | **136** |

- 可执行且适用项：136 − 37 不适用 − 13 未执行 = **86**。
- 本地行为通过率：75/86 = **87.2%**（含 §6 “仅本地参考”）。
- 严格通过率：70/86 = **81.4%**（不含 §6 本地参考）。
- 仅 §1–§5、§7–§9（配置/健康/迁移/安全/E2E/权限/CSV/响应式）：**87/94 = 92.6%**。

章节结论：

| 章节 | 结论 |
| --- | --- |
| 1 配置与密钥 | 不通过：1.1 权限 777、1.10 初始密码仍有效 |
| 2 Compose 与健康 | 有条件通过：2.7 web root |
| 3 迁移与种子 | 通过 7/7 |
| 4 冒烟与安全 | 不通过：4.16；其余 16/17 |
| 5 E2E | 不通过：2/3 |
| 6 性能 | 未通过：非基线机；名单 P95 超标 |
| 7 权限 | 通过 91/91 |
| 8 CSV | 有条件通过：9/10 |
| 9 响应式 | 通过 13/13 |
| 10–13 | 未执行（备份/监控/回滚/上线后 24h，本地无法替代） |

**正式验收结论：不通过。** 本地功能面可作为开发完成度参考，但不能作为 M4 上线签署依据。

---

## 11. 证据索引

| 内容 | 路径 |
| --- | --- |
| E2E 全量输出 | `e2e/qa-evidence/e2e-full-run.txt` |
| E2E 失败现场 | `e2e/test-results/flow-c-cancellation-E2E-3-.../` |
| 运维/安全检查 | `e2e/qa-evidence/ops-security.json`、`ops-checks*.txt` |
| 权限矩阵 | `e2e/qa-evidence/permission-matrix.json` |
| CSV 专项 | `e2e/qa-evidence/csv-export.json`、`csv-*.csv` |
| 导出时延 | `e2e/qa-evidence/export-timing-wsl.txt`、`export-timing.txt` |
| 响应式 | `e2e/screenshots/qa-run/`、`e2e/qa-evidence/mobile-actions.json` |
| 审计遮挡几何证据 | `e2e/qa-evidence/audit-overlap.txt` |
| k6 | `e2e/k6-results/*.json`、`e2e/k6-*-summary.json` |
| 检查单 | `docs-review/acceptance-checklist.md` |

### 数据与环境说明

- 测试数据均带 `E2E-`、`QA-`、`PERF-` 或随机后缀，保留在本地库以便复核；未删除 500 人活动及其报名。
- 未修改产品代码；E2E-3 未通过“改选择器/改等待”掩盖产品缺陷。
- 执行期间未重启 WSL、未执行 `docker compose down -v`、未做 git 提交或分支切换。

---

> **修复复验（FIX-QA，2026-12-02）：** D-QA-01/02 已修复，D-QA-03/04 运维步骤已补写；
> E2E 复验 3/3 通过。详见 `docs-review/qa-fix.md` 与 `e2e/qa-evidence/e2e-fix-run.txt`。
>
> **性能复测（PERF-VERIFY，2026-12-02）：** §6 的「500 行名单分页 P95 331.7/350.9 ms」已定位为应用层
> ORM 集合关系隐式 `selectin` 级联（单请求最多 17 条 SQL），已在 `backend/app/models/{user,event}.py`
> 做最小修复。复测（k6 v0.54.0，5 VUs/30 s，同脚本同阈值）P95 = **89.1 / 89.2 / 90.4 ms**、
> waiting P95 = **88.3 / 88.3 / 89.5 ms**，≤300 ms 达标；nginx/TLS 开销中位 0 ms，纯查询 0.14/0.27 ms。
> 仍须在认证基线机与基线数据规模上重跑，详见 `docs-review/perf-verify.md`。
>
> **最终复核（FINAL-VERIFY，2026-12-02 22:00–22:10）：** 在修复后的当前栈上重跑：后端 198、前端 81、
> E2E **3/3**、权限 **91/91**、冒烟 **6/6**；k6 复测 30 并发 P95 **236.3 ms**、500 行名单 P95 **89.2 ms**；
> 检查单可执行适用项严格通过率 **93/106 = 87.7%**。正式上线验收仍不通过（生产改密/部署基线、
> 异地备份与监控、基线机性能未完成），详见 `docs-review/final-acceptance.md`。
