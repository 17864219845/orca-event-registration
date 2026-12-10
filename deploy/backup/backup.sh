#!/usr/bin/env bash
set -Eeuo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=common.sh
. "${SCRIPT_DIR}/common.sh"
load_env

require_env DATA_ROOT
require_env BACKUP_REMOTE
require_env POSTGRES_DB

if [[ "$DATA_ROOT" != /* ]]; then
    die "DATA_ROOT must be an absolute path"
fi

BACKUP_DIR="${DATA_ROOT}/backup"
RETENTION_DAYS="${BACKUP_RETAIN_DAYS:-14}"
BACKUP_REMOTE_ENCRYPTION="${BACKUP_REMOTE_ENCRYPTION:-server}"

if [[ ! "$RETENTION_DAYS" =~ ^[0-9]+$ ]]; then
    die "BACKUP_RETAIN_DAYS must be an integer"
fi

umask 077
mkdir -p "$BACKUP_DIR"
chmod 700 "$BACKUP_DIR"
export BACKUP_LOG_FILE="${BACKUP_LOG_FILE:-${BACKUP_DIR}/backup.log}"

TMP_FILES=()
cleanup() {
    local file
    for file in "${TMP_FILES[@]:-}"; do
        [[ -n "$file" ]] && rm -f -- "$file"
    done
    return 0
}
trap cleanup EXIT

backup_once() {
    local stamp dump partial checksum partial_checksum hash upload upload_checksum
    stamp="$(date +%Y%m%d)"
    dump="${BACKUP_DIR}/event_registration_${stamp}.dump"
    partial="${dump}.partial"
    checksum="${dump}.sha256"
    partial_checksum="${partial}.sha256"

    TMP_FILES+=("$partial" "$partial_checksum")

    log INFO "starting local pg_dump: $dump"
    docker compose --env-file "$ENV_FILE" -f "${PROJECT_ROOT}/docker-compose.yml" exec -T postgres \
        sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' \
        >"$partial"

    [[ -s "$partial" ]] || die "pg_dump produced an empty file"
    docker compose --env-file "$ENV_FILE" -f "${PROJECT_ROOT}/docker-compose.yml" exec -T postgres \
        pg_restore --list <"$partial" >/dev/null \
        || die "pg_restore --list validation failed"

    hash="$(sha256sum "$partial" | awk '{print $1}')"
    printf '%s\n' "$hash" >"$partial_checksum"
    chmod 600 "$partial" "$partial_checksum"

    mv -f "$partial" "$dump"
    mv -f "$partial_checksum" "$checksum"
    log INFO "local backup validated: $dump sha256=$hash"

    upload="$dump"
    upload_checksum="$checksum"

    case "$BACKUP_REMOTE_ENCRYPTION" in
        server)
            log INFO "remote encryption: server-side"
            ;;
        age)
            require_env BACKUP_AGE_RECIPIENT
            command -v age >/dev/null 2>&1 || die "age is required when BACKUP_REMOTE_ENCRYPTION=age"
            local encrypted encrypted_checksum
            encrypted="${dump}.age"
            encrypted_checksum="${encrypted}.sha256"
            TMP_FILES+=("$encrypted" "$encrypted_checksum")
            age -r "$BACKUP_AGE_RECIPIENT" -o "$encrypted" "$dump"
            sha256sum "$encrypted" | awk '{print $1}' >"$encrypted_checksum"
            chmod 600 "$encrypted" "$encrypted_checksum"
            upload="$encrypted"
            upload_checksum="$encrypted_checksum"
            log INFO "age encryption complete: $encrypted"
            ;;
        *)
            die "BACKUP_REMOTE_ENCRYPTION must be server or age"
            ;;
    esac

    BACKUP_SUPPRESS_ALERT=1 "${SCRIPT_DIR}/sync-remote.sh" "$upload" "$upload_checksum"

    log INFO "remote sync validated; pruning local files older than ${RETENTION_DAYS} days"
    while IFS= read -r old_file; do
        log INFO "retention delete: $old_file"
        rm -f -- "$old_file"
    done < <(find "$BACKUP_DIR" -maxdepth 1 -type f \
        \( -name 'event_registration_*.dump' -o -name 'event_registration_*.dump.age' -o -name 'event_registration_*.dump.sha256' -o -name 'event_registration_*.dump.age.sha256' \) \
        -mtime "+${RETENTION_DAYS}" -print)

    log INFO "backup complete: $dump"
}

if [[ "${BACKUP_ATTEMPT_ONLY:-0}" == "1" ]]; then
    backup_once
    exit 0
fi

exec 9>"${BACKUP_DIR}/.backup.lock"
if ! flock -n 9; then
    log WARN "another backup is already running; skip"
    exit 0
fi

DELAYS_RAW="${BACKUP_RETRY_DELAYS:-5 15}"
read -r -a DELAYS <<<"$DELAYS_RAW"
for index in 0 1 2; do
    attempt=$((index + 1))
    log INFO "backup attempt ${attempt}/3"
    if BACKUP_ATTEMPT_ONLY=1 BACKUP_SUPPRESS_ALERT=1 "$0"; then
        exit 0
    fi
    if [[ "$attempt" -lt 3 ]]; then
        delay_minutes="${DELAYS[$((index))]:-15}"
        [[ "$delay_minutes" =~ ^[0-9]+$ ]] || delay_minutes=15
        log WARN "backup attempt ${attempt} failed; retrying in ${delay_minutes} minutes"
        sleep $((delay_minutes * 60))
    fi
done

alert page "backup failed after 3 attempts; local or remote copy may be stale"
exit 1
