#!/usr/bin/env bash
# Plan E step 7a — P4 (fix1): Copy inspected content from aiserver into a user's SillyTavern
# folder on AMDServer, set ownership amdserveradmin:st (read-only to st), and log metadata.
#
# Usage:
#   AMDSERVER_HOST=<lan-host> bash amdserver/e7/st_add_content.sh [--print-remote-cmd] \
#     <user-handle> <characters|worlds|backgrounds|avatars|themes> <local-file>
#
# Security properties (fix1 / finding 2):
# - USER_HANDLE must match ^[a-z0-9-]{1,32}$.
# - Content-type key is mapped to the SillyTavern folder on AMDServer (no spaced names cross ssh).
# - Original filename NEVER crosses ssh; installed as <sha256[0:16]>.<ext> with ext allowlisted.
# - No scp; file bytes stream over ssh stdin into a mktemp -d directory in admin's home.
# - Remote install refuses symlinks on data root, user root, destination folder, and target file.
# - Original filename is logged only locally on aiserver (0600).
# - Holds no secrets, IPs, or account names.

set -euo pipefail

PRINT_ONLY=0
if [[ "${1:-}" == "--print-remote-cmd" ]]; then
  PRINT_ONLY=1
  shift
fi

USER_HANDLE="${1:?Usage: st_add_content.sh [--print-remote-cmd] <user-handle> <characters|worlds|backgrounds|avatars|themes> <local-file>}"
CONTENT_TYPE="${2:?Specify content-type: characters|worlds|backgrounds|avatars|themes}"
LOCAL_FILE="${3:?Specify path to inspected local file on aiserver}"

if [[ ! "${USER_HANDLE}" =~ ^[a-z0-9-]{1,32}$ ]]; then
  echo "ERROR: invalid user handle (must match ^[a-z0-9-]{1,32}$)" >&2
  exit 1
fi

if [[ ! -f "${LOCAL_FILE}" || -L "${LOCAL_FILE}" ]]; then
  echo "ERROR: local file not found or is a symlink" >&2
  exit 1
fi

BASENAME=$(basename -- "${LOCAL_FILE}")
if [[ "${BASENAME}" != *.* ]]; then
  echo "ERROR: local file must have an extension" >&2
  exit 1
fi

EXT=$(printf '%s' "${BASENAME##*.}" | tr '[:upper:]' '[:lower:]')
if [[ ! "${EXT}" =~ ^[a-z0-9]{1,8}$ ]]; then
  echo "ERROR: invalid file extension" >&2
  exit 1
fi

case "${CONTENT_TYPE}" in
  characters)
    [[ "${EXT}" =~ ^(png|json|webp)$ ]] || { echo "ERROR: extension '.${EXT}' not allowed for characters" >&2; exit 1; }
    ;;
  worlds)
    [[ "${EXT}" =~ ^(json)$ ]] || { echo "ERROR: extension '.${EXT}' not allowed for worlds" >&2; exit 1; }
    ;;
  backgrounds)
    [[ "${EXT}" =~ ^(png|jpg|jpeg|webp|gif)$ ]] || { echo "ERROR: extension '.${EXT}' not allowed for backgrounds" >&2; exit 1; }
    ;;
  avatars)
    [[ "${EXT}" =~ ^(png|jpg|jpeg|webp|gif)$ ]] || { echo "ERROR: extension '.${EXT}' not allowed for avatars" >&2; exit 1; }
    ;;
  themes)
    [[ "${EXT}" =~ ^(json)$ ]] || { echo "ERROR: extension '.${EXT}' not allowed for themes" >&2; exit 1; }
    ;;
  *)
    echo "ERROR: unsupported content-type '${CONTENT_TYPE}' (allowed: characters|worlds|backgrounds|avatars|themes)" >&2
    exit 1
    ;;
esac

SIZE=$(stat -c %s -- "${LOCAL_FILE}")
SHA256=$(sha256sum -- "${LOCAL_FILE}" | awk '{print $1}')

