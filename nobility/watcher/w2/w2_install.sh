#!/usr/bin/env bash
# gstories Watcher Increment W2 installer (aiserver, root route).
# Implements SPEC.md v0.11 W-R1, W-R3, W-R5, W-R8 (gs-watch account, root:gs-watch 0750 parent,
# touchless ed25519 key made inside gs-watch, 15-min pull + 10-min liveness timers, 16 KB cap,
# strict schema & freshness checks, 30-day history, logged pull_missed until W3).
#
# Usage (run as root via /root/run/):
#   sudo AMDSERVER_IP=<lan_ip> [AMDSERVER_HOSTKEY_FILE=<path>] [RESET_CONFIG=1] bash w2_install.sh apply
#   sudo bash w2_install.sh check
#   sudo [PURGE_DATA=1] bash w2_install.sh rollback
set -Eeuo pipefail
umask 022

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
BACKUP_ROOT="${W2_BACKUP_ROOT:-/root/w2-backup}"
INITIAL_BACKUP_DIR="${BACKUP_ROOT}/initial"
RUN_BACKUP_DIR="${BACKUP_ROOT}/last-apply"

LIB_DIR="${W2_LIB_DIR:-/usr/local/lib/gs-watch}"
ETC_DIR="${W2_ETC_DIR:-/etc/gs-watch}"
STATE_ROOT="${W2_STATE_ROOT:-/var/lib/gs-watch}"
SSH_DIR="${STATE_ROOT}/ssh"
BASELINES_DIR="${STATE_ROOT}/baselines"
CONTROL_DIR="${STATE_ROOT}/control"
DATA_DIR="${STATE_ROOT}/data"
HISTORY_DIR="${DATA_DIR}/history"
UNIT_DIR="${W2_UNIT_DIR:-/etc/systemd/system}"

WATCH_USER="gs-watch"
WATCH_GROUP="gs-watch"
DESKTOP_USER="osmon"

CODE_FILES=(
  "schema.py:0644"
  "gs-watch-pull:0755"
  "gs-watch-liveness:0755"
)

UNIT_FILES=(
  "gs-watch-pull.service"
  "gs-watch-pull.timer"
  "gs-watch-liveness.service"
  "gs-watch-liveness.timer"
)

validate_ip() {
  local ip="$1"
  /usr/bin/python3 -IB - "$ip" <<'PY'
import ipaddress, sys
val = sys.argv[1]
if not val or val.startswith("-") or any(c.isspace() for c in val):
    sys.exit(1)
try:
    ipaddress.ip_address(val)
except ValueError:
    sys.exit(1)
PY
}

validate_hostkey_file() {
  local amd_ip="$1"
  local src="$2"
  [[ -f "$src" && ! -L "$src" ]] || {
    echo "AMDSERVER_HOSTKEY_FILE must be a regular non-symlink file" >&2
    return 1
  }
  /usr/bin/python3 -IB - "$amd_ip" "$src" <<'PY'
import re, sys
amd_ip, src = sys.argv[1], sys.argv[2]
with open(src, "r", encoding="ascii") as fh:
    lines = [ln.strip() for ln in fh.read().splitlines() if ln.strip() and not ln.strip().startswith("#")]
if len(lines) != 1:
    sys.stderr.write("known_hosts source must contain exactly one host key line\n")
    sys.exit(1)
parts = lines[0].split()
if len(parts) < 3 or parts[0] != amd_ip or parts[1] not in (
    "ssh-ed25519", "ecdsa-sha2-nistp256", "ecdsa-sha2-nistp384", "ecdsa-sha2-nistp521"
):
    sys.stderr.write("known_hosts line must match '<AMDSERVER_IP> <ed25519|ecdsa-sha2-*> <key>'\n")
    sys.exit(1)
if not re.match(r"^[A-Za-z0-9+/=]{32,512}\Z", parts[2]):
    sys.stderr.write("invalid base64 host key field\n")
    sys.exit(1)
PY
}

check_no_symlinks() {
  # B1: refuse if any path inside gs-watch-owned or state directories is a symlink.
  local p
  for p in \
    "$STATE_ROOT" \
    "$SSH_DIR" \
    "$DATA_DIR" \
    "$HISTORY_DIR" \
    "${SSH_DIR}/id_ed25519" \
    "${SSH_DIR}/id_ed25519.pub" \
    "${DATA_DIR}/pull_state.json"
  do
    if [[ -L "$p" ]]; then
      echo "w2_install: refusing — symlink detected at ${p}" >&2
      return 1
    fi
  done
}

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

