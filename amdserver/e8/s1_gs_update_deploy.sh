#!/usr/bin/env bash
# Plan E step 8 / Steward S1 deploy script for AMDServer (PLAN.md v0.9, SPEC.md v0.10).
# Run on AMDServer as root (by the royal chat in an owner Titan window, ONLY after D6
# review and the owner's deploy go):
#   sudo bash s1_gs_update_deploy.sh apply      # back up pre-S1 gs-update, install S1 gs-update
#   sudo bash s1_gs_update_deploy.sh check      # verify ownership, mode, syntax, SHA-256, REFUSED_ARGS
#   sudo bash s1_gs_update_deploy.sh rollback   # restore pre-S1 gs-update (refuses if gsstew sudoers exists)
#
# Holds no IP addresses or secrets. Backups in /root/s1-backup/.
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
SRC_SCRIPT="${S1_SRC_SCRIPT:-${SCRIPT_DIR}/h1/gs-update}"
DST_SCRIPT="${S1_DST_SCRIPT:-/usr/local/sbin/gs-update}"
BACKUP_DIR="${S1_BACKUP_DIR:-/root/s1-backup}"
BACKUP_FILE="${BACKUP_DIR}/gs-update.pre-s1"
BACKUP_SHA="${BACKUP_DIR}/gs-update.pre-s1.sha256"
UPDATE_DIR="${S1_UPDATE_DIR:-/var/lib/gs-update}"
SUDOERS_GSSTEW="${S1_SUDOERS_GSSTEW:-/etc/sudoers.d/gsstew}"
PYTHON_BIN="${S1_PYTHON_BIN:-/usr/bin/python3}"

die() {
  echo "s1_gs_update_deploy: ERROR: $*" >&2
  exit 1
}

require_root() {
  if [[ "${S1_SKIP_ROOT_CHECK:-0}" != "1" && "$(id -u)" -ne 0 ]]; then
    die "must run as root"
  fi
}

check_python_syntax() {
  local target="$1"
  "${PYTHON_BIN}" -IB -c '
import ast, pathlib, sys
ast.parse(pathlib.Path(sys.argv[1]).read_text(encoding="utf-8"), filename=sys.argv[1])
' "$target" || die "syntax check failed for ${target}"
}

maybe_restorecon() {
  local target="$1"
  if command -v restorecon >/dev/null 2>&1; then
    restorecon -F "$target" >/dev/null 2>&1 || true
  fi
}

do_apply() {
  require_root
  [[ -f "${SRC_SCRIPT}" && ! -L "${SRC_SCRIPT}" ]] || die "source script missing or symlink: ${SRC_SCRIPT}"
  check_python_syntax "${SRC_SCRIPT}"

  install -d -m 0700 "${BACKUP_DIR}"
  if [[ ! -e "${BACKUP_FILE}" && -f "${DST_SCRIPT}" ]]; then
    install -m 0600 "${DST_SCRIPT}" "${BACKUP_FILE}"
    sha256sum "${BACKUP_FILE}" | awk '{print $1}' > "${BACKUP_SHA}"
    chmod 0600 "${BACKUP_SHA}"
    echo "backed up pre-S1 ${DST_SCRIPT} -> ${BACKUP_FILE} (sha256: $(cat "${BACKUP_SHA}"))"
  elif [[ -e "${BACKUP_FILE}" ]]; then
    echo "preserving existing pre-S1 backup at ${BACKUP_FILE}"
  else
    echo "no pre-existing ${DST_SCRIPT} to back up"
  fi

  install -d -m 0755 "${UPDATE_DIR}"
  maybe_restorecon "${UPDATE_DIR}"

  local dst_dir tmp_dst
  dst_dir="$(dirname -- "${DST_SCRIPT}")"
  install -d -m 0755 "${dst_dir}"
  tmp_dst="$(mktemp "${dst_dir}/.gs-update.s1.XXXXXX")"
  trap 'rm -f -- "${tmp_dst:-}"' EXIT
  cp -- "${SRC_SCRIPT}" "${tmp_dst}"
  chmod 0755 "${tmp_dst}"
  if [[ "$(id -u)" -eq 0 ]]; then
    chown 0:0 "${tmp_dst}"
  fi
  mv -f -- "${tmp_dst}" "${DST_SCRIPT}"
  trap - EXIT
  maybe_restorecon "${DST_SCRIPT}"

  local installed_sha
  installed_sha="$(sha256sum "${DST_SCRIPT}" | awk '{print $1}')"
  echo "installed ${DST_SCRIPT} (0755, sha256: ${installed_sha})"
}

