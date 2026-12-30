#!/usr/bin/env bash
# gstories Watcher Increment W2 installer (aiserver, root route).
# Implements SPEC.md v0.11 W-R1, W-R3, W-R5, W-R8 (gs-watch account, root:gs-watch 0750 parent,
# touchless ed25519 key made inside gs-watch, 15-min pull + 10-min liveness timers, 16 KB cap,
# strict schema & freshness checks, 30-day history, logged pull_missed until W3).
#
# Usage (run as root via /root/run/):
#   sudo AMDSERVER_IP=<lan_ip> [AMDSERVER_HOSTKEY_FILE=<path>] bash w2_install.sh apply
#   sudo bash w2_install.sh check
#   sudo [PURGE_DATA=1] bash w2_install.sh rollback
set -euo pipefail
umask 022

[[ "$(id -u)" -eq 0 ]] || { echo "w2_install: run as root" >&2; exit 1; }

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
BACKUP_DIR="/root/w2-backup"

LIB_DIR="/usr/local/lib/gs-watch"
ETC_DIR="/etc/gs-watch"
STATE_ROOT="/var/lib/gs-watch"
SSH_DIR="${STATE_ROOT}/ssh"
BASELINES_DIR="${STATE_ROOT}/baselines"
CONTROL_DIR="${STATE_ROOT}/control"
DATA_DIR="${STATE_ROOT}/data"
HISTORY_DIR="${DATA_DIR}/history"
UNIT_DIR="/etc/systemd/system"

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

backup_file() {
  local dst="$1"
  local tag="$2"
  install -d -m 0700 "$BACKUP_DIR"
  if [[ -e "${BACKUP_DIR}/${tag}" || -e "${BACKUP_DIR}/${tag}.absent" ]]; then
    return 0
  fi
  if [[ -e "$dst" || -L "$dst" ]]; then
    cp -a "$dst" "${BACKUP_DIR}/${tag}"
  else
    : > "${BACKUP_DIR}/${tag}.absent"
  fi
}

restore_file() {
  local dst="$1"
  local tag="$2"
  if [[ -e "${BACKUP_DIR}/${tag}.absent" ]]; then
    rm -f "$dst"
  elif [[ -e "${BACKUP_DIR}/${tag}" ]]; then
    cp -a "${BACKUP_DIR}/${tag}" "$dst"
  fi
}

do_rollback() {
  set +e
  echo "--- W2 rollback starting ---"
  /usr/bin/systemctl disable --now gs-watch-pull.timer gs-watch-liveness.timer 2>/dev/null || true
  /usr/bin/systemctl stop gs-watch-pull.service gs-watch-liveness.service 2>/dev/null || true

  for u in "${UNIT_FILES[@]}"; do
    restore_file "${UNIT_DIR}/${u}" "unit_${u}"
  done
  for spec in "${CODE_FILES[@]}"; do
    local f="${spec%%:*}"
    restore_file "${LIB_DIR}/${f}" "code_${f}"
  done
  restore_file "${ETC_DIR}/config.json" "etc_config.json"
  restore_file "${ETC_DIR}/known_hosts" "etc_known_hosts"

  if [[ -d "$LIB_DIR" ]] && [[ -z "$(ls -A "$LIB_DIR" 2>/dev/null)" ]]; then
    rmdir "$LIB_DIR" 2>/dev/null || true
  fi

  if [[ "${PURGE_DATA:-0}" == "1" ]]; then
    rm -rf "$STATE_ROOT" "$ETC_DIR"
    echo "--- PURGE_DATA=1: removed ${STATE_ROOT} and ${ETC_DIR} ---"
  else
    echo "--- Preserved ${SSH_DIR} and ${DATA_DIR} (set PURGE_DATA=1 to remove) ---"
  fi

  /usr/bin/systemctl daemon-reload 2>/dev/null || true
  echo "--- W2 rollback finished ---"
}

