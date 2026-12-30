#!/usr/bin/env bash
# Root-owned ExecStartPre=+ check for Gatehouse units (finding 1).
# Refuses to start the service unless `table inet egress` is loaded and holds an unconditional
# `meta skuid <account> [counter ...] drop` rule for the service account.
set -euo pipefail

[[ $# == 1 ]] || { echo "[gatehouse] usage: check-egress.sh ACCOUNT" >&2; exit 64; }
account="$1"
case "$account" in
    gh-home|gh-front) ;;
    *) echo "[gatehouse] unknown account" >&2; exit 64 ;;
esac

uid="$(id -u -- "$account")" || { echo "[gatehouse] account missing" >&2; exit 1; }
rules="$(nft list table inet egress 2>/dev/null)" || {
    echo "[gatehouse] table inet egress is not loaded" >&2
    exit 1
}

if ! grep -Eq "^[[:space:]]*meta skuid (\"${account}\"|${uid})([[:space:]]+counter([[:space:]]+packets[[:space:]]+[0-9]+[[:space:]]+bytes[[:space:]]+[0-9]+)?)?[[:space:]]+drop([[:space:]]|$)" <<<"$rules"; then
    echo "[gatehouse] no unconditional egress drop rule for ${account} (uid ${uid}) in table inet egress" >&2
    exit 1
fi

