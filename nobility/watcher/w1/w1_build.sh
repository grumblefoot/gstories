#!/usr/bin/env bash
# Plan E step 8 H2 / Watcher W1.1 build (SPEC.md v0.9 W-R1, W-R2, W-R4–W-R7; ANSWERS.md 2026-12-30).
# Run on AMDServer as root (by the royal chat in a Titan window, ONLY after D6 code review and
# the owner's separate deploy go):
#   sudo AISERVER_IP=<ip> bash w1_build.sh apply     # 10-min dead-man's switch, then install + sshd reload
#   sudo AISERVER_IP=<ip> bash w1_build.sh check     # verify sshd -T, gsmon confinement, status.json, logs
#   sudo AISERVER_IP=<ip> bash w1_build.sh cancel    # runs check first; cancel dead-man after fresh Titan login
#   sudo bash w1_build.sh rollback                   # restore everything (also run by w1-deadman.timer)
#
# How AllowUsers combines with 10-e7a-hardening.conf:
#   Per sshd_config(5) on Fedora 45 / OpenSSH, "AllowUsers" may appear multiple times in sshd_config
#   with each instance appending to the list. /etc/ssh/sshd_config.d/10-e7a-hardening.conf sets
#   `AllowUsers amdserveradmin`. This script writes /etc/ssh/sshd_config.d/20-gsmon.conf with a
#   global `AllowUsers gsmon@<AISERVER_IP>` ABOVE `Match User gsmon` and ends with `Match all`.
#   Both directives add up (they do NOT replace each other), and `check` normalizes OpenSSH 10.6p1's
#   CamelCase `sshd -T` keywords (`awk '{ $1 = tolower($1); print }'`) to prove that both
#   `amdserveradmin` and `gsmon@<AISERVER_IP>` are present (matching the gsmon line whole) and that
#   `amdserveradmin` does not inherit `gsmon`'s Match block.
#
# Holds no IP addresses or secrets. Logs to /root/w1_build.log; backups in /root/w1-backup/.
set -euo pipefail

BK="${W1_BK:-/root/w1-backup}"
DUMP_BIN=/usr/local/bin/gsmon-dump
STATUS_BIN=/usr/local/sbin/gsmon-status
STATUS_SVC=/etc/systemd/system/gsmon-status.service
STATUS_TMR=/etc/systemd/system/gsmon-status.timer
SSHD_DROPIN=/etc/ssh/sshd_config.d/20-gsmon.conf
AUTH_KEYS_DIR=/etc/ssh/authorized_keys
AUTH_KEYS_FILE=/etc/ssh/authorized_keys/gsmon
JOURNALD_DROPIN=/etc/systemd/journald.conf.d/50-gs-caps.conf
LOGROTATE_DROPIN=/etc/logrotate.d/gs-app-logs
GSMON_DIR=/var/lib/gsmon

validate_ip() {
  local ip="$1"
  if [[ "$ip" =~ ^([0-9]{1,3}\.){3}[0-9]{1,3}$ ]]; then
    local IFS=.
    local -a octets=($ip)
    for o in "${octets[@]}"; do
      (( o >= 0 && o <= 255 )) || return 1
    done
    return 0
  fi
  [[ "$ip" =~ ^[0-9a-fA-F:]+$ && "$ip" == *:* ]]
}

normalize_sshd_t() {
  # OpenSSH 10.6p1 prints CamelCase keywords (AllowUsers, PermitTTY, ForceCommand).
  # Lowercase column 1 only so paths and usernames keep their exact case (B1).
  awk '{ $1 = tolower($1); print }'
}

