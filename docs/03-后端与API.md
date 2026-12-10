# 03 · 后端与 API

> 版本：v1.2 ｜ 日期：2026-12-02 ｜ 依据：02 的数据模型与状态机、00 的角色定义 ｜ 读者：后端、前端、测试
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
| 排序 | `sort=start_at,-created_at`，`-` 为降序；每端点白名单见 §5；服务端在所有排序末尾隐式追加 `id` 作为确定性 tie-breaker（如 `start_at,id`），保证翻页不重不漏 |
| 过滤 | 未识别的查询参数忽略；枚举值非法返回 422；可空字段排序统一 `NULLS LAST`（降序时 `NULLS FIRST`） |
| 追踪 | 客户端可传 `X-Request-Id`（8–64 位字母数字与连字符）；**合法客户端值优先；客户端未提供时使用网关（Nginx）注入的 `$request_id`；两者都没有则后端生成 UUID**（与 06 一致）；响应头与审计日志记录同一个值 |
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
| access token | 默认有效期 30 分钟（可由服务端环境变量 `ACCESS_TOKEN_EXPIRE_MINUTES` 配置，**配置上限 ≤30 分钟**，与 00 A7/08 R2 的「最长 30 分钟」风险口径一致；客户端以响应 `expires_in` 为准，示例中的 1800 仅为示意）；载荷 `sub`（用户 ID）、`role`、`typ=access`、`iat`、`exp` |
| refresh token | 有效期 7 天；载荷 `sub`、`typ=refresh`、`iat`、`exp`；**只能用于换发 access token** |
| 刷新 | `POST /auth/refresh` 校验 refresh 有效性、账号存在且 `status=active`，返回新的 access token；refresh 本身不轮换（有效期到期后需重新登录） |
| 登录 | 校验用户名 + 密码（Argon2id），失败统一返回 `AUTH_INVALID_CREDENTIALS`（不区分账号不存在/密码错误）；成功更新 `last_login_at` 并写 `auth.login` 日志 |
| 登出 | 无服务端接口；前端清除本地令牌即视为登出 |
| 停用账号 | 立即禁止新登录与刷新；已签发的 access token 在下一次过期前仍有效（最长 30 分钟），见 00 A7 |
| 存储 | 前端存 `localStorage`（access + refresh），配合 05 §4（令牌存储）、05 §10 D4 与 06 §5 的 CSP 与 XSS 防护；不接受在 URL 或 Cookie 中传递令牌 |
| 密码 | Argon2id（`time_cost=3, memory_cost=65536, parallelism=4` 为默认参数，可用环境变量覆盖）；数据库只存哈希；创建/重置时服务层校验密码长度至少 8 位（建议 12 位），拒绝常见弱密码 |
| 改密 | 本期不提供用户自助改密，仅管理员在用户编辑中重置（见 00 A6） |
| 登录限流 | 同一 `username + IP` 5 次/分钟，超限 429 `RATE_LIMITED`；成功登录后计数清零 |

令牌校验失败语义：

| 情况 | 返回 |
| --- | --- |
| 无 `Authorization` 头 | 401 `AUTH_TOKEN_INVALID` |
| 格式不是 `Bearer <token>` | 401 `AUTH_TOKEN_INVALID` |
| 签名错误或 `typ` 不符 | 401 `AUTH_TOKEN_INVALID` |
| 已过期 | 401 `AUTH_TOKEN_EXPIRED`（前端据此跳转登录或触发一次刷新） |
| 用户不存在/已软删 | 401 `AUTH_TOKEN_INVALID` |

> **停用不回收已签发的 access token**：access token 校验只验证签名、`typ`、`exp` 与用户存在性，不查 `users.status`；停用只阻止 `/auth/login` 与 `/auth/refresh`（返回 403 `AUTH_ACCOUNT_DISABLED`，见 §7）。旧 access token 最长 30 分钟内仍可用，与 00 A7、01 ADR-10、02 §3.2 口径一致。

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
| 查看活动详情 | 全部 | 本人的全部 + 他人已发布/已结束 + **本人有报名记录（任意状态）的已取消活动（只读）** | 已发布/已结束 + **本人有报名记录的活动（含已取消，只读）** |
| 创建活动 | 允许 | 允许 | — |
| 编辑活动 | 全部 | 本人 | — |
| 删除草稿活动 | 全部 | 本人 | — |
| 发布 / 取消 / 结束活动 | 全部 | 本人 | — |
| 转移活动组织者 | 允许（仅 `admin`） | — | — |
| 活动统计 | 全部 | 本人 | — |
| 报名名单 | 全部 | 本人活动 | — |
| 签到 | 全部 | 本人活动 | — |
| 导出名单 | 全部 | 本人活动 | — |
| 报名（本人） | 允许 | 允许 | 允许 |
| 取消报名 | 本人的 + 任意（订正） | 本人报名的 | 本人的 |
| 我的报名 | 本人 | 本人 | 本人 |
| 操作日志查询 | 允许 | — | — |

规则细化：

