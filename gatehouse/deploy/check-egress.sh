#!/usr/bin/env bash
# Root-owned ExecStartPre=+ check for Gatehouse units (finding 1).
# Refuses to start the service unless `table inet egress` is loaded and holds at least one rule
# matching the service account's skuid.
set -euo pipefail

[[ $# == 1 ]] || { echo "[gatehouse] usage: check-egress.sh ACCOUNT" >&2; exit 64; }
account="$1"
case "$account" in
    gh-home|gh-front|gh-watcher) ;;
    *) echo "[gatehouse] unknown account" >&2; exit 64 ;;
esac

uid="$(id -u -- "$account")" || { echo "[gatehouse] account missing" >&2; exit 1; }
rules="$(nft list table inet egress 2>/dev/null)" || {
    echo "[gatehouse] table inet egress is not loaded" >&2
    exit 1
}

if ! grep -Eq "meta skuid (\"${account}\"|${uid})([[:space:]]|$)" <<<"$rules"; then
    echo "[gatehouse] no egress rule for ${account} (uid ${uid}) in table inet egress" >&2
    exit 1
fi

