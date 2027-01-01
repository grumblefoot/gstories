#!/usr/bin/env bash
# gstories Watcher Increment W2.1 installer (aiserver, root route).
# Implements SPEC.md v0.16 W-R1, W-R3, W-R5, W-R8 (gs-watch account, root:gs-watch 0750 parent,
# touchless ed25519 key made inside gs-watch, executables in /usr/local/sbin [bin_t], schema.py in
# /usr/local/lib/gs-watch, 15-min pull + 10-min liveness timers, 16 KB cap, strict schema &
# freshness checks, 30-day history, logged pull_missed until W3).
#
# Usage (run as root via /root/run/):
#   sudo AMDSERVER_IP=<lan_ip> [AMDSERVER_HOSTKEY_FILE=<path>] [RESET_CONFIG=1] bash w2_install.sh apply
#   sudo bash w2_install.sh check
#   sudo [PURGE_DATA=1] bash w2_install.sh rollback
set -Eeuo pipefail
umask 022

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"

# S5: Honour W2_* path overrides ONLY when sourced by the offline test suite.
# When executed directly as root, all system paths are strictly hardcoded.
if [[ "${BASH_SOURCE[0]}" != "$0" ]]; then
  BACKUP_ROOT="${W2_BACKUP_ROOT:-/root/w2-backup}"
  SBIN_DIR="${W2_SBIN_DIR:-/usr/local/sbin}"
  LIB_DIR="${W2_LIB_DIR:-/usr/local/lib/gs-watch}"
  ETC_DIR="${W2_ETC_DIR:-/etc/gs-watch}"
  STATE_ROOT="${W2_STATE_ROOT:-/var/lib/gs-watch}"
  UNIT_DIR="${W2_UNIT_DIR:-/etc/systemd/system}"
  SYSTEMCTL_BIN="${W2_SYSTEMCTL_BIN:-/usr/bin/systemctl}"
else
  BACKUP_ROOT="/root/w2-backup"
  SBIN_DIR="/usr/local/sbin"
  LIB_DIR="/usr/local/lib/gs-watch"
  ETC_DIR="/etc/gs-watch"
  STATE_ROOT="/var/lib/gs-watch"
  UNIT_DIR="/etc/systemd/system"
  SYSTEMCTL_BIN="/usr/bin/systemctl"
fi

INITIAL_BACKUP_DIR="${BACKUP_ROOT}/initial"
RUN_BACKUP_DIR="${BACKUP_ROOT}/last-apply"
SSH_DIR="${STATE_ROOT}/ssh"
BASELINES_DIR="${STATE_ROOT}/baselines"
CONTROL_DIR="${STATE_ROOT}/control"
DATA_DIR="${STATE_ROOT}/data"
HISTORY_DIR="${DATA_DIR}/history"

WATCH_USER="gs-watch"
WATCH_GROUP="gs-watch"
DESKTOP_USER="osmon"

LIB_FILES=(
  "schema.py:0644"
)

SBIN_FILES=(
  "gs-watch-pull:0755"
  "gs-watch-liveness:0755"
)

LEGACY_LIB_PROGS=(
  "gs-watch-pull"
  "gs-watch-liveness"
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
# N2: reject scoped IPv6 ('%'), leading '-', or whitespace so puller HOST_RE agrees.
if not val or val.startswith("-") or "%" in val or any(c.isspace() for c in val):
    sys.exit(1)
try:
    ipaddress.ip_address(val)
except ValueError:
    sys.exit(1)
PY
}