verify_sshd_t_outputs() {
  # Pure verification helper (unit-tested offline with captured OpenSSH 10.6p1 CamelCase output).
  # Args: <aiserver_ip> <amdserveradmin_sshd_t_text> <gsmon_sshd_t_text>
  local ip="$1"
  local adm_norm mon_norm
  adm_norm="$(normalize_sshd_t <<<"$2")"
  mon_norm="$(normalize_sshd_t <<<"$3")"

  local fail=0
  _vpass() { echo "[PASS] $*"; }
  _verr()  { echo "[FAIL] $*" >&2; fail=1; }

  # 1. amdserveradmin still allowed, no gsmon ForceCommand inherited
  if grep -qE '^allowusers (.* )?amdserveradmin( |$)' <<<"$adm_norm"; then
    _vpass "amdserveradmin present in AllowUsers"
  else
    _verr "amdserveradmin missing from AllowUsers"
  fi
  if grep -qxF 'forcecommand /usr/local/bin/gsmon-dump' <<<"$adm_norm"; then
    _verr "amdserveradmin inherited gsmon ForceCommand (Match all broken)"
  else
    _vpass "amdserveradmin does not inherit gsmon ForceCommand"
  fi

  # 2. gsmon allowed ONLY from aiserver IP: require exactly one gsmon entry across all
  #    AllowUsers lines and require it to equal gsmon@<ip> (rejects bare gsmon, gsmon@*,
  #    gsmon@10.0.0.10 for 10.0.0.1, or duplicate gsmon entries; B1, R1 note 7).
  local gsmon_entries
  gsmon_entries="$(
    awk '
      $1 == "allowusers" {
        for (i = 2; i <= NF; i++) {
          if ($i == "gsmon" || index($i, "gsmon@") == 1) print $i
        }
      }
    ' <<<"$mon_norm"
  )"
  if [[ "$gsmon_entries" == "gsmon@${ip}" ]]; then
    _vpass "exactly one gsmon AllowUsers entry: gsmon@${ip}"
  else
    _verr "unexpected gsmon AllowUsers entries: '${gsmon_entries:-<none>}' (expected exactly 'gsmon@${ip}')"
  fi
  for want in \
    "forcecommand /usr/local/bin/gsmon-dump" \
    "authorizedkeysfile /etc/ssh/authorized_keys/%u" \
    "disableforwarding yes" \
    "allowagentforwarding no" \
    "allowtcpforwarding no" \
    "allowstreamlocalforwarding no" \
    "x11forwarding no" \
    "permittty no" \
    "permituserrc no"; do
    if grep -qxF "$want" <<<"$mon_norm"; then
      _vpass "sshd -T gsmon: ${want}"
    else
      _verr "sshd -T gsmon missing: ${want}"
    fi
  done

  return "$fail"
}

