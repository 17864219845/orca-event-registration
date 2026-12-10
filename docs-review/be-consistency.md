# BE-CONSISTENCY 后端横向一致性核查报告

- 任务：`task_c0666b1c6b78` / dispatch `ctx_6e2deb9c1aab`
- 工作区：`D:\project\testmu\orca-event-registration`
- 角色：BE-CONSISTENCY（横向一致性核查 + 最小修复）
- 日期：2026-12-02
- 范围：仅 `backend/`；未改 `frontend/`、`deploy/`、compose、CI、`docs/`
- 结论：**8 项核查全部完成；发现并修复 3 处真实不一致；质量门禁全绿（198 passed）**
- 重要限制：本机无可用 PostgreSQL/Docker，**未做实库执行与并发验证**；结论均基于代码、离线 OpenAPI 与离线 Alembic SQL

---

## 1. 核查结论总表

| # | 核查项 | 结论 | 关键证据 | 处置 |
| --- | --- | --- | --- | --- |
| 1 | 抽象唯一性（DI / UoW / 错误入口） | 通过 | 仅 `app/api/deps.py`；`app/core/deps.py` 不存在；`UnitOfWork` 协议唯一（`app/db/repositories/protocols.py:183`）；`SqlUnitOfWork` 唯一（`app/db/unit_of_work.py:21`）；错误处理器仅 `register_exception_handlers`（`app/core/errors.py:143`），在 `app/main.py:70` 注册一次 | 无需修改 |
| 2 | 路由 vs 文档 03 | 31 个文档端点全部实现，方法/路径/成功码一致；另有 1 个文档外扩展 `GET /audit-logs/{log_id}` | 见 §3 完整对照表 | 扩展端点保留，标记「文档外扩展」 |
| 3 | 错误码与统一错误包 | 通过 | `ErrorCode`（`app/core/errors.py:19-52`）覆盖文档 03 §7 全部错误码；所有业务错误经 `ApiError`/统一处理器输出 `{error:{code,message,details?,request_id}}`；唯一额外码 `METHOD_NOT_ALLOWED` 为应用层 405 兜底 | 不修改；文档外扩展记录在案 |
| 4 | 审计覆盖 | 通过 | 18 个 action 全部接入，写操作与业务同事务 `commit`；导出用独立事务先写 `registration.export` 再流式输出；`event.transfer` 未复用 `event.update` | 无需修改 |
| 5 | 导出契约 | 通过 | 默认 `active`、`status`/`q` 过滤、7 列含「签到人」、UTF-8 BOM、CRLF、流式响应、文件名 ASCII | 无需修改 |
| 6 | 时区 | 通过（代码层面） | 输入经 `ShanghaiInputDateTime`（`app/schemas/event.py:33`）；输出经 `ShanghaiDateTime`（`app/schemas/common.py:21`）；状态比较统一 `await uow.events.now()`（`app/db/repositories/event_repo.py:34-36`） | 无需修改 |
| 7 | 迁移完整性 | 通过（离线） | `alembic upgrade head --sql` 生成 4 枚举 + 5 表 + 全部约束/索引；`downgrade 0001_initial:base --sql` 可执行；离线元数据比对无缺项 | 无需修改；实库未验证 |
| 8 | 质量门禁 | 通过 | `ruff check .` 全绿；`mypy app` 57 files 无问题；`pytest` **198 passed** | 新增 1 条回归测试 |

---

## 2. 抽象唯一性核查

| 检查点 | 结果 | 证据 |
| --- | --- | --- |
| 是否存在 `app/core/deps.py` | **不存在**，无重复 DI 入口 | `ls app/core/deps.py` → No such file |
| 唯一 DI 模块 | `app/api/deps.py` | 全部路由与 service 依赖均从此导入；`app/api/deps.py:34-133` |
| UnitOfWork 协议 | 唯一定义 | `app/db/repositories/protocols.py:183` `class UnitOfWork(Protocol)` |
| UoW 实现 | 唯一实现 | `app/db/unit_of_work.py:21` `class SqlUnitOfWork` |
| 仓储导出 | 单一出口 | `app/db/repositories/__init__.py` 导出 5 个 SQL 仓储 |
| 错误处理器 | 单一注册点 | `app/core/errors.py:143`；`app/main.py:70` 仅调用一次 |
| 健康检查错误体 | 复用统一构造，非第二套处理器 | `app/core/errors.py:110` `build_error_body` |
| 路由注册 | `router.py` 注册 6 个子路由，无重复挂载 | `app/api/v1/router.py:9-14` |

