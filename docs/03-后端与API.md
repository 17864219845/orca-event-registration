# 03 · 后端与 API

> 版本：v1.0 ｜ 日期：2026-12-02 ｜ 依据：02 的数据模型与状态机、00 的角色定义 ｜ 读者：后端、前端、测试
>
> 本篇是接口契约的唯一来源；枚举取值、字段类型以 02 为准，本篇不重复定义取值。

## 1. 通用约定

| 项 | 约定 |
| --- | --- |
| Base URL | 生产 `https://<host>/api/v1`；本地 `http://localhost:8000/api/v1` |
| 版本 | 路径版本 `/api/v1`；破坏性变更升 `/api/v2`，本期不预置 |
| 内容类型 | 请求与响应 `application/json; charset=utf-8`；导出接口为 `text/csv; charset=utf-8` |
| 时间 | 输出 ISO 8601 带偏移，统一 `+08:00`（例：`2026-12-05T19:30:00+08:00`）；入参接受同时区格式，未带时区按 `Asia/Shanghai` 解释 |
| ID | 全部为 UUID 字符串，路径与响应中不使用自增数字 |
| 分页 | `page` 从 1 开始（默认 1），`page_size` 默认 20、最大 200；超出返回 422 |
| 排序 | `sort=start_at,-created_at`，`-` 为降序；每端点白名单见 §5 |
| 过滤 | 未识别的查询参数忽略；枚举值非法返回 422 |
| 追踪 | 客户端可传 `X-Request-Id`（8–64 位字母数字与连字符），否则服务端生成 UUID；响应头原样返回 |
| 认证 | `Authorization: Bearer <access_token>`；除登录、刷新、健康检查外全部需要 |
| 响应头 | `X-Request-Id`；导出接口额外有 `Content-Disposition` |
| 幂等 | 本期不引入 `Idempotency-Key`；写操作依靠唯一约束与状态机保证重复提交不会产生第二条数据（见 §9） |

## 2. 统一响应包与错误包

### 2.1 成功响应

详情与动作：

```json
{
  "data": {
    "id": "5f0c2f4e-8f4b-4b3e-9a1e-2a7f6c1d9b10"
  }
}
```

列表：

```json
{
  "data": [],
  "meta": {
    "page": 1,
    "page_size": 20,
    "total": 0,
    "total_pages": 0
  }
}
```

- `201` 用于创建成功，响应体同详情包；`204` 用于无返回体的删除（用户、分类、草稿活动），响应体为空。
- 分页 `meta` 固定四个字段；`total_pages = ceil(total / page_size)`，`total = 0` 时为 0。

### 2.2 错误响应

```json
{
  "error": {
    "code": "REGISTRATION_FULL",
    "message": "活动名额已满",
    "details": { "capacity": 50, "active_count": 50 },
    "request_id": "0f5e8f0c-3a1f-4b0e-9c33-7f0e2f7a9d21"
  }
}
```

| 字段 | 必填 | 说明 |
| --- | --- | --- |
| `code` | 是 | 大写下划线错误码，见 §7；前端按此映射提示，不解析 `message` |
| `message` | 是 | 面向用户的中文可读信息，不含内部细节 |
| `details` | 否 | 结构化补充（字段错误列表、当前容量等）；不得含敏感信息 |
| `request_id` | 是 | 与响应头一致，用于排查 |

字段校验失败（422）的 `details` 结构：

```json
{
  "fields": [
    { "field": "start_at", "message": "开始时间必须晚于当前时间" },
    { "field": "capacity", "message": "名额必须大于 0" }
  ]
}
```

## 3. 认证方式与令牌生命周期