- `admin` 可对任意活动执行管理操作（代操作），日志记录真实操作人；不改变活动的 `organizer_id`（转移组织者使用 #31 专用接口）。
- 组织者访问他人草稿活动返回 **403**（资源存在但无权），不返回 404。
- 参与者访问草稿活动详情返回 **403**；访问已取消活动时，**本人有报名记录（任意状态）**则允许只读查看并返回 `cancel_reason`，未报名过的已取消活动仍返回 **403**。`organizer` 报名了他人活动、该活动被取消时，同样按此例外可只读查看（不因其 organizer 角色而获得他人活动的草稿可见性）。
- `admin` 可代任意用户取消报名（用于订正），日志 `actor_role=admin`，与 00 §4.3 一致。
- 删除用户前检查其是否有未删除活动或有效报名，存在则 409 `USER_IN_USE`；**本期不提供删除此类用户的路径**，管理员可将账号停用。活动阻塞可先通过 #31 转移组织者解除；但 `checked_in` 报名不可撤销、活动开始后的 `registered` 报名不可取消，因此这类用户本期不可删除。
- 所有列表查询必须带作用域，禁止「先查全量再前端过滤」。
- **统一校验顺序**：认证（401）→ 资源存在与可见性（404/403）→ 状态机（409）→ 字段/业务校验（422/409）→ 唯一约束（409）。不可见资源一律 403，不进入状态机判断；由此避免向无权用户泄露活动状态。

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
| 4 | GET | `/users` | 用户列表；过滤 `role`、`status`、`q`（用户名/显示名模糊）；排序 `username/created_at/last_login_at`，默认 `username` 升序 | admin | 是 | 200 |
| 5 | POST | `/users` | 创建用户（`username/display_name/role/password`，`email` 可选） | admin | 否 | 201 |
| 6 | GET | `/users/{id}` | 用户详情 | admin | 否 | 200 |
| 7 | PATCH | `/users/{id}` | 编辑 `display_name/email/role/status/password`；**`username` 不可修改** | admin | 否 | 200 |
| 8 | DELETE | `/users/{id}` | 软删除用户；有未删除活动或有效报名时 409 `USER_IN_USE` | admin | 否 | 204 |

### 5.3 分类

| # | 方法 | 路径 | 说明 | 权限 | 分页 | 成功 |
| --- | --- | --- | --- | --- | --- | --- |
| 9 | GET | `/categories` | 分类列表；`include_inactive`（仅 admin 生效）、`q`；排序 `sort_order/created_at/name`，默认 `sort_order,created_at` 升序；`sort=name` 按数据库排序规则（`locale=C` 码点序） | 登录 | 是 | 200 |
| 10 | POST | `/categories` | 创建分类 | admin | 否 | 201 |
| 11 | PATCH | `/categories/{id}` | 编辑 `name/description/sort_order/is_active` | admin | 否 | 200 |
| 12 | DELETE | `/categories/{id}` | 软删除分类（需无活动引用） | admin | 否 | 204 |

> 下拉选项场景使用 `page_size=200` 一次取全（分类总量预计 < 20）；本期不额外提供不分页接口。

### 5.4 活动

| # | 方法 | 路径 | 说明 | 权限 | 分页 | 成功 |
| --- | --- | --- | --- | --- | --- | --- |
| 13 | GET | `/events` | 活动列表；过滤 `q`（标题）、`category_id`、`status`、`start_from`、`start_to`（`start_at >= start_from` 且 `start_at < start_to`，左闭右开，按 `Asia/Shanghai` 解释）、`mine`（true 只看本人负责/当前归属的活动，organizer/admin 有效）；排序 `start_at/created_at/title`，默认 `start_at`；`sort=title` 按 `locale=C` 码点序 | 登录（按角色作用域） | 是 | 200 |
| 14 | POST | `/events` | 创建草稿活动 | organizer/admin | 否 | 201 |
| 15 | GET | `/events/{id}` | 活动详情（含 `active_count`、`registration_open`、`registration_closed_reason`、`is_registered`、`my_registration`、`cancel_reason`） | 登录（按角色作用域） | 否 | 200 |
| 16 | PATCH | `/events/{id}` | 部分更新（未出现的字段不变）；`draft` 可改全部字段；`published` 仅 `title/description/capacity/category_id`，锁定字段提交原值不报错；`cancelled`/`finished` 返回 409 `EVENT_STATUS_INVALID` | 当前组织者/admin | 否 | 200 |
| 17 | DELETE | `/events/{id}` | 删除草稿活动 | 当前组织者/admin | 否 | 204 |
| 18 | POST | `/events/{id}/publish` | 草稿 → 已发布 | 当前组织者/admin | 否 | 200 |
| 19 | POST | `/events/{id}/cancel` | 已发布 → 已取消，body 需 `cancel_reason`（1–500 字） | 当前组织者/admin | 否 | 200 |
| 20 | POST | `/events/{id}/finish` | 已发布 → 已结束；`now() < end_at` 时 409 `EVENT_NOT_FINISHED` | 当前组织者/admin | 否 | 200 |
| 21 | GET | `/events/{id}/stats` | 报名/签到统计；已取消活动仍返回历史统计（只读），`attendance_rate=null` | 当前组织者/admin | 否 | 200 |
| 22 | GET | `/events/{id}/registrations` | 报名名单；过滤 `status`（`registered/checked_in/cancelled/active/all`，默认 `active`）、`q`（用户名/显示名）；排序 `registered_at/checked_in_at`，默认 `-registered_at`；已取消活动返回只读名单 | 当前组织者/admin | 是 | 200 |
| 23 | GET | `/events/{id}/registrations/export` | 导出名单 CSV；过滤 `status`（默认 `active`）、`q`（用户名/显示名，匹配规则与 #22 完全相同）；已取消活动仍可导出（只读）；同一筛选条件下导出行数 = #22 名单条数 | 当前组织者/admin | 否 | 200 |
| 31 | PATCH | `/admin/events/{id}/organizer` | 转移活动组织者，body `organizer_id`；目标须为 `role=organizer` 且 `status=active`、不能等于当前组织者；任意未删除活动状态（含 `cancelled`/`finished`）均可转移；仅改 `organizer_id`，不改变活动状态、报名记录与统计；用于解除用户删除阻塞 | admin | 否 | 200 |

### 5.5 报名与签到

