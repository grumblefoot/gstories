#!/usr/bin/env bash
# Plan E7b step G2, B0: AMDServer host store & curated library setup (apply | check | rollback).
# Run on AMDServer as root by the Royal chat during B0 staging/deploy (never by build chats).
#
# Usage:
#   sudo bash b0_setup_host_stores.sh apply    --stage-dir DIR --st-archive FILE
#   sudo bash b0_setup_host_stores.sh check    [--manifest FILE]
#   sudo bash b0_setup_host_stores.sh rollback
#
# What apply does:
#   1. Verifies staged OCI archives against images.sha256 (E-D8: no network downloads).
#   2. Creates /var/lib/bailey/{imagestore,library,users} with root:root 0755 and SELinux
#      fcontext rules:
#        - /var/lib/bailey/imagestore -> equivalence with /var/lib/containers/storage
#        - /var/lib/bailey/library    -> container_ro_file_t
#        - /var/lib/bailey/users      -> equivalence with /home (home_root_t / user_home_dir_t)
#   3. Loads the 3 OCI archives into /var/lib/bailey/imagestore using a dedicated
#      CONTAINERS_STORAGE_CONF with driver="overlay", mount_program="/usr/bin/fuse-overlayfs",
#      and force_mask="shared" so unprivileged bu-<8> accounts can read them as additionalimagestores.
#   4. Seeds /var/lib/bailey/library/ from the verified ST 1.20.2 archive via b0_seed_library.py
#      and verifies against library_manifest.sha256.
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
IMAGESTORE="${BAILEY_IMAGESTORE:-/var/lib/bailey/imagestore}"
LIBRARY="${BAILEY_LIBRARY:-/var/lib/bailey/library}"
USERS_DIR="${BAILEY_USERS_DIR:-/var/lib/bailey/users}"
RUNROOT="${BAILEY_RUNROOT:-/run/bailey-imagestore}"
EXPECTED_IMAGES=(
  "localhost/bailey-pgvector:pg16"
  "localhost/bailey-spm:v0.6.0"
  "localhost/bailey-st:1.20.2"
)

MODE="${1:-}"
[[ -n "${MODE}" ]] || { echo "usage: $0 apply|check|rollback [options]" >&2; exit 2; }
shift

