#!/bin/sh
set -eu

: "${POSTGRES_DB:?POSTGRES_DB is required}"
: "${POSTGRES_USER:?POSTGRES_USER is required}"
: "${APP_DB_USER:?APP_DB_USER is required}"
: "${APP_DB_PASSWORD:?APP_DB_PASSWORD is required}"
: "${OPS_DB_USER:?OPS_DB_USER is required}"
: "${OPS_DB_PASSWORD:?OPS_DB_PASSWORD is required}"
: "${POSTGRES_PASSWORD:?POSTGRES_PASSWORD is required}"

if [ "$POSTGRES_USER" != "event_owner" ] || [ "$APP_DB_USER" != "app" ] || [ "$OPS_DB_USER" != "ops" ]; then
    echo "init roles requires POSTGRES_USER=event_owner, APP_DB_USER=app, OPS_DB_USER=ops" >&2
    exit 1
fi

psql \
    --no-psqlrc \
    --set=ON_ERROR_STOP=1 \
    --username "$POSTGRES_USER" \
    --dbname "$POSTGRES_DB" \
    --file=/docker-entrypoint-initdb.d/templates/init-roles.sql

echo "database roles event_owner/app/ops initialized; bootstrap_admin is NOLOGIN"