| 项 | 方案 |
| --- | --- |
| 方案 | JWT（HS256），密钥来自环境变量 `SECRET_KEY`，仅服务端持有 |
| access token | 有效期 30 分钟；载荷 `sub`（用户 ID）、`role`、`typ=access`、`iat`、`exp` |
| refresh token | 有效期 7 天；载荷 `sub`、`typ=refresh`、`iat`、`exp`；**只能用于换发 access token** |
| 刷新 | `POST /auth/refresh` 校验 refresh 有效性、账号存在且 `status=active`，返回新的 access token；refresh 本身不轮换（有效期到期后需重新登录） |
| 登录 | 校验用户名 + 密码（Argon2id），失败统一返回 `AUTH_INVALID_CREDENTIALS`（不区分账号不存在/密码错误）；成功更新 `last_login_at` 并写 `auth.login` 日志 |
| 登出 | 无服务端接口；前端清除本地令牌即视为登出 |
| 停用账号 | 立即禁止新登录与刷新；已签发的 access token 在下一次过期前仍有效（最长 30 分钟），见 00 A7 |
| 存储 | 前端存 `localStorage`（access + refresh），配合 05 §6 的 CSP 与 XSS 防护；不接受在 URL 或 Cookie 中传递令牌 |
| 密码 | Argon2id（`time_cost=3, memory_cost=65536, parallelism=4` 为默认参数，可用环境变量覆盖）；数据库只存哈希 |
| 登录限流 | 同一 `username + IP` 5 次/分钟，超限 429 `RATE_LIMITED`；成功登录后计数清零 |

令牌校验失败语义：

| 情况 | 返回 |
| --- | --- |
| 无 `Authorization` 头 | 401 `AUTH_TOKEN_INVALID` |
| 格式不是 `Bearer <token>` | 401 `AUTH_TOKEN_INVALID` |
| 签名错误或 `typ` 不符 | 401 `AUTH_TOKEN_INVALID` |
| 已过期 | 401 `AUTH_TOKEN_EXPIRED`（前端据此跳转登录或触发一次刷新） |
| 用户不存在/已软删 | 401 `AUTH_TOKEN_INVALID` |
| 用户被停用 | 403 `AUTH_ACCOUNT_DISABLED` |

## 4. 角色权限矩阵

> 行 = 资源与操作，列 = 角色。`—` 表示禁止（403）。「本人」表示资源归属校验通过（活动的 `organizer_id`、报名的 `user_id`）。

| 资源 / 操作 | `admin` | `organizer` | `participant` |
| --- | --- | --- | --- |
| 登录 / 刷新 / 查看本人信息 | 允许 | 允许 | 允许 |
| 用户列表 / 详情 | 允许 | — | — |
| 创建 / 编辑 / 删除用户 | 允许 | — | — |
| 分类列表 | 允许（含停用） | 允许（仅启用） | 允许（仅启用） |
| 创建 / 编辑 / 删除分类 | 允许 | — | — |
| 活动列表 | 全部（含草稿） | 已发布/已结束 + 本人的全部 | 已发布/已结束 |
| 查看活动详情 | 全部 | 本人的全部 + 他人已发布/已结束 | 已发布/已结束 |
| 创建活动 | 允许 | 允许 | — |
| 编辑活动 | 全部 | 本人 | — |
| 删除草稿活动 | 全部 | 本人 | — |
| 发布 / 取消 / 结束活动 | 全部 | 本人 | — |
| 活动统计 | 全部 | 本人 | — |
| 报名名单 | 全部 | 本人活动 | — |
| 签到 | 全部 | 本人活动 | — |
| 导出名单 | 全部 | 本人活动 | — |
| 报名（本人） | 允许 | 允许 | 允许 |
| 取消报名 | 本人的 + 任意（订正） | 本人报名的 | 本人的 |
| 我的报名 | 本人 | 本人 | 本人 |
| 操作日志查询 | 允许 | — | — |

规则细化：

- `admin` 可对任意活动执行管理操作（代操作），日志记录真实操作人；不改变活动的 `organizer_id`。
- 组织者访问他人草稿活动返回 **403**（资源存在但无权），不返回 404。
- 参与者访问草稿或已取消活动详情返回 **403**。
- 所有列表查询必须带作用域，禁止「先查全量再前端过滤」。

## 5. 端点清单

> 所有路径前缀 `/api/v1`。分页列标注「是」的端点返回 `data + meta`。

### 5.1 认证

| # | 方法 | 路径 | 说明 | 权限 | 分页 | 成功 |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | POST | `/auth/login` | 用户名密码登录 | 公开 | 否 | 200 |
| 2 | POST | `/auth/refresh` | 用 refresh token 换 access token | 公开（需 refresh） | 否 | 200 |
| 3 | GET | `/auth/me` | 当前登录用户信息 | 登录 | 否 | 200 |

### 5.2 用户