write_config_file() {
  # S3: preserve existing valid config.json (e.g. w4_enabled, required_units) on re-apply
  # and update only amdserver_host, unless RESET_CONFIG=1 is explicitly set.
  local amd_ip="$1"
  local dst="$2"
  local watch_group="$3"
  local reset_cfg="${4:-0}"
  local use_chown="${5:-1}"
  /usr/bin/python3 -IB - "$amd_ip" "$dst" "$watch_group" "$reset_cfg" "$use_chown" <<'PY'
import grp, json, os, secrets, sys
amd_ip, dst, watch_group, reset_cfg, use_chown = sys.argv[1:6]
default_cfg = {
    "amdserver_host": amd_ip,
    "ssh_user": "gsmon",
    "ssh_port": 22,
    "ssh_key_path": "/var/lib/gs-watch/ssh/id_ed25519",
    "known_hosts_path": "/etc/gs-watch/known_hosts",
    "ssh_timeout_s": 20,
    "pull_missed_threshold_s": 3600,
    "history_retention_days": 30,
    "w4_enabled": False,
    "required_units": [
        "egress-rules",
        "gpu-tune",
        "llm-chat",
        "llm-embed",
        "spm-postgres",
        "spm-engine",
        "spm-proxy",
        "sillytavern",
        "stfront",
        "tailscaled",
        "chronyd",
        "gsmon-status.timer",
    ],
}
cfg = default_cfg
if reset_cfg != "1" and os.path.exists(dst):
    with open(dst, "r", encoding="utf-8") as fh:
        existing = json.load(fh)
    if not isinstance(existing, dict):
        sys.stderr.write("existing config.json is not a JSON object; pass RESET_CONFIG=1 to overwrite\n")
        sys.exit(1)
    existing["amdserver_host"] = amd_ip
    cfg = existing

data = (json.dumps(cfg, indent=2, sort_keys=False) + "\n").encode("ascii")
tmp = f"{dst}.{secrets.token_hex(8)}.tmp"
fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o640)
try:
    if use_chown == "1":
        gid = grp.getgrnam(watch_group).gr_gid
        os.fchown(fd, 0, gid)
    os.fchmod(fd, 0o640)
    os.write(fd, data)
    os.fsync(fd)
except Exception:
    os.close(fd)
    try:
        os.unlink(tmp)
    except OSError:
        pass
    raise
os.close(fd)
os.replace(tmp, dst)
PY
}

restore_snapshot() {
  local bdir="$1"
  local fail=0
  if [[ ! -d "$bdir" ]]; then
    echo "FAIL: backup directory ${bdir} does not exist" >&2
    return 1
  fi
  for u in "${UNIT_FILES[@]}"; do
    restore_from_dir "$bdir" "${UNIT_DIR}/${u}" "unit_${u}" || fail=1
  done
  for spec in "${CODE_FILES[@]}"; do
    local f="${spec%%:*}"
    restore_from_dir "$bdir" "${LIB_DIR}/${f}" "code_${f}" || fail=1
  done
  restore_from_dir "$bdir" "${ETC_DIR}/config.json" "etc_config.json" || fail=1
  restore_from_dir "$bdir" "${ETC_DIR}/known_hosts" "etc_known_hosts" || fail=1
  return "$fail"
}