validate_status_json() {
  # Pure verification helper (unit-tested offline via W1_BUILD_LIB_ONLY=1; R2-B1, W1.4).
  # Reads status.json from stdin, checks schema_version == 1, generated_at within 600s,
  # and drops.egress_rules_active is True (and spm-postgres == active when --require-spm-active
  # is passed), and prints a one-line summary.
  local req_spm=0
  if [[ "${1:-}" == "--require-spm-active" ]]; then
    req_spm=1
  fi
  /usr/bin/python3 -IB -c '
import datetime, json, sys
req_spm = sys.argv[1] == "1"
d = json.load(sys.stdin)
assert d["schema_version"] == 1, "bad schema_version"
gen = datetime.datetime.strptime(d["generated_at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=datetime.UTC)
age = (datetime.datetime.now(datetime.UTC) - gen).total_seconds()
assert -60 <= age <= 600, "stale generated_at (age=%ds)" % age
assert d["drops"]["egress_rules_active"] is True, "egress_rules_active is not true"
if req_spm:
    assert d["units"].get("spm-postgres", {}).get("active") == "active", "spm-postgres is not active"
print("age=%ds" % age, "spm-postgres=%s" % d["units"].get("spm-postgres"), "time_sync=%s" % d.get("time_sync"))
' "$req_spm"
}

check_spm_linger_gate() {
  # Verify spm-postgres == active when spm exists and lingers; print explicit [SKIP] otherwise
  # (never silent). Test overrides are honored ONLY when sourced with W1_BUILD_LIB_ONLY=1 (W1.4.1).
  local raw_status="$1"
  local spm_exists linger_file
  if [[ "${W1_BUILD_LIB_ONLY:-0}" == "1" && -n "${2:-}" ]]; then
    spm_exists="$2"
    linger_file="${3:-/var/lib/systemd/linger/spm}"
  else
    if getent passwd spm >/dev/null 2>&1; then spm_exists=1; else spm_exists=0; fi
    linger_file="/var/lib/systemd/linger/spm"
  fi
  if [[ "$spm_exists" != "1" ]]; then
    echo "[SKIP] spm account absent; skipping spm-postgres active check"
    return 0
  fi
  if [[ ! -f "$linger_file" ]]; then
    echo "[SKIP] spm exists without linger (${linger_file} missing; lost linger is a fault on AMDServer)"
    return 0
  fi
  if validate_status_json --require-spm-active <<<"$raw_status" >/dev/null; then
    echo "[PASS] spm-postgres is active while spm exists and lingers"
    return 0
  else
    echo "[FAIL] spm-postgres is not active while spm exists and lingers" >&2
    return 1
  fi
}

save_if_exists() {
  # Record original state once using .absent markers so a second `apply` never overwrites
  # the original pre-W1 state (S4).
  local src="$1" name="$2"
  if [[ -e "${BK}/${name}" || -e "${BK}/${name}.absent" ]]; then
    return 0
  fi
  if [[ -e "$src" ]]; then
    cp -a "$src" "${BK}/${name}"
    echo "backed up ${src} -> ${BK}/${name}"
  else
    : > "${BK}/${name}.absent"
    echo "recorded absent: ${src} (${BK}/${name}.absent)"
  fi
}

restore_or_remove() {
  local dst="$1" name="$2"
  if [[ -e "${BK}/${name}" ]]; then
    cp -a "${BK}/${name}" "$dst" || echo "WARNING: failed to restore ${dst}" >&2
    restorecon "$dst" 2>/dev/null || true
    echo "restored ${dst} from ${BK}/${name}"
  elif [[ -e "${BK}/${name}.absent" ]]; then
    rm -f "$dst" || echo "WARNING: failed to remove ${dst}" >&2
    echo "removed ${dst}"
  else
    echo "WARNING: no backup or .absent marker for ${dst} in ${BK}; leaving untouched" >&2
  fi
}

do_rollback() {
  set +e
  trap '' PIPE
  trap - ERR INT TERM HUP
  echo "rollback: starting"
  systemctl disable --now gsmon-status.timer 2>/dev/null || true
  systemctl stop gsmon-status.service 2>/dev/null || true
  restore_or_remove "${SSHD_DROPIN}" "20-gsmon.conf"
  if sshd -t; then
    systemctl reload sshd || true
  else
    echo "WARNING: sshd -t failed after restoring ${SSHD_DROPIN}; removing it to keep sshd safe"
    rm -f "${SSHD_DROPIN}"
    sshd -t && systemctl reload sshd || true
  fi
  restore_or_remove "${AUTH_KEYS_FILE}" "authorized_keys.gsmon"
  restore_or_remove "${DUMP_BIN}" "gsmon-dump"
  restore_or_remove "${STATUS_BIN}" "gsmon-status"
  restore_or_remove "${STATUS_SVC}" "gsmon-status.service"
  restore_or_remove "${STATUS_TMR}" "gsmon-status.timer"
  restore_or_remove "${JOURNALD_DROPIN}" "50-gs-caps.conf"
  restore_or_remove "${LOGROTATE_DROPIN}" "gs-app-logs"
  if [[ -f "${BK}/gsmon.shell" ]]; then
    local orig_shell
    orig_shell="$(cat "${BK}/gsmon.shell")"
    [[ -n "${orig_shell}" ]] && usermod --shell "${orig_shell}" gsmon || true
  else
    usermod --shell /sbin/nologin gsmon 2>/dev/null || true
  fi
  systemctl daemon-reload || true
  systemctl restart systemd-journald || true
  systemctl stop w1-deadman.timer 2>/dev/null || true
  systemctl reset-failed w1-deadman.service w1-deadman.timer 2>/dev/null || true
  echo "rollback: done (note: /var/lib/gsmon/ runtime files left in place; remove manually if desired)"
}

do_apply() {
  local ip="${AISERVER_IP:-${2:-}}"
  [[ -n "$ip" ]] || { echo "ERROR: set AISERVER_IP=<aiserver LAN/tailnet IP>" >&2; exit 1; }
  validate_ip "$ip" || { echo "ERROR: invalid AISERVER_IP: ${ip}" >&2; exit 1; }

  getent passwd gsmon >/dev/null || { echo "ERROR: gsmon account missing (created in H1)" >&2; exit 1; }
  for f in gsmon-dump gsmon-status gsmon-status.service gsmon-status.timer 50-gs-caps.conf gs-app-logs.logrotate; do
    [[ -f "${HERE}/${f}" ]] || { echo "ERROR: missing ${HERE}/${f}" >&2; exit 1; }
  done

  mkdir -p "${BK}"
  chmod 0700 "${BK}"
  printf '%s\n' "$ip" > "${BK}/aiserver_ip"
  chmod 0600 "${BK}/aiserver_ip"
  if [[ ! -f "${BK}/gsmon.shell" ]]; then
    getent passwd gsmon | cut -d: -f7 > "${BK}/gsmon.shell"
  fi

  save_if_exists "${SSHD_DROPIN}" "20-gsmon.conf"
  save_if_exists "${AUTH_KEYS_FILE}" "authorized_keys.gsmon"
  save_if_exists "${DUMP_BIN}" "gsmon-dump"
  save_if_exists "${STATUS_BIN}" "gsmon-status"
  save_if_exists "${STATUS_SVC}" "gsmon-status.service"
  save_if_exists "${STATUS_TMR}" "gsmon-status.timer"
  save_if_exists "${JOURNALD_DROPIN}" "50-gs-caps.conf"
  save_if_exists "${LOGROTATE_DROPIN}" "gs-app-logs"
  cp -a "${HERE}/w1_build.sh" /root/w1_build.sh
  chmod 0700 /root/w1_build.sh

  # Roll back automatically if any step fails or SSH drops before the dead-man timer is armed (S4).
  trap 'trap "" PIPE; echo "ERROR: apply failed or interrupted mid-run; rolling back" >&2; do_rollback; exit 1' ERR INT TERM HUP

  # 1. Directories and empty root-owned authorized_keys/gsmon (key added at W2).
  install -d -o root -g gsmon -m 0750 "${GSMON_DIR}"
  install -d -o root -g gsmon -m 0750 "${GSMON_DIR}/detail"
  install -d -o root -g root -m 0755 "${AUTH_KEYS_DIR}"
  if [[ ! -e "${AUTH_KEYS_FILE}" ]]; then
    install -o root -g gsmon -m 0640 /dev/null "${AUTH_KEYS_FILE}"
  else
    chown root:gsmon "${AUTH_KEYS_FILE}"
    chmod 0640 "${AUTH_KEYS_FILE}"
  fi

  # 2. Install binaries, units, journald caps, and logrotate drop-in.
  install -o root -g root -m 0755 "${HERE}/gsmon-dump" "${DUMP_BIN}"
  install -o root -g root -m 0755 "${HERE}/gsmon-status" "${STATUS_BIN}"
  install -o root -g root -m 0644 "${HERE}/gsmon-status.service" "${STATUS_SVC}"
  install -o root -g root -m 0644 "${HERE}/gsmon-status.timer" "${STATUS_TMR}"
  install -d -o root -g root -m 0755 /etc/systemd/journald.conf.d
  install -o root -g root -m 0644 "${HERE}/50-gs-caps.conf" "${JOURNALD_DROPIN}"
  install -o root -g root -m 0644 "${HERE}/gs-app-logs.logrotate" "${LOGROTATE_DROPIN}"

  # 3. Configure gsmon account: login shell = gsmon-dump, password hash = '*'.
  usermod --shell "${DUMP_BIN}" -p '*' gsmon

  # 4. Write 20-gsmon.conf and validate sshd -t BEFORE touching sshd.
  cat > "${SSHD_DROPIN}" <<EOF
# Watcher W1.1 (SPEC.md v0.9 W-R2): allow gsmon from aiserver only; appends to AllowUsers amdserveradmin.
AllowUsers gsmon@${ip}

Match User gsmon
    ForceCommand /usr/local/bin/gsmon-dump
    AuthorizedKeysFile /etc/ssh/authorized_keys/%u
    DisableForwarding yes
    AllowAgentForwarding no
    AllowTcpForwarding no
    AllowStreamLocalForwarding no
    X11Forwarding no
    PermitTTY no
    PermitUserRC no
Match all
EOF
  chown root:root "${SSHD_DROPIN}"
  chmod 0600 "${SSHD_DROPIN}"

  restorecon -RF "${DUMP_BIN}" "${STATUS_BIN}" "${STATUS_SVC}" "${STATUS_TMR}" \
    "${JOURNALD_DROPIN}" "${LOGROTATE_DROPIN}" "${SSHD_DROPIN}" \
    "${AUTH_KEYS_DIR}" "${GSMON_DIR}" 2>/dev/null || true

  sshd -t
  echo "apply: sshd -t passed"

  # 5. Arm 10-minute dead-man's switch BEFORE reloading sshd (S5).
  systemctl stop w1-deadman.timer 2>/dev/null || true
  systemctl reset-failed w1-deadman.service w1-deadman.timer 2>/dev/null || true
  systemd-run --quiet --on-active=10m --unit=w1-deadman /bin/bash /root/w1_build.sh rollback
  trap - ERR INT TERM HUP
  echo "apply: dead-man's switch set (rollback in 10 minutes unless cancelled)"

  systemctl reload sshd
  systemctl daemon-reload
  systemctl restart systemd-journald
  systemctl enable --now gsmon-status.timer
  # Use start (not restart): if enable --now already triggered gsmon-status.service, start joins
  # that in-flight oneshot job instead of killing it with SIGTERM (W1-PG-2).
  systemctl start gsmon-status.service

  echo "APPLIED. Run 'sudo AISERVER_IP=${ip} bash /root/w1_build.sh check' AND verify a fresh Titan SSH login, then: sudo AISERVER_IP=${ip} bash /root/w1_build.sh cancel"
}

do_check() {
  # Run every check to completion without aborting early on the first failure (N2).
  set +e
  local ip="${AISERVER_IP:-${2:-}}"
  if [[ -z "$ip" && -f "${BK}/aiserver_ip" ]]; then
    ip="$(cat "${BK}/aiserver_ip")"
  fi
  if [[ -z "$ip" ]] || ! validate_ip "$ip"; then
    echo "ERROR: set valid AISERVER_IP=<aiserver IP>" >&2
    set -e
    return 1
  fi

  local fail=0
  pass() { echo "[PASS] $*"; }
  err()  { echo "[FAIL] $*" >&2; fail=1; }

  # 1. sshd -T for amdserveradmin and gsmon (CamelCase normalized; B1)
  local adm_t mon_t
  adm_t="$(sshd -T -C "user=amdserveradmin,addr=${ip}" 2>/dev/null)"
  mon_t="$(sshd -T -C "user=gsmon,addr=${ip}" 2>/dev/null)"
  if ! verify_sshd_t_outputs "$ip" "$adm_t" "$mon_t"; then
    fail=1
  fi

  # 2. gsmon account properties & H1 egress rule (N2)
  local sh pw grps
  sh="$(getent passwd gsmon | cut -d: -f7)"
  [[ "$sh" == "/usr/local/bin/gsmon-dump" ]] && pass "gsmon login shell is gsmon-dump" || err "gsmon shell is ${sh}"
  pw="$(getent shadow gsmon | cut -d: -f2)"
  [[ "$pw" == "*" ]] && pass "gsmon shadow password field is '*'" || err "gsmon shadow password field is not '*'"
  grps="$(id -Gn gsmon)"
  [[ "$grps" == "gsmon" ]] && pass "gsmon has no supplemental groups (${grps})" || err "gsmon groups: ${grps}"
  if sudo -l -U gsmon 2>&1 | grep -qi "not allowed"; then
    pass "gsmon has no sudo privileges"
  else
    err "gsmon has unexpected sudo privileges"
  fi
  local nft_out gsmon_uid
  nft_out="$(nft list table inet egress 2>/dev/null)"
  gsmon_uid="$(id -u gsmon 2>/dev/null)"
  if [[ -n "$gsmon_uid" ]] && grep -qE "skuid (\"gsmon\"|${gsmon_uid}) counter .* drop" <<<"$nft_out"; then
    pass "H1 egress table drops gsmon outbound/loopback"
  else
    err "H1 egress table missing gsmon drop rule"
  fi

  # 3. File ownership, modes, and SELinux labels (N2)
  local sc_stat ad_stat ak_stat
  sc_stat="$(stat -c '%U:%G %a' "${SSHD_DROPIN}" 2>/dev/null)"
  [[ "$sc_stat" == "root:root 600" ]] && pass "20-gsmon.conf is root:root 600" || err "20-gsmon.conf: ${sc_stat}"
  ad_stat="$(stat -c '%U:%G %a' "${AUTH_KEYS_DIR}" 2>/dev/null)"
  [[ "$ad_stat" == "root:root 755" ]] && pass "/etc/ssh/authorized_keys is root:root 755" || err "/etc/ssh/authorized_keys: ${ad_stat}"
  ak_stat="$(stat -c '%U:%G %a' "${AUTH_KEYS_FILE}" 2>/dev/null)"
  if [[ "$ak_stat" == "root:gsmon 640" ]]; then
    if [[ ! -s "${AUTH_KEYS_FILE}" ]]; then
      pass "authorized_keys/gsmon is root:gsmon 640 (empty, pre-W2)"
    elif awk -v pfx="restrict,from=\"${ip}\" " 'NF && index($0, pfx) != 1 { exit 1 }' "${AUTH_KEYS_FILE}"; then
      pass "authorized_keys/gsmon is root:gsmon 640 (all keys restricted to ${ip})"
    else
      err "authorized_keys/gsmon contains key line not restricted to ${ip}"
    fi
  else
    err "authorized_keys/gsmon: ${ak_stat}"
  fi

  for bin in "${DUMP_BIN}" "${STATUS_BIN}"; do
    local ctx
    ctx="$(ls -Z "$bin" 2>/dev/null | awk '{print $1}')"
    if grep -q ':bin_t:' <<<"$ctx"; then
      pass "SELinux bin_t on ${bin} (${ctx})"
    else
      err "SELinux label on ${bin} is ${ctx} (expected bin_t)"
    fi
  done

  local st_stat st_size
  st_stat="$(stat -c '%U:%G %a' "${GSMON_DIR}/status.json" 2>/dev/null)"
  st_size="$(stat -c '%s' "${GSMON_DIR}/status.json" 2>/dev/null || echo 0)"
  [[ "$st_stat" == "root:gsmon 640" ]] && pass "status.json mode is root:gsmon 640" || err "status.json mode: ${st_stat}"
  (( st_size > 0 && st_size <= 16384 )) && pass "status.json size is ${st_size} bytes (<= 16384)" || err "status.json bad size: ${st_size}"

  if [[ -f "${GSMON_DIR}/detail/p_egress_live.txt" ]]; then
    pass "detail/p_egress_live.txt exists"
  else
    err "detail/p_egress_live.txt missing"
  fi

  # 4. Functional gsmon-dump checks as gsmon (valid v1 JSON, fresh generated_at, egress active)
  local raw_status dump_summary
  if raw_status="$(sudo -u gsmon SSH_ORIGINAL_COMMAND="status" "${DUMP_BIN}" -c "${DUMP_BIN}")" \
    && dump_summary="$(validate_status_json <<<"$raw_status")"; then
    pass "gsmon-dump status valid/fresh/egress-ok (${dump_summary})"
    check_spm_linger_gate "$raw_status" || fail=1
  else
    err "gsmon-dump status failed freshness/egress validation"
  fi
  local bad_out
  if bad_out="$(sudo -u gsmon SSH_ORIGINAL_COMMAND="id" "${DUMP_BIN}" -c "${DUMP_BIN}" 2>&1)"; then
    err "gsmon-dump 'id' unexpectedly succeeded"
  else
    [[ -z "$bad_out" ]] && pass "gsmon-dump 'id' returned 0 bytes and non-zero exit" || err "gsmon-dump 'id' produced output"
  fi

  # 5. Effective journald caps, logrotate dry-run, timer, and AVCs (N2)
  local jcfg
  jcfg="$(systemd-analyze cat-config systemd/journald.conf 2>/dev/null)"
  if grep -q '^SystemMaxUse=2G$' <<<"$jcfg" && grep -q '^SystemKeepFree=10G$' <<<"$jcfg"; then
    pass "effective journald config has SystemMaxUse=2G and SystemKeepFree=10G"
  else
    err "journald caps not reflected in cat-config"
  fi
  if logrotate -d "${LOGROTATE_DROPIN}" >/dev/null 2>&1; then
    pass "logrotate -d passed on ${LOGROTATE_DROPIN}"
  else
    err "logrotate -d failed on ${LOGROTATE_DROPIN}"
  fi
  if systemctl is-active --quiet gsmon-status.timer; then
    pass "gsmon-status.timer is active"
  else
    err "gsmon-status.timer is not active"
  fi
  if command -v ausearch >/dev/null 2>&1; then
    local avcs
    avcs="$(ausearch --input-logs -m avc -ts recent 2>/dev/null | grep -cE 'gsmon|logrotate' || true)"
    (( avcs == 0 )) && pass "0 recent SELinux AVCs for gsmon/logrotate" || err "${avcs} recent SELinux AVCs for gsmon/logrotate"
  fi

  set -e
  if (( fail == 0 )); then
    echo "CHECK: ALL PASS"
    return 0
  else
    echo "CHECK: FAILED" >&2
    return 1
  fi
}

# Allow offline pytest to source helper functions without executing main.
if [[ "${W1_BUILD_LIB_ONLY:-0}" == "1" ]]; then
  return 0 2>/dev/null || exit 0
fi

[[ "$(id -u)" -eq 0 ]] || { echo "run as root"; exit 1; }
HERE="$(cd "$(dirname "$0")" && pwd)"
LOG=/root/w1_build.log
exec > >(trap '' HUP INT TERM; exec tee -a "${LOG}") 2>&1
echo "=== $(date -Is) w1_build.sh ${1:-}"

case "${1:-}" in
  apply)    do_apply "$@" ;;
  check)    do_check "$@" ;;
  cancel)
    # Refuse to cancel the dead-man's switch unless check passes AND rollback has not fired (S5).
    do_check "$@" || { echo "ERROR: check failed; dead-man's switch NOT cancelled" >&2; exit 1; }
    if systemctl is-active --quiet w1-deadman.service; then
      echo "ERROR: w1-deadman.service is already running; rollback triggered" >&2
      exit 1
    fi
    if ! systemctl is-active --quiet w1-deadman.timer; then
      echo "ERROR: w1-deadman.timer is not active (already fired or not armed); verify host state before continuing" >&2
      exit 1
    fi
    systemctl stop w1-deadman.timer
    if systemctl is-active --quiet w1-deadman.service || [[ ! -f "${SSHD_DROPIN}" ]]; then
      echo "ERROR: rollback fired while stopping w1-deadman.timer" >&2
      exit 1
    fi
    systemctl reset-failed w1-deadman.service w1-deadman.timer 2>/dev/null || true
    echo "dead-man's switch cancelled; W1.1 kept"
    ;;
  rollback) do_rollback ;;
  *)
    echo "usage: $0 apply|check|cancel|rollback" >&2
    exit 2
    ;;
esac