| # | 方法 | 路径 | 说明 | 权限 | 分页 | 成功 |
| --- | --- | --- | --- | --- | --- | --- |
| 24 | POST | `/events/{id}/registrations` | 本人报名该活动；新建返回 201，已取消记录重新激活返回 200 | 登录（本人） | 否 | 201/200 |
| 25 | POST | `/registrations/{id}/cancel` | 取消报名（活动开始前）；开始后 409 `REGISTRATION_CANCEL_CLOSED` | 本人/admin | 否 | 200 |
| 26 | PATCH | `/registrations/{id}/check-in` | 标记签到（活动须为 `published`） | 活动当前组织者/admin | 否 | 200 |
| 27 | GET | `/me/registrations` | 我的报名；过滤 `status`（`registered/checked_in/cancelled`，默认全部）、`event_status`（`draft` 不可见）；排序字段白名单仅 `registered_at`，默认 `-registered_at` | 登录 | 是 | 200 |

### 5.6 审计与健康检查

| # | 方法 | 路径 | 说明 | 权限 | 分页 | 成功 |
| --- | --- | --- | --- | --- | --- | --- |
| 28 | GET | `/audit-logs` | 操作日志；过滤 `q`（操作人用户名/显示名）、`actor_id`、`action`、`resource_type`、`resource_id`、`request_id`、`created_from`、`created_to`；排序字段白名单仅 `created_at`，默认 `-created_at` | admin | 是 | 200 |
| 29 | GET | `/healthz` | 存活检查；固定根路径 `/healthz`，不带 `/api/v1` | 公开 | 否 | 200 |
| 30 | GET | `/readyz` | 依赖就绪；固定根路径 `/readyz`，`SELECT 1` 失败 503 | 公开 | 否 | 200/503 |

> 健康检查路由统一为根路径 `/healthz`、`/readyz`，不在 `/api/v1` 前缀下；反向代理与探针按此配置。

### 5.7 端点 → 页面映射（与 05 对应）

| 页面 | 使用端点 |
| --- | --- |
| 登录 | 1 |
| 活动列表 | 13、9 |
| 活动详情 | 15、24、25 |
| 我的报名 | 27、25 |
| 活动管理 | 13（`mine=true`）、14、17、18、19、20、31 |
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

> `expires_in` 默认 1800 秒，但可由服务端 `ACCESS_TOKEN_EXPIRE_MINUTES` 调整，示例值仅作示意；客户端应以实际返回值为准，不写死 1800。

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
    "description": "面向全体员工的安全生产专题培训，含消防演练。",
    "category": { "id": "3a5b7c9d-1e2f-4a6b-8c0d-2e4f6a8b0c1d", "name": "培训" },
    "organizer": { "id": "0d0f7c1a-6b0e-4b8f-8c3d-1f2e3a4b5c6d", "display_name": "张组织" },
    "status": "draft",
    "start_at": "2026-12-10T14:00:00+08:00",
    "end_at": "2026-12-10T16:30:00+08:00",
    "location": "总部大楼 3 层多功能厅",
    "capacity": 80,
    "active_count": 0,
    "registration_deadline": "2026-12-08T18:00:00+08:00",
    "registration_open": false,
    "registration_closed_reason": "not_published",
    "is_registered": false,
    "my_registration": null,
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
    "registration_closed_reason": null,
    "is_registered": false,
    "my_registration": null,
    "published_at": "2026-12-02T10:20:00+08:00",
    "cancelled_at": null,
    "finished_at": null,
    "cancel_reason": null,
    "created_at": "2026-12-02T10:12:00+08:00",
    "updated_at": "2026-12-02T10:20:00+08:00"
  }
}
```

> `registration_open` 与 `registration_closed_reason` 由服务端同一次计算得出（`registration_open = reason IS NULL`），前端不自行推导；原因取值与优先级见 02 §3.7。`my_registration` 为本人报名摘要（`id/status/registered_at/cancelled_at/checked_in_at/checked_in_by`）或 `null`。已取消/已结束活动对有权查看者只读返回，`cancel_reason` 为活动取消原因（未取消为 `null`）；参与者仅对本人有报名记录的活动可见已取消详情。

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

> 上例仅展示关键字段；发布/取消/结束/编辑/转移组织者的完整响应均为 `EventDetail`（同 §6.3、§6.12）。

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
    "user": { "id": "7f6e5d4c-3b2a-4c1d-9e8f-7a6b5c4d3e2f", "username": "li01", "display_name": "李参与" },
    "status": "registered",
    "registered_at": "2026-12-03T09:01:00+08:00",
    "checked_in_at": null,
    "checked_in_by": null,
    "cancelled_at": null
  }
}
```

> 新建报名返回 `201`；若该用户此前取消过、本次复用原记录重新激活，返回 `200`（`id` 不变）。`checked_in_by` 为 `{id, username, display_name} | null`，未签到时为 `null`。

### 6.7 取消报名

```http
POST /api/v1/registrations/c1d2e3f4-a5b6-4c7d-8e9f-0a1b2c3d4e5f/cancel
Authorization: Bearer <access_token>
```

```json
{ "data": { "id": "c1d2e3f4-a5b6-4c7d-8e9f-0a1b2c3d4e5f", "event_id": "9b8c7d6e-5f4a-3b2c-1d0e-9f8a7b6c5d4e", "status": "cancelled", "cancelled_at": "2026-12-04T11:30:00+08:00" } }
```

