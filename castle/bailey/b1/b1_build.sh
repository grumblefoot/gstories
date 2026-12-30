#!/usr/bin/env bash
# Plan E7b step G2, B1: AMDServer host install + single full egress-rules reload
# (apply | cancel | check | rollback), modeled on amdserver/e8/h1/h1_build.sh.
#
# Run on AMDServer as root by the Royal chat ONLY AFTER G1 (Gatehouse) is live and
# B0 host stores are applied, from a root-owned copy whose SHA-256 hashes the owner
# has verified.
#
# Usage:
#   sudo bash b1_build.sh apply      # install B1 files, arm 5-min deadman, reload egress-rules
#   sudo bash b1_build.sh cancel     # after a NEW ssh session passes checks: keep the change
#   sudo bash b1_build.sh check      # verify files, modes, nft -c, sets, and `inst check`
#   sudo bash b1_build.sh rollback   # restore pre-B1 egress.nft & restart stack (deadman target)
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"

if [[ "$(id -u)" -eq 0 ]]; then
  ROOT_PREFIX=""
else
  ROOT_PREFIX="${BAILEY_TEST_ROOT:-}"
fi

BK="${ROOT_PREFIX}/root/b1-backup"
NFT="${ROOT_PREFIX}/etc/nftables/egress.nft"
NFT_BAILEY="${ROOT_PREFIX}/etc/nftables/egress.bailey.nft"
INST_BIN="${ROOT_PREFIX}/usr/local/sbin/inst"
CHECK_EGRESS="${ROOT_PREFIX}/usr/local/libexec/bailey/check-egress.sh"
SHARE_DIR="${ROOT_PREFIX}/usr/local/share/bailey"
INSTANCES_JSON="${ROOT_PREFIX}/etc/bailey/instances.json"
LOG_FILE="${ROOT_PREFIX}/var/log/bailey/inst.jsonl"

STACK=(
  llm-chat@hauhau.service
  llm-embed.service
  spm-engine.service
  spm-proxy.service
  sillytavern.service
  stfront.service
)

MODE="${1:-}"
[[ -n "${MODE}" ]] || { echo "usage: $0 apply|cancel|check|rollback" >&2; exit 2; }

require_root_or_test() {
  if [[ "$(id -u)" -ne 0 && -z "${ROOT_PREFIX}" ]]; then
    echo "error: must run as root (or set BAILEY_TEST_ROOT for non-root offline tests)" >&2
    exit 1
  fi
}

restart_active_bailey_and_stack() {
  systemctl restart egress-rules.service
  systemctl start tailscaled.service "${STACK[@]}" || true
  if [[ "$(id -u)" -eq 0 ]] && getent passwd spm >/dev/null 2>&1; then
    local spm_uid
    spm_uid="$(id -u spm)"
    sudo -u spm XDG_RUNTIME_DIR="/run/user/${spm_uid}" systemctl --user start spm-postgres.service || true
  fi
  # Start ONLY active Bailey instances (never revive state=="stopped" rows; R3 Note 3).
  if [[ -f "${INSTANCES_JSON}" ]]; then
    local active_uids uid
    active_uids="$(python3 -I - "${INSTANCES_JSON}" <<'PYEOF'
import json, sys
from pathlib import Path
doc = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
for r in doc.get("instances", []):
    if r.get("state") == "active" and r.get("uid") is not None:
        print(int(r["uid"]))
PYEOF
)"
    while IFS= read -r uid; do
      [[ -n "${uid}" ]] || continue
      systemctl start "user@${uid}.service" || true
    done <<< "${active_uids}"
  fi
  systemctl try-restart gatehouse-front.service || true
}

