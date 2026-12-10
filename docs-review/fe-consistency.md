# 前端跨模块一致性核查（FE-CONSISTENCY）

> 日期：2026-12-02 ｜ 范围：`frontend/` ｜ 依据：`docs/05-前端规划.md`、`docs/03-后端与API.md`、`docs/08-实施路线与验收.md` T-09–T-23、`docs-review/decisions.md`
>
> 结论：7 项核查全部通过。共享文件未发生互相覆盖；三批 worker 的测试合并后为 **16 个文件 / 73 个用例**，全部通过。应用 3 组最小修复（重复实现合并），未改 `api/client.ts` 行为契约、未改路由路径、未改 `backend/`、`deploy/`、compose、CI、`docs/`。

## 0. 验证结果

在 `frontend/` 执行：

| 命令 | 结果 |
| --- | --- |
| `npm run test` | 16 个测试文件 / **73 个用例全部通过**（8.2s） |
| `npm run build` | `vue-tsc --noEmit && vite build` 成功；仅有 `index-*.js ≈1.3 MB > 500 kB` 的 chunk 体积警告 |
| `npm run lint` | `eslint . --max-warnings 0` 通过，0 error / 0 warning |

---

## 1. 核查表

### 1.1 共享文件合并完整性 —— ✅ 通过

`src/api/registrations.ts` 与 `src/stores/registration.ts` 同时包含报名侧与名单侧能力，没有任一侧被另一 worker 顶掉：

| 能力 | API 证据 | Store 证据 |
| --- | --- | --- |
| 创建报名 #24 | `src/api/registrations.ts:22` `registerForEvent` | 由页面直接调用（`EventDetailView.vue:190`） |
| 取消报名 #25 | `src/api/registrations.ts:30` `cancelRegistration` | 由页面直接调用（`EventDetailView.vue:209`、`MyRegistrationsView.vue:255`） |
| 我的报名 #27 | `src/api/registrations.ts:46` `listMyRegistrations` | `src/stores/registration.ts:51` `fetchMyRegistrations` |
| 名单查询 #22 | `src/api/registrations.ts:53` `listEventRegistrations` | `src/stores/registration.ts:74` `fetchEventRegistrations` |
| 签到 #26 | `src/api/registrations.ts:38` `checkInRegistration` | 由名单页直接调用（`RegistrationManageView.vue:343`） |
| 统计 #21 | `src/api/events.ts:73` `getEventStats`，在 `registrations.ts:19` 透传导出 | `src/stores/registration.ts:89` `fetchEventStats`（含缓存失效 `:96`） |
| 导出 #23 | `src/api/registrations.ts:64` `exportEventRegistrations`（默认 `status=active`、`q` 透传、75s 超时、返回原始响应） | 由名单页直接调用（`RegistrationManageView.vue:441`） |

自查 `events.ts` / `stores/event.ts`：

- `src/api/events.ts:21-88` 覆盖 #13–#21、#31；`getEventStats` 仅此一处实现。
- `src/stores/event.ts:37` `fetchList`、`:48` `fetchDetail(force)`、`:57` `invalidateDetail`、`:66` `invalidateList`，无报名侧职责混入。
- 命名、错误处理、返回类型一致：单对象接口统一解包 `{data}`，列表保留 `{data, meta}`；错误不吞掉，由 `api/client.ts` 归一为 `ApiError` 后交给页面 `resolveErrorMessage`。

**已修复**：`registrations.ts` 原先重复实现了 `getEventStats`（与 `events.ts` 完全同构）。按 `docs/05:224` 的模块划分（stats 归属 `events.ts`），删除重复实现并改为 `export { getEventStats } from './events'`，`stores/registration.ts` 与 `tests/api/registrations.spec.ts` 的既有导入路径保持不变。

### 1.2 路由与页面 —— ✅ 通过

