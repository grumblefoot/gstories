#!/usr/bin/env bash
# Plan E step 7a, P7: retire aiserver's always-on SPM leftovers (no root; run as the owner's user).
#
#   bash amdserver/e7/p7_aiserver_retire_spm.sh             # final dump, stop container, disable crons
#   bash amdserver/e7/p7_aiserver_retire_spm.sh --rollback  # restore crontab, start container
#
# 1. One final manual dump of the household SPM database (never pruned: no `_nightly` in its name),
#    checked with `pg_restore --list` and hashed. Its content is never read.
# 2. Stops `spm-postgres` (restart=no, no enabled unit), so it stays stopped; start it on demand
#    with `podman start spm-postgres`.
# 3. Comments out the nightly DB backup and daily digest cron lines (logrotate stays), after
#    saving the crontab.
# Logs to ~/.cache/p7_aiserver_retire_spm.log. Holds no secrets or addresses.

set -euo pipefail

LOG="${HOME}/.cache/p7_aiserver_retire_spm.log"
mkdir -p "$(dirname "${LOG}")"
exec > >(tee -a "${LOG}") 2>&1
echo "=== $(date -Is) p7_aiserver_retire_spm.sh ${1:-retire}"

export XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}"
DB=litellm_postgres
DUMP_DIR="${HOME}/Desktop/Experiments/SillyTavern/backups/db"
CRON_BACKUP_DIR="${HOME}/.cache/p7-crontab-backup"
MARK="# P7-retired "

if [[ "${1:-}" == "--rollback" ]]; then
  latest=$(ls -t "${CRON_BACKUP_DIR}"/crontab.* 2>/dev/null | head -1 || true)
  [[ -n "${latest}" ]] || { echo "ERROR: no saved crontab in ${CRON_BACKUP_DIR}"; exit 1; }
  crontab "${latest}"
  echo "Restored crontab from ${latest}"
  podman start spm-postgres
  podman ps --filter name=spm-postgres --format '{{.Names}} {{.Status}}'
  exit 0
fi

# 1. Final dump
podman ps --filter name=spm-postgres --filter status=running --format '{{.Names}}' | grep -qx spm-postgres \
  || { echo "ERROR: spm-postgres is not running; start it first (podman start spm-postgres)"; exit 1; }
mkdir -p "${DUMP_DIR}"
OUT="${DUMP_DIR}/${DB}_$(date +%Y%m%d_%H%M)_p7final.dump"
podman exec spm-postgres pg_dump -U spm_user -Fc "${DB}" > "${OUT}.part"
podman exec -i spm-postgres pg_restore --list < "${OUT}.part" > /dev/null
mv -- "${OUT}.part" "${OUT}"
chmod 0600 -- "${OUT}"
echo "Final dump: $(basename "${OUT}") size=$(stat -c %s "${OUT}") sha256=$(sha256sum "${OUT}" | cut -c1-64)"

# 2. Stop the container
podman stop spm-postgres
podman ps -a --filter name=spm-postgres --format '{{.Names}} {{.Status}}'

# 3. Disable the nightly backup and daily digest cron lines
mkdir -p "${CRON_BACKUP_DIR}"
SAVED="${CRON_BACKUP_DIR}/crontab.$(date +%Y%m%d_%H%M%S)"
crontab -l > "${SAVED}"
echo "Saved crontab to ${SAVED}"
awk -v mark="${MARK}" '
  /^[[:space:]]*#/ { print; next }
  /spm_backup_live\.sh/ || /-m spm digest/ { print mark $0; next }
  { print }
' "${SAVED}" | crontab -
echo "Active cron lines now:"
crontab -l | grep -v '^[[:space:]]*#' | grep -v '^[[:space:]]*$' || echo "  <none>"
echo "DONE"