> 上例仅展示关键字段；取消/签到完整响应为 `RegistrationSummary`（同 §6.9、§6.12）。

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
    "checked_in_by": { "id": "0d0f7c1a-6b0e-4b8f-8c3d-1f2e3a4b5c6d", "username": "organizer01", "display_name": "张组织" }
  }
}
```

> 上例仅展示关键字段，完整响应为 `RegistrationSummary`；`checked_in_by` 由 02 §5.4 的 uuid 外键映射为对象 `{id, username, display_name}` 或 `null`；签到后不可撤销。

### 6.9 名单与统计

```http
GET /api/v1/events/9b8c7d6e-5f4a-3b2c-1d0e-9f8a7b6c5d4e/registrations?status=checked_in&page=1&page_size=20
```

```json
{
  "data": [
    {
      "id": "c1d2e3f4-a5b6-4c7d-8e9f-0a1b2c3d4e5f",
      "event_id": "9b8c7d6e-5f4a-3b2c-1d0e-9f8a7b6c5d4e",
      "user": { "id": "7f6e5d4c-3b2a-4c1d-9e8f-7a6b5c4d3e2f", "username": "li01", "display_name": "李参与" },
      "status": "checked_in",
      "registered_at": "2026-12-03T09:01:00+08:00",
      "cancelled_at": null,
      "checked_in_at": "2026-12-10T13:52:00+08:00",
      "checked_in_by": { "id": "0d0f7c1a-6b0e-4b8f-8c3d-1f2e3a4b5c6d", "username": "organizer01", "display_name": "张组织" }
    }
  ],
  "meta": { "page": 1, "page_size": 20, "total": 1, "total_pages": 1 }
}
```

> 名单每行统一返回 `user: {id, username, display_name}` 与 `checked_in_by: {id, username, display_name} | null`，字段名/类型与 02 §5.4 对齐。已取消活动仍返回历史名单，但页面与接口均为只读（不可签到）；名单默认 `status=active`。筛选别名 `active/all` 的展开见 02 §3.4。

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

口径：`active_count = registered_count + checked_in_count`；`remaining = max(capacity - active_count, 0)`；`attendance_rate = checked_in_count / active_count`（`active_count=0` 时为 0），保留 3 位小数。已取消活动仍按有效报名统计 `active_count`（取消活动不改写报名记录，见 02 §6.1），但 `attendance_rate` 无业务意义，返回 `null`。

### 6.10 导出 CSV

```http
GET /api/v1/events/9b8c7d6e-5f4a-3b2c-1d0e-9f8a7b6c5d4e/registrations/export?status=active&q=%E5%8F%82%E4%B8%8E
Authorization: Bearer <access_token>

HTTP/1.1 200 OK
Content-Type: text/csv; charset=utf-8
Content-Disposition: attachment; filename="event-9b8c7d6e-registrations-20261210.csv"
```

```csv
序号,用户名,显示名,报名状态,报名时间,签到时间,签到人
1,li01,李参与,已报名,2026-12-03 09:01,,
2,wang02,王参与,已签到,2026-12-03 10:15,2026-12-10 13:52,张组织
```

约定：
- UTF-8 **带 BOM**（Excel 直接打开不乱码）；时间按 `Asia/Shanghai` 格式化为 `YYYY-MM-DD HH:mm`。
- 列固定为 **7 列**：序号、用户名、显示名、报名状态、报名时间、签到时间、**签到人**。签到人取 `checked_in_by` 的 `display_name`，未签到或操作人已删除时为空。
- `status=active`（默认，仅 `registered` + `checked_in`）/`registered`/`checked_in`/`cancelled`/`all`；`q` 为可选关键词（用户名/显示名），**匹配规则与 #22 完全相同**（两个端点共用同一筛选参数解析，URL 编码；示例中 `%E5%8F%82%E4%B8%8E` 即「参与」）。导出默认值与名单页一致（`active`），并跟随当前筛选条件；**同一组筛选参数下，CSV 数据行数必须等于 #22 返回的 `meta.total`**（覆盖 `status`、`q` 及二者组合，验收口径见 00 P7 与 08 T-19）。
- 排序固定 `registered_at ASC, id ASC`；无论是否有数据均返回 200，无数据时返回 BOM + 仅表头。
- 导出前对所有文本单元格做 CSV 公式注入防护：以 `= + - @` 开头的值前置 `'`，并按 CSV 规则转义逗号、双引号与换行。
- 每次导出在开始流式响应前用独立事务写一条 `registration.export` 日志（见 §9.3）。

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

### 6.12 公共 DTO 定义

> 字段类型以 02 为准；下表是 03 的响应契约。外键 `xxx_id` 在响应中统一映射为嵌套对象（`category`、`organizer`、`user`、`checked_in_by`），不直接输出裸 UUID。所有时间为 ISO 8601 `+08:00` 字符串，可空字段返回 `null`。

**UserSummary**（`user` / `actor` 的最小对象；`organizer` 使用专用对象 `{id, display_name}`，不含 `username`，见 EventDetail）

| 字段 | 类型 | 可空 | 说明 |
| --- | --- | --- | --- |
| `id` | uuid | 否 | 用户 ID |
| `username` | string | 否 | 登录名 |
| `display_name` | string | 否 | 展示名 |

**UserDetail**

| 字段 | 类型 | 可空 | 说明 |
| --- | --- | --- | --- |
| `id` | uuid | 否 | — |
| `username` | string | 否 | 创建后不可修改 |
| `display_name` | string | 否 | — |
| `email` | string | 是 | 未设置为 `null` |
| `role` | `user_role` | 否 | 02 §3.1 |
| `status` | `user_status` | 否 | 02 §3.2 |
| `last_login_at` | timestamp | 是 | 从未登录为 `null` |
| `created_at` | timestamp | 否 | — |
| `updated_at` | timestamp | 否 | — |

**Category**

| 字段 | 类型 | 可空 | 说明 |
| --- | --- | --- | --- |
| `id` | uuid | 否 | — |
| `name` | string | 否 | 未删除记录内唯一 |
| `description` | string | 是 | — |
| `sort_order` | integer | 否 | 升序 |
| `is_active` | boolean | 否 | 停用后不出现在参与者筛选 |
| `created_at` / `updated_at` | timestamp | 否 | — |