- 所有业务路由均指向真实惰性组件，无占位：`src/router/index.ts:24,30,36,42,48,54,60,66,72,78`（登录/403/404 见 `:10,86,92`）。
- 共 10 条业务路由、9 个业务视图；`EventEditView` 由新建/编辑共用（`:48,:54`）。
- 根路径重定向活动列表：`src/router/index.ts:19`。
- `meta.roles` 与 05 §2.2 一致：
  - `event-list` / `event-detail` / `my-registrations`：`admin, organizer, participant`（`:25,:31,:37`）
  - `event-manage` / `event-create` / `event-edit` / `event-registrations`：`organizer, admin`（`:43,:49,:55,:61`）
  - `category-manage` / `user-manage` / `audit-logs`：`admin`（`:67,:73,:79`）
- 未授权直达跳转：`src/router/guards.ts:30,38` 未登录 → `login?redirect=fullPath`；`:42-44` 角色不符 → `forbidden`；`tests/router/guards.spec.ts:47-76` 覆盖未登录、角色不符、已登录访问 `/login` 三种情形。

### 1.3 类型一致性 —— ✅ 通过

- `src/types/` 9 个模块经脚本比对，**无同名重复导出**；`src/types/index.ts:1-9` 统一再导出。
- 关键 DTO 与 03 §6.12 逐字段一致：

| DTO | 前端定义 | 对照 03 的结论 |
| --- | --- | --- |
| `EventSummary` | `src/types/event.ts:22` | 字段与 03:576-588 一致（含 `category {id,name}`、`active_count`） |
| `EventDetail` | `src/types/event.ts:36` | 与 03:590-611 一致；`organizer` 使用 `{id, display_name}`，`my_registration` 可空，派生字段 `registration_open` / `registration_closed_reason` 由服务端给 |
| `EventStats` | `src/types/event.ts:62` | 7 字段与 03:654-664 一致；`attendance_rate: number \| null`，前端不自算 |
| `RegistrationSummary` | `src/types/registration.ts:11` | 与 03:613-624 一致；`checked_in_by: UserSummary \| null` |
| `MyRegistration` | `src/types/registration.ts:44` | 与 03:626-636 一致；`event.cancel_reason` 保留 |
| `AuditLog` | `src/types/audit.ts:5` | 与 03:638-652 一致；`actor`/`summary`/`detail`/`ip`/`request_id` 均可空 |
| `PageMeta` / `Paginated` / `ApiEnvelope` | `src/types/common.ts:3,11,17` | 与 03:666 及统一响应包一致 |

- 枚举集中在 `src/types/enums.ts:6-56`，取值来自 02 §3；`RegistrationStatusFilter`（`:15`）仅用于查询参数，未污染报名状态类型。

### 1.4 公共约定 —— ✅ 通过（含 2 处合并）

- **四态**：9 个数据视图全部使用 `useAsyncState` + `Empty/Error/Loading/ForbiddenState`，代表性证据：
  - `EventListView.vue:197`（`:84-87` 四态）
  - `EventDetailView.vue:133`（`:3,16,17`）
  - `EventEditView.vue:264`（`:8-10`）
  - `MyRegistrationsView.vue:188`（`:38-41`）
  - `EventManageView.vue:230`（`:44-46,99`）
  - `RegistrationManageView.vue:180,189,201`（列表/统计独立错误态 `:79-83`）
  - `CategoryManageView.vue:149`（`:24-26,60`）
  - `UserManageView.vue:233`（`:48-50,91`）
  - `AuditLogView.vue:219`（`:5,69-73`）
