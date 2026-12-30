#!/usr/bin/env bash
# Plan E7b step G2, B1: fail-closed ExecStartPre=+ check for user@<uid>.service and `inst start`.
# Installed at /usr/local/libexec/bailey/check-egress.sh (root:root 0755).
#
# Verifies:
#   1. <uid> is a member of `inet egress bailey_uids`.
#   2. `inet egress output` contains the `@bailey_uids` drop rule BEFORE `oifname "lo" accept`.
set -euo pipefail

UID_ARG="${1:-}"
if [[ ! "${UID_ARG}" =~ ^[0-9]+$ ]] || [[ "${UID_ARG}" -eq 0 ]]; then
  echo "check-egress: invalid non-zero numeric uid required" >&2
  exit 2
fi

if ! command -v nft >/dev/null 2>&1; then
  echo "check-egress: nft not found" >&2
  exit 1
fi

# 1. Confirm uid is present in the live bailey_uids set.
if ! nft get element inet egress bailey_uids "{ ${UID_ARG} }" >/dev/null 2>&1; then
  echo "check-egress: uid ${UID_ARG} not present in inet egress bailey_uids" >&2
  exit 1
fi

# 2. Confirm the @bailey_uids drop rule exists strictly BEFORE `oifname "lo" accept`.
CHAIN_OUT="$(nft -nn list chain inet egress output)"
DROP_LINE="$(printf '%s\n' "${CHAIN_OUT}" | grep -nE 'meta skuid @bailey_uids counter packets [0-9]+ bytes [0-9]+ drop' | head -n1 | cut -d: -f1 || true)"
LO_LINE="$(printf '%s\n' "${CHAIN_OUT}" | grep -nE 'oifname "lo" accept' | head -n1 | cut -d: -f1 || true)"

if [[ -z "${DROP_LINE}" ]]; then
  echo "check-egress: missing @bailey_uids drop rule in inet egress output" >&2
  exit 1
fi
if [[ -z "${LO_LINE}" ]]; then
  echo "check-egress: missing oifname \"lo\" accept rule in inet egress output" >&2
  exit 1
fi
if [[ "${DROP_LINE}" -ge "${LO_LINE}" ]]; then
  echo "check-egress: @bailey_uids drop rule (line ${DROP_LINE}) is not before oifname \"lo\" accept (line ${LO_LINE})" >&2
  exit 1
fi

exit 0

