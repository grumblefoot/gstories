#!/usr/bin/env bash
# Plan E8 app update: swap SillyTavern's code in /opt/sillytavern for a build staged by st_stage.sh.
# Data (/var/lib/st/data) stays in place; config.yaml (written by E7a P4) is carried over unchanged.
# Holds no secrets, IPs or account names. Run on AMDServer as root.
#
#   sudo bash st_update.sh install --sha256 <hex>   # backup data, swap code, lock, start, check
#   sudo bash st_update.sh rollback                 # put the previous code back (data untouched)
#   sudo bash st_update.sh rollback --restore-data  # also restore the data backup (loses chats since)
set -euo pipefail
[[ "$(id -u)" -eq 0 ]] || { echo "run as root" >&2; exit 1; }

NEW_TAG="1.20.2"
OLD_TAG="1.20.1"
HERE="$(cd "$(dirname "$0")" && pwd)"
ARCHIVE="${HERE}/SillyTavern-${NEW_TAG}-built-node26.tar.gz"
APP=/opt/sillytavern
PREV=/opt/sillytavern-${OLD_TAG}
NEXT=/opt/sillytavern.new
DATA=/var/lib/st/data
BK=/root/st-update-${NEW_TAG}
EXT_REL=public/scripts/extensions/third-party/SPM-Chat-ID
MODE="${1:-}"; shift || true

log() { logger -t st-update -- "$*"; echo "st-update: $*"; }
version_of() { python3 -I -c 'import json,sys;print(json.load(open(sys.argv[1]))["version"])' "$1/package.json"; }
wait_http() {  # url, seconds
  for _ in $(seq 1 "$2"); do curl -fsS -o /dev/null -m 3 "$1" && return 0; sleep 1; done; return 1
}
start_stack() {
  systemctl start sillytavern.service || return 1
  wait_http http://127.0.0.1:8001/csrf-token 60 || return 1
  /usr/local/sbin/st-lock-content.sh || return 1
  systemctl restart sillytavern.service || return 1
  wait_http http://127.0.0.1:8001/csrf-token 60 || return 1
  systemctl start stfront.service || return 1
  wait_http http://127.0.0.1:8000/csrf-token 30 || return 1
}
symlink_check() {
  python3 -I - "$1" <<'PYEOF'
import os, sys
root = os.path.realpath(sys.argv[1])
for dp, dns, fns in os.walk(root, followlinks=False):
    for n in dns + fns:
        p = os.path.join(dp, n)
        if os.path.islink(p):
            t = os.path.realpath(p)
            if not (t == root or t.startswith(root + os.sep)):
                raise SystemExit(f"escaping symlink {p} -> {t}")
PYEOF
}

do_rollback() {
  local restore_data="${1:-no}"
  if [[ "${restore_data}" == "yes" ]]; then
    [[ -f "${BK}/data.tar" ]] || { log "no data backup at ${BK}/data.tar"; exit 1; }
    sha256sum -c --quiet "${BK}/data.tar.sha256" || { log "data backup fails its hash; refused"; exit 1; }
  fi
  local swap=yes
  if [[ ! -d "${PREV}" ]]; then
    # An automatic rollback may already have put the old code back.
    if [[ "${restore_data}" == "yes" && "$(version_of "${APP}" 2>/dev/null || true)" == "${OLD_TAG}" ]]; then
      swap=no
    else
      log "no ${PREV}; nothing to roll back to"; exit 1
    fi
  fi
  log "rollback to ${OLD_TAG} (restore data: ${restore_data})"
  systemctl stop stfront.service sillytavern.service
  if [[ "${swap}" == "yes" ]]; then
    if [[ -d "${APP}" ]]; then
      rm -rf "${APP}.failed"; mv "${APP}" "${APP}.failed"
    fi
    mv "${PREV}" "${APP}"
    restorecon -R "${APP}"
  fi
  if [[ "${restore_data}" == "yes" ]]; then
    rm -rf "${DATA}.failed"; mv "${DATA}" "${DATA}.failed"
    tar -xpf "${BK}/data.tar" --numeric-owner --acls --xattrs --selinux -C /var/lib/st
  fi
  start_stack || { log "rollback: stack did not come back; check by hand"; exit 1; }
  log "rollback done: running $(version_of "${APP}")"
}

