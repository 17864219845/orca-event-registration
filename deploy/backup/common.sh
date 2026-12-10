#!/usr/bin/env bash

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
ENV_FILE="${ENV_FILE:-${PROJECT_ROOT}/.env}"

load_env() {
    if [[ ! -f "$ENV_FILE" ]]; then
        echo "env file not found: $ENV_FILE" >&2
        exit 1
    fi
    set -a
    # shellcheck disable=SC1090
    . "$ENV_FILE"
    set +a
}

require_env() {
    local name="$1"
    if [[ -z "${!name:-}" ]]; then
        echo "required environment variable is empty: $name" >&2
        exit 1
    fi
}

log() {
    local level="$1"
    shift
    local line
    line="$(date -u '+%Y-%m-%dT%H:%M:%SZ') ${level} $*"
    printf '%s\n' "$line" >&2
    if [[ -n "${BACKUP_LOG_FILE:-}" ]]; then
        printf '%s\n' "$line" >>"$BACKUP_LOG_FILE" 2>/dev/null || true
    fi
}

die() {
    log ERROR "$*"
    alert page "$*"
    exit 1
}

alert() {
    local level="$1"
    shift
    local message="$*"

    if [[ "${BACKUP_SUPPRESS_ALERT:-0}" == "1" ]]; then
        return 0
    fi

    log "$level" "ALERT: $message"

    if [[ -n "${BACKUP_ALERT_WEBHOOK:-}" ]]; then
        if command -v curl >/dev/null 2>&1; then
            local escaped payload
            escaped="$(printf '%s' "$message" | tr '\r\n' '  ' | sed 's/\\/\\\\/g; s/"/\\"/g')"
            payload="$(printf '{"source":"event-registration-backup","level":"%s","message":"%s"}' "$level" "$escaped")"
            curl -fsS --max-time 10 \
                -H 'Content-Type: application/json' \
                --data "$payload" \
                "$BACKUP_ALERT_WEBHOOK" >/dev/null \
                || log WARN "alert webhook failed"
        else
            log WARN "curl is not installed; alert webhook skipped"
        fi
    fi

    if [[ -n "${BACKUP_ALERT_COMMAND:-}" ]]; then
        BACKUP_ALERT_LEVEL="$level" BACKUP_ALERT_MESSAGE="$message" \
            bash -c "$BACKUP_ALERT_COMMAND" \
            || log WARN "alert command failed"
    fi
}
