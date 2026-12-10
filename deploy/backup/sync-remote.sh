#!/usr/bin/env bash
set -Eeuo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=common.sh
. "${SCRIPT_DIR}/common.sh"
load_env

require_env BACKUP_REMOTE

SOURCE_FILE="${1:?usage: sync-remote.sh <file> <sha256-file>}"
CHECKSUM_FILE="${2:?usage: sync-remote.sh <file> <sha256-file>}"
RETENTION_DAYS="${BACKUP_RETAIN_DAYS:-14}"

[[ -f "$SOURCE_FILE" ]] || die "source file not found: $SOURCE_FILE"
[[ -f "$CHECKSUM_FILE" ]] || die "checksum file not found: $CHECKSUM_FILE"
[[ "$RETENTION_DAYS" =~ ^[0-9]+$ ]] || die "BACKUP_RETAIN_DAYS must be an integer"

EXPECTED_HASH="$(awk 'NR == 1 {print $1}' "$CHECKSUM_FILE")"
[[ "$EXPECTED_HASH" =~ ^[0-9a-f]{64}$ ]] || die "invalid sha256 file: $CHECKSUM_FILE"
ACTUAL_HASH="$(sha256sum "$SOURCE_FILE" | awk '{print $1}')"
[[ "$ACTUAL_HASH" == "$EXPECTED_HASH" ]] || die "local sha256 mismatch for $SOURCE_FILE"

SOURCE_NAME="$(basename "$SOURCE_FILE")"
CHECKSUM_NAME="$(basename "$CHECKSUM_FILE")"
SOURCE_SIZE="$(stat -c %s "$SOURCE_FILE")"

on_error() {
    local status=$?
    alert page "remote backup sync failed at line $1"
    exit "$status"
}
trap 'on_error $LINENO' ERR

case "$BACKUP_REMOTE" in
    rclone:*)
        command -v rclone >/dev/null 2>&1 || die "rclone is not installed"
        REMOTE="${BACKUP_REMOTE#rclone:}"
        [[ -n "$REMOTE" ]] || die "rclone remote path is empty"
        REMOTE="${REMOTE%/}"

        log INFO "uploading with rclone to ${REMOTE}/${SOURCE_NAME}"
        rclone copyto "$SOURCE_FILE" "${REMOTE}/${SOURCE_NAME}"
        rclone copyto "$CHECKSUM_FILE" "${REMOTE}/${CHECKSUM_NAME}"

        REMOTE_HASH="$(rclone cat "${REMOTE}/${CHECKSUM_NAME}" | awk 'NR == 1 {print $1}')"
        [[ "$REMOTE_HASH" == "$EXPECTED_HASH" ]] || die "remote sha256 file mismatch"

        REMOTE_SIZE="$(rclone lsl "${REMOTE}/${SOURCE_NAME}" | awk 'NR == 1 {print $1}')"
        [[ "$REMOTE_SIZE" == "$SOURCE_SIZE" ]] || die "remote size mismatch: ${REMOTE_SIZE} != ${SOURCE_SIZE}"

        rclone check "$(dirname "$SOURCE_FILE")" "$REMOTE" \
            --include "$SOURCE_NAME" --one-way

        log INFO "rclone remote verified: ${REMOTE}/${SOURCE_NAME}"
        log INFO "pruning rclone objects older than ${RETENTION_DAYS} days"
        rclone delete "$REMOTE" \
            --include 'event_registration_*' \
            --min-age "${RETENTION_DAYS}d"
        ;;
    *:*)
        command -v rsync >/dev/null 2>&1 || die "rsync is not installed"
        command -v ssh >/dev/null 2>&1 || die "ssh is not installed"
        [[ "$BACKUP_REMOTE" =~ ^([A-Za-z0-9_.@-]+):(/[A-Za-z0-9._/-]+)$ ]] \
            || die "BACKUP_REMOTE must be user@host:/absolute/path (no spaces)"
        REMOTE_HOST="${BASH_REMATCH[1]}"
        REMOTE_PATH="${BASH_REMATCH[2]}"

        log INFO "uploading with rsync to ${BACKUP_REMOTE}/"
        rsync -az --checksum "$SOURCE_FILE" "$CHECKSUM_FILE" "${BACKUP_REMOTE%/}/"

        REMOTE_HASH="$(ssh "$REMOTE_HOST" "sha256sum '${REMOTE_PATH}/${SOURCE_NAME}'" | awk '{print $1}')"
        [[ "$REMOTE_HASH" == "$EXPECTED_HASH" ]] || die "remote sha256 mismatch"

        REMOTE_SIZE="$(ssh "$REMOTE_HOST" "stat -c %s '${REMOTE_PATH}/${SOURCE_NAME}'")"
        [[ "$REMOTE_SIZE" == "$SOURCE_SIZE" ]] || die "remote size mismatch: ${REMOTE_SIZE} != ${SOURCE_SIZE}"

        log INFO "rsync remote verified: ${REMOTE_HOST}:${REMOTE_PATH}/${SOURCE_NAME}"
        log INFO "pruning rsync objects older than ${RETENTION_DAYS} days"
        ssh "$REMOTE_HOST" \
            "find '${REMOTE_PATH}' -maxdepth 1 -type f -name 'event_registration_*' -mtime +${RETENTION_DAYS} -print -delete"
        ;;
    *)
        die "BACKUP_REMOTE must start with rclone: or be user@host:/absolute/path"
        ;;
esac

log INFO "remote sync complete: ${SOURCE_NAME}"