**结论**：不存在重复的 DI / UnitOfWork / 错误入口；与 BE-REG 的扩展兼容。**保留现有唯一实现，未删除任何文件。**

---

## 3. 路由清单对照（文档 03 共 31 个）

说明：路径均带 `/api/v1` 前缀，健康检查除外。枚举方式为 `app.openapi()["paths"]`（当前 FastAPI 的 included router 为惰性对象，不能直接遍历 `app.routes`）。

### 3.1 认证 / 用户

| # | Method | Path | 权限 | 文档成功码 | 实现 | 实际 | 结论 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | POST | `/auth/login` | 公开 | 200 | `app/api/v1/auth.py:25` | 200 | 一致 |
| 2 | POST | `/auth/refresh` | 公开（需 refresh） | 200 | `app/api/v1/auth.py:34` | 200 | 一致 |
| 3 | GET | `/auth/me` | 登录 | 200 | `app/api/v1/auth.py:47` | 200 | 一致 |
| 4 | GET | `/users` | admin | 200 | `app/api/v1/users.py:20` | 200 | 一致 |
| 5 | POST | `/users` | admin | 201 | `app/api/v1/users.py:49` | 201 | 一致 |
| 6 | GET | `/users/{id}` | admin | 200 | `app/api/v1/users.py:64` | 200 | 一致 |
| 7 | PATCH | `/users/{id}` | admin | 200 | `app/api/v1/users.py:74` | 200 | 一致 |
| 8 | DELETE | `/users/{id}` | admin | 204 | `app/api/v1/users.py:85` | 204 | 一致 |

### 3.2 分类

| # | Method | Path | 权限 | 文档成功码 | 实现 | 实际 | 结论 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 9 | GET | `/categories` | 登录 | 200 | `app/api/v1/categories.py:23` | 200 | 一致 |
| 10 | POST | `/categories` | admin | 201 | `app/api/v1/categories.py:47` | 201 | 一致 |
| 11 | PATCH | `/categories/{id}` | admin | 200 | `app/api/v1/categories.py:62` | 200 | 一致 |
| 12 | DELETE | `/categories/{id}` | admin | 204 | `app/api/v1/categories.py:77` | 204 | 一致 |

### 3.3 活动（含 #31）

| # | Method | Path | 权限 | 文档成功码 | 实现 | 实际 | 结论 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 13 | GET | `/events` | 登录（按角色作用域） | 200 | `app/api/v1/events.py:32` | 200 | 一致 |
| 14 | POST | `/events` | organizer/admin | 201 | `app/api/v1/events.py:63`；`app/services/event_service.py:114-118` | 201 | 一致 |
| 15 | GET | `/events/{id}` | 登录（按角色作用域） | 200 | `app/api/v1/events.py:78`；可见性 `event_service.py:104-111` | 200 | 一致 |
| 16 | PATCH | `/events/{id}` | 当前组织者/admin | 200 | `app/api/v1/events.py:92`；`event_service.py:408-416` | 200 | 一致 |
| 17 | DELETE | `/events/{id}` | 当前组织者/admin | 204 | `app/api/v1/events.py:107` | 204 | 一致 |
| 18 | POST | `/events/{id}/publish` | 当前组织者/admin | 200 | `app/api/v1/events.py:122` | 200 | 一致 |
| 19 | POST | `/events/{id}/cancel` | 当前组织者/admin | 200 | `app/api/v1/events.py:136` | 200 | 一致 |
| 20 | POST | `/events/{id}/finish` | 当前组织者/admin | 200 | `app/api/v1/events.py:151` | 200 | 一致 |
| 21 | GET | `/events/{id}/stats` | 当前组织者/admin | 200 | `app/api/v1/registrations.py:39`；`registration_service.py:431-437` | 200 | 一致 |
| 31 | PATCH | `/admin/events/{id}/organizer` | admin | 200 | `app/api/v1/events.py:165`；`event_service.py:411-413` | 200 | 一致 |

