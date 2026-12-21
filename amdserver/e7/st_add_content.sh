#!/usr/bin/env bash
# Plan E step 7a — P4: Copy inspected content from aiserver into a user's SillyTavern folder
# on AMDServer, set ownership amdserveradmin:st (read-only to st), and log filename/size/SHA-256.
#
# Usage:
#   AMDSERVER_HOST=<lan-host> bash amdserver/e7/st_add_content.sh <user-handle> <content-type> <local-file>
#
# content-type: characters | worlds | backgrounds | avatars | presets | themes
#
# Holds no secrets, IPs, or account names.

set -euo pipefail

USER_HANDLE="${1:?Usage: st_add_content.sh <user-handle> <characters|worlds|backgrounds|avatars|presets|themes> <local-file>}"
CONTENT_TYPE="${2:?Specify content-type: characters|worlds|backgrounds|avatars|presets|themes}"
LOCAL_FILE="${3:?Specify path to inspected local file on aiserver}"

AMDSERVER_HOST="${AMDSERVER_HOST:?Set AMDSERVER_HOST to AMDServer LAN host}"
AMDSERVER_USER="${AMDSERVER_USER:-amdserveradmin}"
SSH_KEY="${SSH_KEY:-${HOME}/.ssh/amdserver_test}"
SSH_OPTS=(-i "${SSH_KEY}" -o ForwardAgent=no -o BatchMode=yes)

if [[ ! -f "${LOCAL_FILE}" ]]; then
  echo "ERROR: file not found: ${LOCAL_FILE}" >&2
  exit 1
fi

case "${CONTENT_TYPE}" in
  characters)  SUBDIR="characters" ;;
  worlds)      SUBDIR="worlds" ;;
  backgrounds) SUBDIR="backgrounds" ;;
  avatars)     SUBDIR="User Avatars" ;;
  presets)     SUBDIR="presets" ;;
  themes)      SUBDIR="themes" ;;
  *)
    echo "ERROR: unsupported content-type '${CONTENT_TYPE}'" >&2
    exit 1
    ;;
esac

BASENAME=$(basename "${LOCAL_FILE}")
SIZE=$(stat -c %s "${LOCAL_FILE}")
SHA256=$(sha256sum "${LOCAL_FILE}" | awk '{print $1}')

# Copy to temporary staging path, then install atomically as amdserveradmin:st 0640 (read-only to st)
TMP_REMOTE="/tmp/st_import_${RANDOM}_${BASENAME}"
scp "${SSH_OPTS[@]}" "${LOCAL_FILE}" "${AMDSERVER_USER}@${AMDSERVER_HOST}:${TMP_REMOTE}"

ssh "${SSH_OPTS[@]}" "${AMDSERVER_USER}@${AMDSERVER_HOST}" \
  sudo bash -s -- "${USER_HANDLE}" "${SUBDIR}" "${BASENAME}" "${TMP_REMOTE}" "${SHA256}" "${SIZE}" <<'EOF'
set -euo pipefail
USER_HANDLE="$1"
SUBDIR="$2"
BASENAME="$3"
TMP_REMOTE="$4"
EXPECTED_SHA="$5"
EXPECTED_SIZE="$6"

DEST_DIR="/var/lib/st/data/${USER_HANDLE}/${SUBDIR}"
if [[ ! -d "/var/lib/st/data/${USER_HANDLE}" ]]; then
  rm -f "${TMP_REMOTE}"
  echo "ERROR: SillyTavern user directory not found for handle '${USER_HANDLE}'" >&2
  exit 1
fi
echo "${EXPECTED_SHA}  ${TMP_REMOTE}" | sha256sum -c -
install -d -o amdserveradmin -g st -m 0750 "${DEST_DIR}"
install -o amdserveradmin -g st -m 0640 "${TMP_REMOTE}" "${DEST_DIR}/${BASENAME}"
rm -f "${TMP_REMOTE}"

# Log filename, size, and SHA-256 (no content)
LOG_FILE="/var/log/gstories-st-content-imports.log"
printf "%s user=%s subdir=%s file=%s size=%s sha256=%s\n" \
  "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "${USER_HANDLE}" "${SUBDIR}" "${BASENAME}" "${EXPECTED_SIZE}" "${EXPECTED_SHA}" \
  >> "${LOG_FILE}"
chmod 0640 "${LOG_FILE}"
echo "Installed read-only for st: ${DEST_DIR}/${BASENAME} (size=${EXPECTED_SIZE}, sha256=${EXPECTED_SHA})"
EOF

