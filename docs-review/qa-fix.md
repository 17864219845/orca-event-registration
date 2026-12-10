# QA 缺陷修复与复验（FIX-QA）

> 任务：`task_53988fbf6063` / dispatch `ctx_3d0d724ffb0c`
> 执行人：FIX-QA
> 执行日期：2026-12-02（Asia/Shanghai）
> 环境：WSL2 Ubuntu + Docker 29.9.0/Compose v5.6；`https://localhost`（自签证书）；
> 前端产物挂载 `frontend/dist`（web 容器），未重建 API 镜像。
> 依据：`docs-review/qa-run.md` §9（D-QA-01/02/03/04）、`docs/03` §6.10、`docs/05`、`docs/06` §9。

---

## 1. 结论摘要

| 缺陷 | 原级别 | 修复结果 | 复验 |
| --- | --- | --- | --- |
| D-QA-01 审计页「查询」被日期控件遮挡 | 中 | **已修复**（前端） | 三视口几何检查通过；E2E-3 通过 |
| D-QA-02 导出文件名缺活动标题 | 低 | **已修复**（前端下载层） | 单测 + E2E-2 文件名断言通过 |
| D-QA-03 初始管理员密码仍有效 | 高（运维） | **文档已补**（未执行改密） | `deploy/README.md` §12、检查单 §0.1 |
| D-QA-04 `.env` 权限 / web root 镜像 | 中（部署基线） | **确认并补写** | 文档已明确 600 与 unprivileged 镜像 |
| E2E 全量 | — | **3 / 3 通过** | 11.0 s，见 `e2e/qa-evidence/e2e-fix-run.txt` |

前端质量门：`npm run test` 17 个文件 / **81 条全通过**；`npm run lint` **0 error**；
`npm run build` **成功**，`frontend/dist` 已于 2026-12-02 21:22 重建（web 容器直接挂载该目录）。

---

## 2. D-QA-01（中）审计页查询按钮被日期控件遮挡

### 2.1 根因

`AuditLogView.vue` 原先在 scoped 样式里写 `.filter-bar__range { grid-column: span 2; width: 100% }`。
Element Plus 的 `el-date-picker` 根节点**不会继承父组件的 scope id**（实测根节点只有
`class` 与 `tabindex`，没有 `data-v-*`），因此该规则从未命中：

- 日期控件保持 `el-date-editor--datetimerange` 默认宽度 `400px`（实测 420px 含内边距）；
- 网格项默认 `min-width:auto`，把所在轨道撑到 420px，向第 3 列溢出；
- 1440 下日期控件右边界 677px、按钮起点 639px，重叠 38px，
  `elementFromPoint(按钮中心)` 命中 `.filter-bar__range`。

### 2.2 修法

`frontend/src/views/AuditLogView.vue`：

1. 用 `:deep()` 命中 Element Plus 根节点：
   `.filter-bar :deep(.filter-bar__range) { grid-column: 1 / -1; width: 100%; min-width: 0 }`。
2. 日期范围独占一整行，**操作按钮另起一行**并右对齐（`grid-column: 1 / -1`），
   即使控件宽度异常也不会与按钮同格。
3. 日期输入 `min-width: 0`，允许 375 视口收缩。
4. 查询按钮补 `data-test="audit-query"`，供单测/E2E 稳定定位。
5. 手机宽度下两个按钮等分整行，保持可点。

### 2.3 复验

**单测**：`frontend/tests/views/audit-log.spec.ts` 新增
“资源 ID 查询按钮可见可点并触发筛选（D-QA-01）”：
断言按钮存在、`isVisible()`、未禁用，点击后请求带 `resource_id=event-e1`。

**三视口几何检查**：新增 `e2e/scripts/audit-filter-geometry.mjs`，输出
`e2e/qa-evidence/audit-filter-geometry.json` 与三张截图 `audit-fix-{1440,768,375}.png`。

