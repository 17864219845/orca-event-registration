# PostgreSQL 账号初始化与最小授权

## 自动执行时机

compose 将 `deploy/postgres/init/` 只读挂载到 postgres 容器的
`/docker-entrypoint-initdb.d`。仅当 `DATA_ROOT/postgres` 为空、数据库首次初始化时，
官方镜像才会执行 `001-init-roles.sh`；已有数据库不会重跑。

官方镜像会把 `POSTGRES_USER`（`event_owner`）创建为 bootstrap superuser（OID 10）。
PostgreSQL 禁止降权 bootstrap superuser，也不允许在当前会话中重命名它，因此模板会：

- 创建仅存在于初始化期间的临时超级用户 `init_admin_temp`；
- 把 bootstrap 角色改名为 `bootstrap_admin`，初始化完成后设为 `NOLOGIN`；
- 新建非超级用户 `event_owner`，作为数据库与 `public` schema 属主；
- 创建/修正 `app`、`ops` 账号，收紧 `CONNECT`、schema 与默认权限；
- 删除 `init_admin_temp`。

`bootstrap_admin` 是保留的 NOLOGIN 超级用户，只用于容器内单用户维护模式；不要写入
`.env`，也不能用于 api/migrate/seed。`event_owner` 最终为
`NOSUPERUSER NOCREATEDB NOCREATEROLE`，仅用于迁移与种子。

`POSTGRES_USER` 必须为 `event_owner`，`APP_DB_USER` 必须为 `app`，`OPS_DB_USER`
必须为 `ops`，否则初始化脚本拒绝执行。

## 迁移后必须执行授权

迁移以 `event_owner` 创建表。每次执行 `migrate` 后，都要运行：

```sh
docker compose exec -T postgres \
  psql -U event_owner -d event_registration \
  -v ON_ERROR_STOP=1 \
  -f /opt/event-registration/postgres/post-migrate-grants.sql
```

该脚本幂等，完成精确收紧：

| 账号 | 权限 |
| --- | --- |
| `event_owner` | 数据库属主、schema 对象所有者；仅用于 migrate/seed |
| `app` | 业务表 `SELECT/INSERT/UPDATE`；`audit_logs` 仅 `SELECT/INSERT`；无 DELETE/TRUNCATE |
| `ops` | 仅 `audit_logs` 的 `SELECT/DELETE`；无其他表权限、无 CREATE、无超级用户能力 |

## 已有环境手工补建

已有数据库不会重跑 init 脚本，也**不要**重跑 `init-roles.sql`：模板假定 OID 10 仍叫
`event_owner`，只适用于首次初始化。角色已存在时，只需要以 `event_owner` 运行迁移后的
授权脚本。若角色缺失或需要轮换密码，`event_owner` 是 `NOCREATEROLE`，必须由 DBA 在
维护窗口使用 `bootstrap_admin` 的单用户模式（`postgres --single`）临时启用/创建所需角色，
完成后再设回 `NOLOGIN`。密码只从服务器 `.env` 读取，不写入命令历史、镜像或日志；不要把
单用户模式下的 SQL 粘贴到聊天或工单。

## 180 天审计清理

只能使用 `ops` 分批删除，只允许 `audit_logs`。示例：

```sh
set -a; . ./.env; set +a
docker compose exec -T -e PGPASSWORD="$OPS_DB_PASSWORD" postgres \
  psql -U ops -d "$POSTGRES_DB" \
  -c 'DELETE FROM audit_logs WHERE id IN (SELECT id FROM audit_logs WHERE created_at < now() - make_interval(days => 180) LIMIT 10000);'
```

重复执行直到影响行数为 0；记录操作人、时间与删除行数。禁止用 `TRUNCATE` 或一次性删除全表。
