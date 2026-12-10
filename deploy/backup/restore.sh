#!/usr/bin/env bash
set -Eeuo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=common.sh
. "${SCRIPT_DIR}/common.sh"
load_env

require_env DATA_ROOT
require_env POSTGRES_DB
require_env POSTGRES_USER

DUMP_FILE="${1:-}"
CONFIRM="${2:-}"

if [[ -z "$DUMP_FILE" || "$CONFIRM" != "--yes" ]]; then
    cat >&2 <<'EOF'
usage: restore.sh <backup.dump|backup.dump.age> --yes

恢复会停止 api、清空目标库的 public schema 并覆盖对象。执行前必须：
1. 明确本次是“版本回滚”还是“灾难恢复到当前版本”；
2. 版本回滚先把 API_IMAGE_TAG/WEB_IMAGE_TAG 固定为升级前版本，并只使用升级前备份；
3. 确认已保存当前数据的应急备份；
4. 恢复完成后由运维核对 alembic revision，再手工启动服务。
EOF
    exit 2
fi

[[ -f "$DUMP_FILE" ]] || die "backup file not found: $DUMP_FILE"
CHECKSUM_FILE="${DUMP_FILE}.sha256"
[[ -f "$CHECKSUM_FILE" ]] || die "checksum file not found: $CHECKSUM_FILE"

EXPECTED_HASH="$(awk 'NR == 1 {print $1}' "$CHECKSUM_FILE")"
ACTUAL_HASH="$(sha256sum "$DUMP_FILE" | awk '{print $1}')"
[[ "$EXPECTED_HASH" =~ ^[0-9a-f]{64}$ ]] || die "invalid checksum file: $CHECKSUM_FILE"
[[ "$EXPECTED_HASH" == "$ACTUAL_HASH" ]] || die "sha256 mismatch for $DUMP_FILE"

TMP_FILES=()
cleanup() {
    local file
    for file in "${TMP_FILES[@]:-}"; do
        [[ -n "$file" ]] && rm -f -- "$file"
    done
    return 0
}
trap cleanup EXIT

on_error() {
    local status=$?
    alert page "restore failed at line $1"
    exit "$status"
}
trap 'on_error $LINENO' ERR

RESTORE_FILE="$DUMP_FILE"
if [[ "$RESTORE_FILE" == *.age ]]; then
    require_env BACKUP_AGE_IDENTITY
    command -v age >/dev/null 2>&1 || die "age is required to decrypt $RESTORE_FILE"
    [[ -f "$BACKUP_AGE_IDENTITY" ]] || die "age identity not found: $BACKUP_AGE_IDENTITY"
    RESTORE_FILE="$(mktemp)"
    TMP_FILES+=("$RESTORE_FILE")
    age -d -i "$BACKUP_AGE_IDENTITY" -o "$RESTORE_FILE" "$DUMP_FILE"
fi

docker compose --env-file "$ENV_FILE" -f "${PROJECT_ROOT}/docker-compose.yml" exec -T postgres \
    pg_restore --list <"$RESTORE_FILE" >/dev/null \
    || die "pg_restore --list validation failed"

log INFO "stopping api before restore"
docker compose --env-file "$ENV_FILE" -f "${PROJECT_ROOT}/docker-compose.yml" stop api

log INFO "resetting public schema in ${POSTGRES_DB}"
docker compose --env-file "$ENV_FILE" -f "${PROJECT_ROOT}/docker-compose.yml" exec -T postgres \
    psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -v ON_ERROR_STOP=1 \
    -c 'DROP SCHEMA public CASCADE; CREATE SCHEMA public AUTHORIZATION event_owner;'

log INFO "restoring $DUMP_FILE"
docker compose --env-file "$ENV_FILE" -f "${PROJECT_ROOT}/docker-compose.yml" exec -T postgres \
    pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" \
    --single-transaction <"$RESTORE_FILE"

log INFO "re-applying table grants"
docker compose --env-file "$ENV_FILE" -f "${PROJECT_ROOT}/docker-compose.yml" exec -T postgres \
    psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -v ON_ERROR_STOP=1 \
    -f /opt/event-registration/postgres/post-migrate-grants.sql

cat >&2 <<'EOF'
restore completed; api remains stopped.

version rollback:
  docker compose run --rm migrate alembic current   # must equal backup revision
  # never run alembic upgrade head in this branch

disaster recovery to current version:
  docker compose run --rm migrate alembic current
  # only if the backup revision is older than head: alembic upgrade head
  # run post-migrate-grants.sql again after upgrade

then start and smoke test:
  docker compose up -d --no-deps api web
  curl -k https://<host>/healthz
  curl -k https://<host>/readyz
EOF