- **分页**：`usePagination` 统一 20/50/100（`src/composables/usePagination.ts:3-4`）；`EventListView:178`、`MyRegistrationsView:174`、`EventManageView:214`、`AuditLogView:157`、`UserManageView:216` 均服务端分页；名单页复用 store 的分页状态（`registration.ts:76-84` + `PaginationBar:118`）。分类页按 05 §3.8 未要求分页条，使用 `page_size=200` 全量筛选。
- **错误提示**：`resolveErrorMessage(toApiError(...))` 共 31 处；仅 3 处业务专用静态文案（`CategoryManageView.vue:309` 分类占用、`UserManageView.vue:449` 用户占用、`CopyText.vue:22` 复制失败），语义明确，不做合并。
- **权限判断**：统一走 `auth.hasRole()` / `usePermission().can()/hasRole()`（`stores/auth.ts`、`composables/usePermission.ts:9-22`）；页面证据 `EventManageView.vue:208`、`AuditLogView.vue:155`、`EventDetailView.vue:142-143`。唯一直接比较角色字符串的 `RegistrationManageView.vue` 已修复（见 §3）。
- **CSV 下载**：仅名单页触发，统一 `exportEventRegistrations` → `downloadCsvResponse`（`RegistrationManageView.vue:441-445`、`utils/csv.ts`）；导出前把未提交的筛选同步到 store，`status` 与 `q` 与页面筛选一致（`:429-444`）。
- **时间格式化**：展示统一 `formatDateTime`；查询参数统一 `toIsoWithOffset`（`utils/time.ts:17,24`，`EventListView:218-219,235`、`AuditLogView:196-197`）。`EventEditView.vue:287-295` 保留局部 `toApiTime/toInput`：日期选择器给出的是无时区字符串，必须按 `Asia/Shanghai` 解释（`dayjs.tz(value, APP_TIMEZONE)`）；而 `toIsoWithOffset` 对无时区输入按浏览器本地时区解释，二者语义不同，故不做机械替换。
- **已合并的明显重复**：
  1. 名单页 `canCheckIn` / `canCancel` 在 `RegistrationTable.vue` 与 `RegistrationCards.vue` 中逐字重复，且 `RegistrationManageView.vue` 的 `canAdminCancel` 是同一判定。现集中到 `src/utils/registration.ts:8,18`，三处调用（`RegistrationTable.vue:87-96`、`RegistrationCards.vue:85-94`、`RegistrationManageView.vue:372-379`）。
  2. `getEventStats` 重复实现（见 §1.1）。

### 1.5 端点调用清单 —— ✅ 通过

31 个端点中，前端使用 **29 个**；未使用的 2 个是 `/healthz`、`/readyz`（运维探针，05 未要求前端调用）。**无文档外调用**；除 `api/client.ts` 外无直接 `axios` 使用（`api/registrations.ts` 与 `utils/csv.ts` 仅 `import type { AxiosResponse }`）。

