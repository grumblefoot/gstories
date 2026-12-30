#!/usr/bin/env bash
# Plan E step 8 H2 / Watcher W1 build (SPEC.md v0.8 W-R1, W-R2, W-R4–W-R7; ANSWERS.md 2026-12-30).
# Run on AMDServer as root (by the royal chat in a Titan window, ONLY after D6 code review and
# the owner's separate deploy go):
#   sudo AISERVER_IP=<ip> bash w1_build.sh apply     # 5-min dead-man's switch, then install + sshd reload
#   sudo AISERVER_IP=<ip> bash w1_build.sh check     # verify sshd -T, gsmon confinement, status.json, logs
#   sudo bash w1_build.sh cancel                     # after check AND a fresh Titan SSH login pass
#   sudo bash w1_build.sh rollback                   # restore everything (also run by w1-deadman.timer)
#
# How AllowUsers combines with 10-e7a-hardening.conf:
#   Per sshd_config(5) on Fedora 45 / OpenSSH, "AllowUsers" may appear multiple times in sshd_config
#   with each instance appending to the list. /etc/ssh/sshd_config.d/10-e7a-hardening.conf sets
#   `AllowUsers amdserveradmin`. This script writes /etc/ssh/sshd_config.d/20-gsmon.conf with a
#   global `AllowUsers gsmon@<AISERVER_IP>` ABOVE `Match User gsmon` and ends with `Match all`.
#   Both directives add up (they do NOT replace each other), and `check` proves via `sshd -T` that
#   both `amdserveradmin` and `gsmon@<AISERVER_IP>` are present and `amdserveradmin` does not
#   inherit `gsmon`'s Match block.
#
# Holds no IP addresses or secrets. Logs to /root/w1_build.log; backups in /root/w1-backup/.
set -euo pipefail
[[ "$(id -u)" -eq 0 ]] || { echo "run as root"; exit 1; }

HERE="$(cd "$(dirname "$0")" && pwd)"
LOG=/root/w1_build.log
exec > >(tee -a "${LOG}") 2>&1
echo "=== $(date -Is) w1_build.sh ${1:-}"

BK=/root/w1-backup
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
  # Allow IPv6 literal (e.g. post-9b tailnet IPv6) with hex digits and colons only.
  [[ "$ip" =~ ^[0-9a-fA-F:]+$ && "$ip" == *:* ]]
}

save_if_exists() {
  local src="$1" name="$2"
  if [[ -e "$src" && ! -e "${BK}/${name}" ]]; then
    cp -a "$src" "${BK}/${name}"
    echo "backed up ${src} -> ${BK}/${name}"
  fi
}

restore_or_remove() {
  local dst="$1" name="$2"
  if [[ -e "${BK}/${name}" ]]; then
    cp -a "${BK}/${name}" "$dst"
    restorecon "$dst" 2>/dev/null || true
    echo "restored ${dst} from ${BK}/${name}"
  else
    rm -f "$dst"
    echo "removed ${dst}"
  fi
}