do_rollback() {
  # S1: clear traps immediately so rollback is re-entrancy-safe.
  trap - ERR INT TERM HUP
  set +e
  local bdir="${1:-$INITIAL_BACKUP_DIR}"
  local fail=0
  echo "--- W2 rollback starting (from ${bdir}) ---"

  if [[ ! -d "$bdir" ]]; then
    echo "FAIL: no backup found at ${bdir}; nothing rolled back" >&2
    return 1
  fi

  if [[ "$bdir" == "$INITIAL_BACKUP_DIR" ]]; then
    /usr/bin/systemctl disable --now gs-watch-pull.timer gs-watch-liveness.timer 2>/dev/null || true
    /usr/bin/systemctl stop gs-watch-pull.service gs-watch-liveness.service 2>/dev/null || true
  fi

  restore_snapshot "$bdir" || fail=1

  if [[ -d "$LIB_DIR" ]] && [[ -z "$(ls -A "$LIB_DIR" 2>/dev/null)" ]]; then
    rmdir "$LIB_DIR" 2>/dev/null || true
  fi

  if [[ "$bdir" == "$INITIAL_BACKUP_DIR" ]]; then
    if [[ "${PURGE_DATA:-0}" == "1" ]]; then
      rm -rf "$STATE_ROOT" "$ETC_DIR"
      echo "--- PURGE_DATA=1: removed ${STATE_ROOT} and ${ETC_DIR} ---"
    else
      echo "--- Preserved ${WATCH_USER} account, ${SSH_DIR}, and ${DATA_DIR} (set PURGE_DATA=1 to remove dirs) ---"
    fi
    echo "--- Reminder (N4): if ${SSH_DIR}/id_ed25519.pub was added to AMDServer /etc/ssh/authorized_keys/gsmon, remove it there too ---"
  fi

  /usr/bin/systemctl daemon-reload 2>/dev/null || true
  if [[ "$fail" -ne 0 ]]; then
    echo "--- W2 rollback completed WITH ERRORS ---" >&2
    return 1
  fi
  echo "--- W2 rollback finished cleanly ---"
  return 0
}