| # | 方法 路径 | 前端函数（file:line） | 使用位置 / 状态 |
| --- | --- | --- | --- |
| 1 | POST `/auth/login` | `api/auth.ts:12` `login` | `LoginView` → `stores/auth.ts` |
| 2 | POST `/auth/refresh` | `api/auth.ts:21` `refresh`；`api/client.ts:214` 内部单飞刷新 | 应用路径走 client 内部刷新；`api/auth.ts` 导出当前仅被测试 mock，属预留封装 |
| 3 | GET `/auth/me` | `api/auth.ts:30` `getMe` | `stores/auth.ts:67`，由 `router/guards.ts:35` 调用 |
| 4 | GET `/users` | `api/users.ts:12` | `UserManageView.vue:221` |
| 5 | POST `/users` | `api/users.ts:17` | `UserManageView.vue:412` |
| 6 | GET `/users/{id}` | `api/users.ts:23` | `UserManageView.vue:371` |
| 7 | PATCH `/users/{id}` | `api/users.ts:29` | `UserManageView.vue:402` |
| 8 | DELETE `/users/{id}` | `api/users.ts:35` | `UserManageView.vue:442` |
| 9 | GET `/categories` | `api/categories.ts:12` | `stores/category.ts:43`（列表/下拉）、`CategoryManageView.vue:140` |
| 10 | POST `/categories` | `api/categories.ts:17` | `CategoryManageView.vue:268`、`stores/category.ts:66` |
| 11 | PATCH `/categories/{id}` | `api/categories.ts:23` | `CategoryManageView.vue:175,265`、`stores/category.ts:72` |
| 12 | DELETE `/categories/{id}` | `api/categories.ts:32` | `CategoryManageView.vue:302`、`stores/category.ts:78` |
| 13 | GET `/events` | `api/events.ts:21` | 列表页 / 管理页（经 `stores/event.ts:37`） |
| 14 | POST `/events` | `api/events.ts:26` | `EventEditView.vue:485` |
| 15 | GET `/events/{id}` | `api/events.ts:32` | 详情页 / 编辑页 / 名单页 |
| 16 | PATCH `/events/{id}` | `api/events.ts:38` | `EventEditView.vue:482` |
| 17 | DELETE `/events/{id}` | `api/events.ts:47` | `EventManageView` / `EventStatusActions` |
| 18 | POST `/events/{id}/publish` | `api/events.ts:52` | 管理页 / 详情页操作组件 |
| 19 | POST `/events/{id}/cancel` | `api/events.ts:58` | 管理页（必填原因 1–500） |
| 20 | POST `/events/{id}/finish` | `api/events.ts:67` | 管理页（`now >= end_at` 才可用） |
| 21 | GET `/events/{id}/stats` | `api/events.ts:73`（`registrations.ts:19` 透传） | `stores/registration.ts:91` → 名单页统计卡 |
| 22 | GET `/events/{id}/registrations` | `api/registrations.ts:53` | `stores/registration.ts:76` |
| 23 | GET `/events/{id}/registrations/export` | `api/registrations.ts:64` | `RegistrationManageView.vue:441` |
| 24 | POST `/events/{id}/registrations` | `api/registrations.ts:22` | `EventDetailView.vue:190` |
| 25 | POST `/registrations/{id}/cancel` | `api/registrations.ts:30` | `EventDetailView.vue:209`、`MyRegistrationsView.vue:255`、`RegistrationManageView.vue:401`（admin） |
| 26 | PATCH `/registrations/{id}/check-in` | `api/registrations.ts:38` | `RegistrationManageView.vue:343` |
| 27 | GET `/me/registrations` | `api/registrations.ts:46` | `stores/registration.ts:57` → 我的报名页 |
| 28 | GET `/audit-logs` | `api/audit.ts:9` | `AuditLogView.vue:204` |
| 29 | GET `/healthz` | — | 未使用（运维探针，非前端职责） |
| 30 | GET `/readyz` | — | 未使用（同上） |
| 31 | PATCH `/admin/events/{id}/organizer` | `api/events.ts:79` | `EventManageView.vue:416`（仅 admin） |

### 1.6 测试与构建 —— ✅ 通过（附计数口径说明）

- 16 个 spec 文件 / 73 个用例全部通过；build、lint 全绿（见 §0）。
- 合并后的用例构成可完整对上，**不存在互相顶掉**：

| 批次（按 worker 报告归属） | 测试文件 | 用例数 |
| --- | --- | --- |
| FE-FOUNDATION | `api/client` 7、`router/guards` 6、`stores/auth` 4、`utils/time` 5 | 4 文件 / **22** |
| FE-EVENTS | `components/registration-actions` 8、`views/event-list` 5、`views/event-detail` 6、`views/event-manage` 4、`views/event-edit` 3、`views/my-registrations` 3 | 6 文件 / **29** |
| FE-REG | `api/registrations` 6、`api/audit` 3、`components/RegistrationCards` 4、`components/RegistrationStatsCards` 2、`views/registration-manage` 3、`views/audit-log` 4 | 6 文件 / **22** |
| **合计** |  | 16 文件 / **73** |

**关于「不少于 73 + 20」的口径纠正**：FE-EVENTS 报告的「73 用例全部通过」是其运行时看到的工作区**累计总数**，不是它自己新增的用例数——它只改了上表 6 个事件测试文件，这 6 个文件当前合计 29 例，无法单独构成 73。FE-REG 与 FE-EVENTS 在同一 worktree 上并发运行，FE-REG 完成时间晚约 80 秒，两者的最终 `npm run test` 看到的是同一份合并后的测试集，所以都报 73。实际合并集 = 22 + 29 + 22 = 73；「73 + 20 = 93」的前提把 FE-EVENTS 的累计总数误当成了增量，会把 FE-REG 的用例重复计数。**没有任何 worker 的测试被覆盖或丢失**；FE-REG 报告的「20 例」与当前其 6 个文件 22 例的差异，属报告口径/后续补充，均包含在 73 内。

### 1.7 已知待办：`EventEditView` 时间校验 —— ✅ 生产不受影响

