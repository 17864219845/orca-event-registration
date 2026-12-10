# 前端（Vue 3 + TypeScript）

活动报名系统 SPA。契约来源：`docs/03-后端与API.md`、`docs/05-前端规划.md`。

## 命令

```bash
npm ci          # 按 package-lock.json 安装
npm run dev     # 本地开发，/api 代理到 http://localhost:8000
npm run build   # vue-tsc --noEmit && vite build
npm run test    # Vitest + MSW
npm run lint    # ESLint
```

环境变量见 `.env.example`（`VITE_API_BASE_URL`、`VITE_APP_VERSION`）。

## 目录

```text
src/
├─ api/          # client.ts（令牌/401 刷新/错误归一）+ 按资源拆分的模块
├─ components/   # 通用组件（四态、StatusTag、分页、CopyText、CapacityBar 等）
├─ composables/  # useAsyncState / usePagination / usePermission
├─ constants/    # 枚举文案、权限表、错误码文案（取自 02/03）
├─ layouts/      # AuthLayout / AdminLayout
├─ router/       # index.ts（全部路由）+ guards.ts（meta.roles）
├─ stores/       # auth / category（已实现），event / registration（占位）
├─ types/        # 按 03 手写的类型（5 个领域 + 通用）
├─ utils/        # time（Asia/Shanghai）、csv、tokenStorage
└─ views/        # 已实现登录/用户管理/分类管理，其余为占位视图
```

## 后续 worker 的文件边界

以下文件为带类型签名的空壳/占位，活动、报名、审计 worker 直接替换实现即可，**不要改动**
路由表、`api/client.ts`、类型导出入口与公共组件的行为约定：

- 视图：`views/EventListView.vue`、`EventDetailView.vue`、`EventManageView.vue`、
  `EventEditView.vue`、`MyRegistrationsView.vue`、`RegistrationManageView.vue`、
  `AuditLogView.vue`
- API：`api/events.ts`、`api/registrations.ts`、`api/audit.ts`
- Store：`stores/event.ts`、`stores/registration.ts`
- 领域组件：可在 `components/` 下新增活动/名单/审计专用组件

类型可追加，但不要与 `src/types` 既有字段/枚举冲突（枚举取值以 `docs/02` §3 为准）。

## 约定

- 令牌只存 `localStorage`；401 单航班刷新后重放，失败统一走 `resetSession()` 跳登录。
- 列表页服务端分页；四态统一用 `useAsyncState` + `LoadingState/EmptyState/ErrorState/ForbiddenState`。
- 权限判断用 `usePermission().can()`，不散写角色字符串；服务端仍是最终判定。
- 时间展示统一 `Asia/Shanghai`、`YYYY-MM-DD HH:mm`。