if [[ ! "${SIZE}" =~ ^[0-9]+$ || ! "${SHA256}" =~ ^[0-9a-f]{64}$ ]]; then
  echo "ERROR: failed to compute valid size/sha256" >&2
  exit 1
fi

SAFE_NAME="${SHA256:0:16}.${EXT}"

# Static remote script: receives ONLY validated fixed-format positional args; reads file bytes on stdin.
read -r -d '' REMOTE_SCRIPT <<'REMOTE_EOF' || true
set -euo pipefail
USER_HANDLE="$1"
CONTENT_TYPE="$2"
EXT="$3"
EXPECTED_SHA="$4"
EXPECTED_SIZE="$5"

if [[ ! "${USER_HANDLE}" =~ ^[a-z0-9-]{1,32}$ ]]; then
  echo "ERROR: invalid user handle" >&2; exit 1
fi
if [[ ! "${EXT}" =~ ^[a-z0-9]{1,8}$ ]]; then
  echo "ERROR: invalid ext" >&2; exit 1
fi
if [[ ! "${EXPECTED_SHA}" =~ ^[0-9a-f]{64}$ ]]; then
  echo "ERROR: invalid sha256" >&2; exit 1
fi
if [[ ! "${EXPECTED_SIZE}" =~ ^[0-9]+$ ]]; then
  echo "ERROR: invalid size" >&2; exit 1
fi

case "${CONTENT_TYPE}" in
  characters)  SUBDIR="characters";   [[ "${EXT}" =~ ^(png|json|webp)$ ]] || exit 1 ;;
  worlds)      SUBDIR="worlds";       [[ "${EXT}" =~ ^(json)$ ]] || exit 1 ;;
  backgrounds) SUBDIR="backgrounds";  [[ "${EXT}" =~ ^(png|jpg|jpeg|webp|gif)$ ]] || exit 1 ;;
  avatars)     SUBDIR="User Avatars"; [[ "${EXT}" =~ ^(png|jpg|jpeg|webp|gif)$ ]] || exit 1 ;;
  themes)      SUBDIR="themes";       [[ "${EXT}" =~ ^(json)$ ]] || exit 1 ;;
  *)           echo "ERROR: unsupported content-type" >&2; exit 1 ;;
esac

SAFE_NAME="${EXPECTED_SHA:0:16}.${EXT}"
TMP_DIR=$(mktemp -d "${HOME}/st_import.XXXXXX")
trap 'rm -rf -- "${TMP_DIR}"' EXIT
chmod 0700 -- "${TMP_DIR}"
PAYLOAD="${TMP_DIR}/payload"

cat > "${PAYLOAD}"

ACTUAL_SIZE=$(stat -c %s -- "${PAYLOAD}")
if [[ "${ACTUAL_SIZE}" != "${EXPECTED_SIZE}" ]]; then
  echo "ERROR: size mismatch (expected=${EXPECTED_SIZE}, got=${ACTUAL_SIZE})" >&2
  exit 1
fi
printf '%s  %s\n' "${EXPECTED_SHA}" "${PAYLOAD}" | sha256sum -c - >/dev/null

sudo bash -c '
set -euo pipefail
USER_HANDLE="$1"
SUBDIR="$2"
SAFE_NAME="$3"
PAYLOAD="$4"
EXPECTED_SHA="$5"
EXPECTED_SIZE="$6"
CONTENT_TYPE="$7"

DATA_ROOT="/var/lib/st/data"
USER_DIR="${DATA_ROOT}/${USER_HANDLE}"
DEST_DIR="${USER_DIR}/${SUBDIR}"
DEST_FILE="${DEST_DIR}/${SAFE_NAME}"

if [[ -L "${DATA_ROOT}" || ! -d "${DATA_ROOT}" ]]; then
  echo "ERROR: data root invalid or symlink" >&2; exit 1
fi
if [[ -L "${USER_DIR}" || ! -d "${USER_DIR}" ]]; then
  echo "ERROR: user directory missing or symlink for handle" >&2; exit 1
