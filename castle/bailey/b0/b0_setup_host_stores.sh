#!/usr/bin/env bash
# Plan E7b step G2, B0: AMDServer host store & curated library setup (apply | check | rollback).
# Run on AMDServer as root by the Royal chat during B0 staging/deploy (never by build chats),
# from a root-owned copy whose SHA-256 hashes (together with b0_seed_library.py, images.sha256,
# and library_manifest.sha256) the owner has verified.
#
# Usage:
#   sudo bash b0_setup_host_stores.sh apply    --stage-dir DIR --st-archive FILE
#   sudo bash b0_setup_host_stores.sh check
#   sudo bash b0_setup_host_stores.sh rollback
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"

# Hardcoded host paths when running as root (never trust environment overrides as root).
# Non-root offline tests may set BAILEY_TEST_ROOT to exercise apply/check/rollback in scratch dirs.
if [[ "$(id -u)" -eq 0 ]]; then
  ROOT_PREFIX=""
  TMP_PARENT="/var/tmp"
else
  ROOT_PREFIX="${BAILEY_TEST_ROOT:-}"
  TMP_PARENT="${ROOT_PREFIX}/tmp"
fi

BAILEY_BASE="${ROOT_PREFIX}/var/lib/bailey"
IMAGESTORE="${BAILEY_BASE}/imagestore"
LIBRARY="${BAILEY_BASE}/library"
USERS_DIR="${BAILEY_BASE}/users"
RUNROOT="${ROOT_PREFIX}/run/bailey-imagestore"
INSTANCES_JSON="${ROOT_PREFIX}/etc/bailey/instances.json"

IMAGES_MANIFEST="${HERE}/images.sha256"
MANIFEST="${HERE}/library_manifest.sha256"

EXPECTED_ARCHIVES=(
  "bailey-pgvector-pg16.oci.tar"
  "bailey-spm-v0.6.0.oci.tar"
  "bailey-st-1.20.2.oci.tar"
)

# Pinned image IDs matching castle/bailey/b0/images.sha256 (verified on apply and check).
declare -A EXPECTED_IMAGE_IDS=(
  ["localhost/bailey-pgvector:pg16"]="5fa1d4c74299c466a1a051ed66ce7a44b69cf27b66444a202f7e5592963ed596"
  ["localhost/bailey-spm:v0.6.0"]="7af3ab9d3fe9cf9318e578ed05188dc3c4bd012493bfb8946134f22ad5d0b640"
  ["localhost/bailey-st:1.20.2"]="40705ad485787aa8862fcee44e09b0eb42f0b00f17b9d150846255f32c214841"
)

MODE="${1:-}"
[[ -n "${MODE}" ]] || { echo "usage: $0 apply|check|rollback [options]" >&2; exit 2; }
shift

STAGE_DIR=""
ST_ARCHIVE=""