do_rollback() {
  echo "rollback: starting"
  systemctl disable --now gsmon-status.timer gsmon-status.service 2>/dev/null || true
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
  systemctl daemon-reload
  systemctl restart systemd-journald || true
  systemctl stop w1-deadman.timer 2>/dev/null || true
  echo "rollback: done"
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

  # 3. Configure gsmon account: login shell = gsmon-dump, password hash = '*' (unlocked for key auth).
  usermod --shell "${DUMP_BIN}" -p '*' gsmon

  # 4. Write 20-gsmon.conf and validate sshd -t BEFORE touching sshd.
  cat > "${SSHD_DROPIN}" <<EOF
# Watcher W1 (SPEC.md v0.8 W-R2): allow gsmon from aiserver only; appends to AllowUsers amdserveradmin.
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

  if ! sshd -t; then
    echo "ERROR: sshd -t failed; restoring ${SSHD_DROPIN} immediately without reloading sshd" >&2
    restore_or_remove "${SSHD_DROPIN}" "20-gsmon.conf"
    exit 1
  fi
  echo "apply: sshd -t passed"

  # 5. Arm 5-minute dead-man's switch BEFORE reloading sshd.
  systemctl stop w1-deadman.timer 2>/dev/null || true
  systemd-run --quiet --on-active=5m --unit=w1-deadman /bin/bash /root/w1_build.sh rollback
  echo "apply: dead-man's switch set (rollback in 5 minutes unless cancelled)"

  systemctl reload sshd
  systemctl daemon-reload
  systemctl restart systemd-journald
  systemctl enable --now gsmon-status.timer
  systemctl restart gsmon-status.service

  echo "APPLIED. Run 'sudo AISERVER_IP=${ip} bash /root/w1_build.sh check' AND verify a fresh Titan SSH login, then: sudo bash /root/w1_build.sh cancel"
}