- `EventEditView.vue:450-468` 的 `applyChronologyErrors()` 在 `submit()` 内（`:470-475`）于 `formRef.validate()` 之后再次校验时间先后；`tests/views/event-edit.spec.ts:71-117` 证明非法时间不会发请求（`postCalls === 0`）。
- 根因确认：`node_modules/async-validator/package.json` 声明 `main: dist-node/index.js`（CJS）、`module: dist-web/index.js`（ESM）；Vitest 将依赖外置给 Node，走 `main`，CJS 默认导出 interop 导致 Element Plus 表单规则在测试环境静默不触发。
- 生产不受影响：Vite 客户端构建默认按 `browser → module → ...` 解析，无 `browser` 字段时使用 `module`（ESM），不存在该 CJS interop；`npm run build` 通过。
- 处理结论：保留 `applyChronologyErrors()` 作为防御性兜底（对程序化赋值同样有效，行为正确）；未修改测试基建。残余：仓库无浏览器 E2E，未在生产 bundle 上实测 Element Plus 表单规则，建议后续 E2E 任务补一条真实表单校验用例。

---

## 2. 已修复项（3 组，均为最小改动）

| # | 文件 | 改动 | 理由 |
| --- | --- | --- | --- |
| 1 | `frontend/src/api/registrations.ts` | 删除重复的 `getEventStats` 实现，改为 `export { getEventStats } from './events'` | 05 §5.1 将 #21 归属 `events.ts`；消除两份同构实现，同时保持 store/tests 的 `@/api/registrations` 导入路径不变 |
| 2 | `frontend/src/views/RegistrationManageView.vue:154,165,178` | `auth.user?.role === 'admin'` → `usePermission().hasRole('admin')` | 05 §4/§6 要求权限判断统一走 `auth.hasRole()` / `usePermission()`，不散写角色字符串 |
| 3 | 新增 `frontend/src/utils/registration.ts`；改 `RegistrationTable.vue`、`RegistrationCards.vue`、`RegistrationManageView.vue` | 抽出 `canCheckInRegistration` / `canCancelRegistration`，表格、移动卡片、名单页共用同一判定 | 三处逐字重复（published + registered；admin + 未开始）；避免桌面/移动/页面级判定漂移 |

未改动：`api/client.ts`、路由路径与 `meta.roles`、所有测试文件、后端/部署/CI/文档。修改后 `test/build/lint` 复跑全绿。

---

## 3. 剩余风险与未合并项

| 级别 | 项 | 说明 / 建议 |
| --- | --- | --- |
| 中（协作口径） | 验收项「73 + 20」与实测 73 不一致 | 非代码缺陷；见 §1.6。建议验收按「合并后 73 例且三批文件均在」判定，而非两批总数相加 |
| 低 | 首屏 chunk ≈1.3 MB | Element Plus 全量注册（`main.ts`）导致 Vite 500 kB 警告；不影响功能。后续可按需引入或 `manualChunks` 拆包 |
| 低 | `confirmAction` 在两个页面重复 | `EventDetailView.vue:160-171` 与 `EventManageView.vue:281-292` 实现相同；可后续抽 `utils/confirm.ts`，本次未动以控制回归面 |
| 低 | 时间转换存在两套入口 | `utils/time.ts:24` 与 `EventEditView.vue:287`；语义不同（前者按浏览器时区解释无时区输入，后者强制 `Asia/Shanghai`），不宜直接合并；若要统一，应新增 `fromZonedInput()` 并替换编辑页 |
| 低 | 未使用的导出 | `api/auth.ts:21` `refresh`（client 内部已实现刷新）、`stores/category.ts:65-80` 的 `create/update/remove`（分类页直接调 API 后 `invalidate()`）。均为有效封装/预留，无行为风险 |
| 低 | 分类页无分页条 | 05 §3.8 未要求分页；`page_size=200` 与 05 §3.1 的下拉口径一致。若分类数可能 >200，需后续补分页 |
| 低（文档） | `frontend/README.md` 仍描述部分 store/页面为占位 | 与当前实现不符；本次边界禁止改文档，建议独立文档任务更新 |