| # | 方法 | 路径 | 说明 | 权限 | 分页 | 成功 |
| --- | --- | --- | --- | --- | --- | --- |
| 4 | GET | `/users` | 用户列表；过滤 `role`、`status`、`q`（用户名/显示名模糊）；排序 `username/created_at/last_login_at` | admin | 是 | 200 |
| 5 | POST | `/users` | 创建用户 | admin | 否 | 201 |
| 6 | GET | `/users/{id}` | 用户详情 | admin | 否 | 200 |
| 7 | PATCH | `/users/{id}` | 编辑 `display_name/email/role/status/password` | admin | 否 | 200 |
| 8 | DELETE | `/users/{id}` | 软删除用户 | admin | 否 | 204 |

### 5.3 分类

| # | 方法 | 路径 | 说明 | 权限 | 分页 | 成功 |
| --- | --- | --- | --- | --- | --- | --- |
| 9 | GET | `/categories` | 分类列表；`include_inactive`（仅 admin 生效）、`q`；排序 `sort_order/created_at/name` | 登录 | 是 | 200 |
| 10 | POST | `/categories` | 创建分类 | admin | 否 | 201 |
| 11 | PATCH | `/categories/{id}` | 编辑 `name/description/sort_order/is_active` | admin | 否 | 200 |
| 12 | DELETE | `/categories/{id}` | 软删除分类（需无活动引用） | admin | 否 | 204 |

> 下拉选项场景使用 `page_size=200` 一次取全（分类总量预计 < 20）；本期不额外提供不分页接口。

### 5.4 活动

| # | 方法 | 路径 | 说明 | 权限 | 分页 | 成功 |
| --- | --- | --- | --- | --- | --- | --- |
| 13 | GET | `/events` | 活动列表；过滤 `q`（标题）、`category_id`、`status`、`start_from`、`start_to`、`mine`（true 只看本人创建，organizer/admin 有效）；排序 `start_at/created_at/title`，默认 `start_at` | 登录（按角色作用域） | 是 | 200 |
| 14 | POST | `/events` | 创建草稿活动 | organizer/admin | 否 | 201 |
| 15 | GET | `/events/{id}` | 活动详情（含 `active_count`、`registration_open`、`is_registered`、`my_registration`） | 登录（按角色作用域） | 否 | 200 |
| 16 | PATCH | `/events/{id}` | 编辑活动（发布后仅 `title/description/capacity/category_id`） | 创建者/admin | 否 | 200 |
| 17 | DELETE | `/events/{id}` | 删除草稿活动 | 创建者/admin | 否 | 204 |
| 18 | POST | `/events/{id}/publish` | 草稿 → 已发布 | 创建者/admin | 否 | 200 |
| 19 | POST | `/events/{id}/cancel` | 已发布 → 已取消，body 需 `reason`（写入 `cancel_reason`） | 创建者/admin | 否 | 200 |
| 20 | POST | `/events/{id}/finish` | 已发布 → 已结束 | 创建者/admin | 否 | 200 |
| 21 | GET | `/events/{id}/stats` | 报名/签到统计 | 创建者/admin | 否 | 200 |
| 22 | GET | `/events/{id}/registrations` | 报名名单；过滤 `status`（`registered/checked_in/cancelled/active/all`，默认 `all`）、`q`（用户名/显示名）；排序 `registered_at/checked_in_at`，默认 `-registered_at` | 创建者/admin | 是 | 200 |
| 23 | GET | `/events/{id}/registrations/export` | 导出名单 CSV；`status` 默认 `active` | 创建者/admin | 否 | 200 |

### 5.5 报名与签到

| # | 方法 | 路径 | 说明 | 权限 | 分页 | 成功 |
| --- | --- | --- | --- | --- | --- | --- |
| 24 | POST | `/events/{id}/registrations` | 本人报名该活动 | 登录（本人） | 否 | 201 |
| 25 | POST | `/registrations/{id}/cancel` | 取消报名（活动开始前） | 本人/admin | 否 | 200 |
| 26 | PATCH | `/registrations/{id}/check-in` | 标记签到 | 活动创建者/admin | 否 | 200 |
| 27 | GET | `/me/registrations` | 我的报名；过滤 `status`、`event_status`；排序 `-registered_at` | 登录 | 是 | 200 |

### 5.6 审计与健康检查

| # | 方法 | 路径 | 说明 | 权限 | 分页 | 成功 |
| --- | --- | --- | --- | --- | --- | --- |
| 28 | GET | `/audit-logs` | 操作日志；过滤 `q`（操作人用户名/显示名）、`actor_id`、`action`、`resource_type`、`resource_id`、`created_from`、`created_to`；排序 `-created_at` | admin | 是 | 200 |
| 29 | GET | `/healthz` | 存活检查（不带 `/api/v1`） | 公开 | 否 | 200 |
| 30 | GET | `/readyz` | 依赖就绪（`SELECT 1`，失败 503） | 公开 | 否 | 200/503 |