**EventSummary**（列表项，不含大字段）

| 字段 | 类型 | 可空 | 说明 |
| --- | --- | --- | --- |
| `id` | uuid | 否 | — |
| `title` | string | 否 | — |
| `category` | `{id, name}` | 否 | 分类 |
| `status` | `event_status` | 否 | 02 §3.3 |
| `start_at` / `end_at` | timestamp | 否 | — |
| `location` | string | 否 | — |
| `capacity` | integer | 否 | — |
| `active_count` | integer | 否 | `registered` + `checked_in` |
| `registration_deadline` | timestamp | 否 | — |

**EventDetail**（详情 / 创建 / 编辑 / 状态动作响应）

| 字段 | 类型 | 可空 | 说明 |
| --- | --- | --- | --- |
| `id` | uuid | 否 | — |
| `title` | string | 否 | — |
| `description` | string | 是 | — |
| `category` | `{id, name}` | 否 | — |
| `organizer` | `{id, display_name}` | 否 | 当前组织者专用对象（不含 `username`） |
| `status` | `event_status` | 否 | — |
| `start_at` / `end_at` | timestamp | 否 | — |
| `location` | string | 否 | — |
| `capacity` | integer | 否 | — |
| `active_count` | integer | 否 | — |
| `registration_deadline` | timestamp | 否 | — |
| `registration_open` | boolean | 否 | 服务端计算 |
| `registration_closed_reason` | string \| null | 是 | 02 §3.7；`null` 表示可报名 |
| `is_registered` | boolean | 否 | 当前用户是否存在有效报名 |
| `my_registration` | `MyRegistration` \| null | 是 | 当前用户报名摘要 |
| `published_at` / `cancelled_at` / `finished_at` | timestamp | 是 | 未发生为 `null` |
| `cancel_reason` | string | 是 | 活动取消原因；未取消为 `null` |
| `created_at` / `updated_at` | timestamp | 否 | — |

**RegistrationSummary**（名单行 / 报名响应）

| 字段 | 类型 | 可空 | 说明 |
| --- | --- | --- | --- |
| `id` | uuid | 否 | 报名记录 ID |
| `event_id` | uuid | 否 | 活动 ID |
| `user` | `UserSummary` | 否 | 报名人 |
| `status` | `registration_status` | 否 | 02 §3.4 |
| `registered_at` | timestamp | 否 | — |
| `cancelled_at` | timestamp | 是 | — |
| `checked_in_at` | timestamp | 是 | — |
| `checked_in_by` | `UserSummary` \| null | 是 | 由 02 §5.4 外键映射；未签到时 `null` |

**MyRegistration**（我的报名列表项）

| 字段 | 类型 | 可空 | 说明 |
| --- | --- | --- | --- |
| `id` | uuid | 否 | 报名记录 ID |
| `event` | `{id, title, status, start_at, end_at, location, cancel_reason}` | 否 | 活动摘要；`cancel_reason` 供已取消活动展示 |
| `status` | `registration_status` | 否 | — |
| `registered_at` | timestamp | 否 | — |
| `cancelled_at` | timestamp | 是 | — |
| `checked_in_at` | timestamp | 是 | — |
| `checked_in_by` | `UserSummary` \| null | 是 | — |

**AuditLog**

| 字段 | 类型 | 可空 | 说明 |
| --- | --- | --- | --- |
| `id` | uuid | 否 | — |
| `actor` | `UserSummary` \| null | 是 | 无操作人时为 `null` |
| `actor_role` | string | 否 | `admin/organizer/participant` |
| `action` | string | 否 | 02 §3.5 |
| `resource_type` | string | 否 | 02 §3.6 |
| `resource_id` | uuid \| null | 是 | 登录等无目标为 `null` |
| `summary` | string \| null | 是 | — |
| `detail` | object \| null | 是 | 脱敏后的字段差异 |
| `ip` | string \| null | 是 | — |
| `request_id` | string \| null | 是 | 与响应头一致 |
| `created_at` | timestamp | 否 | — |

**EventStats**

| 字段 | 类型 | 可空 | 说明 |
| --- | --- | --- | --- |
| `capacity` | integer | 否 | — |
| `active_count` | integer | 否 | `registered_count + checked_in_count` |
| `registered_count` | integer | 否 | — |
| `checked_in_count` | integer | 否 | — |
| `cancelled_count` | integer | 否 | — |
| `remaining` | integer | 否 | `max(capacity - active_count, 0)` |
| `attendance_rate` | number \| null | 是 | 3 位小数；活动已取消时为 `null`，前端展示为「不适用」（见 05） |

**PageMeta**：`page`、`page_size`、`total`、`total_pages`，均为 integer。
**ErrorBody**：`error: { code: string, message: string, details?: object, request_id: string }`（见 §2.2）。
**Health**：`{"status": "ok"}`；`/readyz` 额外返回 `checks: {db: "ok"}`。

### 6.13 端点请求/响应 schema 摘要

> 下表与 §5 端点编号一一对应；请求字段均按 JSON 提交（GET 为查询参数），`?` 表示可选。响应统一包在 `data` 中，列表额外带 `meta`（见 §2.1）。未列出的错误以 §7 为准。