STAGE_DIR=""
ST_ARCHIVE=""
MANIFEST="${HERE}/library_manifest.sha256"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --stage-dir)
      [[ $# -ge 2 ]] || { echo "error: --stage-dir requires a value" >&2; exit 2; }
      STAGE_DIR="$2"; shift 2 ;;
    --st-archive)
      [[ $# -ge 2 ]] || { echo "error: --st-archive requires a value" >&2; exit 2; }
      ST_ARCHIVE="$2"; shift 2 ;;
    --manifest)
      [[ $# -ge 2 ]] || { echo "error: --manifest requires a value" >&2; exit 2; }
      MANIFEST="$2"; shift 2 ;;
    *)
      echo "error: unknown argument: $1" >&2; exit 2 ;;
  esac
done

require_root() {
  [[ "$(id -u)" -eq 0 ]] || { echo "error: must run as root" >&2; exit 1; }
}

make_storage_conf() {
  local conf_path="$1"
  cat > "${conf_path}" <<EOF
[storage]
driver = "overlay"
graphroot = "${IMAGESTORE}"
runroot = "${RUNROOT}"

[storage.options]
mount_program = "/usr/bin/fuse-overlayfs"

[storage.options.overlay]
mount_program = "/usr/bin/fuse-overlayfs"
force_mask = "shared"
EOF
  chmod 0600 "${conf_path}"
}

apply_selinux_labels() {
  if ! command -v semanage >/dev/null 2>&1 || ! command -v restorecon >/dev/null 2>&1; then
    echo "error: semanage/restorecon not found" >&2
    exit 1
  fi
  semanage fcontext -a -e /var/lib/containers/storage "${IMAGESTORE}" 2>/dev/null || true
  semanage fcontext -a -t container_ro_file_t "${LIBRARY}(/.*)?" 2>/dev/null || \
    semanage fcontext -m -t container_ro_file_t "${LIBRARY}(/.*)?"
  semanage fcontext -a -e /home "${USERS_DIR}" 2>/dev/null || true
  restorecon -RF "${IMAGESTORE}" "${LIBRARY}" "${USERS_DIR}"
}

case "${MODE}" in
  apply)
    require_root
    [[ -n "${STAGE_DIR}" && -d "${STAGE_DIR}" ]] || { echo "error: --stage-dir required and must exist" >&2; exit 2; }
    [[ -n "${ST_ARCHIVE}" && -f "${ST_ARCHIVE}" ]] || { echo "error: --st-archive required and must exist" >&2; exit 2; }
    [[ -f "${STAGE_DIR}/images.sha256" ]] || { echo "error: missing ${STAGE_DIR}/images.sha256" >&2; exit 1; }

    echo "[b0] verifying staged OCI archive hashes..."
    ( cd "${STAGE_DIR}" && sha256sum -c images.sha256 )

    install -d -o root -g root -m 0755 /var/lib/bailey "${IMAGESTORE}" "${LIBRARY}" "${USERS_DIR}"

    TMPCONF="$(mktemp)"
    trap 'rm -f "${TMPCONF}"' EXIT
    make_storage_conf "${TMPCONF}"

    echo "[b0] loading OCI archives into ${IMAGESTORE} (force_mask=shared)..."
    CONTAINERS_STORAGE_CONF="${TMPCONF}" podman load -i "${STAGE_DIR}/bailey-pgvector-pg16.oci.tar"
    CONTAINERS_STORAGE_CONF="${TMPCONF}" podman load -i "${STAGE_DIR}/bailey-spm-v0.6.0.oci.tar"
    CONTAINERS_STORAGE_CONF="${TMPCONF}" podman load -i "${STAGE_DIR}/bailey-st-1.20.2.oci.tar"

    echo "[b0] seeding curated library into ${LIBRARY}..."
    python3 -I "${HERE}/b0_seed_library.py" \
      --archive "${ST_ARCHIVE}" \
      --dest "${LIBRARY}"
    chown -R root:root "${LIBRARY}"

    if [[ -f "${MANIFEST}" ]]; then
      echo "[b0] verifying seeded library against ${MANIFEST}..."
      ( cd "${LIBRARY}" && sha256sum -c --quiet "${MANIFEST}" )
    fi

    echo "[b0] applying SELinux fcontexts..."
    apply_selinux_labels
    echo "[b0] apply complete"
    ;;

  check)
    require_root
    TMPCONF="$(mktemp)"
    trap 'rm -f "${TMPCONF}"' EXIT
    make_storage_conf "${TMPCONF}"

    for img in "${EXPECTED_IMAGES[@]}"; do
      CONTAINERS_STORAGE_CONF="${TMPCONF}" podman image exists "${img}" || {
        echo "FAIL: missing image in ${IMAGESTORE}: ${img}" >&2
        exit 1
      }
    done
    [[ -d "${LIBRARY}/_uploads" ]] || { echo "FAIL: missing ${LIBRARY}/_uploads" >&2; exit 1; }
    [[ -f "${LIBRARY}/sysprompt/.migrated" ]] || { echo "FAIL: missing sysprompt/.migrated" >&2; exit 1; }
    if [[ -f "${MANIFEST}" ]]; then
      ( cd "${LIBRARY}" && sha256sum -c --quiet "${MANIFEST}" )
    fi
    ls -Zd "${IMAGESTORE}" "${LIBRARY}" "${USERS_DIR}"
    echo "PASS: b0 host stores verified"
    ;;

  rollback)
    require_root
    if [[ -d "${USERS_DIR}" ]] && [[ -n "$(ls -A "${USERS_DIR}" 2>/dev/null)" ]]; then
      echo "error: refusing rollback while ${USERS_DIR} is non-empty (delete instances first)" >&2
      exit 1
    fi
    rm -rf "${IMAGESTORE}" "${LIBRARY}" "${RUNROOT}"
    if command -v semanage >/dev/null 2>&1; then
      semanage fcontext -d "${IMAGESTORE}" 2>/dev/null || true
      semanage fcontext -d "${LIBRARY}(/.*)?" 2>/dev/null || true
      semanage fcontext -d "${USERS_DIR}" 2>/dev/null || true
    fi
    echo "[b0] rollback complete"
    ;;

  *)
    echo "usage: $0 apply|check|rollback [options]" >&2
    exit 2
    ;;
esac

