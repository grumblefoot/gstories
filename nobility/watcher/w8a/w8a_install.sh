#!/usr/bin/env bash
# gstories Watcher Increment W8a installer (aiserver, root route).
# Implements SPEC.md v0.13 W-R19 / W-C15 (gs-aiserver-status.service/.timer, polkit start-only
# rule for osmon, numbers-only /var/lib/gs-aiserver-status/status.json, root-only state/ cursors).
#
# Usage (run as root via /root/run/):
#   sudo bash w8a_install.sh apply
#   sudo bash w8a_install.sh check
#   sudo [PURGE_DATA=1] bash w8a_install.sh rollback
set -Eeuo pipefail
umask 022

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"

# Honour W8A_* path overrides ONLY when sourced by the offline test suite.
if [[ "${BASH_SOURCE[0]}" != "$0" ]]; then
  BACKUP_ROOT="${W8A_BACKUP_ROOT:-/root/w8a-backup}"
  SBIN_DIR="${W8A_SBIN_DIR:-/usr/local/sbin}"
  BASE_DIR="${W8A_BASE_DIR:-/var/lib/gs-aiserver-status}"
  UNIT_DIR="${W8A_UNIT_DIR:-/etc/systemd/system}"
  POLKIT_DIR="${W8A_POLKIT_DIR:-/etc/polkit-1/rules.d}"
  SYSTEMCTL_BIN="${W8A_SYSTEMCTL_BIN:-/usr/bin/systemctl}"
else
  BACKUP_ROOT="/root/w8a-backup"
  SBIN_DIR="/usr/local/sbin"
  BASE_DIR="/var/lib/gs-aiserver-status"
  UNIT_DIR="/etc/systemd/system"
  POLKIT_DIR="/etc/polkit-1/rules.d"
  SYSTEMCTL_BIN="/usr/bin/systemctl"
fi

INITIAL_BACKUP_DIR="${BACKUP_ROOT}/initial"
RUN_BACKUP_DIR="${BACKUP_ROOT}/last-apply"
STATE_DIR="${BASE_DIR}/state"
BIN_PATH="${SBIN_DIR}/gs-aiserver-status"
POLKIT_FILE="50-gs-aiserver-status.rules"
DESKTOP_USER="osmon"

UNIT_FILES=(
  "gs-aiserver-status.service"
  "gs-aiserver-status.timer"
)

backup_into_dir() {
  local bdir="$1"
  local dst="$2"
  local tag="$3"
  local overwrite="${4:-0}"
  install -d -m 0700 "$bdir"
  if [[ "$overwrite" != "1" ]] && [[ -e "${bdir}/${tag}" || -e "${bdir}/${tag}.absent" ]]; then
    return 0
  fi
  rm -f "${bdir}/${tag}" "${bdir}/${tag}.absent"
  if [[ -e "$dst" || -L "$dst" ]]; then
    cp -a "$dst" "${bdir}/${tag}"
  else
    : > "${bdir}/${tag}.absent"
  fi
}

restore_from_dir() {
  local bdir="$1"
  local dst="$2"
  local tag="$3"
  if [[ -e "${bdir}/${tag}.absent" ]]; then
    rm -f "$dst"
  elif [[ -e "${bdir}/${tag}" ]]; then
    cp -a "${bdir}/${tag}" "$dst"
  else
    echo "WARN: no backup record for ${dst} in ${bdir}" >&2
    return 1
  fi
}

restore_snapshot() {
  local bdir="$1"
  local fail=0
  if [[ ! -d "$bdir" ]]; then
    echo "FAIL: backup directory ${bdir} does not exist" >&2
    return 1
  fi
  restore_from_dir "$bdir" "$BIN_PATH" "bin_gs-aiserver-status" || fail=1
  for u in "${UNIT_FILES[@]}"; do
    restore_from_dir "$bdir" "${UNIT_DIR}/${u}" "unit_${u}" || fail=1
  done
  restore_from_dir "$bdir" "${POLKIT_DIR}/${POLKIT_FILE}" "polkit_${POLKIT_FILE}" || fail=1
  return "$fail"
}