| # | 请求字段 / 查询参数 | 成功响应 | 主要错误 |
| --- | --- | --- | --- |
| 1 | `username`、`password` | 200 `{access_token, refresh_token, token_type, expires_in, user: AuthUser}` | 401 `AUTH_INVALID_CREDENTIALS`、403 `AUTH_ACCOUNT_DISABLED`、429 |
| 2 | `refresh_token` | 200 `{access_token, token_type, expires_in}` | 401 token 类、403 `AUTH_ACCOUNT_DISABLED` |
| 3 | — | 200 `AuthUser`（`UserSummary` + `role` + `status`） | 401 |
| 4 | `role?`、`status?`、`q?`、`page?`、`page_size?`、`sort?` | 200 `UserDetail[]` + meta | 401/403 |
| 5 | `username`、`display_name`、`role?`、`password`、`email?` | 201 `UserDetail` | 409 `USERNAME_TAKEN`/`EMAIL_TAKEN`、422 |
| 6 | — | 200 `UserDetail` | 404 |
| 7 | `display_name?`、`email?`、`role?`、`status?`、`password?`（`username` 不可提交） | 200 `UserDetail` | 409 `EMAIL_TAKEN`/`USER_LAST_ADMIN`/`USER_SELF_OPERATION`、422 |
| 8 | — | 204 无体 | 409 `USER_IN_USE`/`USER_LAST_ADMIN`/`USER_SELF_OPERATION` |
| 9 | `include_inactive?`、`q?`、`page?`、`page_size?`、`sort?` | 200 `Category[]` + meta | 401 |
| 10 | `name`、`description?`、`sort_order?`、`is_active?` | 201 `Category` | 409 `CATEGORY_NAME_TAKEN`、422 |
| 11 | 同 #10，均可选 | 200 `Category` | 409 `CATEGORY_NAME_TAKEN`、422 |
| 12 | — | 204 无体 | 409 `CATEGORY_IN_USE` |
| 13 | `q?`、`category_id?`、`status?`、`start_from?`、`start_to?`、`mine?`、`page?`、`page_size?`、`sort?` | 200 `EventSummary[]` + meta | 401/403 |
| 14 | `title`、`description?`、`category_id`、`start_at`、`end_at`、`location`、`capacity`、`registration_deadline` | 201 `EventDetail` | 409 `CATEGORY_INACTIVE`、422 `EVENT_TIME_INVALID` |
| 15 | — | 200 `EventDetail` | 403 `FORBIDDEN`、404 |
| 16 | 部分字段：`title?`、`description?`、`capacity?`、`category_id?`；`draft` 可提交全部字段（含 `start_at`/`end_at`/`location`/`registration_deadline`），`published` 仅这 4 项 | 200 `EventDetail` | 409 `EVENT_FIELD_LOCKED`/`EVENT_CAPACITY_BELOW_REGISTERED`/`EVENT_STATUS_INVALID`/`CATEGORY_INACTIVE`、422 |
| 17 | — | 204 无体 | 409 `EVENT_STATUS_INVALID`（非草稿） |
| 18 | —（无请求体） | 200 `EventDetail` | 409 `EVENT_STATUS_INVALID`/`CATEGORY_INACTIVE`、422 `EVENT_TIME_INVALID` |
| 19 | `cancel_reason`（1–500 字） | 200 `EventDetail` | 409 `EVENT_STATUS_INVALID`、422 |
| 20 | —（无请求体） | 200 `EventDetail` | 409 `EVENT_NOT_FINISHED`/`EVENT_STATUS_INVALID` |
| 21 | — | 200 `EventStats` | 403/404 |
| 22 | `status?`、`q?`、`page?`、`page_size?`、`sort?` | 200 `RegistrationSummary[]` + meta | 403/404 |
| 23 | `status?`（默认 `active`）、`q?`（用户名/显示名，匹配规则同 #22） | 200 `text/csv`（7 列，见 §6.10；同一筛选下行数 = #22 `meta.total`） | 403/404/422/429 |
| 24 | —（无请求体） | 201（新建）/200（重新激活）`RegistrationSummary` | 409 `REGISTRATION_FULL`/`REGISTRATION_CLOSED`/`REGISTRATION_DUPLICATED`/`EVENT_NOT_PUBLISHED` |
| 25 | —（无请求体） | 200 `RegistrationSummary` | 409 `REGISTRATION_STATUS_INVALID`/`REGISTRATION_CANCEL_CLOSED`/`EVENT_NOT_PUBLISHED` |
| 26 | —（无请求体） | 200 `RegistrationSummary` | 409 `REGISTRATION_STATUS_INVALID`/`EVENT_NOT_PUBLISHED` |
| 27 | `status?`（三个原值）、`event_status?`、`page?`、`page_size?`、`sort?`（仅 `registered_at`） | 200 `MyRegistration[]` + meta | 401/422 |
| 28 | `q?`、`actor_id?`、`action?`、`resource_type?`、`resource_id?`、`request_id?`、`created_from?`、`created_to?`、`page?`、`page_size?`、`sort?`（仅 `created_at`） | 200 `AuditLog[]` + meta | 401/403/422 |
| 29 | — | 200 `{"status":"ok"}` | — |
| 30 | — | 200 `{"status":"ok","checks":{"db":"ok"}}` | 503 `SERVICE_UNAVAILABLE` |
| 31 | `organizer_id`（目标用户；须存在且未删除、`role=organizer`、`status=active`，且不等于当前 `organizer_id`） | 200 `EventDetail`（`organizer` 已更新） | 403、404、409 `EVENT_ORGANIZER_UNCHANGED`、422 `EVENT_ORGANIZER_INVALID` |

补充示例（#19 活动取消、#28 日志查询、#31 转移组织者）：

```json
{ "data": { "id": "9b8c7d6e-5f4a-3b2c-1d0e-9f8a7b6c5d4e", "status": "cancelled", "cancelled_at": "2026-12-09T10:00:00+08:00", "cancel_reason": "场地临时检修" } }
```

```http
GET /api/v1/audit-logs?action=registration.export&request_id=0f5e8f0c-3a1f-4b0e-9c33-7f0e2f7a9d21&page=1&page_size=20
```