patch_egress_candidate() {
  local src_nft="$1"
  local dst_nft="$2"
  # Apply Bailey sets, gh-front @front_ports accept (directly above G1's gh-front drop),
  # bailey_uids rules, loopback port wall, and bottom include — idempotently and without
  # duplicating G1's `meta skuid "gh-front" counter drop`.
  python3 -I - "${src_nft}" "${dst_nft}" <<'PYEOF'
import sys
from pathlib import Path

src = Path(sys.argv[1]).read_text(encoding="utf-8")
dst = Path(sys.argv[2])

if "set bailey_uids" in src:
    raise SystemExit("error: egress.nft already contains set bailey_uids")

gh_drop = 'meta skuid "gh-front" counter drop'
if gh_drop not in src:
    raise SystemExit("error: prerequisite G1 anchor `meta skuid \"gh-front\" counter drop` not found in egress.nft")

lo_accept = 'oifname "lo" accept'
if lo_accept not in src:
    raise SystemExit("error: `oifname \"lo\" accept` not found in egress.nft")

# 1. Add sets after `set update_cg { type cgroupsv2; }`
set_anchor = "set update_cg { type cgroupsv2; }"
if set_anchor not in src:
    raise SystemExit("error: `set update_cg` anchor not found in egress.nft")
out = src.replace(
    set_anchor,
    set_anchor
    + "\n    set bailey_uids { type uid; }"
    + "\n    set front_ports { type inet_service; }",
    1,
)

# 2. Add gh-front @front_ports accept directly above G1's gh-front drop (without duplicating the drop).
out = out.replace(
    gh_drop,
    'meta skuid "gh-front" ip daddr 127.0.0.1 tcp dport @front_ports accept\n        ' + gh_drop,
    1,
)

# 3. Add bailey_uids rules and loopback port wall directly before `oifname "lo" accept`.
bailey_block = (
    "# Bailey per-user accounts: keep's two IPv4 loopback ports only.\n"
    "        meta skuid @bailey_uids ip daddr 127.0.0.1 tcp dport { 8081, 8082 } accept\n"
    "        meta skuid @bailey_uids counter drop\n"
    "        # Only gh-front may connect to Bailey loopback ports (18001-18099 ST, 19001-19099 SPM).\n"
    '        ip daddr 127.0.0.1 tcp dport { 18001-18099, 19001-19099 } meta skuid != "gh-front" counter drop\n\n        '
)
out = out.replace(lo_accept, bailey_block + lo_accept, 1)

# 4. Append include after the closing brace of table inet egress.
include_line = 'include "/etc/nftables/egress.bailey.nft"'
if include_line not in out:
    out = out.rstrip() + "\n\n" + include_line + "\n"

dst.write_text(out, encoding="utf-8")
PYEOF
}