do_check() {
  local ip="${AISERVER_IP:-${2:-}}"
  if [[ -z "$ip" && -f "${BK}/aiserver_ip" ]]; then
    ip="$(cat "${BK}/aiserver_ip")"
  fi
  [[ -n "$ip" ]] || { echo "ERROR: set AISERVER_IP=<aiserver IP>" >&2; exit 1; }
  validate_ip "$ip" || { echo "ERROR: invalid AISERVER_IP: ${ip}" >&2; exit 1; }

  local fail=0
  pass() { echo "[PASS] $*"; }
  err()  { echo "[FAIL] $*" >&2; fail=1; }

  # 1. sshd -T for amdserveradmin (still allowed, no gsmon ForceCommand)
  local adm_t
  adm_t="$(sshd -T -C "user=amdserveradmin,addr=${ip}")"
  if grep -qE '^allowusers .*\bamdserveradmin\b' <<<"$adm_t"; then
    pass "amdserveradmin present in AllowUsers"
  else
    err "amdserveradmin missing from AllowUsers"
  fi
  if grep -q '^forcecommand /usr/local/bin/gsmon-dump$' <<<"$adm_t"; then
    err "amdserveradmin inherited gsmon ForceCommand (Match all broken)"
  else
    pass "amdserveradmin does not inherit gsmon ForceCommand"
  fi

  # 2. sshd -T for gsmon
  local mon_t
  mon_t="$(sshd -T -C "user=gsmon,addr=${ip}")"
  if grep -qF "gsmon@${ip}" <<<"$(grep '^allowusers ' <<<"$mon_t")"; then
    pass "gsmon@${ip} present in AllowUsers"
  else
    err "gsmon@${ip} missing from AllowUsers"
  fi
  if grep '^allowusers ' <<<"$mon_t" | grep -qE '(^| )gsmon( |$)'; then
    err "bare 'gsmon' (without @addr) found in AllowUsers"
  else
    pass "no bare gsmon entry in AllowUsers"
  fi
  for want in \
    "forcecommand /usr/local/bin/gsmon-dump" \
    "authorizedkeysfile /etc/ssh/authorized_keys/%u" \
    "disableforwarding yes" \
    "allowagentforwarding no" \
    "allowtcpforwarding no" \
    "allowstreamlocalforwarding no" \
    "x11forwarding no" \
    "permitty no" \
    "permituserrc no"; do
    if grep -qxF "$want" <<<"$mon_t"; then
      pass "sshd -T gsmon: ${want}"
    else
      err "sshd -T gsmon missing: ${want}"
    fi
  done

  # 3. gsmon account properties
  local sh pw grps
  sh="$(getent passwd gsmon | cut -d: -f7)"
  [[ "$sh" == "/usr/local/bin/gsmon-dump" ]] && pass "gsmon login shell is gsmon-dump" || err "gsmon shell is ${sh}"
  pw="$(getent shadow gsmon | cut -d: -f2)"
  [[ "$pw" == "*" ]] && pass "gsmon shadow password field is '*'" || err "gsmon shadow password field is '${pw}'"
  grps="$(id -Gn gsmon)"
  [[ "$grps" == "gsmon" ]] && pass "gsmon has no supplemental groups (${grps})" || err "gsmon groups: ${grps}"
  if sudo -l -U gsmon 2>&1 | grep -qi "not allowed"; then
    pass "gsmon has no sudo privileges"
  else
    err "gsmon has unexpected sudo privileges"
  fi

  # 4. File ownership & modes
  local ak_stat
  ak_stat="$(stat -c '%U:%G %a %s' "${AUTH_KEYS_FILE}")"
  [[ "$ak_stat" == "root:gsmon 640 0" ]] && pass "authorized_keys/gsmon is root:gsmon 640 (empty)" || err "authorized_keys/gsmon: ${ak_stat}"

  local st_stat st_size
  st_stat="$(stat -c '%U:%G %a' "${GSMON_DIR}/status.json")"
  st_size="$(stat -c '%s' "${GSMON_DIR}/status.json")"
  [[ "$st_stat" == "root:gsmon 640" ]] && pass "status.json mode is root:gsmon 640" || err "status.json mode: ${st_stat}"
  (( st_size > 0 && st_size <= 16384 )) && pass "status.json size is ${st_size} bytes (<= 16384)" || err "status.json bad size: ${st_size}"

  if [[ -f "${GSMON_DIR}/detail/p_egress_live.txt" ]]; then
    pass "detail/p_egress_live.txt exists"
  else
    err "detail/p_egress_live.txt missing"
  fi

  # 5. Functional gsmon-dump checks as gsmon
  if sudo -u gsmon SSH_ORIGINAL_COMMAND="status" "${DUMP_BIN}" -c "${DUMP_BIN}" | /usr/bin/python3 -IB -c 'import json,sys; d=json.load(sys.stdin); assert d["schema_version"]==1'; then
    pass "gsmon-dump status returns valid v1 JSON"
  else
    err "gsmon-dump status failed"
  fi
  local bad_out
  if bad_out="$(sudo -u gsmon SSH_ORIGINAL_COMMAND="id" "${DUMP_BIN}" -c "${DUMP_BIN}" 2>&1)"; then
    err "gsmon-dump 'id' unexpectedly succeeded"
  else
    [[ -z "$bad_out" ]] && pass "gsmon-dump 'id' returned 0 bytes and non-zero exit" || err "gsmon-dump 'id' produced output"
  fi

  # 6. journald caps and logrotate dry-run
  if systemd-analyze cat-config systemd/journald.conf | grep -q '^SystemMaxUse=2G$' && \
     systemd-analyze cat-config systemd/journald.conf | grep -q '^SystemKeepFree=10G$'; then
    pass "journald caps active (SystemMaxUse=2G, SystemKeepFree=10G)"
  else
    err "journald caps not reflected in cat-config"
  fi
  if logrotate -d "${LOGROTATE_DROPIN}" >/dev/null 2>&1; then
    pass "logrotate -d passed on ${LOGROTATE_DROPIN}"
  else
    err "logrotate -d failed on ${LOGROTATE_DROPIN}"
  fi

  # 7. Timer active
  systemctl is-active --quiet gsmon-status.timer && pass "gsmon-status.timer is active" || err "gsmon-status.timer is not active"

  (( fail == 0 )) && echo "CHECK: ALL PASS" || { echo "CHECK: FAILED" >&2; exit 1; }
}

case "${1:-}" in
  apply)    do_apply "$@" ;;
  check)    do_check "$@" ;;
  cancel)
    systemctl stop w1-deadman.timer 2>/dev/null || true
    echo "dead-man's switch cancelled; W1 kept"
    ;;
  rollback) do_rollback ;;
  *)
    echo "usage: $0 apply|check|cancel|rollback" >&2
    exit 2
    ;;
esac