### 5.7 端点 → 页面映射（与 05 对应）

| 页面 | 使用端点 |
| --- | --- |
| 登录 | 1 |
| 活动列表 | 13、9 |
| 活动详情 | 15、24、25 |
| 我的报名 | 27、25 |
| 活动管理 | 13（`mine=true`）、14、17、18、19、20 |
| 活动编辑 | 14 / 16、9、15 |
| 名单与签到 | 22、26、23、21、15 |
| 分类管理 | 9、10、11、12 |
| 用户管理 | 4、5、6、7、8 |
| 操作日志 | 28 |
| 全局（登录态/导航） | 2、3 |

## 6. 核心请求/响应示例

### 6.1 登录

```http
POST /api/v1/auth/login
Content-Type: application/json

{ "username": "organizer01", "password": "********" }
```

```json
{
  "data": {
    "access_token": "<jwt>",
    "refresh_token": "<jwt>",
    "token_type": "bearer",
    "expires_in": 1800,
    "user": {
      "id": "0d0f7c1a-6b0e-4b8f-8c3d-1f2e3a4b5c6d",
      "username": "organizer01",
      "display_name": "张组织",
      "role": "organizer",
      "status": "active"
    }
  }
}
```

### 6.2 创建活动（草稿）

```http
POST /api/v1/events
Authorization: Bearer <access_token>
Content-Type: application/json

{
  "title": "2026 年第四季度安全生产培训",
  "description": "面向全体员工的安全生产专题培训，含消防演练。",
  "category_id": "3a5b7c9d-1e2f-4a6b-8c0d-2e4f6a8b0c1d",
  "start_at": "2026-12-10T14:00:00+08:00",
  "end_at": "2026-12-10T16:30:00+08:00",
  "location": "总部大楼 3 层多功能厅",
  "capacity": 80,
  "registration_deadline": "2026-12-08T18:00:00+08:00"
}
```

```json
{
  "data": {
    "id": "9b8c7d6e-5f4a-3b2c-1d0e-9f8a7b6c5d4e",
    "title": "2026 年第四季度安全生产培训",
    "category": { "id": "3a5b7c9d-1e2f-4a6b-8c0d-2e4f6a8b0c1d", "name": "培训" },
    "organizer": { "id": "0d0f7c1a-6b0e-4b8f-8c3d-1f2e3a4b5c6d", "display_name": "张组织" },
    "status": "draft",
    "start_at": "2026-12-10T14:00:00+08:00",
    "end_at": "2026-12-10T16:30:00+08:00",
    "location": "总部大楼 3 层多功能厅",
    "capacity": 80,
    "active_count": 0,
    "registration_deadline": "2026-12-08T18:00:00+08:00",
    "published_at": null,
    "cancelled_at": null,
    "finished_at": null,
    "cancel_reason": null,
    "created_at": "2026-12-02T10:12:00+08:00",
    "updated_at": "2026-12-02T10:12:00+08:00"
  }
}
```

### 6.3 活动详情（参与者视角）

```http
GET /api/v1/events/9b8c7d6e-5f4a-3b2c-1d0e-9f8a7b6c5d4e
Authorization: Bearer <access_token>
```

```json
{
  "data": {
    "id": "9b8c7d6e-5f4a-3b2c-1d0e-9f8a7b6c5d4e",
    "title": "2026 年第四季度安全生产培训",
    "description": "面向全体员工的安全生产专题培训，含消防演练。",
    "category": { "id": "3a5b7c9d-1e2f-4a6b-8c0d-2e4f6a8b0c1d", "name": "培训" },
    "organizer": { "id": "0d0f7c1a-6b0e-4b8f-8c3d-1f2e3a4b5c6d", "display_name": "张组织" },
    "status": "published",
    "start_at": "2026-12-10T14:00:00+08:00",
    "end_at": "2026-12-10T16:30:00+08:00",
    "location": "总部大楼 3 层多功能厅",
    "capacity": 80,
    "active_count": 37,
    "registration_deadline": "2026-12-08T18:00:00+08:00",
    "registration_open": true,
    "is_registered": false,
    "my_registration": null,
    "published_at": "2026-12-02T10:20:00+08:00",
    "created_at": "2026-12-02T10:12:00+08:00",
    "updated_at": "2026-12-02T10:20:00+08:00"
  }
}
```

