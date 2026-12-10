\set ON_ERROR_STOP on

-- 官方镜像会把 POSTGRES_USER（event_owner）创建为 bootstrap superuser（OID 10）。
-- PostgreSQL 不允许降权 bootstrap superuser，也不能在当前会话中重命名自己，
-- 因此先用临时超级用户完成下面的切换：
--   1. 把 bootstrap 角色改名为 bootstrap_admin，并最终设为 NOLOGIN；
--   2. 新建真正的最小权限 event_owner，作为数据库与 public schema 属主；
--   3. 创建 app/ops，收紧数据库、schema 与默认权限。
-- bootstrap_admin 仅用于单用户维护模式，不提供任何远程登录能力。

\getenv owner_user POSTGRES_USER
\getenv owner_password POSTGRES_PASSWORD
\getenv db_name POSTGRES_DB
\getenv app_user APP_DB_USER
\getenv app_password APP_DB_PASSWORD
\getenv ops_user OPS_DB_USER
\getenv ops_password OPS_DB_PASSWORD

SELECT 'CREATE ROLE init_admin_temp LOGIN SUPERUSER'
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'init_admin_temp')
\gexec

\connect - init_admin_temp

ALTER ROLE :"owner_user" RENAME TO bootstrap_admin;

CREATE ROLE :"owner_user"
    LOGIN
    PASSWORD :'owner_password'
    NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;

ALTER DATABASE :"db_name" OWNER TO :"owner_user";
REVOKE ALL ON DATABASE :"db_name" FROM PUBLIC;
GRANT CONNECT ON DATABASE :"db_name" TO :"owner_user";

ALTER SCHEMA public OWNER TO :"owner_user";
REVOKE ALL ON SCHEMA public FROM PUBLIC;
GRANT USAGE, CREATE ON SCHEMA public TO :"owner_user";

SELECT format(
    'CREATE ROLE %I LOGIN PASSWORD %L NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS',
    :'app_user',
    :'app_password'
)
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = :'app_user')
\gexec

SELECT format(
    'CREATE ROLE %I LOGIN PASSWORD %L NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS',
    :'ops_user',
    :'ops_password'
)
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = :'ops_user')
\gexec

ALTER ROLE :"app_user" WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS PASSWORD :'app_password';
ALTER ROLE :"ops_user" WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS PASSWORD :'ops_password';

GRANT CONNECT ON DATABASE :"db_name" TO :"app_user", :"ops_user";
GRANT USAGE ON SCHEMA public TO :"app_user", :"ops_user";

-- event_owner 之后创建的表/序列默认授予 app；ops 不获得任何默认权限。
ALTER DEFAULT PRIVILEGES FOR ROLE :"owner_user" IN SCHEMA public
    GRANT SELECT, INSERT, UPDATE ON TABLES TO :"app_user";
ALTER DEFAULT PRIVILEGES FOR ROLE :"owner_user" IN SCHEMA public
    GRANT USAGE, SELECT ON SEQUENCES TO :"app_user";
ALTER DEFAULT PRIVILEGES FOR ROLE :"owner_user" IN SCHEMA public
    REVOKE ALL ON TABLES FROM :"ops_user";
ALTER DEFAULT PRIVILEGES FOR ROLE :"owner_user" IN SCHEMA public
    REVOKE ALL ON SEQUENCES FROM :"ops_user";

\connect - bootstrap_admin

DROP ROLE init_admin_temp;
ALTER ROLE bootstrap_admin WITH NOLOGIN;