fi
if [[ "$(realpath -- "${USER_DIR}")" != "${USER_DIR}" ]]; then
  echo "ERROR: user directory realpath mismatch" >&2; exit 1
fi
if [[ -L "${DEST_DIR}" ]]; then
  echo "ERROR: destination folder is a symlink" >&2; exit 1
fi
if [[ -e "${DEST_DIR}" ]]; then
  if [[ ! -d "${DEST_DIR}" ]]; then
    echo "ERROR: destination path is not a directory" >&2; exit 1
  fi
  if [[ "$(realpath -- "${DEST_DIR}")" != "${DEST_DIR}" ]]; then
    echo "ERROR: destination folder realpath mismatch" >&2; exit 1
  fi
else
  install -d -o amdserveradmin -g st -m 0750 -- "${DEST_DIR}"
fi
if [[ -L "${DEST_FILE}" ]]; then
  echo "ERROR: target file is a symlink" >&2; exit 1
fi

install -o amdserveradmin -g st -m 0640 -- "${PAYLOAD}" "${DEST_FILE}"

LOG_FILE="/var/log/gstories-st-content-imports.log"
printf "%s user=%s key=%s subdir=%s file=%s size=%s sha256=%s\n" \
  "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "${USER_HANDLE}" "${CONTENT_TYPE}" "${SUBDIR}" "${SAFE_NAME}" "${EXPECTED_SIZE}" "${EXPECTED_SHA}" \
  >> "${LOG_FILE}"
chmod 0640 "${LOG_FILE}"
echo "Installed read-only for st: ${DEST_DIR}/${SAFE_NAME} (size=${EXPECTED_SIZE}, sha256=${EXPECTED_SHA})"
' _ "${USER_HANDLE}" "${SUBDIR}" "${SAFE_NAME}" "${PAYLOAD}" "${EXPECTED_SHA}" "${EXPECTED_SIZE}" "${CONTENT_TYPE}"
REMOTE_EOF

# Build the exact remote command string using printf %q on fixed-format validated tokens only.
REMOTE_CMD=$(printf 'bash -c %q _ %q %q %q %q %q' \
  "${REMOTE_SCRIPT}" "${USER_HANDLE}" "${CONTENT_TYPE}" "${EXT}" "${SHA256}" "${SIZE}")

if [[ "${PRINT_ONLY}" -eq 1 ]]; then
  printf '%s\n' "${REMOTE_CMD}"
  exit 0
fi

AMDSERVER_HOST="${AMDSERVER_HOST:?Set AMDSERVER_HOST to AMDServer LAN host}"
AMDSERVER_USER="${AMDSERVER_USER:-amdserveradmin}"
SSH_KEY="${SSH_KEY:-${HOME}/.ssh/amdserver_test}"
SSH_OPTS=(-i "${SSH_KEY}" -o ForwardAgent=no -o BatchMode=yes)

# Stream file bytes over ssh stdin (no scp, no user-derived filename on ssh command line)
ssh "${SSH_OPTS[@]}" "${AMDSERVER_USER}@${AMDSERVER_HOST}" "${REMOTE_CMD}" < "${LOCAL_FILE}"

# Record original filename only in the local log on aiserver
LOCAL_LOG="${ST_ADD_CONTENT_LOCAL_LOG:-${HOME}/.local/share/gstories/st_content_imports.log}"
mkdir -p -- "$(dirname -- "${LOCAL_LOG}")"
SAFE_LOG_ORIG=$(printf '%s' "${BASENAME}" | tr '\r\n\t' '   ')
printf "%s user=%s key=%s safe_name=%s orig_name=%q size=%s sha256=%s\n" \
  "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "${USER_HANDLE}" "${CONTENT_TYPE}" "${SAFE_NAME}" "${SAFE_LOG_ORIG}" "${SIZE}" "${SHA256}" \
  >> "${LOCAL_LOG}"
chmod 0600 -- "${LOCAL_LOG}"