case "${MODE}" in
  rollback)
    case "${1:-}" in
      "") do_rollback no ;;
      --restore-data) do_rollback yes ;;
      *) echo "rollback takes no option or --restore-data" >&2; exit 2 ;;
    esac
    exit 0 ;;
  install) ;;
  *) echo "usage: st_update.sh install --sha256 <hex> | rollback [--restore-data]" >&2; exit 2 ;;
esac

[[ "${1:-}" == "--sha256" && -n "${2:-}" ]] || { echo "install needs --sha256 <hex>" >&2; exit 2; }
WANT="$2"

log "1/7 preflight"
echo "${WANT}  ${ARCHIVE}" | sha256sum -c --quiet -
[[ "$(version_of "${APP}")" == "${OLD_TAG}" ]] || { log "running version is not ${OLD_TAG}; refused"; exit 1; }
[[ ! -e "${PREV}" && ! -e "${NEXT}" ]] || { log "${PREV} or ${NEXT} exists from an earlier run; refused"; exit 1; }
systemctl is-active --quiet egress-rules.service || { log "egress-rules not active; refused"; exit 1; }
avail=$(df --output=avail -k /opt | tail -1)
(( avail > 2*1024*1024 )) || { log "less than 2 GiB free on /opt; refused"; exit 1; }

log "2/7 unpack to ${NEXT}"
install -d -o root -g root -m 0755 "${NEXT}"
tar -xzf "${ARCHIVE}" --strip-components=1 --no-same-owner --no-same-permissions -C "${NEXT}"
[[ "$(version_of "${NEXT}")" == "${NEW_TAG}" ]] || { log "archive is not ${NEW_TAG}"; rm -rf "${NEXT}"; exit 1; }
symlink_check "${NEXT}"
if ! diff -r -q "${APP}/${EXT_REL}" "${NEXT}/${EXT_REL}" >/dev/null; then
  log "SPM-Chat-ID extension differs from the running one; refused"; rm -rf "${NEXT}"; exit 1
fi
[[ ! -e "${NEXT}/config.yaml" ]] || { log "archive carries a config.yaml; refused"; rm -rf "${NEXT}"; exit 1; }
cp -p "${APP}/config.yaml" "${NEXT}/config.yaml"
chown -R root:root "${NEXT}"
chmod -R a+rX,go-w,a-s "${NEXT}"
chmod 0644 "${NEXT}/config.yaml"

log "3/7 back up data and old code list"
install -d -o root -g root -m 0700 "${BK}"
systemctl stop stfront.service sillytavern.service
tar -cpf "${BK}/data.tar" --numeric-owner --acls --xattrs --selinux -C /var/lib/st data
chmod 0600 "${BK}/data.tar"
sha256sum "${BK}/data.tar" > "${BK}/data.tar.sha256"
log "  data backup $(du -h "${BK}/data.tar" | cut -f1), $(tar -tf "${BK}/data.tar" | wc -l) entries"

log "4/7 swap code (${OLD_TAG} kept at ${PREV})"
mv "${APP}" "${PREV}"
mv "${NEXT}" "${APP}"
restorecon -R "${APP}"

log "5/7 start, lock content, restart"
if ! start_stack; then
  log "new version did not start; rolling back"
  do_rollback no
  exit 1
fi

log "6/7 checks"
fail=0
v=$(version_of "${APP}" 2>/dev/null || true); [[ "${v}" == "${NEW_TAG}" ]] || { log "version ${v}"; fail=1; }
systemctl is-active --quiet sillytavern.service stfront.service || { log "a unit is not active"; fail=1; }
code=$(curl -s -o /dev/null -m 5 -w '%{http_code}' http://127.0.0.1:8000/ || true); log "  stfront / -> ${code}"
[[ "${code}" =~ ^(200|302)$ ]] || fail=1
n=$(journalctl -u sillytavern.service --since "-3min" -q --no-pager | grep -ciE "EACCES|error" || true)
log "  sillytavern journal error/EACCES lines in last 3 min: ${n}"
if (( fail )); then
  log "checks failed; rolling back"
  do_rollback no
  exit 1
fi

log "7/7 done: SillyTavern ${NEW_TAG} running; rollback: sudo bash $0 rollback"