do_apply() {
  local amd_ip="${AMDSERVER_IP:-}"
  if [[ -z "$amd_ip" ]] || ! validate_ip "$amd_ip"; then
    echo "w2_install: set AMDSERVER_IP to a valid IPv4 or IPv6 literal" >&2
    exit 2
  fi

  # Verify all source files are present before mutating anything.
  for spec in "${CODE_FILES[@]}"; do
    local f="${spec%%:*}"
    [[ -f "${SCRIPT_DIR}/${f}" ]] || { echo "missing source: ${SCRIPT_DIR}/${f}" >&2; exit 2; }
  done
  for u in "${UNIT_FILES[@]}"; do
    [[ -f "${SCRIPT_DIR}/${u}" ]] || { echo "missing unit: ${SCRIPT_DIR}/${u}" >&2; exit 2; }
  done

  if [[ -n "${AMDSERVER_HOSTKEY_FILE:-}" ]]; then
    [[ -f "$AMDSERVER_HOSTKEY_FILE" && ! -L "$AMDSERVER_HOSTKEY_FILE" ]] || {
      echo "AMDSERVER_HOSTKEY_FILE must be a regular non-symlink file" >&2
      exit 2
    }
  fi

  trap 'echo "w2_install: error during apply, rolling back" >&2; do_rollback; exit 1' ERR INT TERM HUP

  # 1. System account gs-watch (W-R3: no sudo, no wheel, not in gs-steward).
  if ! id -u "$WATCH_USER" >/dev/null 2>&1; then
    /usr/sbin/useradd --system --user-group --home-dir "$STATE_ROOT" \
      --no-create-home --shell /usr/sbin/nologin "$WATCH_USER"
  fi
  /usr/sbin/usermod --shell /usr/sbin/nologin --home "$STATE_ROOT" "$WATCH_USER"

  # 2. Directory layout with exact W-R3 ownership and modes.
  install -d -o root -g root -m 0755 "$LIB_DIR"
  install -d -o root -g "$WATCH_GROUP" -m 0750 "$ETC_DIR"
  install -d -o root -g "$WATCH_GROUP" -m 0750 "$STATE_ROOT"
  install -d -o "$WATCH_USER" -g "$WATCH_GROUP" -m 0700 "$SSH_DIR"
  install -d -o root -g "$WATCH_GROUP" -m 0750 "$BASELINES_DIR"
  install -d -o root -g "$WATCH_GROUP" -m 0750 "$CONTROL_DIR"
  install -d -o "$WATCH_USER" -g "$WATCH_GROUP" -m 0700 "$DATA_DIR"
  install -d -o "$WATCH_USER" -g "$WATCH_GROUP" -m 0700 "$HISTORY_DIR"

  # 3. Generate touchless ed25519 SSH key inside gs-watch (only .pub leaves).
  if [[ ! -f "${SSH_DIR}/id_ed25519" ]]; then
    /usr/sbin/runuser -u "$WATCH_USER" -- /usr/bin/ssh-keygen \
      -t ed25519 -N "" -C "gs-watch@aiserver" -f "${SSH_DIR}/id_ed25519" >/dev/null
  fi
  chown "${WATCH_USER}:${WATCH_GROUP}" "${SSH_DIR}/id_ed25519" "${SSH_DIR}/id_ed25519.pub"
  chmod 0600 "${SSH_DIR}/id_ed25519"
  chmod 0644 "${SSH_DIR}/id_ed25519.pub"

  # 4. Install root-owned Python code.
  for spec in "${CODE_FILES[@]}"; do
    local f="${spec%%:*}"
    local mode="${spec##*:}"
    backup_file "${LIB_DIR}/${f}" "code_${f}"
    install -o root -g root -m "$mode" "${SCRIPT_DIR}/${f}" "${LIB_DIR}/${f}"
  done

  # 5. Write /etc/gs-watch/config.json (root:gs-watch 0640) safely via Python json.dumps + random temp.
  backup_file "${ETC_DIR}/config.json" "etc_config.json"
  /usr/bin/python3 -IB - "$amd_ip" "${ETC_DIR}/config.json" "$WATCH_GROUP" <<'PY'
import grp, json, os, secrets, sys
amd_ip, dst, watch_group = sys.argv[1], sys.argv[2], sys.argv[3]
gid = grp.getgrnam(watch_group).gr_gid
cfg = {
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
data = (json.dumps(cfg, indent=2, sort_keys=False) + "\n").encode("ascii")
tmp = f"{dst}.{secrets.token_hex(8)}.tmp"
fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o640)
try:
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

  # 6. Install /etc/gs-watch/known_hosts (root:gs-watch 0640) using random temp.
  backup_file "${ETC_DIR}/known_hosts" "etc_known_hosts"
  if [[ -n "${AMDSERVER_HOSTKEY_FILE:-}" ]]; then
    /usr/bin/python3 -IB - "$amd_ip" "$AMDSERVER_HOSTKEY_FILE" "${ETC_DIR}/known_hosts" "$WATCH_GROUP" <<'PY'
import grp, os, re, secrets, sys
amd_ip, src, dst, watch_group = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
gid = grp.getgrnam(watch_group).gr_gid
lines = [ln.strip() for ln in open(src, "r", encoding="ascii").read().splitlines() if ln.strip() and not ln.strip().startswith("#")]
if len(lines) != 1:
    sys.stderr.write("known_hosts source must contain exactly one host key line\n")
    sys.exit(1)
parts = lines[0].split()
if len(parts) < 3 or parts[0] != amd_ip or parts[1] not in ("ssh-ed25519", "ecdsa-sha2-nistp256", "ecdsa-sha2-nistp384", "ecdsa-sha2-nistp521"):
    sys.stderr.write("known_hosts line must match '<AMDSERVER_IP> <ed25519|ecdsa-sha2-*> <key>'\n")
    sys.exit(1)
if not re.match(r"^[A-Za-z0-9+/=]{32,512}\Z", parts[2]):
    sys.stderr.write("invalid base64 host key field\n")
    sys.exit(1)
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

  # 6b. Seed pull_state.json with first_started_at if absent so liveness fires pull_missed
  #     even if gs-watch-pull is stopped/disabled before its very first run (S3).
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
    backup_file "${UNIT_DIR}/${u}" "unit_${u}"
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

  # 5. Self-test as gs-watch and timer state.
  if /usr/sbin/runuser -u "$WATCH_USER" -- "${LIB_DIR}/gs-watch-pull" --self-test >/dev/null 2>&1; then
    echo "OK: gs-watch-pull --self-test"
  else
    echo "FAIL: gs-watch-pull --self-test" >&2
    fail=1
  fi

  for t in gs-watch-pull.timer gs-watch-liveness.timer; do
    if /usr/bin/systemctl is-enabled "$t" >/dev/null 2>&1 && /usr/bin/systemctl is-active "$t" >/dev/null 2>&1; then
      echo "OK: ${t} enabled and active"
    else
      echo "FAIL: ${t} not enabled/active" >&2
      fail=1
    fi
  done

  if [[ ! -s "${ETC_DIR}/known_hosts" ]]; then
    echo "WARN: ${ETC_DIR}/known_hosts is empty (pin AMDServer host key for live pulls)"
  fi

  return "$fail"
}

case "${1:-}" in
  apply) do_apply ;;
  check) do_check ;;
  rollback) do_rollback ;;
  *) echo "usage: $0 apply|check|rollback" >&2; exit 2 ;;
esac