### 3.4 报名

| # | Method | Path | 权限 | 文档成功码 | 实现 | 实际 | 结论 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 22 | GET | `/events/{id}/registrations` | 当前组织者/admin | 200 | `app/api/v1/registrations.py:53` | 200 | 一致 |
| 23 | GET | `/events/{id}/registrations/export` | 当前组织者/admin | 200 | `app/api/v1/registrations.py:84` | 200 | 一致 |
| 24 | POST | `/events/{id}/registrations` | 登录（本人） | 201/200 | `app/api/v1/registrations.py:119` | 201/200 | 一致（本次修复 OpenAPI 补齐 200） |
| 25 | POST | `/registrations/{id}/cancel` | 本人/admin | 200 | `app/api/v1/registrations.py:141`；`registration_service.py:172-179` | 200 | 一致 |
| 26 | PATCH | `/registrations/{id}/check-in` | 活动当前组织者/admin | 200 | `app/api/v1/registrations.py:155`；`registration_service.py:229-236` | 200 | 一致 |
| 27 | GET | `/me/registrations` | 登录 | 200 | `app/api/v1/registrations.py:169` | 200 | 一致 |

### 3.5 审计 / 健康

| # | Method | Path | 权限 | 文档成功码 | 实现 | 实际 | 结论 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 28 | GET | `/audit-logs` | admin | 200 | `app/api/v1/audit_logs.py:24` | 200 | 一致 |
| 29 | GET | `/healthz` | 公开 | 200 | `app/health.py:22` | 200 | 一致 |
| 30 | GET | `/readyz` | 公开 | 200/503 | `app/health.py:28` | 200/503 | 一致 |
| — | GET | `/audit-logs/{log_id}` | admin | 文档未列 | `app/api/v1/audit_logs.py:62` | 200/403/404 | **文档外扩展，保留** |

### 3.6 差异结论

- **缺失端点：0**
- **方法/路径/成功码不匹配：0**（修复前 #24 的 OpenAPI 仅声明 201，见 §10-3；运行时行为本就支持 200）
- **额外端点：1**：`GET /api/v1/audit-logs/{log_id}`，admin-only，含 200/403/404，测试覆盖于 `backend/tests/test_audit.py:281-313`。
  - 前端 `frontend/src/api/audit.ts` 只调用列表接口，详情页从列表行数据渲染，**该端点不是前端审计页的必需项**。
  - 处置：**保留**（对排查友好、无副作用、已被测试覆盖），在本文标记为「文档外扩展」；**建议**后续文档 03 的 #28 补一条详情端点说明，本次按要求未改 `docs/`。

---

## 4. 错误码与统一错误包

| 检查点 | 结论 | 证据 |
| --- | --- | --- |
| 统一响应结构 | 所有错误均为 `{error:{code,message,details?,request_id}}` | `app/core/errors.py:110-124` `build_error_body` |
| 业务错误入口 | 统一 `ApiError`，无路由内自拼 JSON | `app/core/errors.py:95-108`；各 service 抛 `ApiError` |
| 参数校验错误 | `RequestValidationError` → 422 `VALIDATION_ERROR` | `app/core/errors.py:153-165`，`details.fields` |
| HTTP 异常兜底 | `StarletteHTTPException` → 映射错误码 | `app/core/errors.py:167-179` |
| 数据库故障 | `OperationalError` → 503 `SERVICE_UNAVAILABLE` | `app/core/errors.py:181-190` |
| 未捕获异常 | → 500 `INTERNAL_ERROR`，不泄露堆栈 | `app/core/errors.py:192-...` |
| 错误码取值域 | 文档 03 §7 全部错误码均已定义；无业务自定义新码 | `app/core/errors.py:19-49` 与 docs/03 §7 表逐项比对 |