```json
{
  "data": [
    {
      "id": "a1b2c3d4-e5f6-4a7b-8c9d-0e1f2a3b4c5d",
      "actor": { "id": "0d0f7c1a-6b0e-4b8f-8c3d-1f2e3a4b5c6d", "username": "organizer01", "display_name": "张组织" },
      "actor_role": "organizer",
      "action": "registration.export",
      "resource_type": "event",
      "resource_id": "9b8c7d6e-5f4a-3b2c-1d0e-9f8a7b6c5d4e",
      "summary": "导出活动报名名单（status=active）",
      "detail": { "status": "active", "rows": 37 },
      "ip": "10.0.0.8",
      "request_id": "0f5e8f0c-3a1f-4b0e-9c33-7f0e2f7a9d21",
      "created_at": "2026-12-10T09:00:00+08:00"
    }
  ],
  "meta": { "page": 1, "page_size": 20, "total": 1, "total_pages": 1 }
}
```

```json
{ "data": { "id": "9b8c7d6e-5f4a-3b2c-1d0e-9f8a7b6c5d4e", "organizer": { "id": "7f6e5d4c-3b2a-4c1d-9e8f-7a6b5c4d3e2f", "display_name": "李组织" }, "updated_at": "2026-12-05T15:30:00+08:00" } }
```

> `AuthUser` = `{id, username, display_name, role, status}`。所有资源动作响应（发布/取消/结束/编辑/转移组织者）返回 `EventDetail`，不返回裸 ID；`RegistrationSummary` 同时用于名单、报名、取消、签到响应。
>
> `#31` 转移组织者使用审计动作 `event.transfer`，`detail` 记录旧/新 `organizer_id`（如 `{"organizer_id":{"from":"<旧>","to":"<新>"}}`），不复用 `event.update`；活动状态不受限制（含 `cancelled`/`finished` 终态），转移不改变活动状态、报名记录与统计（见 02 §3.5、§6.1）。

## 7. 错误码表

| code | HTTP | 含义 | 触发条件 |
| --- | --- | --- | --- |
| `AUTH_INVALID_CREDENTIALS` | 401 | 用户名或密码错误 | 登录失败（不区分账号是否存在） |
| `AUTH_TOKEN_INVALID` | 401 | 令牌无效 | 缺失、格式错误、签名错误、用户不存在 |
| `AUTH_TOKEN_EXPIRED` | 401 | 令牌已过期 | access/refresh `exp` 已过 |
| `AUTH_ACCOUNT_DISABLED` | 403 | 账号已停用 | 登录或刷新时 `users.status=disabled`；access token 校验不查用户状态（旧 token 最长 30 分钟仍可用） |
| `FORBIDDEN` | 403 | 无权限 | 角色不允许或资源不归属本人 |
| `NOT_FOUND` | 404 | 资源不存在 | ID 无效或已软删除 |
| `VALIDATION_ERROR` | 422 | 参数校验失败 | 类型/长度/枚举/格式错误，`details.fields` 给出明细 |
| `EVENT_STATUS_INVALID` | 409 | 当前状态不允许该操作 | 状态机 §6.1 之外的流转 |
| `EVENT_NOT_PUBLISHED` | 409 | 活动未发布 | 对非已发布活动报名/取消/签到（调用者有权查看该活动时） |
| `EVENT_NOT_FINISHED` | 409 | 活动尚未到结束时间 | `POST /events/{id}/finish` 时 `now() < end_at` |
| `EVENT_FIELD_LOCKED` | 409 | 字段已锁定 | 发布后修改时间/地点/报名截止且提交值与库中值不同，`details.fields` 列出字段 |
| `EVENT_TIME_INVALID` | 422 | 时间不合法 | `end_at <= start_at`、`deadline > start_at`、发布时时间已过 |
| `EVENT_CAPACITY_BELOW_REGISTERED` | 409 | 容量低于已报名数 | 编辑容量时 `capacity < active_count` |
| `EVENT_ORGANIZER_UNCHANGED` | 409 | 目标组织者与当前相同 | #31 的 `organizer_id` 等于当前 `organizer_id` |
| `EVENT_ORGANIZER_INVALID` | 422 | 目标组织者不合法 | #31 目标用户非 `organizer` 或 `status` 非 `active`，`details.field=organizer_id` |
| `REGISTRATION_FULL` | 409 | 名额已满 | `active_count >= capacity` |
| `REGISTRATION_CLOSED` | 409 | 报名已关闭 | 已过截止时间或活动已开始 |
| `REGISTRATION_DUPLICATED` | 409 | 已报名 | 同一用户存在有效报名，`details.registration_id` 给出记录 ID |
| `REGISTRATION_STATUS_INVALID` | 409 | 报名状态不允许该操作 | 取消已签到、签到已取消等 |
| `REGISTRATION_CANCEL_CLOSED` | 409 | 取消窗口已关闭 | 活动已开始（`now() >= start_at`）后取消报名 |
| `CATEGORY_IN_USE` | 409 | 分类被引用 | 删除分类时存在未删除活动 |
| `CATEGORY_INACTIVE` | 409 | 分类已停用 | 创建/编辑活动选择停用分类，或发布时分类被停用 |
| `CATEGORY_NAME_TAKEN` | 409 | 分类名已存在 | 创建/编辑分类与未删除分类重名，`details.field=name` |
| `USERNAME_TAKEN` | 409 | 用户名已存在 | 创建用户时用户名重复（用户名创建后不可修改） |
| `EMAIL_TAKEN` | 409 | 邮箱已存在 | 创建/编辑用户与未删除用户邮箱重复，`details.field=email` |
| `USER_IN_USE` | 409 | 用户仍被引用 | 软删除用户时存在未删除活动或有效报名，`details` 给出关联数量 |
| `USER_LAST_ADMIN` | 409 | 不能移除最后一个管理员 | 删除/降级最后一个 `admin` |
| `USER_SELF_OPERATION` | 409 | 不能对自己执行该操作 | 删除/停用自己 |
| `RATE_LIMITED` | 429 | 请求过于频繁 | 登录或导出限流触发，响应头 `Retry-After` 秒数 |
| `SERVICE_UNAVAILABLE` | 503 | 依赖不可用 | 数据库连接失败/连接池耗尽等依赖故障，或 `/readyz` 探测失败；可带 `Retry-After` |
| `INTERNAL_ERROR` | 500 | 服务器内部错误 | 未捕获的业务异常；日志带 `request_id`，不回传堆栈 |