> `registration_open` 由服务端按「已发布 + 未截止 + 未开始 + 未满」计算，前端不自行推导；`my_registration` 为本人报名摘要（`id/status/registered_at/checked_in_at`）或 `null`。

### 6.4 活动列表

```http
GET /api/v1/events?status=published&category_id=3a5b7c9d-1e2f-4a6b-8c0d-2e4f6a8b0c1d&start_from=2026-12-01T00:00:00%2B08:00&page=1&page_size=20&sort=start_at
```

```json
{
  "data": [
    {
      "id": "9b8c7d6e-5f4a-3b2c-1d0e-9f8a7b6c5d4e",
      "title": "2026 年第四季度安全生产培训",
      "category": { "id": "3a5b7c9d-1e2f-4a6b-8c0d-2e4f6a8b0c1d", "name": "培训" },
      "status": "published",
      "start_at": "2026-12-10T14:00:00+08:00",
      "end_at": "2026-12-10T16:30:00+08:00",
      "location": "总部大楼 3 层多功能厅",
      "capacity": 80,
      "active_count": 37,
      "registration_deadline": "2026-12-08T18:00:00+08:00"
    }
  ],
  "meta": { "page": 1, "page_size": 20, "total": 1, "total_pages": 1 }
}
```

列表不返回 `description` 等大字段（02 §5.3 的完整字段只在详情返回）。

### 6.5 发布活动

```http
POST /api/v1/events/9b8c7d6e-5f4a-3b2c-1d0e-9f8a7b6c5d4e/publish
Authorization: Bearer <access_token>
```

```json
{ "data": { "id": "9b8c7d6e-5f4a-3b2c-1d0e-9f8a7b6c5d4e", "status": "published", "published_at": "2026-12-02T10:20:00+08:00" } }
```

### 6.6 报名

```http
POST /api/v1/events/9b8c7d6e-5f4a-3b2c-1d0e-9f8a7b6c5d4e/registrations
Authorization: Bearer <access_token>
```

```json
{
  "data": {
    "id": "c1d2e3f4-a5b6-4c7d-8e9f-0a1b2c3d4e5f",
    "event_id": "9b8c7d6e-5f4a-3b2c-1d0e-9f8a7b6c5d4e",
    "user": { "id": "7f6e5d4c-3b2a-4c1d-9e8f-7a6b5c4d3e2f", "display_name": "李参与" },
    "status": "registered",
    "registered_at": "2026-12-03T09:01:00+08:00",
    "checked_in_at": null,
    "cancelled_at": null
  }
}
```

### 6.7 取消报名

```http
POST /api/v1/registrations/c1d2e3f4-a5b6-4c7d-8e9f-0a1b2c3d4e5f/cancel
Authorization: Bearer <access_token>
```

```json
{ "data": { "id": "c1d2e3f4-a5b6-4c7d-8e9f-0a1b2c3d4e5f", "status": "cancelled", "cancelled_at": "2026-12-04T11:30:00+08:00" } }
```

### 6.8 签到

```http
PATCH /api/v1/registrations/c1d2e3f4-a5b6-4c7d-8e9f-0a1b2c3d4e5f/check-in
Authorization: Bearer <access_token>
```

```json
{
  "data": {
    "id": "c1d2e3f4-a5b6-4c7d-8e9f-0a1b2c3d4e5f",
    "status": "checked_in",
    "checked_in_at": "2026-12-10T13:52:00+08:00",
    "checked_in_by": { "id": "0d0f7c1a-6b0e-4b8f-8c3d-1f2e3a4b5c6d", "display_name": "张组织" }
  }
}
```

### 6.9 名单与统计

```http
GET /api/v1/events/9b8c7d6e-5f4a-3b2c-1d0e-9f8a7b6c5d4e/registrations?status=checked_in&page=1&page_size=20
```

```json
{
  "data": [
    {
      "id": "c1d2e3f4-a5b6-4c7d-8e9f-0a1b2c3d4e5f",
      "user": { "id": "7f6e5d4c-3b2a-4c1d-9e8f-7a6b5c4d3e2f", "username": "li01", "display_name": "李参与" },
      "status": "checked_in",
      "registered_at": "2026-12-03T09:01:00+08:00",
      "checked_in_at": "2026-12-10T13:52:00+08:00"
    }
  ],
  "meta": { "page": 1, "page_size": 20, "total": 1, "total_pages": 1 }
}
```