do_check() {
  require_root
  [[ -f "${DST_SCRIPT}" && ! -L "${DST_SCRIPT}" ]] || die "${DST_SCRIPT} missing or symlink"
  [[ -d "${UPDATE_DIR}" && ! -L "${UPDATE_DIR}" ]] || die "${UPDATE_DIR} missing or symlink"

  local mode_script mode_dir
  mode_script="$(stat -c '%a' "${DST_SCRIPT}")"
  mode_dir="$(stat -c '%a' "${UPDATE_DIR}")"
  [[ "${mode_script}" == "755" ]] || die "${DST_SCRIPT} mode is ${mode_script} (expected 755)"
  [[ "${mode_dir}" == "755" ]] || die "${UPDATE_DIR} mode is ${mode_dir} (expected 755)"

  if [[ "${S1_SKIP_ROOT_CHECK:-0}" != "1" ]]; then
    local own_script own_dir
    own_script="$(stat -c '%u:%g' "${DST_SCRIPT}")"
    own_dir="$(stat -c '%u:%g' "${UPDATE_DIR}")"
    [[ "${own_script}" == "0:0" ]] || die "${DST_SCRIPT} owner is ${own_script} (expected 0:0)"
    [[ "${own_dir}" == "0:0" ]] || die "${UPDATE_DIR} owner is ${own_dir} (expected 0:0)"
  fi

  check_python_syntax "${DST_SCRIPT}"

  local dst_sha src_sha
  dst_sha="$(sha256sum "${DST_SCRIPT}" | awk '{print $1}')"
  [[ -f "${SRC_SCRIPT}" && ! -L "${SRC_SCRIPT}" ]] || die "source script missing for SHA-256 verification: ${SRC_SCRIPT}"
  src_sha="$(sha256sum "${SRC_SCRIPT}" | awk '{print $1}')"
  [[ "${dst_sha}" == "${src_sha}" ]] || die "SHA-256 mismatch: installed=${dst_sha} source=${src_sha}"

  # Verify invalid-argument refusal (exit 64, stdout exactly REFUSED_ARGS)
  if [[ "${S1_SKIP_ROOT_CHECK:-0}" != "1" ]]; then
    local out rc
    set +e
    out="$("${DST_SCRIPT}" --invalid-s1-check-arg)"
    rc=$?
    set -e
    [[ "${rc}" -eq 64 ]] || die "invalid-arg check expected exit 64, got ${rc}"
    [[ "${out}" == "REFUSED_ARGS" ]] || die "invalid-arg check expected REFUSED_ARGS, got '${out}'"
  fi

  echo "check PASS: ${DST_SCRIPT} (0755, sha256: ${dst_sha}), ${UPDATE_DIR} (0755)"
}

do_rollback() {
  require_root

  # Never expose unguarded pre-S1 gs-update to gsstew (PLAN.md S1 Rollback).
  if [[ -e "${SUDOERS_GSSTEW}" || -L "${SUDOERS_GSSTEW}" ]]; then
    die "refusing rollback: ${SUDOERS_GSSTEW} exists (remove S2 gsstew sudoers first)"
  fi

  [[ -f "${BACKUP_FILE}" && ! -L "${BACKUP_FILE}" ]] || die "backup file missing: ${BACKUP_FILE}"
  [[ -f "${BACKUP_SHA}" && ! -L "${BACKUP_SHA}" ]] || die "backup sha256 missing: ${BACKUP_SHA}"

  local expected_sha actual_sha
  expected_sha="$(tr -d '[:space:]' < "${BACKUP_SHA}")"
  actual_sha="$(sha256sum "${BACKUP_FILE}" | awk '{print $1}')"
  [[ "${actual_sha}" == "${expected_sha}" ]] || die "backup SHA-256 mismatch: expected=${expected_sha} actual=${actual_sha}"

  local dst_dir tmp_dst
  dst_dir="$(dirname -- "${DST_SCRIPT}")"
  tmp_dst="$(mktemp "${dst_dir}/.gs-update.rollback.XXXXXX")"
  trap 'rm -f -- "${tmp_dst:-}"' EXIT
  cp -- "${BACKUP_FILE}" "${tmp_dst}"
  chmod 0755 "${tmp_dst}"
  if [[ "$(id -u)" -eq 0 ]]; then
    chown 0:0 "${tmp_dst}"
  fi
  mv -f -- "${tmp_dst}" "${DST_SCRIPT}"
  trap - EXIT
  maybe_restorecon "${DST_SCRIPT}"

  local restored_sha
  restored_sha="$(sha256sum "${DST_SCRIPT}" | awk '{print $1}')"
  [[ "${restored_sha}" == "${expected_sha}" ]] || die "restored SHA-256 mismatch"

  # Explicitly preserve /var/lib/gs-update/{unreviewed,installing} (never rm -rf /var/lib/gs-update).
  if [[ -e "${UPDATE_DIR}/unreviewed" || -L "${UPDATE_DIR}/unreviewed" || -e "${UPDATE_DIR}/installing" || -L "${UPDATE_DIR}/installing" ]]; then
    echo "WARNING: preserved unreviewed/installing mark(s) in ${UPDATE_DIR}; the restored pre-S1 gs-update does not honor them" >&2
  fi
  echo "rollback PASS: restored ${DST_SCRIPT} (sha256: ${restored_sha}); ${UPDATE_DIR} preserved"
}

case "${1:-}" in
  apply)    do_apply ;;
  check)    do_check ;;
  rollback) do_rollback ;;
  *)        die "usage: $0 {apply|check|rollback}" ;;
esac