validate_status_file() {
  local path="$1"
  /usr/bin/python3 -IB - "$path" <<'PY'
import json, os, stat, sys
p = sys.argv[1]
fd = os.open(p, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
try:
    st = os.fstat(fd)
    if not stat.S_ISREG(st.st_mode):
        sys.stderr.write("status.json is not a regular file\n")
        sys.exit(1)
    raw = os.read(fd, 16385)
finally:
    os.close(fd)
if len(raw) > 16384:
    sys.stderr.write("status.json exceeds 16384 bytes\n")
    sys.exit(1)
doc = json.loads(raw.decode("utf-8", errors="strict"))
req = {"schema_version", "generated_at", "boot_id", "window", "units", "proving_ground", "selinux", "journal", "system", "collector_health"}
if not isinstance(doc, dict) or set(doc.keys()) != req or doc.get("schema_version") != 1:
    sys.stderr.write("status.json schema mismatch\n")
    sys.exit(1)
ch = doc.get("collector_health", {})
if ch.get("status") != "ok":
    sys.stderr.write(f"collector_health degraded: parse={ch.get('parse_errors')} collector={ch.get('collector_errors')}\n")
    sys.exit(1)
PY
}

do_rollback() {
  trap - ERR
  trap '' INT TERM HUP PIPE
  set +e
  local bdir="${1:-$INITIAL_BACKUP_DIR}"
  local fail=0
  echo "--- W8a rollback starting (from ${bdir}) ---"

  if [[ ! -d "$bdir" ]]; then
    echo "FAIL: no backup found at ${bdir}; nothing rolled back" >&2
    return 1
  fi

  if [[ "$bdir" == "$INITIAL_BACKUP_DIR" || -e "${bdir}/unit_gs-aiserver-status.timer.absent" || -e "${bdir}/timer_was_disabled" ]]; then
    "$SYSTEMCTL_BIN" disable --now gs-aiserver-status.timer 2>/dev/null || true
    "$SYSTEMCTL_BIN" stop gs-aiserver-status.service 2>/dev/null || true
    if "$SYSTEMCTL_BIN" is-active --quiet gs-aiserver-status.timer 2>/dev/null; then
      echo "FAIL: gs-aiserver-status.timer is still active after disable --now" >&2
      fail=1
    fi
    if "$SYSTEMCTL_BIN" is-enabled --quiet gs-aiserver-status.timer 2>/dev/null; then
      echo "FAIL: gs-aiserver-status.timer is still enabled after disable --now" >&2
      fail=1
    fi
    if "$SYSTEMCTL_BIN" is-active --quiet gs-aiserver-status.service 2>/dev/null; then
      echo "FAIL: gs-aiserver-status.service is still active after stop" >&2
      fail=1
    fi
  fi

  restore_snapshot "$bdir" || fail=1

  if [[ "$bdir" == "$INITIAL_BACKUP_DIR" ]]; then
    if [[ "${PURGE_DATA:-0}" == "1" ]]; then
      rm -rf "$BASE_DIR"
      echo "--- PURGE_DATA=1: removed ${BASE_DIR} ---"
    else
      echo "--- Preserved ${BASE_DIR} (set PURGE_DATA=1 to remove) ---"
    fi
  fi

  "$SYSTEMCTL_BIN" daemon-reload 2>/dev/null || true
  if [[ "$fail" -ne 0 ]]; then
    echo "--- W8a rollback completed WITH ERRORS ---" >&2
    return 1
  fi
  echo "--- W8a rollback finished cleanly ---"
  return 0
}

do_apply() {
  # Verify all source files exist before mutating anything.
  [[ -f "${SCRIPT_DIR}/gs-aiserver-status" ]] || { echo "missing source: gs-aiserver-status" >&2; exit 2; }
  [[ -f "${SCRIPT_DIR}/${POLKIT_FILE}" ]] || { echo "missing source: ${POLKIT_FILE}" >&2; exit 2; }
  for u in "${UNIT_FILES[@]}"; do
    [[ -f "${SCRIPT_DIR}/${u}" ]] || { echo "missing unit: ${u}" >&2; exit 2; }
  done

  # Snapshot current state into initial (once) and last-apply (every run) before mutating.
  install -d -m 0700 "$BACKUP_ROOT" "$INITIAL_BACKUP_DIR" "$RUN_BACKUP_DIR"
  backup_into_dir "$INITIAL_BACKUP_DIR" "$BIN_PATH" "bin_gs-aiserver-status" 0
  backup_into_dir "$RUN_BACKUP_DIR" "$BIN_PATH" "bin_gs-aiserver-status" 1
  for u in "${UNIT_FILES[@]}"; do
    backup_into_dir "$INITIAL_BACKUP_DIR" "${UNIT_DIR}/${u}" "unit_${u}" 0
    backup_into_dir "$RUN_BACKUP_DIR" "${UNIT_DIR}/${u}" "unit_${u}" 1
  done
  backup_into_dir "$INITIAL_BACKUP_DIR" "${POLKIT_DIR}/${POLKIT_FILE}" "polkit_${POLKIT_FILE}" 0
  backup_into_dir "$RUN_BACKUP_DIR" "${POLKIT_DIR}/${POLKIT_FILE}" "polkit_${POLKIT_FILE}" 1
  rm -f "${RUN_BACKUP_DIR}/timer_was_disabled"
  if ! "$SYSTEMCTL_BIN" is-enabled --quiet gs-aiserver-status.timer 2>/dev/null; then
    : > "${RUN_BACKUP_DIR}/timer_was_disabled"
  fi

  trap 'trap "" INT TERM HUP PIPE; set +e; echo "w8a_install: error during apply, rolling back to pre-apply state" >&2; do_rollback "$RUN_BACKUP_DIR"; exit 1' ERR INT TERM HUP PIPE

  # 1. Create root-owned directories (status.json readable by osmon; state/ root-only 0700).
  install -d -o root -g root -m 0755 "$BASE_DIR"
  install -d -o root -g root -m 0700 "$STATE_DIR"

  # 2. Install executable, systemd units, and polkit rule (never alter existing POLKIT_DIR perms).
  [[ -d "$POLKIT_DIR" && ! -L "$POLKIT_DIR" ]] || { echo "FAIL: ${POLKIT_DIR} is missing or a symlink" >&2; return 1; }
  install -o root -g root -m 0755 "${SCRIPT_DIR}/gs-aiserver-status" "$BIN_PATH"
  for u in "${UNIT_FILES[@]}"; do
    install -o root -g root -m 0644 "${SCRIPT_DIR}/${u}" "${UNIT_DIR}/${u}"
  done
  install -o root -g root -m 0644 "${SCRIPT_DIR}/${POLKIT_FILE}" "${POLKIT_DIR}/${POLKIT_FILE}"

  if command -v restorecon >/dev/null 2>&1; then
    restorecon "$BIN_PATH" "${POLKIT_DIR}/${POLKIT_FILE}"
    restorecon -R "$BASE_DIR"
    for u in "${UNIT_FILES[@]}"; do
      restorecon "${UNIT_DIR}/${u}"
    done
  fi

  "$SYSTEMCTL_BIN" daemon-reload
  "$SYSTEMCTL_BIN" enable --now gs-aiserver-status.timer
  "$SYSTEMCTL_BIN" start gs-aiserver-status.service

  trap - ERR INT TERM HUP PIPE
  echo "--- W8a apply complete ---"
}

check_mode() {
  local path="$1"
  local expected_owner="$2"
  local expected_mode="$3"
  local actual_owner actual_mode
  if [[ -L "$path" ]]; then
    echo "FAIL: ${path} is a symlink" >&2
    return 1
  fi
  actual_owner="$(stat -c '%U:%G' "$path")"
  actual_mode="$(stat -c '%a' "$path")"
  if [[ "$actual_owner" != "$expected_owner" || "$actual_mode" != "$expected_mode" ]]; then
    echo "FAIL: ${path} is ${actual_owner} ${actual_mode}, expected ${expected_owner} ${expected_mode}" >&2
    return 1
  fi
  echo "OK: ${path} (${actual_owner} ${actual_mode})"
}

do_check() {
  local fail=0

  # 1. File ownership & modes.
  check_mode "$BIN_PATH" "root:root" "755" || fail=1
  check_mode "${UNIT_DIR}/gs-aiserver-status.service" "root:root" "644" || fail=1
  check_mode "${UNIT_DIR}/gs-aiserver-status.timer" "root:root" "644" || fail=1
  check_mode "${POLKIT_DIR}/${POLKIT_FILE}" "root:root" "644" || fail=1
  check_mode "$BASE_DIR" "root:root" "755" || fail=1
  check_mode "$STATE_DIR" "root:root" "700" || fail=1

  # 2. Timer enabled & active, live oneshot run under systemd produces valid status.json.
  if "$SYSTEMCTL_BIN" is-enabled gs-aiserver-status.timer >/dev/null 2>&1 \
      && "$SYSTEMCTL_BIN" is-active gs-aiserver-status.timer >/dev/null 2>&1; then
    echo "OK: gs-aiserver-status.timer enabled and active"
  else
    echo "FAIL: gs-aiserver-status.timer not enabled/active" >&2
    fail=1
  fi

  if "$SYSTEMCTL_BIN" start gs-aiserver-status.service; then
    echo "OK: gs-aiserver-status.service executed under systemd"
  else
    echo "FAIL: gs-aiserver-status.service failed under systemd" >&2
    fail=1
  fi

  check_mode "${BASE_DIR}/status.json" "root:root" "644" || fail=1
  check_mode "${STATE_DIR}/cursors.json" "root:root" "600" || fail=1

  if validate_status_file "${BASE_DIR}/status.json"; then
    echo "OK: status.json valid v1 schema, <= 16384 bytes, collector_health=ok"
  else
    echo "FAIL: status.json validation failed" >&2
    fail=1
  fi

  # 3. Isolation checks as osmon: can read status.json, cannot read state/ or write status.json.
  if id -u "$DESKTOP_USER" >/dev/null 2>&1; then
    if /usr/sbin/runuser -u "$DESKTOP_USER" -- test -r "${BASE_DIR}/status.json" 2>/dev/null; then
      echo "OK: ${DESKTOP_USER} can read status.json"
    else
      echo "FAIL: ${DESKTOP_USER} cannot read status.json" >&2
      fail=1
    fi
    for p in "$STATE_DIR" "${STATE_DIR}/cursors.json"; do
      if /usr/sbin/runuser -u "$DESKTOP_USER" -- test -r "$p" 2>/dev/null; then
        echo "FAIL: ${DESKTOP_USER} can read ${p}" >&2
        fail=1
      else
        echo "OK: ${DESKTOP_USER} cannot read ${p}"
      fi
    done
    if /usr/sbin/runuser -u "$DESKTOP_USER" -- test -w "$BASE_DIR" 2>/dev/null; then
      echo "FAIL: ${DESKTOP_USER} can write ${BASE_DIR}" >&2
      fail=1
    else
      echo "OK: ${DESKTOP_USER} cannot write ${BASE_DIR}"
    fi
  fi

  # 4. Auditd check (informational warning if auditd is off).
  if "$SYSTEMCTL_BIN" is-active --quiet auditd.service 2>/dev/null; then
    echo "OK: auditd.service active"
  else
    echo "WARN: auditd.service is not active; SELinux AVC and auth_failures counts may stay 0"
  fi

  return "$fail"
}

if [[ "${BASH_SOURCE[0]}" == "$0" ]]; then
  [[ "$(id -u)" -eq 0 ]] || { echo "w8a_install: run as root" >&2; exit 1; }
  case "${1:-}" in
    apply) do_apply ;;
    check) do_check ;;
    rollback) do_rollback "$INITIAL_BACKUP_DIR" ;;
    *) echo "usage: $0 apply|check|rollback" >&2; exit 2 ;;
  esac
fi