do_apply() {
  local amd_ip="${AMDSERVER_IP:-}"
  if [[ -z "$amd_ip" ]] || ! validate_ip "$amd_ip"; then
    echo "w2_install: set AMDSERVER_IP to a valid IPv4 or IPv6 literal" >&2
    exit 2
  fi

  # Verify all source files, host-key file (S2), and symlink safety (B1) BEFORE any mutation.
  for spec in "${CODE_FILES[@]}"; do
    local f="${spec%%:*}"
    [[ -f "${SCRIPT_DIR}/${f}" ]] || { echo "missing source: ${SCRIPT_DIR}/${f}" >&2; exit 2; }
  done
  for u in "${UNIT_FILES[@]}"; do
    [[ -f "${SCRIPT_DIR}/${u}" ]] || { echo "missing unit: ${SCRIPT_DIR}/${u}" >&2; exit 2; }
  done
  if [[ -n "${AMDSERVER_HOSTKEY_FILE:-}" ]]; then
    validate_hostkey_file "$amd_ip" "$AMDSERVER_HOSTKEY_FILE" || exit 2
  fi
  check_no_symlinks || exit 2

  # S2: snapshot current state into both initial (once) and last-apply (every run) BEFORE mutating.
  install -d -m 0700 "$BACKUP_ROOT" "$INITIAL_BACKUP_DIR" "$RUN_BACKUP_DIR"
  for spec in "${CODE_FILES[@]}"; do
    local f="${spec%%:*}"
    backup_into_dir "$INITIAL_BACKUP_DIR" "${LIB_DIR}/${f}" "code_${f}" 0
    backup_into_dir "$RUN_BACKUP_DIR" "${LIB_DIR}/${f}" "code_${f}" 1
  done
  for u in "${UNIT_FILES[@]}"; do
    backup_into_dir "$INITIAL_BACKUP_DIR" "${UNIT_DIR}/${u}" "unit_${u}" 0
    backup_into_dir "$RUN_BACKUP_DIR" "${UNIT_DIR}/${u}" "unit_${u}" 1
  done
  backup_into_dir "$INITIAL_BACKUP_DIR" "${ETC_DIR}/config.json" "etc_config.json" 0
  backup_into_dir "$RUN_BACKUP_DIR" "${ETC_DIR}/config.json" "etc_config.json" 1
  backup_into_dir "$INITIAL_BACKUP_DIR" "${ETC_DIR}/known_hosts" "etc_known_hosts" 0
  backup_into_dir "$RUN_BACKUP_DIR" "${ETC_DIR}/known_hosts" "etc_known_hosts" 1

  # S1 & S2: on mid-apply error, restore RUN_BACKUP_DIR (previous working state, not pre-W2 wipe).
  trap 'echo "w2_install: error during apply, rolling back to pre-apply state" >&2; do_rollback "$RUN_BACKUP_DIR"; exit 1' ERR INT TERM HUP

  # 1. System account gs-watch (W-R3: no sudo, no wheel, not in gs-steward).
  if ! id -u "$WATCH_USER" >/dev/null 2>&1; then
    /usr/sbin/useradd --system --user-group --home-dir "$STATE_ROOT" \
      --no-create-home --shell /usr/sbin/nologin "$WATCH_USER"
  fi
  /usr/sbin/usermod --shell /usr/sbin/nologin --home "$STATE_ROOT" "$WATCH_USER"

  # 2. Directory layout with exact W-R3 ownership and modes.
  #    B1: never let root chown/chmod inside gs-watch-owned ssh/ or data/ directories.
  install -d -o root -g root -m 0755 "$LIB_DIR"
  install -d -o root -g "$WATCH_GROUP" -m 0750 "$ETC_DIR"
  install -d -o root -g "$WATCH_GROUP" -m 0750 "$STATE_ROOT"
  install -d -o "$WATCH_USER" -g "$WATCH_GROUP" -m 0700 "$SSH_DIR"
  install -d -o root -g "$WATCH_GROUP" -m 0750 "$BASELINES_DIR"
  install -d -o root -g "$WATCH_GROUP" -m 0750 "$CONTROL_DIR"
  install -d -o "$WATCH_USER" -g "$WATCH_GROUP" -m 0700 "$DATA_DIR"

  # Re-check symlinks right before acting as gs-watch (B1).
  check_no_symlinks
  /usr/sbin/runuser -u "$WATCH_USER" -- /usr/bin/install -d -m 0700 "$HISTORY_DIR"

  # 3. Generate touchless ed25519 SSH key inside gs-watch (only .pub leaves; B1: never root chown/chmod).
  if [[ ! -f "${SSH_DIR}/id_ed25519" ]]; then
    /usr/sbin/runuser -u "$WATCH_USER" -- /usr/bin/ssh-keygen \
      -t ed25519 -N "" -C "gs-watch@aiserver" -f "${SSH_DIR}/id_ed25519" >/dev/null
  fi
  check_no_symlinks
  /usr/sbin/runuser -u "$WATCH_USER" -- /usr/bin/chmod 0600 "${SSH_DIR}/id_ed25519"
  /usr/sbin/runuser -u "$WATCH_USER" -- /usr/bin/chmod 0644 "${SSH_DIR}/id_ed25519.pub"

  # 4. Install root-owned Python code.
  for spec in "${CODE_FILES[@]}"; do
    local f="${spec%%:*}"
    local mode="${spec##*:}"
    install -o root -g root -m "$mode" "${SCRIPT_DIR}/${f}" "${LIB_DIR}/${f}"
  done

  # 5. Write /etc/gs-watch/config.json (root:gs-watch 0640), preserving existing settings (S3).
  write_config_file "$amd_ip" "${ETC_DIR}/config.json" "$WATCH_GROUP" "${RESET_CONFIG:-0}" 1

  # 6. Install /etc/gs-watch/known_hosts (root:gs-watch 0640) using random temp (S4).
  if [[ -n "${AMDSERVER_HOSTKEY_FILE:-}" ]]; then
    /usr/bin/python3 -IB - "$amd_ip" "$AMDSERVER_HOSTKEY_FILE" "${ETC_DIR}/known_hosts" "$WATCH_GROUP" <<'PY'
import grp, os, secrets, sys
amd_ip, src, dst, watch_group = sys.argv[1:5]
gid = grp.getgrnam(watch_group).gr_gid
with open(src, "r", encoding="ascii") as fh:
    lines = [ln.strip() for ln in fh.read().splitlines() if ln.strip() and not ln.strip().startswith("#")]
parts = lines[0].split()
out = f"{parts[0]} {parts[1]} {parts[2]}\n".encode("ascii")
tmp = f"{dst}.{secrets.token_hex(8)}.tmp"
fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o640)
try:
    os.fchown(fd, 0, gid)
    os.fchmod(fd, 0o640)
    os.write(fd, out)
    os.fsync(fd)
except Exception:
    os.close(fd)
    try:
        os.unlink(tmp)
    except OSError:
        pass
    raise
os.close(fd)
os.replace(tmp, dst)
PY
  elif [[ ! -f "${ETC_DIR}/known_hosts" ]]; then
    install -o root -g "$WATCH_GROUP" -m 0640 /dev/null "${ETC_DIR}/known_hosts"
  fi

  # 6b. Seed pull_state.json as gs-watch if absent so liveness fires pull_missed even if
  #     gs-watch-pull is stopped/disabled before its first run.
  if [[ ! -e "${DATA_DIR}/pull_state.json" ]]; then
    /usr/sbin/runuser -u "$WATCH_USER" -- /usr/bin/python3 -IB - "${DATA_DIR}/pull_state.json" <<'PY'