**唯一的文档外错误码**：`METHOD_NOT_ALLOWED`（`app/core/errors.py:52`）。原因：FastAPI 对方法不允许抛 405；文档约定「网关层 405 不走统一错误包」，但应用层绕过网关直连时仍需兜底。测试明确覆盖（`backend/tests/test_core.py:97-98`）。**结论：保留，属应用层兜底扩展，不视为自造业务码。**

---

## 5. 审计覆盖

所有写操作：先 `audit.record(...)`，再 `await self._uow.commit()`，同事务提交。

| 领域 | 动作 | 代码位置 | 同事务 |
| --- | --- | --- | --- |
| 认证 | `auth.login` | `app/services/auth_service.py:55-59` | 是 |
| 用户 | `user.create` | `app/services/user_service.py:74-78` | 是 |
| 用户 | `user.update` | `app/services/user_service.py:152-156` | 是 |
| 用户 | `user.delete` | `app/services/user_service.py:189-193` | 是 |
| 分类 | `category.create` | `app/services/category_service.py:62-66` | 是 |
| 分类 | `category.update` | `app/services/category_service.py:116-120` | 是 |
| 分类 | `category.delete` | `app/services/category_service.py:146-150` | 是 |
| 活动 | `event.create` | `app/services/event_service.py:157-161` | 是 |
| 活动 | `event.update` | `app/services/event_service.py:277-281` | 是 |
| 活动 | `event.delete` | `app/services/event_service.py:301-305` | 是 |
| 活动 | `event.publish` | `app/services/event_service.py:338-342` | 是 |
| 活动 | `event.cancel` | `app/services/event_service.py:365-369` | 是 |
| 活动 | `event.finish` | `app/services/event_service.py:395-399` | 是 |
| 活动 | `event.transfer` | `app/services/event_service.py:440-444` | 是 |
| 报名 | `registration.create`（含重新激活） | `app/services/registration_service.py:481-485` | 是 |
| 报名 | `registration.cancel` | `app/services/registration_service.py:205-209` | 是 |
| 报名 | `registration.check_in` | `app/services/registration_service.py:260-264` | 是 |
| 导出 | `registration.export` | `app/services/registration_service.py:414-418` | **独立事务，先写后流** |

核查结论：

- action 名称与文档 03 §9.3 / 02 §5.5 **完全一致**（18 个，无多余/缺失），`tests/test_audit.py:316-337` 固化了取值域。
- `event.transfer` 单独使用 `event.transfer`，`detail={"organizer_id":{"from":...,"to":...}}`，未复用 `event.update`（`event_service.py:440-445`）。
- 导出：`export_registrations` 在构造迭代器前调用 `audit.record_independent`（`registration_service.py:410-420`），随后才返回 `StreamingResponse`（`registrations.py:107-116`），满足「审计先写、再流式」。
- 审计 `detail` 经 JSON 安全转换（`app/core/audit.py`），未记录密码/令牌/完整请求体。
- 重新激活复用原记录时记 `registration.create`（`reactivated=True` 仅影响 detail/注释）：文档 §5.5 无单独 re-activate 动作，归属 `registration.create` 合理。

---

## 6. 导出契约

| 契约点 | 结论 | 证据 |
| --- | --- | --- |
| 默认 `status=active` | 通过 | `registration_service.py:333-341`（缺省展开为 registered+checked_in） |
| `status` 取值 `registered/checked_in/cancelled/active/all` | 通过 | `RegistrationStatusAlias`（`app/core/enums.py`）；导出路由 `registrations.py:94-96` |
| `q` 过滤用户名/显示名，规则与名单一致 | 通过 | 名单与导出复用同一筛选条件构造（`_registration_filters`/对应函数） |
| 7 列 | 通过 | `app/services/registration_service.py:40-49`，含「签到人」 |
| UTF-8 BOM | 通过 | `registration_service.py:375-377`：`b"\xef\xbb\xbf" + header` |
| CRLF | 通过 | `registration_service.py:86-88`：`lineterminator="\r\n"` |
| 流式输出 | 通过 | `_csv_chunks` 逐行 `yield`；`StreamingResponse`（`registrations.py:110-116`） |
| 公式注入防护 | 通过 | CSV 单元格前缀处理（`registration_service.py` 转义逻辑） |
| 文件名与字符集 | 通过 | `event-{id[:8]}-registrations-YYYYMMDD.csv`（`registration_service.py:396-401`）；纯 ASCII，无中文编码风险 |
| 已取消活动可导出 | 通过 | 服务层不因事件状态拒绝导出，仅鉴权（`registration_service.py:343-372`） |
| 导出行数 = 名单条数 | 通过（逻辑同源） | 同一筛选函数；测试见 `tests/test_export.py` |
| 限流 5 次/分钟 | 通过 | `registrations.py:99-105`；`deps.py:84-88` |