case "${MODE}" in
  apply)
    require_root_or_test

    # Hard prerequisites: G1 live (gh-front account + anchor in egress.nft).
    if [[ "$(id -u)" -eq 0 ]]; then
      getent passwd gh-front >/dev/null 2>&1 || {
        echo "error: prerequisite G1 not live (gh-front account missing)" >&2
        exit 1
      }
    fi
    [[ -f "${NFT}" ]] || { echo "error: missing ${NFT}" >&2; exit 1; }

    install -d -m 0700 "${BK}"
    [[ -f "${BK}/egress.nft" ]] || cp -a "${NFT}" "${BK}/egress.nft"
    if [[ "$(id -u)" -eq 0 ]]; then
      cp -a "${HERE}/b1_build.sh" "${ROOT_PREFIX}/root/b1_build.sh"
      chmod 0700 "${ROOT_PREFIX}/root/b1_build.sh"
    fi

    # Install B1 binaries, shared templates/helpers, and initial empty state files.
    install -d -m 0755 \
      "$(dirname "${INST_BIN}")" \
      "$(dirname "${CHECK_EGRESS}")" \
      "${SHARE_DIR}" \
      "$(dirname "${INSTANCES_JSON}")" \
      "$(dirname "${NFT_BAILEY}")"
    install -d -m 0700 "$(dirname "${LOG_FILE}")"

    install -m 0755 "${HERE}/inst" "${INST_BIN}"
    install -m 0755 "${HERE}/check-egress.sh" "${CHECK_EGRESS}"
    install -m 0755 "${HERE}/postgres-init-role.sh" "${SHARE_DIR}/postgres-init-role.sh"
    install -m 0644 "${HERE}/st-config.yaml" "${SHARE_DIR}/st-config.yaml"
    install -m 0644 "${HERE}/uds-relay.py" "${SHARE_DIR}/uds-relay.py"

    if [[ ! -f "${INSTANCES_JSON}" ]]; then
      printf '{"instances": []}\n' > "${INSTANCES_JSON}"
      chmod 0644 "${INSTANCES_JSON}"
    fi
    if [[ ! -f "${NFT_BAILEY}" ]]; then
      install -m 0644 "${HERE}/egress.bailey.nft" "${NFT_BAILEY}"
    fi
    if [[ ! -f "${LOG_FILE}" ]]; then
      install -m 0600 /dev/null "${LOG_FILE}"
    fi

    if [[ "$(id -u)" -eq 0 ]]; then
      chown root:root "${INST_BIN}" "${CHECK_EGRESS}" \
        "${SHARE_DIR}/postgres-init-role.sh" "${SHARE_DIR}/st-config.yaml" "${SHARE_DIR}/uds-relay.py" \
        "${INSTANCES_JSON}" "${NFT_BAILEY}" "${LOG_FILE}"
      if command -v semanage >/dev/null 2>&1 && command -v restorecon >/dev/null 2>&1; then
        existing_share="$(semanage fcontext -l -C | awk -v p="${SHARE_DIR}(/.*)?" '$1 == p {print $NF; exit}')"
        if [[ -z "${existing_share}" ]]; then
          semanage fcontext -a -t container_ro_file_t "${SHARE_DIR}(/.*)?"
        elif [[ "${existing_share}" != *":container_ro_file_t:"* ]]; then
          semanage fcontext -m -t container_ro_file_t "${SHARE_DIR}(/.*)?"
        fi
        restorecon -RF "${SHARE_DIR}" "${INST_BIN}" "${CHECK_EGRESS}" "${INSTANCES_JSON}" "${NFT_BAILEY}" "${LOG_FILE}"
      fi
    fi

    # Build and validate patched egress.nft candidate with nft -c -f before replacing live file.
    TMP_CAND="$(mktemp)"
    trap 'rm -f "${TMP_CAND}"' EXIT
    patch_egress_candidate "${NFT}" "${TMP_CAND}"
    nft -c -f "${TMP_CAND}"

    # Arm 5-minute dead-man's switch (identical to h1_build.sh) before replacing live egress.nft.
    if [[ "$(id -u)" -eq 0 ]]; then
      systemd-run --quiet --on-active=5m --unit=b1-deadman /bin/bash /root/b1_build.sh rollback
    else
      systemd-run --quiet --on-active=5m --unit=b1-deadman /bin/bash "${HERE}/b1_build.sh" rollback
    fi

    install -m 0644 "${TMP_CAND}" "${NFT}"
    restart_active_bailey_and_stack
    echo "APPLIED. Open a NEW ssh session, verify checks, then run: sudo bash /root/b1_build.sh cancel"
    ;;

  cancel)
    require_root_or_test
    systemctl stop b1-deadman.timer 2>/dev/null || true
    echo "b1 dead-man's switch cancelled; B1 kept"
    ;;

  check)
    require_root_or_test
    [[ -x "${INST_BIN}" ]] || { echo "FAIL: missing executable ${INST_BIN}" >&2; exit 1; }
    [[ -x "${CHECK_EGRESS}" ]] || { echo "FAIL: missing executable ${CHECK_EGRESS}" >&2; exit 1; }
    [[ -x "${SHARE_DIR}/postgres-init-role.sh" ]] || { echo "FAIL: postgres-init-role.sh must be 0755" >&2; exit 1; }
    [[ -f "${SHARE_DIR}/st-config.yaml" ]] || { echo "FAIL: missing st-config.yaml" >&2; exit 1; }
    [[ -f "${SHARE_DIR}/uds-relay.py" ]] || { echo "FAIL: missing uds-relay.py" >&2; exit 1; }
    [[ -f "${NFT_BAILEY}" ]] || { echo "FAIL: missing ${NFT_BAILEY}" >&2; exit 1; }
    nft -c -f "${NFT}"
    nft -nn list set inet egress bailey_uids >/dev/null
    nft -nn list set inet egress front_ports >/dev/null
    "${INST_BIN}" check
    echo "PASS: b1 host install verified"
    ;;

  rollback)
    require_root_or_test
    if [[ -f "${BK}/egress.nft" ]]; then
      cp -a "${BK}/egress.nft" "${NFT}"
    fi
    restart_active_bailey_and_stack
    systemctl stop b1-deadman.timer 2>/dev/null || true
    echo "b1 rollback complete"
    ;;

  *)
    echo "usage: $0 apply|cancel|check|rollback" >&2
    exit 2
    ;;
esac