import datetime, json, os, secrets, sys
dst = sys.argv[1]
now = datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
data = (json.dumps({"first_started_at": now}, separators=(",", ":")) + "\n").encode("ascii")
tmp = f"{dst}.{secrets.token_hex(8)}.tmp"
fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
try:
    os.fchmod(fd, 0o600)
    os.write(fd, data)
    os.fsync(fd)
except Exception:
    os.close(fd)
    try:
        os.unlink(tmp)
    except OSError:
        pass
    raise
os.close(fd)
os.replace(tmp, dst)
PY
  fi

  # 7. Install systemd units and enable timers.
  for u in "${UNIT_FILES[@]}"; do
    install -o root -g root -m 0644 "${SCRIPT_DIR}/${u}" "${UNIT_DIR}/${u}"
  done

  if command -v restorecon >/dev/null 2>&1; then
    restorecon -R "$LIB_DIR" "$ETC_DIR" "$STATE_ROOT"
    for u in "${UNIT_FILES[@]}"; do
      restorecon "${UNIT_DIR}/${u}"
    done
  fi

  /usr/bin/systemctl daemon-reload
  /usr/bin/systemctl enable --now gs-watch-pull.timer gs-watch-liveness.timer

  trap - ERR INT TERM HUP
  echo "--- W2 apply complete ---"
  echo "Public key to install in AMDServer /etc/ssh/authorized_keys/gsmon (prefixed with restrict,from=\"<aiserver_ip>\"):"
  cat "${SSH_DIR}/id_ed25519.pub"
  if [[ ! -s "${ETC_DIR}/known_hosts" ]]; then
    echo "NOTE: ${ETC_DIR}/known_hosts is empty; pin AMDServer's host key before expecting live pulls to succeed."
  fi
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

  # 1. Account and group boundaries (W-R3).
  if ! id -u "$WATCH_USER" >/dev/null 2>&1; then
    echo "FAIL: user ${WATCH_USER} does not exist" >&2
    return 1
  fi
  local shell groups_watch groups_osmon
  shell="$(getent passwd "$WATCH_USER" | cut -d: -f7 || true)"
  [[ "$shell" == "/usr/sbin/nologin" ]] && echo "OK: ${WATCH_USER} shell=${shell}" || { echo "FAIL: ${WATCH_USER} shell=${shell}" >&2; fail=1; }

  groups_watch=" $(id -Gn "$WATCH_USER") "
  for forbidden in wheel gs-steward sudo; do
    if [[ "$groups_watch" == *" ${forbidden} "* ]]; then
      echo "FAIL: ${WATCH_USER} must not be in group ${forbidden}" >&2
      fail=1
    fi
  done
  echo "OK: ${WATCH_USER} groups:${groups_watch}"

  if id -u "$DESKTOP_USER" >/dev/null 2>&1; then
    groups_osmon=" $(id -Gn "$DESKTOP_USER") "
    if [[ "$groups_osmon" == *" ${WATCH_GROUP} "* ]]; then
      echo "FAIL: ${DESKTOP_USER} must not be in group ${WATCH_GROUP}" >&2
      fail=1
    else
      echo "OK: ${DESKTOP_USER} not in ${WATCH_GROUP}"
    fi
  fi

  # 2. Directory and file ownership/modes.
  check_mode "$LIB_DIR" "root:root" "755" || fail=1
  check_mode "${LIB_DIR}/schema.py" "root:root" "644" || fail=1
  check_mode "${LIB_DIR}/gs-watch-pull" "root:root" "755" || fail=1
  check_mode "${LIB_DIR}/gs-watch-liveness" "root:root" "755" || fail=1
  check_mode "$ETC_DIR" "root:${WATCH_GROUP}" "750" || fail=1
  check_mode "${ETC_DIR}/config.json" "root:${WATCH_GROUP}" "640" || fail=1
  check_mode "${ETC_DIR}/known_hosts" "root:${WATCH_GROUP}" "640" || fail=1
  check_mode "$STATE_ROOT" "root:${WATCH_GROUP}" "750" || fail=1
  check_mode "$SSH_DIR" "${WATCH_USER}:${WATCH_GROUP}" "700" || fail=1
  check_mode "${SSH_DIR}/id_ed25519" "${WATCH_USER}:${WATCH_GROUP}" "600" || fail=1
  check_mode "${SSH_DIR}/id_ed25519.pub" "${WATCH_USER}:${WATCH_GROUP}" "644" || fail=1
  check_mode "$BASELINES_DIR" "root:${WATCH_GROUP}" "750" || fail=1
  check_mode "$CONTROL_DIR" "root:${WATCH_GROUP}" "750" || fail=1
  check_mode "$DATA_DIR" "${WATCH_USER}:${WATCH_GROUP}" "700" || fail=1
  check_mode "$HISTORY_DIR" "${WATCH_USER}:${WATCH_GROUP}" "700" || fail=1

  # 3. Isolation checks as osmon (W-C9).
  if id -u "$DESKTOP_USER" >/dev/null 2>&1; then
    for p in "${SSH_DIR}/id_ed25519" "${ETC_DIR}/config.json" "$DATA_DIR"; do
      if /usr/sbin/runuser -u "$DESKTOP_USER" -- test -r "$p" 2>/dev/null; then
        echo "FAIL: ${DESKTOP_USER} can read ${p}" >&2
        fail=1
      else
        echo "OK: ${DESKTOP_USER} cannot read ${p}"
      fi
    done
  fi

  # 4. Isolation checks as gs-watch (W-C9: cannot write code/config/baselines/control or rename baselines).
  for d in "$LIB_DIR" "$ETC_DIR" "$BASELINES_DIR" "$CONTROL_DIR" "$STATE_ROOT"; do
    if /usr/sbin/runuser -u "$WATCH_USER" -- test -w "$d" 2>/dev/null; then
      echo "FAIL: ${WATCH_USER} can write ${d}" >&2
      fail=1
    else
      echo "OK: ${WATCH_USER} cannot write ${d}"
    fi
  done

  # 5. Timer state and live systemd execution checks (S4: proves sandbox + SELinux allow execution).
  for t in gs-watch-pull.timer gs-watch-liveness.timer; do
    if /usr/bin/systemctl is-enabled "$t" >/dev/null 2>&1 && /usr/bin/systemctl is-active "$t" >/dev/null 2>&1; then
      echo "OK: ${t} enabled and active"
    else
      echo "FAIL: ${t} not enabled/active" >&2
      fail=1
    fi
  done

  local check_ts
  check_ts="$(date +%s)"
  /usr/bin/systemctl start gs-watch-liveness.service >/dev/null 2>&1 || true
  if /usr/bin/journalctl -u gs-watch-liveness.service --since "@${check_ts}" --no-pager -o cat \
      | grep -Eq '^(EVENT=liveness_ok|ALERT: (pull_missed|pull_state_missing|pull_state_future_skew))'; then
    echo "OK: gs-watch-liveness.service executed under systemd"
  else
    echo "FAIL: gs-watch-liveness.service produced no expected journal line under systemd" >&2
    fail=1
  fi

  check_ts="$(date +%s)"
  /usr/bin/systemctl start gs-watch-pull.service >/dev/null 2>&1 || true
  if /usr/bin/journalctl -u gs-watch-pull.service --since "@${check_ts}" --no-pager -o cat \
      | grep -Eq '^(EVENT=pull_ok|ALERT: (ssh_failed|ssh_timeout|status_oversize|status_schema_invalid|status_stale|pull_missed))'; then
    echo "OK: gs-watch-pull.service executed under systemd"
  else
    echo "FAIL: gs-watch-pull.service produced no expected journal line under systemd" >&2
    fail=1
  fi

  if [[ ! -s "${ETC_DIR}/known_hosts" ]]; then
    echo "WARN: ${ETC_DIR}/known_hosts is empty (pin AMDServer host key for live pulls)"
  fi

  return "$fail"
}

if [[ "${W2_TEST_LIB:-0}" != "1" ]]; then
  [[ "$(id -u)" -eq 0 ]] || { echo "w2_install: run as root" >&2; exit 1; }
  case "${1:-}" in
    apply) do_apply ;;
    check) do_check ;;
    rollback) do_rollback "$INITIAL_BACKUP_DIR" ;;
    *) echo "usage: $0 apply|check|rollback" >&2; exit 2 ;;
  esac
fi
