#!/usr/bin/env bash
#
# Playwright webServer 启动脚本（默认模式）。
# 依赖：Docker Engine + Compose v2、仓库根 .env、${DATA_ROOT}/certs 下证书。
#
# 流程：postgres 健康 → migrate → seed（幂等）→ 前台运行 api/web。
# 退出时停止 api/web，保留 postgres；需要彻底清理请手工执行 docker compose down。
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"
cd "${REPO_ROOT}"

log() { printf '[e2e:stack] %s\n' "$*"; }
fail() { printf '[e2e:stack] ERROR: %s\n' "$*" >&2; exit 1; }

command -v docker >/dev/null 2>&1 || fail "未找到 docker。请安装 Docker Engine/Desktop，或设置 E2E_NO_SERVER=1 使用已有环境。"
docker compose version >/dev/null 2>&1 || fail "未找到 docker compose（需要 Compose v2）。"
[ -f .env ] || fail "缺少仓库根 .env。请按 .env.example 与 docs/06 §4 准备。"

grep -Eq '^[[:space:]]*ADMIN_INITIAL_PASSWORD=.+' .env \
  || log "提示：.env 未设置 ADMIN_INITIAL_PASSWORD。首次建库需要它；管理员已存在时 seed 会跳过。"

DATA_ROOT_VALUE="$(sed -n 's/^[[:space:]]*DATA_ROOT=//p' .env | tail -n 1 | tr -d '"')"
[ -n "${DATA_ROOT_VALUE}" ] || fail ".env 未设置 DATA_ROOT。"
[ -f "${DATA_ROOT_VALUE}/certs/fullchain.pem" ] \
  || fail "缺少 ${DATA_ROOT_VALUE}/certs/fullchain.pem；请按 deploy/certs/README.md 准备证书。"
[ -f "${DATA_ROOT_VALUE}/certs/privkey.pem" ] \
  || fail "缺少 ${DATA_ROOT_VALUE}/certs/privkey.pem；请按 deploy/certs/README.md 准备证书。"

cleanup() {
  docker compose stop api web >/dev/null 2>&1 || true
}
trap cleanup EXIT INT TERM

log "启动 postgres 并等待 healthy"
docker compose up -d --wait postgres

log "执行迁移（alembic upgrade head）"
docker compose --profile ops run --rm --no-deps migrate

log "执行种子（幂等；管理员已存在时不重置密码）"
docker compose --profile ops run --rm --no-deps seed

log "前台启动 api/web；Playwright 将通过 BASE_URL 的 /healthz 等待就绪"
docker compose up api web