```http
GET /api/v1/events/9b8c7d6e-5f4a-3b2c-1d0e-9f8a7b6c5d4e/stats
```

```json
{
  "data": {
    "capacity": 80,
    "active_count": 37,
    "registered_count": 31,
    "checked_in_count": 6,
    "cancelled_count": 3,
    "remaining": 43,
    "attendance_rate": 0.162
  }
}
```

口径：`active_count = registered_count + checked_in_count`；`remaining = max(capacity - active_count, 0)`；`attendance_rate = checked_in_count / active_count`（`active_count=0` 时为 0），保留 3 位小数。

### 6.10 导出 CSV

```http
GET /api/v1/events/9b8c7d6e-5f4a-3b2c-1d0e-9f8a7b6c5d4e/registrations/export?status=active
Authorization: Bearer <access_token>

HTTP/1.1 200 OK
Content-Type: text/csv; charset=utf-8
Content-Disposition: attachment; filename="event-9b8c7d6e-registrations-20261210.csv"
```

```csv
序号,用户名,显示名,报名状态,报名时间,签到时间
1,li01,李参与,已报名,2026-12-03 09:01, 
2,wang02,王参与,已签到,2026-12-03 10:15,2026-12-10 13:52
```

约定：UTF-8 **带 BOM**（Excel 直接打开不乱码）；时间按 `Asia/Shanghai` 格式化为 `YYYY-MM-DD HH:mm`；列固定为 6 列；`status=active`（默认）/`registered`/`checked_in`/`cancelled`/`all`；每次导出写一条 `registration.export` 日志。

### 6.11 错误示例

```http
POST /api/v1/events/9b8c7d6e-5f4a-3b2c-1d0e-9f8a7b6c5d4e/registrations
```

```json
{
  "error": {
    "code": "REGISTRATION_FULL",
    "message": "活动名额已满",
    "details": { "capacity": 80, "active_count": 80 },
    "request_id": "4c1d9e8f-7a6b-5c4d-3e2f-1a0b9c8d7e6f"
  }
}
```

## 7. 错误码表

| code | HTTP | 含义 | 触发条件 |
| --- | --- | --- | --- |
| `AUTH_INVALID_CREDENTIALS` | 401 | 用户名或密码错误 | 登录失败（不区分账号是否存在） |
| `AUTH_TOKEN_INVALID` | 401 | 令牌无效 | 缺失、格式错误、签名错误、用户不存在 |
| `AUTH_TOKEN_EXPIRED` | 401 | 令牌已过期 | access/refresh `exp` 已过 |
| `AUTH_ACCOUNT_DISABLED` | 403 | 账号已停用 | `users.status=disabled` |
| `FORBIDDEN` | 403 | 无权限 | 角色不允许或资源不归属本人 |
| `NOT_FOUND` | 404 | 资源不存在 | ID 无效或已软删除 |
| `VALIDATION_ERROR` | 422 | 参数校验失败 | 类型/长度/枚举/格式错误，`details.fields` 给出明细 |
| `EVENT_STATUS_INVALID` | 409 | 当前状态不允许该操作 | 状态机 §6.1 之外的流转 |
| `EVENT_NOT_PUBLISHED` | 409 | 活动未发布 | 对非已发布活动报名/取消/签到 |
| `EVENT_FIELD_LOCKED` | 409 | 字段已锁定 | 发布后修改时间/地点，`details.fields` 列出字段 |
| `EVENT_TIME_INVALID` | 422 | 时间不合法 | `end_at <= start_at`、`deadline > start_at`、发布时时间已过 |
| `EVENT_CAPACITY_BELOW_REGISTERED` | 409 | 容量低于已报名数 | 编辑容量时 `capacity < active_count` |
| `REGISTRATION_FULL` | 409 | 名额已满 | `active_count >= capacity` |
| `REGISTRATION_CLOSED` | 409 | 报名已关闭 | 已过截止时间或活动已开始 |
| `REGISTRATION_DUPLICATED` | 409 | 已报名 | 同一用户存在有效报名，`details.registration_id` 给出记录 ID |
| `REGISTRATION_STATUS_INVALID` | 409 | 报名状态不允许该操作 | 取消已签到、签到已取消等 |
| `CATEGORY_IN_USE` | 409 | 分类被引用 | 删除分类时存在未删除活动 |
| `CATEGORY_INACTIVE` | 409 | 分类已停用 | 创建/编辑活动选择停用分类，或发布时分类被停用 |
| `USERNAME_TAKEN` | 409 | 用户名已存在 | 创建用户或改名重复 |
| `USER_LAST_ADMIN` | 409 | 不能移除最后一个管理员 | 删除/降级最后一个 `admin` |
| `USER_SELF_OPERATION` | 409 | 不能对自己执行该操作 | 删除/停用自己 |
| `RATE_LIMITED` | 429 | 请求过于频繁 | 登录或导出限流触发，响应头 `Retry-After` 秒数 |
| `SERVICE_UNAVAILABLE` | 503 | 依赖不可用 | `/readyz` 数据库探测失败 |
| `INTERNAL_ERROR` | 500 | 服务器内部错误 | 未捕获异常；日志带 `request_id`，不回传堆栈 |