> 网关层错误（Nginx 返回的 405 方法不允许、413 请求体过大）不走统一错误包，前端需按 HTTP 状态兜底归一为 `ApiError`（见 05 §5.2）。数据库等依赖故障统一 503 `SERVICE_UNAVAILABLE`，未捕获异常才是 500。

前端处理约定：`401` → 尝试刷新一次，仍失败跳登录；`403` → 无权限提示页/占位；`404` → 空状态或不存在提示；`409/422` → 表单或操作级提示，优先展示 `message`；`429` → 提示稍后再试；`5xx` → 通用错误并提供 `request_id`。

## 8. 异步任务 / SSE / Webhook

本期**无**异步任务、无 SSE、无 Webhook、无文件上传。规模上限统一为**并发 ≤30、单场报名 ≤500**（见 00 §6、01 §1/§5.2/ADR-01）；CSV 在请求内流式输出，单场 500 行的生成时间远低于接口超时。若未来单场规模显著增长（> 5000）或并发超过 30，升级路径见 01 §6 末尾的升级触发条件，届时引入后台任务并改写本文。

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
| 重复报名 | `uq_registrations_event_user` + 状态判断：已有效则 409 `REGISTRATION_DUPLICATED` 并返回已有记录 ID；已取消则在同一事务内复用记录重新激活，返回 200（`id` 不变） |
| 重复发布/结束/取消 | 状态机拒绝，409 `EVENT_STATUS_INVALID`，不会产生重复副作用 |
| 重复创建活动 | 不拦截；用户可删除草稿或保留，不做去重（标题不唯一） |
| 并发修改同一活动 | 事务内 `SELECT ... FOR UPDATE` 串行化；后提交者基于最新状态校验 |
| 报名状态流转并发（报名/取消/重新报名/签到） | 同一事务内先按「先活动行、后报名行」顺序对 `registrations` 行 `SELECT ... FOR UPDATE`，再校验状态并更新；或使用 `UPDATE ... WHERE id=:id AND status=:expected` 原子条件更新并检查受影响行数。禁止无锁读后更新，避免产生 `cancelled` 与 `checked_in_at` 并存等非法组合 |
| 最后管理员并发变更 | 统计 `admin` 数量与更新在同一事务内对 `users` 行加锁，避免并发降级到 0 个管理员 |
| 分类删除与活动创建并发 | 删除前锁定分类行并在同一事务内检查活动引用；活动创建/编辑读取同一分类行，避免引用已软删分类 |

### 9.3 审计

- 写操作由 service 层调用 `audit.record(action, resource_type, resource_id, summary, detail)`，与业务同事务提交。
- 记录内容：操作人、角色快照、动作、资源、关键字段新值、IP、`request_id`。
- 不记录：密码、令牌、完整请求体、响应体。
- 导出行为也记日志（谁在何时导出了哪个活动的名单、范围）：在开始流式响应前用独立事务写入 `registration.export`，再输出 CSV；传输中断仍保留「发起导出」的事实。
- 转移组织者（#31）记 `event.transfer`，`detail` 记录旧/新 `organizer_id`（`{"organizer_id":{"from":"<旧>","to":"<新>"}}`），不复用 `event.update`，保证 T-22「每个写操作有且仅有一条审计」的覆盖率。
- 查询接口 `GET /audit-logs` 仅 admin，默认按时间倒序分页；支持按 `request_id` 过滤，用于与响应头/应用日志关联排查。
- 审计表与 service 层 `audit.record` 钩子骨架在 M0 建表/搭建，**M1 起接入写操作**；M1–M3 每个新增写操作必须在同一里程碑接入（与 08 的 M0/M1 安排一致）。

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
| v1.1 | 2026-12-02 | 按审阅决策修订：停用 token 语义（D1）、名单/导出默认与 7 列（D2）、审计交付时点（D3）、已取消活动可见性与 `cancel_reason`（D5）、结束前置条件（D6）、取消活动只读语义（D7）、`USER_IN_USE` 与组织者转移接口（D8）；补公共 DTO 与端点 schema（S1-04）、`checked_in_by` 对象化（S1-03）、报名行锁（S1-05）、`request_id` 过滤、统一健康检查根路径及错误码/排序/导出细节 |
| v1.2 | 2026-12-02 | 复审收口：导出补 `q` 并明确「同筛选行数 = 名单条数」（W3-RR-S1-02）、organizer 已取消活动只读例外（W2R-S2-01）、`event.transfer` 审计与旧/新 `organizer_id`（W2R-S2-03）、#31 目标校验与 409/422（W2R-S2-04）、用户删除限制（W2R-S2-05）、`organizer_id` 为当前组织者（W2R-S2-06）、#16 状态边界（W2R-S2-07）、创建响应补齐 EventDetail 字段（W2R-S2-08）、`organizer` 类型注释与名单示例（W2R-S2-09/10）、请求 ID 优先级（W3-RR-S2-02）、access token 上限 ≤30 分钟、排序白名单、错误列与交叉引用修正（W1 残留/W2R-S3） |