| 视口 | 日期控件宽度 | 按钮与日期重叠面积 | 按钮中心 elementFromPoint | 真实点击 | 横向溢出 |
| --- | --- | --- | --- | --- | --- |
| 1440×900 | 1154 px（整行） | 0 × 0 | 命中按钮内 `SPAN` | 成功 | 无 |
| 768×1024 | 482 px（整行） | 0 × 0 | 命中按钮内 `SPAN` | 成功 | 无 |
| 375×812 | 313 px（整行） | 0 × 0 | 命中按钮内 `SPAN` | 成功 | 无 |

> 注：按钮与日期控件分属两行，`overlapPx.height = 0`，因此不存在可拦截点击的重叠。

**E2E**：`flow-c-cancellation.spec.ts`（E2E-3）此前卡在
`locator.click` 被 `.filter-bar__range` 拦截，修复后通过（见 §6）。

---

## 3. D-QA-02（低）导出文件名缺活动标题

### 3.1 修法与格式

在**前端下载层**覆盖文件名，不改后端导出逻辑与 `Content-Disposition`：

```text
event-<活动 ID 前 8 位>-<净化标题>-<当前筛选状态>-<YYYYMMDD>.csv
```

实际复验下载名：

```text
event-64fc2b37-E2E名单-mx65qqfmxwm1-active-20261205.csv
```

净化规则（`frontend/src/utils/csv.ts`）：

- 去掉路径分隔符与 Windows 保留字符 `\ / : * ? " < > |`、控制字符（按码点判断）；
- 连续空白压缩为 `-`，去掉首尾 `-`/`.`；
- 标题最多 40 字符，空标题回退 `event`；
- 日期取活动 `start_at` 并按 `Asia/Shanghai` 格式化为 `YYYYMMDD`。

### 3.2 文档口径说明

- `docs/03` §6.10 的示例仍是 `event-<id8>-registrations-<date>.csv`（不含标题/状态）；
- 检查单 8.1 的判据是“浏览器下载含活动名与日期”，`docs-review/qa-run.md` D-QA-02 也按此提出；
- 本任务要求文件名包含“活动标题 + 状态 + 日期”，故在**浏览器下载层**实现；
  后端 `Content-Disposition` 保持与 `docs/03` 示例一致，未做改动（不重建 API 镜像）。
- 直接调用导出 API 的客户端仍会拿到旧文件名；网页用户下载已符合检查单 8.1。
  建议文档负责人在后续版本把 §6.10 示例同步为含标题/状态的格式。

### 3.3 改动与测试

| 文件 | 改动 |
| --- | --- |
| `frontend/src/utils/time.ts` | 新增 `DATE_STAMP_FORMAT`、`formatDateStamp()` |
| `frontend/src/utils/csv.ts` | 新增 `sanitizeFilenamePart()`、`buildRegistrationExportFilename()`；`downloadCsvResponse(response, filenameOverride?)` 支持覆盖 |
| `frontend/src/views/RegistrationManageView.vue` | 导出时传入活动 ID/标题/状态/开始时间生成文件名 |
| `frontend/tests/utils/csv.spec.ts` | 新增 7 条：`filename`/`filename*` 解析、标题/状态/日期、净化、空/超长标题、上海时区跨日、覆盖优先级 |
| `e2e/tests/flow-b-roster.spec.ts` | E2E-2 文件名正则改为含标题、`active` 与 8 位日期，并打印实际文件名 |

---

## 4. D-QA-03（高，运维项）初始管理员密码

**未改认证逻辑、未改管理员密码**（本地环境仍需用初始口令跑 E2E；改密属于上线操作）。

已在两处补充“上线前必做（阻断项）”：

1. `deploy/README.md`
   - 文件开头增加阻断提示；
   - 新增 **§12 上线前必做（安全与部署基线）**：
     首次登录改密 → 删除/置空 `ADMIN_INITIAL_PASSWORD` →
     `docker compose up -d --force-recreate api` →
     确认 `api` 环境无该变量、`.env` 计数为 0 →
     初始口令登录必须 401、新密码可登录 → 回填检查单 1.10/4.16。