---

## 7. 时区

| 检查点 | 结论 | 证据 |
| --- | --- | --- |
| 请求中的无时区时间按 Asia/Shanghai 解释 | 通过 | `ShanghaiInputDateTime` = `AfterValidator(_assume_shanghai)`（`app/schemas/event.py:33`）；审计时间过滤同样处理 |
| 响应时间统一 `+08:00` | 通过 | `ShanghaiDateTime` = `PlainSerializer(serialize_datetime)`（`app/schemas/common.py:21`） |
| 状态比较使用数据库 `now()` | 通过 | `await uow.events.now()`（`app/db/repositories/event_repo.py:34-36`，`select(func.now())`）；发布/开始/截止/结束判断均复用 |
| 单一时间源 | 通过 | 服务层未使用 `datetime.now()` 做业务状态判断（仅测试/令牌生成使用 UTC） |
| 边界语义 | 通过 | 报名截止、取消窗口、结束前置条件均与 docs/02 §6.1、03 #20/#25 对齐 |

---

## 8. 迁移完整性（离线）

| 检查点 | 结论 | 证据 |
| --- | --- | --- |
| 单一 head | 通过 | `alembic/versions/0001_initial.py:17-18`（`revision=0001_initial`, `down_revision=None`） |
| 枚举 | 4 个：`user_role`、`user_status`、`event_status`、`registration_status` | `alembic upgrade head --sql` 输出 |
| 表 | 5 张：`users`、`categories`、`events`、`registrations`、`audit_logs` | 同上 |
| 唯一约束/索引 | `uq_users_username`、`uq_users_email_active`、`uq_categories_name_active`、`uq_registrations_event_user` 等 | 同上 |
| 部分索引 | `idx_users_role/status`、`idx_categories_sort`、`idx_events_*`、`idx_audit_logs_*` 均带正确 `WHERE` | 同上 |
| CHECK | 活动时间顺序/截止/取消原因；报名取消/签到时间一致性 | 同上 |
| 外键/删除策略 | 均随建表 DDL 生成 | 同上 |
| downgrade | `alembic downgrade 0001_initial:base --sql` 成功 | 命令退出码 0 |
| 模型 vs 迁移 | 离线元数据比对：表/列/索引/CHECK 无缺项 | 静态比对脚本 |

**限制**：未连接真实 PostgreSQL，**未运行 `alembic upgrade head` 实库执行，也未运行 `alembic revision --autogenerate` 做差异确认**。上述结论为离线 SQL 与静态元数据比对结论。

---

## 9. 质量门禁

| 门禁 | 命令 | 结果 |
| --- | --- | --- |
| 依赖同步 | `uv sync` | 成功（无变更） |
| Lint | `uv run ruff check .` | `All checks passed!` |
| 类型 | `uv run mypy app` | `Success: no issues found in 57 source files` |
| 测试 | `uv run pytest` | **198 passed in 12.19s** |

说明：`ruff format --check` 会要求重排 33 个既有文件；格式不在本任务验收门禁内，未做全量格式化以避免无关大 diff。

---

## 10. 发现的问题与修复

### 10.1 角色变更生效时机与文档不一致（已修复）

