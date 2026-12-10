# 后端 · 活动报名系统（M0 + M1）

FastAPI + SQLAlchemy 2 async（asyncpg）+ Alembic + Pydantic v2 + uv，Python 3.12。

本目录实现 M0 工程骨架与 M1 认证/用户/分类，并预置了 M2/M3/M4 的空模块
（`events`、`registrations`、`audit_logs` 路由与对应 service/schema），
由后续 worker 直接填充，无需修改路由聚合器。

## 1. 环境要求

- Python 3.12（`uv` 会自动使用/下载）
- PostgreSQL 16（仅运行 API、迁移与种子时需要；`pytest` 不依赖数据库）
- uv 0.4+

```bash
cd backend
uv sync                    # 安装运行 + dev 依赖，生成 uv.lock
```

## 2. 环境变量

复制仓库根目录 `.env.example` 为 `.env`（或直接导出环境变量）。后端读取：

| 变量 | 必填 | 默认 | 说明 |
| --- | --- | --- | --- |
| `APP_ENV` | 否 | `development` | `development/test/production`；仅 development 开 `/docs` |
| `SECRET_KEY` | 是 | — | JWT HS256 密钥，启动时校验 ≥32 位 |
| `DATABASE_URL` | 是 | — | API 运行连接串，`postgresql+asyncpg://...` |
| `MIGRATION_DATABASE_URL` | 迁移/种子 | — | 属主账号连接串；优先于 `DATABASE_URL` |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | 否 | `30` | 上限 30 分钟 |
| `REFRESH_TOKEN_EXPIRE_DAYS` | 否 | `7` | — |
| `LOG_LEVEL` | 否 | `INFO` | DEBUG/INFO/WARNING/ERROR |
| `CORS_ORIGINS` | 否 | 空 | 逗号分隔；生产同源留空 |
| `TZ` | 否 | `Asia/Shanghai` | 展示时区 |
| `ADMIN_INITIAL_PASSWORD` | 首次 seed | — | 种子管理员初始密码，seed 后应移除 |
| `ADMIN_USERNAME` | 否 | `admin` | 种子管理员用户名 |
| `ARGON2_TIME_COST` / `ARGON2_MEMORY_COST` / `ARGON2_PARALLELISM` | 否 | 3 / 65536 / 4 | Argon2id 参数 |

最小本地示例：

```bash
export APP_ENV=development
export SECRET_KEY="$(python -c 'import secrets; print(secrets.token_urlsafe(48))')"
export DATABASE_URL="postgresql+asyncpg://app:app@localhost:5432/event_registration"
export MIGRATION_DATABASE_URL="postgresql+asyncpg://event_owner:owner@localhost:5432/event_registration"
export ADMIN_INITIAL_PASSWORD="ChangeMe-12345"
```

## 3. 迁移与种子

```bash
# 结构升级（一次性任务；应用启动不会自动迁移）
uv run alembic upgrade head
uv run alembic downgrade base    # 回滚到空库
uv run alembic current

# 种子：管理员 + 培训/会议/文体活动；幂等，重复执行不重置密码
uv run python -m app.seed
uv run python -m app.seed        # 第二次输出 users+0, categories+0
```

## 4. 启动 API

```bash
uv run uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 1
```

- 健康检查：`GET /healthz`、`GET /readyz`（根路径，不在 `/api/v1` 下）
- 业务接口：`/api/v1/auth/*`、`/api/v1/users`、`/api/v1/categories`
- 本地文档：`http://localhost:8000/docs`（仅 `APP_ENV=development`）

## 5. 质量命令

```bash
uv run ruff check .
uv run mypy app
uv run pytest
```

说明：

- `pytest` 使用内存仓储替身（`tests/fakes.py`）覆盖认证、用户、分类的成功与失败
  路径、权限矩阵子集与审计同事务，不需要 PostgreSQL；SQL 仓储与迁移仍需真实
  PostgreSQL 验证。
- `ruff` / `mypy` / `pytest` 均不依赖数据库与网络。

## 6. 目录与职责

```text
app/
├─ main.py               # create_app：中间件、异常处理器、路由挂载
├─ health.py             # /healthz、/readyz
├─ core/                 # config logging errors security enums audit rate_limit
├─ db/                   # session base repositories unit_of_work
├─ models/               # users categories events registrations audit_logs
├─ schemas/              # 03 契约的请求/响应模型
├─ services/             # auth/user/category；event/registration/audit 占位
└─ api/v1/               # auth users categories；events/registrations/audit_logs 占位
alembic/versions/0001_initial.py   # 4 枚举 + 5 表 + 约束/索引
tests/                   # 不依赖数据库的接口/单元测试
```

## 7. 给后续 worker 的接口约定

- 路由聚合器：`app/api/v1/router.py` 已 include 全部模块，**不要修改它**。
- 事件/报名/审计的空模块已就位：
  - 路由：`app/api/v1/events.py`、`registrations.py`、`audit_logs.py`
  - 服务：`app/services/event_service.py`、`registration_service.py`、`audit_service.py`
  - Schema：`app/schemas/event.py`、`registration.py`、`audit.py`
- `events` 与 `registrations` 路由**不使用 router 级 prefix**：前者需同时挂载
  `/events/...` 与 `/admin/events/{id}/organizer`（#31），后者需挂载
  `/events/{id}/registrations`、`/registrations/{id}/...`、`/me/registrations`。
  添加端点时请写完整路径；`audit_logs` 已固定 `prefix="/audit-logs"`。
- 事务：service 通过 `UnitOfWork`（`uow.users` / `uow.categories` / `uow.audits`）
  读写，并显式 `await uow.commit()`；写操作在同一事务内调用
  `app.core.audit.record(...)` 写审计。
- 依赖：复用 `app/api/deps.py` 的 `get_current_principal` / `require_admin` /
  `get_uow`；认证不查 `users.status`（停用不回收 access token，03 §3）。
- 时间：响应统一用 `app.schemas.common.ShanghaiDateTime` 输出 `+08:00`。

## 8. 本轮范围外

- `backend/Dockerfile` 由 INFRA worker 负责；入口命令为 `uvicorn app.main:app`。
- M2 活动生命周期、M3 报名/名单/导出、M4 审计查询按文档后续交付。