2. `docs-review/acceptance-checklist.md`
   - 新增 **§0.1 上线前必做（阻断项，D-QA-03）**，同样列出改密、移除变量、重启、
   验证 401、回填证据的步骤。

> 说明：seed 幂等且不会重置已有管理员密码；删除变量后再次 seed 不会恢复初始口令。

---

## 5. D-QA-04（环境项，仅记录）部署基线

已确认 `deploy/README.md` 原有内容：

- §3.3 明确 `cp .env.example .env && chmod 600 .env`；
- §1/§3.8 明确 web 使用 `nginxinc/nginx-unprivileged:1.27-alpine`、运行 UID 101。

本次在 §12 再次写成上线检查项：

- 生产 `.env` 必须 `600`，本地 `/mnt/d` DrvFs 无法保留 600 **不代表生产可放宽**；
- 生产 `web` 必须使用 `nginxinc/nginx-unprivileged`（UID 101），不得沿用本地验证的
  root `nginx` 覆盖（`docker-compose.local.yml` 仅为本地验证）；
- 用 `docker compose exec web id` 复核 `uid=101`。

---

## 6. 构建与复验命令

```bash
# 前端质量门（Windows，Node v24.16.0 / npm 11.13.0）
cd frontend
npm run test     # 17 files / 81 tests passed
npm run lint     # 0 error / 0 warning
npm run build    # 成功，dist 于 21:22 重建

# E2E（复用运行中的栈，忽略自签证书）
cd e2e
E2E_NO_SERVER=1 BASE_URL=https://localhost npx playwright test
# 3 passed (11.0s)

# D-QA-01 三视口几何复验
BASE_URL=https://localhost node scripts/audit-filter-geometry.mjs
```

E2E 结果：

| 用例 | 结果 | 耗时 |
| --- | --- | --- |
| E2E-1 建分类/活动/发布/报名/我的报名 | **PASS** | 5.7 s |
| E2E-2 签到 + 统计 + 导出 CSV（含新文件名断言） | **PASS** | 1.3 s |
| E2E-3 取消可见性、权限与审计筛选（原阻塞项） | **PASS** | 2.8 s |

测试数据由 E2E 自动生成唯一后缀（`E2E取消-*`、`E2E名单-*`），保留在本地库以便复核；
未删除既有 500 人活动。

---

## 7. 剩余未解项与风险

1. **正式上线验收仍未通过**：性能未在基线机执行、名单 P95 本地超标（见 `qa-run.md` §5/§9.5），
   本修复不改变该结论。
2. **D-QA-03 尚未实际执行**：需在目标生产环境改密、移除变量并验证 401；文档步骤已就绪。
3. **后端 `Content-Disposition` 仍为旧格式**：按本任务边界仅修前端下载层；
   若要求 API 直连下载也带标题/状态，需要后续改 `_export_filename` 并重建 API。
4. **`docs/03` §6.10 示例与检查单 8.1 口径不一致**：建议文档负责人同步示例，
   避免下一轮验收再次产生同名缺陷。
5. **本地环境限制仍在**：`.env` 权限 777（DrvFs）、web 以 root 运行（本地 nginx 降级）；
   生产必须按 `deploy/README.md` §12 执行。

---

## 8. 证据索引

| 内容 | 路径 |
| --- | --- |
| E2E 全量输出（修复后） | `e2e/qa-evidence/e2e-fix-run.txt` |
| E2E-2 实际下载文件名 | `e2e/qa-evidence/e2e-export-filename.txt` |
| D-QA-01 三视口几何数据 | `e2e/qa-evidence/audit-filter-geometry.json` |
| D-QA-01 截图 1440 / 768 / 375 | `e2e/qa-evidence/audit-fix-1440.png`、`audit-fix-768.png`、`audit-fix-375.png` |
| D-QA-01 复验脚本 | `e2e/scripts/audit-filter-geometry.mjs` |
| 前端单测 | `frontend/tests/views/audit-log.spec.ts`、`frontend/tests/utils/csv.spec.ts` |
| 运维步骤 | `deploy/README.md` §12；`docs-review/acceptance-checklist.md` §0.1 |