- 文档口径：`docs/00` §3.2 / `docs/02` §5.1 —— 修改 `role` 只影响后续登录与刷新令牌后的权限判断；已签发 access token 在 30 分钟窗口内仍按原角色。
- 修复前：`get_current_principal` 直接使用数据库中的 `user.role`，角色一改立即生效，与文档冲突。
- 修复：`app/api/deps.py:66` 改为 `role=claims.role or user.role`，并在 docstring（`deps.py:45-49`）说明快照语义。
- 回归测试：`backend/tests/test_auth.py:305-317` —— 改角色后旧 token 访问 `/users` 仍 403，新 token 才 200。

### 10.2 分类删除与活动创建/编辑的并发锁口径不一致（已修复）

- 文档口径：`docs/02` §5.2 / `docs/03` §9.2 —— 分类删除锁分类行；活动创建/编辑必须读取同一分类行，避免引用已软删分类。
- 修复前：创建活动与编辑改分类走普通读取，可能与删除并发留下悬挂引用。
- 修复：`app/services/event_service.py` 的 `create_event` 与 `_resolve_active_category` 改用 `self._uow.categories.lock(...)`（协议已存在：`protocols.py:54`，实现：`app/db/repositories/categories.py:29`）。
- 未新增抽象，未改动其他模块。

### 10.3 OpenAPI 未声明 #24 的 200 重新激活响应（已修复）

- 文档口径：`docs/03` #24 —— 新建 201，已取消记录重新激活 200。
- 修复前：运行时通过 `response.status_code = 200` 正确返回，但 OpenAPI 只声明 201，契约导出与文档不一致。
- 修复：`app/api/v1/registrations.py:124-126` 增加 `responses={200: {...}}`；导出结果现为 `200,201,422`。
- 端点行为未改，仅补契约声明。

**未修改项**：`app/api/v1/router.py` 无需改动（6 个子路由均已注册，无端点缺失）；`docs/`、`frontend/`、`deploy/`、CI/compose 均未触碰；未执行 git 提交/切换。

---

## 11. 残余风险与未验证项

| 风险 | 说明 | 影响 |
| --- | --- | --- |
| **无真实 PostgreSQL 验证** | 全部测试使用 `FakeStore`/`FakeUnitOfWork` 内存替身；SQL 仓储、行锁、部分索引、CHECK、迁移 DDL 未被真实数据库执行 | 高：实库上的 SQL 语法、锁行为、隔离级别、约束触发均未证明 |
| **并发未验证** | `SELECT ... FOR UPDATE` 顺序（先活动行、后报名行）、分类行锁、最后管理员锁均只有代码审查 | 中高：并发场景未被测试覆盖 |
| **迁移仅离线检查** | 未实库 `upgrade head`，未用 autogenerate 比对；模型/迁移差异为静态比对 | 中：可能存在运行期 DDL 差异 |
| **文档外扩展** | `GET /audit-logs/{log_id}`、错误码 `METHOD_NOT_ALLOWED` | 低：均为向后兼容扩展，但文档 03 未记录详情端点 |
| **进程内限流** | 登录/导出限流为进程内固定窗口，仅单 worker 有效 | 低（当前部署形态已知，docs/03 §9.1 已说明） |
| **`backend/README.md` 过期** | 仍描述「M0 + M1」与占位信息，与当前实现不符 | 低：文档陈旧，不影响运行；按要求未扩大改动 |
| **格式化未统一** | 33 个文件不满足 `ruff format --check` | 低：不影响 lint/类型/测试门禁 |

---

## 12. 复现命令

```bash
cd backend
uv sync
uv run ruff check .
uv run mypy app
uv run pytest

# 导出 OpenAPI 路由（需占位环境变量，不会连接数据库）
SECRET_KEY=0123456789abcdef0123456789abcdef \
DATABASE_URL=postgresql+asyncpg://u:p@localhost/db \
uv run python -c "
from app.main import create_app
spec = create_app().openapi()
for path, ops in sorted(spec['paths'].items()):
    for method, op in ops.items():
        print(method.upper(), path, sorted(op['responses']))
"

# 离线迁移 DDL
SECRET_KEY=0123456789abcdef0123456789abcdef \
DATABASE_URL=postgresql+asyncpg://u:p@localhost/db \
uv run alembic upgrade head --sql
```