前端处理约定：`401` → 尝试刷新一次，仍失败跳登录；`403` → 无权限提示页/占位；`404` → 空状态或不存在提示；`409/422` → 表单或操作级提示，优先展示 `message`；`429` → 提示稍后再试；`5xx` → 通用错误并提供 `request_id`。

## 8. 异步任务 / SSE / Webhook

本期**无**异步任务、无 SSE、无 Webhook、无文件上传。CSV 在请求内流式输出；单场 500 行的生成时间远低于接口超时。若未来单场规模显著增长（> 5000），升级路径见 01 §6 的升级触发条件，届时引入后台任务并改写本文。

## 9. 限流、幂等与审计

### 9.1 限流

| 范围 | 限制 | 存储 | 超限 |
| --- | --- | --- | --- |
| 登录 | 5 次/分钟（`username + IP`） | 进程内固定窗口 | 429 + `Retry-After` |
| 导出 | 5 次/分钟（用户） | 进程内固定窗口 | 429 + `Retry-After` |
| 其他写操作 | 不单独限流 | — | — |

单进程部署（`workers=1`）下进程内计数有效；若未来改为多 worker，需改为 Redis 或网关层限流（见 01 §6）。

### 9.2 幂等与重复提交

| 场景 | 处理 |
| --- | --- |
| 重复报名 | `uq_registrations_event_user` + 状态判断：已有效则 409 `REGISTRATION_DUPLICATED` 并返回已有记录 ID；已取消则复用记录重新激活 |
| 重复发布/结束/取消 | 状态机拒绝，409 `EVENT_STATUS_INVALID`，不会产生重复副作用 |
| 重复创建活动 | 不拦截；用户可删除草稿或保留，不做去重（标题不唯一） |
| 并发修改同一活动 | 事务内 `SELECT ... FOR UPDATE` 串行化；后提交者基于最新状态校验 |

### 9.3 审计

- 写操作由 service 层调用 `audit.record(action, resource_type, resource_id, summary, detail)`，与业务同事务提交。
- 记录内容：操作人、角色快照、动作、资源、关键字段新值、IP、`request_id`。
- 不记录：密码、令牌、完整请求体、响应体。
- 导出行为也记日志（谁在何时导出了哪个活动的名单、范围）。
- 查询接口 `GET /audit-logs` 仅 admin，默认按时间倒序分页。

## 10. 假设与待确认项

| # | 项 | 当前处理 |
| --- | --- | --- |
| C1 | 是否需要在活动详情返回报名名单摘要 | 不返回；名单仅组织者/管理员可见，参与者只看到人数 |
| C2 | 组织者能否代替他人报名 | 不能；报名始终以当前登录用户身份，避免代报带来的身份争议 |
| C3 | 管理员取消他人报名是否通知本人 | 不通知（本期无通知能力） |
| C4 | 活动列表默认是否只显示未来活动 | 否；默认按 `start_at` 升序展示全部可见活动，前端提供「即将开始/已结束」快捷筛选 |
| C5 | 导出是否需要按部门/角色筛选 | 无部门字段，本期不支持 |
| C6 | 密码重置后是否强制下线该用户 | 不支持强制下线（无状态令牌），旧 access token 最长 30 分钟有效 |

## 11. 变更记录

| 版本 | 日期 | 变更 |
| --- | --- | --- |
| v1.0 | 2026-12-02 | 首版：30 个端点、权限矩阵、错误码表 |