while [[ $# -gt 0 ]]; do
  case "$1" in
    --stage-dir)
      [[ $# -ge 2 ]] || { echo "error: --stage-dir requires a value" >&2; exit 2; }
      STAGE_DIR="$2"; shift 2 ;;
    --st-archive)
      [[ $# -ge 2 ]] || { echo "error: --st-archive requires a value" >&2; exit 2; }
      ST_ARCHIVE="$2"; shift 2 ;;
    --manifest)
      if [[ "$(id -u)" -eq 0 ]]; then
        echo "error: --manifest override is not allowed when running as root" >&2
        exit 2
      fi
      [[ $# -ge 2 ]] || { echo "error: --manifest requires a value" >&2; exit 2; }
      MANIFEST="$2"; shift 2 ;;
    --images-manifest)
      if [[ "$(id -u)" -eq 0 ]]; then
        echo "error: --images-manifest override is not allowed when running as root" >&2
        exit 2
      fi
      [[ $# -ge 2 ]] || { echo "error: --images-manifest requires a value" >&2; exit 2; }
      IMAGES_MANIFEST="$2"; shift 2 ;;
    *)
      echo "error: unknown argument: $1" >&2; exit 2 ;;
  esac
done

require_root_or_test() {
  if [[ "$(id -u)" -ne 0 && -z "${ROOT_PREFIX}" ]]; then
    echo "error: must run as root (or set BAILEY_TEST_ROOT for non-root offline tests)" >&2
    exit 1
  fi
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

verify_images_manifest_exact() {
  local manifest_file="$1"
  [[ -f "${manifest_file}" ]] || { echo "error: missing images manifest: ${manifest_file}" >&2; exit 1; }
  python3 -I - "${manifest_file}" "${EXPECTED_ARCHIVES[@]}" <<'PYEOF'
import re, sys
from pathlib import Path

manifest_path = Path(sys.argv[1])
expected = set(sys.argv[2:])
lines = [ln.strip() for ln in manifest_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
seen = set()
for ln in lines:
    m = re.fullmatch(r"([0-9a-f]{64})  (.+)", ln)
    if not m:
        raise SystemExit(f"error: malformed line in {manifest_path}: {ln!r}")
    name = m.group(2)
    if name in seen:
        raise SystemExit(f"error: duplicate entry in {manifest_path}: {name}")
    seen.add(name)
if seen != expected:
    raise SystemExit(f"error: {manifest_path} entries {sorted(seen)} != expected {sorted(expected)}")
PYEOF
}

verify_loaded_image_ids() {
  local conf_path="$1"
  local img expected actual
  for img in "${!EXPECTED_IMAGE_IDS[@]}"; do
    expected="${EXPECTED_IMAGE_IDS[${img}]}"
    CONTAINERS_STORAGE_CONF="${conf_path}" podman image exists "${img}" || {
      echo "FAIL: missing image in ${IMAGESTORE}: ${img}" >&2
      return 1
    }
    actual="$(CONTAINERS_STORAGE_CONF="${conf_path}" podman image inspect --format '{{.Id}}' "${img}")"
    actual="${actual#sha256:}"
    if [[ "${actual}" != "${expected}" ]]; then
      echo "FAIL: image ID mismatch for ${img}: got ${actual}, want ${expected}" >&2
      return 1
    fi
  done
}

verify_imagestore_permissions() {
  # Nothing non-symlink may be group- or world-writable (symlinks always report 0777 on Linux).
  local bad_w
  bad_w="$(find "${IMAGESTORE}" ! -type l -perm /022 -print -quit)"
  if [[ -n "${bad_w}" ]]; then
    echo "FAIL: group/world-writable entry in ${IMAGESTORE}: ${bad_w}" >&2
    return 1
  fi
  # Every regular file must be world-readable and every directory world-readable & traversable.
  local bad_r
  bad_r="$(find "${IMAGESTORE}" \( -type f ! -perm -o=r \) -o \( -type d ! -perm -o=rx \) -print -quit)"
  if [[ -n "${bad_r}" ]]; then
    echo "FAIL: unreadable entry for unprivileged users in ${IMAGESTORE}: ${bad_r}" >&2
    return 1
  fi
  # When running as root, verify traversal as unprivileged `nobody` from `/` (never from a 0700 CWD).
  if [[ "$(id -u)" -eq 0 ]]; then
    ( cd / && runuser -u nobody -- find "${IMAGESTORE}" -maxdepth 4 >/dev/null ) || {
      echo "FAIL: unprivileged user nobody cannot traverse ${IMAGESTORE}" >&2
      return 1
    }
  fi
}

verify_library_strict() {
  local manifest_file="$1"
  local require_root_owner="${2:-0}"
  local allow_missing="${3:-0}"
  [[ -f "${manifest_file}" ]] || { echo "FAIL: missing library manifest: ${manifest_file}" >&2; return 1; }
  [[ -d "${LIBRARY}" ]] || { echo "FAIL: missing library dir: ${LIBRARY}" >&2; return 1; }
  if [[ "${allow_missing}" -eq 0 ]]; then
    [[ -d "${LIBRARY}/_uploads" ]] || { echo "FAIL: missing ${LIBRARY}/_uploads" >&2; return 1; }
    [[ -f "${LIBRARY}/sysprompt/.migrated" ]] || { echo "FAIL: missing sysprompt/.migrated" >&2; return 1; }
  fi

  python3 -I - "${LIBRARY}" "${manifest_file}" "${require_root_owner}" "${allow_missing}" <<'PYEOF'
import hashlib, os, stat, sys
from pathlib import Path

lib = Path(sys.argv[1])
manifest_path = Path(sys.argv[2])
check_root = sys.argv[3] == "1"
allow_missing = sys.argv[4] == "1"

expected = {}
for raw in manifest_path.read_text(encoding="utf-8").splitlines():
    ln = raw.strip()
    if not ln:
        continue
    digest, rel = ln.split("  ", 1)
    expected[rel] = digest

found_files = {}
for root, dirs, files in os.walk(lib, followlinks=False):
    root_p = Path(root)
    st = os.lstat(root_p)
    if not stat.S_ISDIR(st.st_mode):
        raise SystemExit(f"FAIL: non-directory in walk: {root_p}")
    if stat.S_IMODE(st.st_mode) != 0o755:
        raise SystemExit(f"FAIL: dir mode {oct(stat.S_IMODE(st.st_mode))} != 0o755: {root_p}")
    if check_root and (st.st_uid != 0 or st.st_gid != 0):
        raise SystemExit(f"FAIL: dir not owned root:root: {root_p}")

    for name in dirs + files:
        p = root_p / name
        pst = os.lstat(p)
        if stat.S_ISLNK(pst.st_mode):
            raise SystemExit(f"FAIL: symlink not allowed in library: {p}")
        if not (stat.S_ISDIR(pst.st_mode) or stat.S_ISREG(pst.st_mode)):
            raise SystemExit(f"FAIL: special file not allowed in library: {p}")
        if check_root and (pst.st_uid != 0 or pst.st_gid != 0):
            raise SystemExit(f"FAIL: entry not owned root:root: {p}")
        if stat.S_ISREG(pst.st_mode):
            if stat.S_IMODE(pst.st_mode) != 0o644:
                raise SystemExit(f"FAIL: file mode {oct(stat.S_IMODE(pst.st_mode))} != 0o644: {p}")
            rel = p.relative_to(lib).as_posix()
            h = hashlib.sha256(p.read_bytes()).hexdigest()
            found_files[rel] = h

missing = sorted(set(expected) - set(found_files))
extra = sorted(set(found_files) - set(expected))
mismatched = sorted(k for k in (set(expected) & set(found_files)) if expected[k] != found_files[k])

if extra or mismatched or (missing and not allow_missing):
    raise SystemExit(
        f"FAIL: library integrity mismatch: missing={len(missing)} extra={len(extra)} mismatched={len(mismatched)}"
    )
PYEOF
}

selinux_type_of() {
  local path="$1"
  local ctx
  ctx="$(stat -c '%C' "${path}")"
  echo "${ctx}" | awk -F: '{print $3}'
}

ensure_fcontext_equiv() {
  local target="$1"
  local equiv="$2"
  local existing
  existing="$(semanage fcontext -l -C | awk -v t="${target}" '$1 == t && $2 == "=" {print $3; exit}')"
  if [[ -n "${existing}" ]]; then
    if [[ "${existing}" != "${equiv}" ]]; then
      echo "error: SELinux equivalence conflict for ${target}: existing=${existing}, want=${equiv}" >&2
      exit 1
    fi
    return 0
  fi
  semanage fcontext -a -e "${equiv}" "${target}"
}

ensure_fcontext_type() {
  local pattern="$1"
  local ftype="$2"
  local existing
  existing="$(semanage fcontext -l -C | awk -v p="${pattern}" '$1 == p {print $NF; exit}')"
  if [[ -n "${existing}" ]]; then
    if [[ "${existing}" != *":${ftype}:"* ]]; then
      semanage fcontext -m -t "${ftype}" "${pattern}"
    fi
    return 0
  fi
  semanage fcontext -a -t "${ftype}" "${pattern}"
}

delete_fcontext_if_present() {
  local key="$1"
  local present
  present="$(semanage fcontext -l -C | awk -v k="${key}" '$1 == k {print $1; exit}')"
  if [[ -n "${present}" ]]; then
    semanage fcontext -d "${key}"
  fi
}

apply_selinux_labels() {
  if ! command -v semanage >/dev/null 2>&1 || ! command -v restorecon >/dev/null 2>&1; then
    echo "error: semanage/restorecon not found" >&2
    exit 1
  fi
  ensure_fcontext_equiv "${IMAGESTORE}" "/var/lib/containers/storage"
  ensure_fcontext_type "${LIBRARY}(/.*)?" "container_ro_file_t"
  ensure_fcontext_equiv "${USERS_DIR}" "/home"
  # Relabel imagestore and library recursively; relabel USERS_DIR itself ONLY (never recurse into live homes).
  restorecon -RF "${IMAGESTORE}" "${LIBRARY}"
  restorecon -F "${USERS_DIR}"
}

verify_selinux_labels() {
  # Skip SELinux type assertions only in non-root offline test mode.
  if [[ "$(id -u)" -ne 0 ]]; then
    return 0
  fi
  local t_lib t_mig t_users t_ovl ovl_dir
  t_lib="$(selinux_type_of "${LIBRARY}")"
  t_mig="$(selinux_type_of "${LIBRARY}/sysprompt/.migrated")"
  t_users="$(selinux_type_of "${USERS_DIR}")"
  [[ "${t_lib}" == "container_ro_file_t" ]] || { echo "FAIL: ${LIBRARY} type=${t_lib}, want container_ro_file_t" >&2; return 1; }
  [[ "${t_mig}" == "container_ro_file_t" ]] || { echo "FAIL: sysprompt/.migrated type=${t_mig}, want container_ro_file_t" >&2; return 1; }
  [[ "${t_users}" == "home_root_t" ]] || { echo "FAIL: ${USERS_DIR} type=${t_users}, want home_root_t" >&2; return 1; }
  for ovl_dir in "${IMAGESTORE}/overlay" "${IMAGESTORE}/overlay-images" "${IMAGESTORE}/overlay-layers"; do
    if [[ -d "${ovl_dir}" ]]; then
      t_ovl="$(selinux_type_of "${ovl_dir}")"
      [[ "${t_ovl}" == "container_ro_file_t" ]] || { echo "FAIL: ${ovl_dir} type=${t_ovl}, want container_ro_file_t" >&2; return 1; }
    fi
  done
}

unmount_under_path() {
  local base="$1"
  [[ -d "${base}" ]] || return 0
  command -v findmnt >/dev/null 2>&1 || { echo "error: findmnt not found" >&2; exit 1; }
  local all_mounts mounts remaining m
  all_mounts="$(findmnt -rn -o TARGET)"
  mounts="$(printf '%s\n' "${all_mounts}" | awk -v b="${base}" '$0 == b || index($0, b "/") == 1' | sort -r)"
  if [[ -n "${mounts}" ]]; then
    while IFS= read -r m; do
      [[ -n "${m}" ]] || continue
      umount "${m}"
    done <<< "${mounts}"
  fi
  all_mounts="$(findmnt -rn -o TARGET)"
  remaining="$(printf '%s\n' "${all_mounts}" | awk -v b="${base}" '$0 == b || index($0, b "/") == 1')"
  if [[ -n "${remaining}" ]]; then
    echo "error: mounts remain under ${base}: ${remaining}" >&2
    exit 1
  fi
}

dir_is_nonempty() {
  local d="$1"
  [[ -d "${d}" ]] || return 1
  local first
  first="$(find "${d}" -mindepth 1 -maxdepth 1 -print -quit)"
  [[ -n "${first}" ]]
}

case "${MODE}" in
  apply)
    require_root_or_test
    [[ -n "${STAGE_DIR}" && -d "${STAGE_DIR}" ]] || { echo "error: --stage-dir required and must exist" >&2; exit 2; }
    [[ -n "${ST_ARCHIVE}" && -f "${ST_ARCHIVE}" ]] || { echo "error: --st-archive required and must exist" >&2; exit 2; }
    [[ -f "${MANIFEST}" ]] || { echo "error: missing library manifest: ${MANIFEST}" >&2; exit 1; }

    # Refuse apply if live users exist or library is already non-empty.
    if dir_is_nonempty "${USERS_DIR}"; then
      echo "error: refusing apply while ${USERS_DIR} is non-empty" >&2
      exit 1
    fi
    if dir_is_nonempty "${LIBRARY}"; then
      echo "error: refusing apply into non-empty ${LIBRARY}" >&2
      exit 1
    fi

    # Verify the reviewed committed images.sha256 has exactly the 3 expected archive names.
    verify_images_manifest_exact "${IMAGES_MANIFEST}"

    # Copy all staged inputs into a root-only 0700 directory under /var/tmp (disk-backed, not tmpfs)
    # before hashing and loading (closes TOCTOU).
    mkdir -p "${TMP_PARENT}"
    TMPDIR_ROOT="$(mktemp -d "${TMP_PARENT}/bailey-b0.XXXXXX")"
    chmod 0700 "${TMPDIR_ROOT}"
    TMPCONF="${TMPDIR_ROOT}/storage.conf"
    trap 'rm -rf "${TMPDIR_ROOT}"' EXIT

    for arc in "${EXPECTED_ARCHIVES[@]}"; do
      [[ -f "${STAGE_DIR}/${arc}" && ! -L "${STAGE_DIR}/${arc}" ]] || {
        echo "error: missing or symlinked archive: ${STAGE_DIR}/${arc}" >&2
        exit 1
      }
      cp -- "${STAGE_DIR}/${arc}" "${TMPDIR_ROOT}/${arc}"
    done
    [[ -f "${ST_ARCHIVE}" && ! -L "${ST_ARCHIVE}" ]] || {
      echo "error: missing or symlinked ST archive: ${ST_ARCHIVE}" >&2
      exit 1
    }
    cp -- "${ST_ARCHIVE}" "${TMPDIR_ROOT}/st-1.20.2.tar.gz"

    echo "[b0] verifying copied OCI archives against reviewed ${IMAGES_MANIFEST}..."
    ( cd "${TMPDIR_ROOT}" && sha256sum -c "${IMAGES_MANIFEST}" )

    install -d -m 0755 "${BAILEY_BASE}" "${IMAGESTORE}" "${LIBRARY}" "${USERS_DIR}"
    if [[ "$(id -u)" -eq 0 ]]; then
      chown root:root "${BAILEY_BASE}" "${IMAGESTORE}" "${LIBRARY}" "${USERS_DIR}"
    fi
    make_storage_conf "${TMPCONF}"

    echo "[b0] loading verified OCI archive copies into ${IMAGESTORE} (force_mask=shared)..."
    for arc in "${EXPECTED_ARCHIVES[@]}"; do
      CONTAINERS_STORAGE_CONF="${TMPCONF}" podman load -i "${TMPDIR_ROOT}/${arc}"
    done

    # Make store metadata readable by unprivileged bu-<8> accounts without adding write bits.
    chmod -R a+rX,go-w "${IMAGESTORE}"
    verify_loaded_image_ids "${TMPCONF}"
    verify_imagestore_permissions

    echo "[b0] seeding curated library into ${LIBRARY} from verified copy..."
    python3 -I "${HERE}/b0_seed_library.py" \
      --archive "${TMPDIR_ROOT}/st-1.20.2.tar.gz" \
      --dest "${LIBRARY}"
    if [[ "$(id -u)" -eq 0 ]]; then
      chown -R root:root "${LIBRARY}"
    fi

    echo "[b0] verifying seeded library strictly against ${MANIFEST}..."
    verify_library_strict "${MANIFEST}" "$( [[ "$(id -u)" -eq 0 ]] && echo 1 || echo 0 )" 0

    if [[ "$(id -u)" -eq 0 ]]; then
      echo "[b0] applying and verifying SELinux fcontexts..."
      apply_selinux_labels
      verify_selinux_labels
    fi
    echo "[b0] apply complete"
    ;;

  check)
    require_root_or_test
    [[ -f "${MANIFEST}" ]] || { echo "FAIL: missing library manifest: ${MANIFEST}" >&2; exit 1; }
    mkdir -p "${TMP_PARENT}"
    TMPDIR_ROOT="$(mktemp -d "${TMP_PARENT}/bailey-b0-check.XXXXXX")"
    chmod 0700 "${TMPDIR_ROOT}"
    TMPCONF="${TMPDIR_ROOT}/storage.conf"
    trap 'rm -rf "${TMPDIR_ROOT}"' EXIT
    make_storage_conf "${TMPCONF}"

    verify_loaded_image_ids "${TMPCONF}"
    verify_imagestore_permissions
    verify_library_strict "${MANIFEST}" "$( [[ "$(id -u)" -eq 0 ]] && echo 1 || echo 0 )" 0
    verify_selinux_labels
    echo "PASS: b0 host stores verified"
    ;;

  rollback)
    require_root_or_test
    # Refuse rollback if users directory is non-empty (do not hide listing errors).
    if [[ -d "${USERS_DIR}" ]]; then
      USER_ENTRIES="$(find "${USERS_DIR}" -mindepth 1 -maxdepth 1)"
      if [[ -n "${USER_ENTRIES}" ]]; then
        echo "error: refusing rollback while ${USERS_DIR} is non-empty (delete instances first)" >&2
        exit 1
      fi
    fi
    # Refuse rollback if instances.json exists and has any rows (or is unparseable).
    if [[ -e "${INSTANCES_JSON}" ]]; then
      python3 -I - "${INSTANCES_JSON}" <<'PYEOF'
import json, sys
from pathlib import Path
data = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
rows = data.get("instances", data) if isinstance(data, dict) else data
if rows:
    raise SystemExit("error: refusing rollback while instances.json has active/recorded rows")
PYEOF
    fi
    # Refuse rollback only on extra or altered library files (allow missing files so a failed apply
    # or partial seed can always be rolled back cleanly while still protecting B2-added content).
    if [[ -d "${LIBRARY}" ]]; then
      [[ -f "${MANIFEST}" ]] || { echo "error: refusing rollback without ${MANIFEST} to verify no extra library files" >&2; exit 1; }
      verify_library_strict "${MANIFEST}" 0 1 || {
        echo "error: refusing rollback because ${LIBRARY} has extra or altered files (may contain B2 content)" >&2
        exit 1
      }
    fi

    unmount_under_path "${IMAGESTORE}"
    unmount_under_path "${RUNROOT}"
    rm -rf --one-file-system -- "${IMAGESTORE}" "${LIBRARY}" "${RUNROOT}"
    if [[ "$(id -u)" -eq 0 ]] && command -v semanage >/dev/null 2>&1; then
      delete_fcontext_if_present "${IMAGESTORE}"
      delete_fcontext_if_present "${LIBRARY}(/.*)?"
      delete_fcontext_if_present "${USERS_DIR}"
    fi
    echo "[b0] rollback complete"
    ;;

  *)
    echo "usage: $0 apply|check|rollback [options]" >&2
    exit 2
    ;;
esac