validate_hostkey_file() {
  # N1: validates and prints the single normalized host-key line so apply never reads the file twice.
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
print(f"{parts[0]} {parts[1]} {parts[2]}")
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
    mkdir -p "$(dirname -- "$dst")"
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

validate_pubkey_text() {
  # S1 (R4): validate captured pubkey bytes in the caller (root), never inside gs-watch.
  /usr/bin/python3 -IB -c '
import re, sys
raw = sys.stdin.buffer.read(1025)
if len(raw) > 1024:
    sys.stderr.write("pubkey exceeds 1024 bytes\n")
    sys.exit(1)
try:
    text = raw.decode("ascii")
except UnicodeDecodeError:
    sys.stderr.write("pubkey is not valid ASCII\n")
    sys.exit(1)
lines = [ln for ln in text.splitlines() if ln.strip()]
if len(lines) != 1:
    sys.stderr.write("pubkey must contain exactly one non-empty line\n")
    sys.exit(1)
if not re.match(r"^ssh-ed25519 [A-Za-z0-9+/=]{32,256}(?: [A-Za-z0-9._@:-]{1,64})?\Z", lines[0]):
    sys.stderr.write("pubkey is not a valid ssh-ed25519 line\n")
    sys.exit(1)
print(lines[0])
'
}

read_and_validate_pubkey() {
  # S1 (R4): read <=1025 bytes as gs-watch (O_NOFOLLOW, S_ISREG), then validate & print as root.
  local path="$1"
  local use_runuser="${2:-1}"
  local py_read='
import os, stat, sys
fd = os.open(sys.argv[1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
try:
    st = os.fstat(fd)
    if not stat.S_ISREG(st.st_mode):
        sys.stderr.write("pubkey is not a regular file\n")
        sys.exit(1)
    sys.stdout.buffer.write(os.read(fd, 1025))
finally:
    os.close(fd)
'
  local raw
  if [[ "$use_runuser" == "1" ]]; then
    raw="$(/usr/sbin/runuser -u "$WATCH_USER" -- /usr/bin/python3 -IB -c "$py_read" "$path")" || return 1
  else
    raw="$(/usr/bin/python3 -IB -c "$py_read" "$path")" || return 1
  fi
  printf '%s' "$raw" | validate_pubkey_text
}

check_journal_lines() {
  # S1: verify systemd journal output proves the service actually executed without sandbox/write errors.
  local kind="$1"
  local text="$2"
  /usr/bin/python3 -IB - "$kind" "$text" <<'PY'
import re, sys
kind, text = sys.argv[1], sys.argv[2]
lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
forbidden = (
    "reason=spawn_error",
    "ALERT: pull_state_missing",
    "ALERT: pull_state_write_failed",
    "ALERT: history_write_failed",
    "ALERT: history_dir_error",
    "ALERT: config_invalid",
)
for ln in lines:
    for bad in forbidden:
        if bad in ln:
            sys.stderr.write(f"forbidden journal line: {ln}\n")
            sys.exit(1)

if kind == "liveness":
    ok_re = re.compile(r"^(EVENT=liveness_ok|ALERT: (pull_missed age_min=[0-9]+|pull_state_future_skew))\Z")
elif kind == "pull":
    ok_re = re.compile(
        r"^(EVENT=pull_ok\b|ALERT: (ssh_failed reason=nonzero_exit|ssh_timeout\b|status_oversize\b|status_schema_invalid\b|status_stale\b|pull_missed\b))"
    )
else:
    sys.exit(2)

if not any(ok_re.search(ln) for ln in lines):
    sys.stderr.write(f"no expected {kind} journal line found\n")
    sys.exit(1)
PY
}

check_bin_label() {
  # W2.1: verify executables have SELinux type bin_t (and pass matchpathcon -V when live).
  local path="$1"
  local ctx_override="${2:-}"
  if [[ -L "$path" || ! -f "$path" ]]; then
    echo "FAIL: ${path} is missing or not a regular file" >&2
    return 1
  fi
  local ctx selinux_type
  if [[ "${BASH_SOURCE[0]}" != "$0" && -n "$ctx_override" ]]; then
    ctx="$ctx_override"
  else
    ctx="$(stat -c '%C' "$path" 2>/dev/null || true)"
  fi
  selinux_type="$(/usr/bin/python3 -IB - "$ctx" <<'PY'
import sys
parts = sys.argv[1].strip().split(":")
print(parts[2] if len(parts) >= 3 else "")
PY
)"
  if [[ "$selinux_type" != "bin_t" ]]; then
    echo "FAIL: ${path} SELinux type is '${selinux_type}' (context='${ctx}'), expected bin_t" >&2
    return 1
  fi
  if [[ -z "$ctx_override" ]]; then
    if command -v matchpathcon >/dev/null 2>&1; then
      if ! matchpathcon -V "$path" >/dev/null 2>&1; then
        echo "FAIL: matchpathcon -V failed for ${path}" >&2
        return 1
      fi
    else
      echo "WARN: matchpathcon not installed; relying on stat -c '%C' bin_t check for ${path}" >&2
    fi
  fi
  echo "OK: ${path} SELinux label (${ctx})"
}

check_selinux_domain() {
  # W2.1 (S1): prove the unit ran post-exec in unconfined_service_t (never init_t) using the
  # root-owned executable's own /proc/self/attr/current line (SELINUX_DOMAIN=<type>) emitted
  # under _SYSTEMD_UNIT=<unit>. (journald's _SELINUX_CONTEXT on stdout/stderr streams reflects
  # systemd's pre-exec socket peer context, not the post-exec process domain.)
  local unit="$1"
  local journal_text="$2"
  /usr/bin/python3 -IB - "$unit" "$journal_text" <<'PY'
import re, sys
unit, text = sys.argv[1], sys.argv[2]
dom_re = re.compile(r"^SELINUX_DOMAIN=([a-z0-9_]{1,64})\Z")
domains = set()
matched = 0
for raw in text.splitlines():
    ln = raw.strip()
    m = dom_re.match(ln)
    if not m:
        continue
    matched += 1
    dom = m.group(1)
    if dom == "init_t":
        sys.stderr.write(f"{unit}: ran in init_t (SELinux transition failed)\n")
        sys.exit(1)
    if dom != "unconfined_service_t":
        sys.stderr.write(f"{unit}: unexpected SELinux domain '{dom}', expected unconfined_service_t\n")
        sys.exit(1)
    domains.add(dom)

if matched == 0:
    sys.stderr.write(f"{unit}: no SELINUX_DOMAIN=<type> line found in unit journal\n")
    sys.exit(1)
print(f"OK: {unit} SELinux domain={sorted(domains)[0]}")
PY
}

count_avc_lines() {
  local text="$1"
  /usr/bin/python3 -IB - "$text" <<'PY'
import re, sys
print(sum(1 for ln in sys.argv[1].splitlines() if re.match(r"^type=(AVC|USER_AVC)\b", ln)))
PY
}

format_avc_summary() {
  # Print up to 5 compact, fixed-field lines (comm, scontext, tcontext) from AVC/USER_AVC records.
  local text="$1"
  /usr/bin/python3 -IB - "$text" <<'PY'
import re, sys
out = []
for ln in sys.argv[1].splitlines():
    if not re.match(r"^type=(AVC|USER_AVC)\b", ln):
        continue
    fields = []
    for key in ("comm", "scontext", "tcontext"):
        m = re.search(rf"\b{key}=([^\s]+)", ln)
        if m:
            fields.append(f"{key}={m.group(1)}")
    out.append(" ".join(fields) if fields else "type=AVC")
    if len(out) >= 5:
        break
for line in out:
    print(f"  avc: {line}")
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
  for spec in "${LIB_FILES[@]}"; do
    local f="${spec%%:*}"
    if [[ -e "${bdir}/lib_${f}" || -e "${bdir}/lib_${f}.absent" ]]; then
      restore_from_dir "$bdir" "${LIB_DIR}/${f}" "lib_${f}" || fail=1
    else
      restore_from_dir "$bdir" "${LIB_DIR}/${f}" "code_${f}" || fail=1
    fi
  done
  for spec in "${SBIN_FILES[@]}"; do
    local f="${spec%%:*}"
    if [[ -e "${bdir}/sbin_${f}" || -e "${bdir}/sbin_${f}.absent" ]]; then
      restore_from_dir "$bdir" "${SBIN_DIR}/${f}" "sbin_${f}" || fail=1
    elif [[ "$bdir" == "$INITIAL_BACKUP_DIR" ]]; then
      # Pre-W2.1 initial backup predates /usr/local/sbin installation; remove new binary.
      rm -f "${SBIN_DIR}/${f}"
    else
      restore_from_dir "$bdir" "${SBIN_DIR}/${f}" "sbin_${f}" || fail=1
    fi
  done
  for f in "${LEGACY_LIB_PROGS[@]}"; do
    if [[ -e "${bdir}/legacy_${f}" || -e "${bdir}/legacy_${f}.absent" ]]; then
      restore_from_dir "$bdir" "${LIB_DIR}/${f}" "legacy_${f}" || fail=1
    elif [[ -e "${bdir}/code_${f}" || -e "${bdir}/code_${f}.absent" ]]; then
      restore_from_dir "$bdir" "${LIB_DIR}/${f}" "code_${f}" || fail=1
    else
      rm -f "${LIB_DIR}/${f}"
    fi
  done
  restore_from_dir "$bdir" "${ETC_DIR}/config.json" "etc_config.json" || fail=1
  restore_from_dir "$bdir" "${ETC_DIR}/known_hosts" "etc_known_hosts" || fail=1
  return "$fail"
}

do_rollback() {
  # S1, N1 (R4): ignore INT/TERM/HUP/PIPE during rollback so Ctrl-C or broken pipe cannot stop it.
  trap - ERR
  trap '' INT TERM HUP PIPE
  set +e
  local bdir="${1:-$INITIAL_BACKUP_DIR}"
  local fail=0
  echo "--- W2 rollback starting (from ${bdir}) ---"

  if [[ ! -d "$bdir" ]]; then
    echo "FAIL: no backup found at ${bdir}; nothing rolled back" >&2
    return 1
  fi

  # S4, N3 (R4): disable any timer whose backup is .absent (or on full initial rollback) and confirm inactive & disabled.
  local t svc
  for t in gs-watch-pull.timer gs-watch-liveness.timer; do
    if [[ "$bdir" == "$INITIAL_BACKUP_DIR" || -e "${bdir}/unit_${t}.absent" ]]; then
      svc="${t%.timer}.service"
      "$SYSTEMCTL_BIN" disable --now "$t" 2>/dev/null || true
      "$SYSTEMCTL_BIN" stop "$svc" 2>/dev/null || true
      if "$SYSTEMCTL_BIN" is-active --quiet "$t" 2>/dev/null; then
        echo "FAIL: ${t} is still active after disable --now" >&2
        fail=1
      fi
      if "$SYSTEMCTL_BIN" is-enabled --quiet "$t" 2>/dev/null; then
        echo "FAIL: ${t} is still enabled after disable --now" >&2
        fail=1
      fi
    fi
  done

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

  "$SYSTEMCTL_BIN" daemon-reload 2>/dev/null || true
  if [[ "$fail" -ne 0 ]]; then
    echo "--- W2 rollback completed WITH ERRORS ---" >&2
    return 1
  fi
  echo "--- W2 rollback finished cleanly ---"
  return 0
}

snapshot_w2_files() {
  # S2 & W2.1: snapshot current state into both initial (once, preserving pre-W2.1 code_* tags)
  # and last-apply (every run) BEFORE mutating.
  install -d -m 0700 "$BACKUP_ROOT" "$INITIAL_BACKUP_DIR" "$RUN_BACKUP_DIR"
  local spec f u
  for spec in "${LIB_FILES[@]}"; do
    f="${spec%%:*}"
    if [[ ! -e "${INITIAL_BACKUP_DIR}/code_${f}" && ! -e "${INITIAL_BACKUP_DIR}/code_${f}.absent" ]]; then
      backup_into_dir "$INITIAL_BACKUP_DIR" "${LIB_DIR}/${f}" "lib_${f}" 0
    fi
    backup_into_dir "$RUN_BACKUP_DIR" "${LIB_DIR}/${f}" "lib_${f}" 1
  done
  for spec in "${SBIN_FILES[@]}"; do
    f="${spec%%:*}"
    backup_into_dir "$INITIAL_BACKUP_DIR" "${SBIN_DIR}/${f}" "sbin_${f}" 0
    backup_into_dir "$RUN_BACKUP_DIR" "${SBIN_DIR}/${f}" "sbin_${f}" 1
  done
  for f in "${LEGACY_LIB_PROGS[@]}"; do
    if [[ ! -e "${INITIAL_BACKUP_DIR}/code_${f}" && ! -e "${INITIAL_BACKUP_DIR}/code_${f}.absent" ]]; then
      backup_into_dir "$INITIAL_BACKUP_DIR" "${LIB_DIR}/${f}" "legacy_${f}" 0
    fi
    backup_into_dir "$RUN_BACKUP_DIR" "${LIB_DIR}/${f}" "legacy_${f}" 1
  done
  for u in "${UNIT_FILES[@]}"; do
    backup_into_dir "$INITIAL_BACKUP_DIR" "${UNIT_DIR}/${u}" "unit_${u}" 0
    backup_into_dir "$RUN_BACKUP_DIR" "${UNIT_DIR}/${u}" "unit_${u}" 1
  done
  backup_into_dir "$INITIAL_BACKUP_DIR" "${ETC_DIR}/config.json" "etc_config.json" 0
  backup_into_dir "$RUN_BACKUP_DIR" "${ETC_DIR}/config.json" "etc_config.json" 1
  backup_into_dir "$INITIAL_BACKUP_DIR" "${ETC_DIR}/known_hosts" "etc_known_hosts" 0
  backup_into_dir "$RUN_BACKUP_DIR" "${ETC_DIR}/known_hosts" "etc_known_hosts" 1
}

do_apply() {
  local amd_ip="${AMDSERVER_IP:-}"
  if [[ -z "$amd_ip" ]] || ! validate_ip "$amd_ip"; then
    echo "w2_install: set AMDSERVER_IP to a valid IPv4 or IPv6 literal" >&2
    exit 2
  fi

  # Verify all source files, host-key file (S2, N1), and symlink safety (B1) BEFORE any mutation.
  for spec in "${LIB_FILES[@]}" "${SBIN_FILES[@]}"; do
    local f="${spec%%:*}"
    [[ -f "${SCRIPT_DIR}/${f}" ]] || { echo "missing source: ${SCRIPT_DIR}/${f}" >&2; exit 2; }
  done
  for u in "${UNIT_FILES[@]}"; do
    [[ -f "${SCRIPT_DIR}/${u}" ]] || { echo "missing unit: ${SCRIPT_DIR}/${u}" >&2; exit 2; }
  done
  local validated_hostkey=""
  if [[ -n "${AMDSERVER_HOSTKEY_FILE:-}" ]]; then
    validated_hostkey="$(validate_hostkey_file "$amd_ip" "$AMDSERVER_HOSTKEY_FILE")" || exit 2
  fi
  check_no_symlinks || exit 2

  # N2: warn if AMDSERVER_IP changed while known_hosts exists and no new host-key file was supplied.
  if [[ -z "$validated_hostkey" && -s "${ETC_DIR}/known_hosts" && -f "${ETC_DIR}/config.json" ]]; then
    local prev_ip=""
    prev_ip="$(/usr/bin/python3 -IB - "${ETC_DIR}/config.json" <<'PY' 2>/dev/null || true
import json, sys
print(json.load(open(sys.argv[1], encoding="utf-8")).get("amdserver_host", ""))
PY
)"
    if [[ -n "$prev_ip" && "$prev_ip" != "$amd_ip" ]]; then
      echo "WARN (N2): AMDSERVER_IP changed (${prev_ip} -> ${amd_ip}) without AMDSERVER_HOSTKEY_FILE; update ${ETC_DIR}/known_hosts" >&2
    fi
  fi

  # S2 & W2.1: snapshot current state into initial/ and last-apply/ BEFORE mutating.
  snapshot_w2_files

  # S1, S2, N1 (R4): ignore signals/SIGPIPE before echo; restore RUN_BACKUP_DIR on mid-apply error.
  trap 'trap "" INT TERM HUP PIPE; set +e; echo "w2_install: error during apply, rolling back to pre-apply state" >&2; do_rollback "$RUN_BACKUP_DIR"; exit 1' ERR INT TERM HUP

  # 1. System account gs-watch (W-R3: no sudo, no wheel, not in gs-steward).
  if ! id -u "$WATCH_USER" >/dev/null 2>&1; then
    /usr/sbin/useradd --system --user-group --home-dir "$STATE_ROOT" \
      --no-create-home --shell /usr/sbin/nologin "$WATCH_USER"
  fi
  /usr/sbin/usermod --shell /usr/sbin/nologin --home "$STATE_ROOT" "$WATCH_USER"

  # 2. Directory layout with exact W-R3 ownership and modes.
  #    B1: never let root chown/chmod inside gs-watch-owned ssh/ or data/ directories.
  [[ -d "$SBIN_DIR" ]] || install -d -o root -g root -m 0755 "$SBIN_DIR"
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

  # 4. Install root-owned Python library in LIB_DIR and executables in SBIN_DIR (bin_t);
  #    remove legacy executables from LIB_DIR (W2.1 migration).
  for spec in "${LIB_FILES[@]}"; do
    local f="${spec%%:*}"
    local mode="${spec##*:}"
    install -o root -g root -m "$mode" "${SCRIPT_DIR}/${f}" "${LIB_DIR}/${f}"
  done
  for spec in "${SBIN_FILES[@]}"; do
    local f="${spec%%:*}"
    local mode="${spec##*:}"
    install -o root -g root -m "$mode" "${SCRIPT_DIR}/${f}" "${SBIN_DIR}/${f}"
  done
  for f in "${LEGACY_LIB_PROGS[@]}"; do
    rm -f "${LIB_DIR}/${f}"
  done

  # 5. Write /etc/gs-watch/config.json (root:gs-watch 0640), preserving existing settings (S3).
  write_config_file "$amd_ip" "${ETC_DIR}/config.json" "$WATCH_GROUP" "${RESET_CONFIG:-0}" 1

  # 6. Install /etc/gs-watch/known_hosts (root:gs-watch 0640) using the already-validated line (N1).
  if [[ -n "$validated_hostkey" ]]; then
    /usr/bin/python3 -IB - "$validated_hostkey" "${ETC_DIR}/known_hosts" "$WATCH_GROUP" <<'PY'
import grp, os, secrets, sys
line, dst, watch_group = sys.argv[1:4]
gid = grp.getgrnam(watch_group).gr_gid
out = (line + "\n").encode("ascii")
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

  # 6b. Seed pull_state.json as gs-watch if absent (N6: leading dot so TMP_FILE_RE can prune if killed).
  if [[ ! -e "${DATA_DIR}/pull_state.json" ]]; then
    /usr/sbin/runuser -u "$WATCH_USER" -- /usr/bin/python3 -IB - "${DATA_DIR}/pull_state.json" <<'PY'
import datetime, json, os, secrets, sys
from pathlib import Path
dst = Path(sys.argv[1])
now = datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
data = (json.dumps({"first_started_at": now}, separators=(",", ":")) + "\n").encode("ascii")
tmp = dst.parent / f".{dst.name}.{secrets.token_hex(8)}.tmp"
fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
try:
    os.fchmod(fd, 0o600)
    os.write(fd, data)
    os.fsync(fd)
except Exception:
    os.close(fd)
    try:
        os.unlink(str(tmp))
    except OSError:
        pass
    raise
os.close(fd)
os.replace(str(tmp), str(dst))
PY
  fi

  # 7. Install systemd units and enable timers.
  for u in "${UNIT_FILES[@]}"; do
    install -o root -g root -m 0644 "${SCRIPT_DIR}/${u}" "${UNIT_DIR}/${u}"
  done

  if command -v restorecon >/dev/null 2>&1; then
    # S2: -R only on root-owned LIB_DIR and ETC_DIR; label SBIN executables individually (bin_t);
    # label STATE_ROOT and direct subfolders without -R.
    restorecon -R "$LIB_DIR" "$ETC_DIR"
    for spec in "${SBIN_FILES[@]}"; do
      restorecon "${SBIN_DIR}/${spec%%:*}"
    done
    restorecon "$STATE_ROOT" "$SSH_DIR" "$BASELINES_DIR" "$CONTROL_DIR" "$DATA_DIR"
    for u in "${UNIT_FILES[@]}"; do
      restorecon "${UNIT_DIR}/${u}"
    done
  fi

  "$SYSTEMCTL_BIN" daemon-reload
  "$SYSTEMCTL_BIN" enable --now gs-watch-pull.timer gs-watch-liveness.timer

  trap - ERR INT TERM HUP
  echo "--- W2 apply complete ---"
  echo "Public key to install in AMDServer /etc/ssh/authorized_keys/gsmon (prefixed with restrict,from=\"<aiserver_ip>\"):"
  # S1 (R4): single shared helper reads <=1025B as gs-watch, validates & prints as root.
  read_and_validate_pubkey "${SSH_DIR}/id_ed25519.pub" 1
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
  local check_start_date check_start_time
  check_start_date="$(LC_ALL=C date '+%m/%d/%y')"
  check_start_time="$(LC_ALL=C date '+%H:%M:%S')"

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

  # 2. Directory and file ownership/modes, legacy removal, and SELinux bin_t labels.
  check_mode "$LIB_DIR" "root:root" "755" || fail=1
  check_mode "${LIB_DIR}/schema.py" "root:root" "644" || fail=1
  check_mode "${SBIN_DIR}/gs-watch-pull" "root:root" "755" || fail=1
  check_mode "${SBIN_DIR}/gs-watch-liveness" "root:root" "755" || fail=1
  for f in "${LEGACY_LIB_PROGS[@]}"; do
    if [[ -e "${LIB_DIR}/${f}" || -L "${LIB_DIR}/${f}" ]]; then
      echo "FAIL: legacy program still present at ${LIB_DIR}/${f}" >&2
      fail=1
    else
      echo "OK: legacy ${LIB_DIR}/${f} absent"
    fi
  done
  check_bin_label "${SBIN_DIR}/gs-watch-pull" || fail=1
  check_bin_label "${SBIN_DIR}/gs-watch-liveness" || fail=1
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
  for d in "$SBIN_DIR" "$LIB_DIR" "$ETC_DIR" "$BASELINES_DIR" "$CONTROL_DIR" "$STATE_ROOT"; do
    if /usr/sbin/runuser -u "$WATCH_USER" -- test -w "$d" 2>/dev/null; then
      echo "FAIL: ${WATCH_USER} can write ${d}" >&2
      fail=1
    else
      echo "OK: ${WATCH_USER} cannot write ${d}"
    fi
  done

  # 5. Timer state and live systemd execution checks (S1, S4: proves sandbox + SELinux allow execution).
  for t in gs-watch-pull.timer gs-watch-liveness.timer; do
    if "$SYSTEMCTL_BIN" is-enabled "$t" >/dev/null 2>&1 && "$SYSTEMCTL_BIN" is-active "$t" >/dev/null 2>&1; then
      echo "OK: ${t} enabled and active"
    else
      echo "FAIL: ${t} not enabled/active" >&2
      fail=1
    fi
  done

  local check_ts jout
  # R3 Note 1: drain any in-flight timer-triggered run before recording check_ts so the
  # measured start always emits a fresh SELINUX_DOMAIN= line after check_ts.
  "$SYSTEMCTL_BIN" start gs-watch-liveness.service >/dev/null 2>&1 || true
  check_ts="$(date +%s)"
  "$SYSTEMCTL_BIN" start gs-watch-liveness.service >/dev/null 2>&1 || true
  /usr/bin/journalctl --sync >/dev/null 2>&1 || true
  jout="$(/usr/bin/journalctl _SYSTEMD_UNIT=gs-watch-liveness.service --since "@${check_ts}" --no-pager -o cat || true)"
  if check_journal_lines liveness "$jout"; then
    echo "OK: gs-watch-liveness.service executed cleanly under systemd"
  else
    echo "FAIL: gs-watch-liveness.service failed systemd journal check" >&2
    fail=1
  fi
  check_selinux_domain gs-watch-liveness.service "$jout" || fail=1

  "$SYSTEMCTL_BIN" start gs-watch-pull.service >/dev/null 2>&1 || true
  check_ts="$(date +%s)"
  "$SYSTEMCTL_BIN" start gs-watch-pull.service >/dev/null 2>&1 || true
  /usr/bin/journalctl --sync >/dev/null 2>&1 || true
  jout="$(/usr/bin/journalctl _SYSTEMD_UNIT=gs-watch-pull.service --since "@${check_ts}" --no-pager -o cat || true)"
  if check_journal_lines pull "$jout"; then
    local last_pull_line
    last_pull_line="$(printf '%s\n' "$jout" | grep -E '^(EVENT=|ALERT:)' | tail -n 1 || true)"
    echo "OK: gs-watch-pull.service executed under systemd (${last_pull_line})"
    if [[ "$last_pull_line" != EVENT=pull_ok* ]]; then
      echo "WARN (N2): live pull did not succeed yet; verify AMDServer W1, authorized_keys/gsmon, and known_hosts"
    fi
  else
    echo "FAIL: gs-watch-pull.service failed systemd journal check" >&2
    fail=1
  fi
  check_selinux_domain gs-watch-pull.service "$jout" || fail=1

  # 6. SELinux AVC denial check since check started (W2.1: require active auditd; any denial is FAIL).
  if ! "$SYSTEMCTL_BIN" is-active --quiet auditd 2>/dev/null; then
    echo "FAIL: auditd is not active; cannot verify 0 SELinux denials" >&2
    fail=1
  elif command -v ausearch >/dev/null 2>&1; then
    local avc_out avc_rc avc_count
    set +e
    avc_out="$(LC_ALL=C ausearch --input-logs -m avc,user_avc -ts "$check_start_date" "$check_start_time" 2>&1)"
    avc_rc=$?
    set -e
    if [[ "$avc_rc" -eq 1 && "$avc_out" == *"<no matches>"* ]]; then
      echo "OK: 0 SELinux denials since check started (${check_start_date} ${check_start_time})"
    elif [[ "$avc_rc" -eq 0 ]]; then
      avc_count="$(count_avc_lines "$avc_out")"
      if [[ "$avc_count" -gt 0 ]]; then
        echo "FAIL: ${avc_count} SELinux AVC/USER_AVC denial(s) since check started (${check_start_date} ${check_start_time})" >&2
        format_avc_summary "$avc_out" >&2
        fail=1
      else
        echo "OK: 0 SELinux denials since check started (${check_start_date} ${check_start_time})"
      fi
    else
      echo "FAIL: ausearch failed (rc=${avc_rc})" >&2
      fail=1
    fi
  else
    echo "FAIL: ausearch not installed; cannot verify 0 SELinux denials" >&2
    fail=1
  fi

  if [[ ! -s "${ETC_DIR}/known_hosts" ]]; then
    echo "WARN: ${ETC_DIR}/known_hosts is empty (pin AMDServer host key for live pulls)"
  fi

  return "$fail"
}

if [[ "${BASH_SOURCE[0]}" == "$0" ]]; then
  [[ "$(id -u)" -eq 0 ]] || { echo "w2_install: run as root" >&2; exit 1; }
  case "${1:-}" in
    apply) do_apply ;;
    check) do_check ;;
    rollback) do_rollback "$INITIAL_BACKUP_DIR" ;;
    *) echo "usage: $0 apply|check|rollback" >&2; exit 2 ;;
  esac
fi
