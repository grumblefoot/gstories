#!/usr/bin/bash
# gstories royal succession Increment A1 installer (aiserver, root route).
#
# Installs gs-appoint to /usr/local/sbin/gs-appoint (root:root 0755, bin_t) and
# creates /etc/gstories and /etc/gstories/appointments.d (root:root 0755, etc_t).
# Does NOT write /etc/gstories/appointments (the owner does that via gs-appoint).
#
# Usage (as root, from the root-owned copy in /root/run/succession/):
#   bash gs_appoint_install.sh apply | check | rollback
set -euo pipefail
umask 022
export PATH="/usr/sbin:/usr/bin"
export LC_ALL="C"

SRC_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
SBIN_DIR="/usr/local/sbin"
BIN_DST="/usr/local/sbin/gs-appoint"
BASE_DIR="/etc/gstories"
HISTORY_DIR="/etc/gstories/appointments.d"
APPOINTMENTS_FILE="/etc/gstories/appointments"
LOCK_FILE="/etc/gstories/.appointments.lock"
EXPECTED_UID=0
EXPECTED_GID=0

PYTHON_BIN="/usr/bin/python3"
INSTALL_BIN="/usr/bin/install"
STAT_BIN="/usr/bin/stat"
CMP_BIN="/usr/bin/cmp"
SHA256_BIN="/usr/bin/sha256sum"
REALPATH_BIN="/usr/bin/realpath"
TIMEOUT_BIN="/usr/bin/timeout"
FLOCK_BIN="/usr/bin/flock"
RESTORECON_BIN="/usr/sbin/restorecon"
MATCHPATHCON_BIN="/usr/sbin/matchpathcon"

die() {
    echo "gs_appoint_install: ERROR: $*" >&2
    exit 1
}

require_root() {
    [[ "$(id -u)" -eq "$EXPECTED_UID" ]] || die "run as root (root route)"
}

require_tools() {
    local t
    for t in "$PYTHON_BIN" "$INSTALL_BIN" "$STAT_BIN" "$CMP_BIN" "$SHA256_BIN" \
             "$REALPATH_BIN" "$TIMEOUT_BIN" "$FLOCK_BIN" "$RESTORECON_BIN" "$MATCHPATHCON_BIN"; do
        [[ -x "$t" ]] || die "required tool missing or not executable: $t"
    done
}

verify_root_source() {
    local src="${SRC_DIR}/gs-appoint"
    local self="${SRC_DIR}/gs_appoint_install.sh"
    [[ -d "$SRC_DIR" && ! -L "$SRC_DIR" ]] || die "source directory missing or symlink: $SRC_DIR"
    [[ "$("$STAT_BIN" -c '%u:%g' -- "$SRC_DIR")" == "${EXPECTED_UID}:${EXPECTED_GID}" ]] \
        || die "$SRC_DIR must be root-owned (copy folder to /root/run/succession first)"
    [[ -f "$self" && ! -L "$self" ]] || die "installer missing or symlink: $self"
    [[ "$("$STAT_BIN" -c '%u:%g' -- "$self")" == "${EXPECTED_UID}:${EXPECTED_GID}" ]] \
        || die "$self must be root-owned (copy folder to /root/run/succession first)"
    [[ -f "$src" && ! -L "$src" ]] || die "source file missing or symlink: $src"
    [[ "$("$STAT_BIN" -c '%u:%g' -- "$src")" == "${EXPECTED_UID}:${EXPECTED_GID}" ]] \
        || die "$src must be root-owned (copy folder to /root/run/succession first)"
    "$TIMEOUT_BIN" 5 "$PYTHON_BIN" -IB -c '
import ast, pathlib, sys
raw = pathlib.Path(sys.argv[1]).read_bytes()
if len(raw) > 131072:
    raise SystemExit("source file exceeds 131072 bytes")
ast.parse(raw.decode("utf-8"), filename=sys.argv[1])
' "$src" || die "syntax check failed on $src"
}

verify_sbin_target_policy() {
    [[ -d "$SBIN_DIR" ]] || die "$SBIN_DIR directory does not exist"
    if [[ -L "$SBIN_DIR" ]]; then
        [[ "$("$STAT_BIN" -c '%u:%g' -- "$SBIN_DIR")" == "${EXPECTED_UID}:${EXPECTED_GID}" ]] \
            || die "symlink $SBIN_DIR is not owned by ${EXPECTED_UID}:${EXPECTED_GID}"
    fi
    local resolved_sbin
    resolved_sbin="$("$REALPATH_BIN" -e -- "$SBIN_DIR")" || die "cannot resolve $SBIN_DIR"
    [[ -d "$resolved_sbin" && ! -L "$resolved_sbin" ]] || die "resolved $resolved_sbin is not a real directory"
    [[ "$("$STAT_BIN" -c '%u:%g %a' -- "$resolved_sbin")" == "${EXPECTED_UID}:${EXPECTED_GID} 755" ]] \
        || die "resolved $resolved_sbin must be ${EXPECTED_UID}:${EXPECTED_GID} 755"

    local ctx_sbin ctx_real resolved_dst
    resolved_dst="${resolved_sbin}/gs-appoint"
    ctx_sbin="$("$TIMEOUT_BIN" 5 "$MATCHPATHCON_BIN" -n -- "$BIN_DST")" \
        || die "matchpathcon failed on $BIN_DST"
    ctx_real="$("$TIMEOUT_BIN" 5 "$MATCHPATHCON_BIN" -n -- "$resolved_dst")" \
        || die "matchpathcon failed on $resolved_dst"
    [[ "$ctx_sbin" == *:bin_t:* ]] || die "$BIN_DST policy context is $ctx_sbin, expected bin_t"
    [[ "$ctx_real" == *:bin_t:* ]] || die "$resolved_dst policy context is $ctx_real, expected bin_t"
}

cmd_apply() {
    require_root
    require_tools
    verify_root_source
    verify_sbin_target_policy

    local src="${SRC_DIR}/gs-appoint"
    [[ ! -L "$BASE_DIR" ]] || die "$BASE_DIR is a symlink; refusing"
    [[ ! -L "$HISTORY_DIR" ]] || die "$HISTORY_DIR is a symlink; refusing"
    [[ ! -L "$LOCK_FILE" ]] || die "$LOCK_FILE is a symlink; refusing"
    [[ ! -L "$BIN_DST" ]] || die "$BIN_DST is a symlink; refusing"

    local resolved_sbin tmp_bin
    resolved_sbin="$("$REALPATH_BIN" -e -- "$SBIN_DIR")"
    tmp_bin="${resolved_sbin}/.gs-appoint.tmp.$$"

    cleanup_apply_tmp() {
        rm -f -- "${tmp_bin:-}"
    }
    trap cleanup_apply_tmp EXIT ERR INT TERM HUP PIPE

    "$INSTALL_BIN" -d -o "$EXPECTED_UID" -g "$EXPECTED_GID" -m 0755 -- "$BASE_DIR"
    "$INSTALL_BIN" -d -o "$EXPECTED_UID" -g "$EXPECTED_GID" -m 0755 -- "$HISTORY_DIR"
    if [[ ! -e "$LOCK_FILE" ]]; then
        "$INSTALL_BIN" -o "$EXPECTED_UID" -g "$EXPECTED_GID" -m 0600 /dev/null "$LOCK_FILE"
    else
        [[ -f "$LOCK_FILE" ]] || die "$LOCK_FILE exists and is not a regular file"
        chmod 0600 -- "$LOCK_FILE"
        chown "${EXPECTED_UID}:${EXPECTED_GID}" -- "$LOCK_FILE"
    fi
    "$TIMEOUT_BIN" 5 "$RESTORECON_BIN" -F -- "$BASE_DIR" "$HISTORY_DIR" "$LOCK_FILE"

    "$INSTALL_BIN" -o "$EXPECTED_UID" -g "$EXPECTED_GID" -m 0755 -- "$src" "$tmp_bin"
    "$TIMEOUT_BIN" 5 "$RESTORECON_BIN" -F -- "$tmp_bin"
    mv -f -- "$tmp_bin" "$BIN_DST"
    "$TIMEOUT_BIN" 5 "$RESTORECON_BIN" -F -- "$BIN_DST"

    trap - EXIT ERR INT TERM HUP PIPE
    echo "gs_appoint_install: apply finished; running check"
    cmd_check
}

cmd_check() {
    require_root
    require_tools

    local pass=0
    local fail=0
    _pass() { pass=$((pass + 1)); echo "[PASS] $*"; }
    _fail() { fail=$((fail + 1)); echo "[FAIL] $*" >&2; }

    # 1. /usr/local/sbin directory (or Fedora symlink to /usr/local/bin) ownership & mode.
    local resolved_sbin=""
    if [[ -d "$SBIN_DIR" ]]; then
        local sbin_link_ok=1
        if [[ -L "$SBIN_DIR" ]] && [[ "$("$STAT_BIN" -c '%u:%g' -- "$SBIN_DIR")" != "${EXPECTED_UID}:${EXPECTED_GID}" ]]; then
            sbin_link_ok=0
        fi
        resolved_sbin="$("$REALPATH_BIN" -e -- "$SBIN_DIR" 2>/dev/null || true)"
        if [[ "$sbin_link_ok" -eq 1 && -n "$resolved_sbin" && -d "$resolved_sbin" && ! -L "$resolved_sbin" ]] \
            && [[ "$("$STAT_BIN" -c '%u:%g %a' -- "$resolved_sbin")" == "${EXPECTED_UID}:${EXPECTED_GID} 755" ]]; then
            _pass "$SBIN_DIR -> $resolved_sbin (${EXPECTED_UID}:${EXPECTED_GID} 0755)"
        else
            _fail "$SBIN_DIR or resolved target $resolved_sbin has wrong owner/mode"
        fi
    else
        _fail "$SBIN_DIR does not exist"
    fi

    # 2. SELinux policy context on both /usr/local/sbin/gs-appoint and resolved path is bin_t.
    if [[ -n "$resolved_sbin" ]]; then
        local resolved_dst="${resolved_sbin}/gs-appoint"
        local ctx_sbin="" ctx_real=""
        ctx_sbin="$("$TIMEOUT_BIN" 5 "$MATCHPATHCON_BIN" -n -- "$BIN_DST" 2>/dev/null || true)"
        ctx_real="$("$TIMEOUT_BIN" 5 "$MATCHPATHCON_BIN" -n -- "$resolved_dst" 2>/dev/null || true)"
        if [[ "$ctx_sbin" == *:bin_t:* && "$ctx_real" == *:bin_t:* ]]; then
            _pass "matchpathcon policy bin_t on $BIN_DST ($ctx_sbin) and $resolved_dst ($ctx_real)"
        else
            _fail "matchpathcon expected bin_t: $BIN_DST=$ctx_sbin, $resolved_dst=$ctx_real"
        fi
    else
        _fail "cannot verify resolved matchpathcon because $SBIN_DIR did not resolve"
    fi

    # 3. Installed /usr/local/sbin/gs-appoint regular file, owner, mode.
    if [[ -f "$BIN_DST" && ! -L "$BIN_DST" ]] \
        && [[ "$("$STAT_BIN" -c '%u:%g %a' -- "$BIN_DST")" == "${EXPECTED_UID}:${EXPECTED_GID} 755" ]]; then
        _pass "$BIN_DST is regular file (${EXPECTED_UID}:${EXPECTED_GID} 0755)"
    else
        _fail "$BIN_DST missing, symlink, or wrong owner/mode"
    fi

    # 4. Byte-for-byte match and SHA-256 against staged source.
    local src="${SRC_DIR}/gs-appoint"
    if [[ -f "$src" && ! -L "$src" && -f "$BIN_DST" && ! -L "$BIN_DST" ]] \
        && "$TIMEOUT_BIN" 5 "$CMP_BIN" -s -- "$src" "$BIN_DST"; then
        local sha_line sha_val
        sha_line="$("$TIMEOUT_BIN" 5 "$SHA256_BIN" -- "$BIN_DST")"
        sha_val="${sha_line%% *}"
        _pass "$BIN_DST matches $src (sha256: $sha_val)"
    else
        _fail "$BIN_DST missing or differs from $src"
    fi

    # 5. Live SELinux context on installed binary.
    if [[ -f "$BIN_DST" && ! -L "$BIN_DST" ]] \
        && "$TIMEOUT_BIN" 5 "$MATCHPATHCON_BIN" -V -- "$BIN_DST" >/dev/null 2>&1; then
        _pass "$BIN_DST SELinux label verified ($("$STAT_BIN" -c '%C' -- "$BIN_DST"))"
    else
        _fail "$BIN_DST SELinux label mismatch"
    fi

    # 6. /etc/gstories directory owner & mode.
    if [[ -d "$BASE_DIR" && ! -L "$BASE_DIR" ]] \
        && [[ "$("$STAT_BIN" -c '%u:%g %a' -- "$BASE_DIR")" == "${EXPECTED_UID}:${EXPECTED_GID} 755" ]]; then
        _pass "$BASE_DIR is real directory (${EXPECTED_UID}:${EXPECTED_GID} 0755)"
    else
        _fail "$BASE_DIR missing, symlink, or wrong owner/mode"
    fi

    # 7. Live SELinux context on /etc/gstories.
    if [[ -d "$BASE_DIR" && ! -L "$BASE_DIR" ]] \
        && "$TIMEOUT_BIN" 5 "$MATCHPATHCON_BIN" -V -- "$BASE_DIR" >/dev/null 2>&1; then
        _pass "$BASE_DIR SELinux label verified ($("$STAT_BIN" -c '%C' -- "$BASE_DIR"))"
    else
        _fail "$BASE_DIR SELinux label mismatch"
    fi

    # 8. /etc/gstories/appointments.d directory owner & mode.
    if [[ -d "$HISTORY_DIR" && ! -L "$HISTORY_DIR" ]] \
        && [[ "$("$STAT_BIN" -c '%u:%g %a' -- "$HISTORY_DIR")" == "${EXPECTED_UID}:${EXPECTED_GID} 755" ]]; then
        _pass "$HISTORY_DIR is real directory (${EXPECTED_UID}:${EXPECTED_GID} 0755)"
    else
        _fail "$HISTORY_DIR missing, symlink, or wrong owner/mode"
    fi

    # 9. Live SELinux context on /etc/gstories/appointments.d.
    if [[ -d "$HISTORY_DIR" && ! -L "$HISTORY_DIR" ]] \
        && "$TIMEOUT_BIN" 5 "$MATCHPATHCON_BIN" -V -- "$HISTORY_DIR" >/dev/null 2>&1; then
        _pass "$HISTORY_DIR SELinux label verified ($("$STAT_BIN" -c '%C' -- "$HISTORY_DIR"))"
    else
        _fail "$HISTORY_DIR SELinux label mismatch"
    fi

    # 10. Executable smoke check (and appointments file check if already created).
    if [[ -f "$BIN_DST" && ! -L "$BIN_DST" ]] \
        && "$TIMEOUT_BIN" 5 "$BIN_DST" --help >/dev/null 2>&1; then
        local rc=0
        if [[ -e "$APPOINTMENTS_FILE" || -L "$APPOINTMENTS_FILE" ]]; then
            "$TIMEOUT_BIN" 5 "$BIN_DST" --check >/dev/null 2>&1 || rc=$?
            if [[ ("$rc" -eq 0 || "$rc" -eq 3) ]] \
                && "$TIMEOUT_BIN" 5 "$MATCHPATHCON_BIN" -V -- "$APPOINTMENTS_FILE" >/dev/null 2>&1; then
                _pass "$BIN_DST --check valid (exit $rc) and $APPOINTMENTS_FILE SELinux label verified"
            else
                _fail "$BIN_DST --check failed (exit $rc) or $APPOINTMENTS_FILE SELinux label mismatch"
            fi
        else
            "$TIMEOUT_BIN" 5 "$BIN_DST" --check >/dev/null 2>&1 || rc=$?
            if [[ "$rc" -eq 1 ]]; then
                _pass "$BIN_DST executable and reports absent $APPOINTMENTS_FILE cleanly (exit 1)"
            else
                _fail "$BIN_DST --check returned unexpected exit $rc when $APPOINTMENTS_FILE is absent"
            fi
        fi
    else
        _fail "$BIN_DST --help failed"
    fi

    local total=$((pass + fail))
    if [[ "$fail" -eq 0 ]]; then
        echo "RESULT: ALL PASS (${pass}/${total} checks)"
        return 0
    fi
    echo "RESULT: FAIL (${pass}/${total} checks passed, ${fail} failed)" >&2
    return 1
}

_check_no_appointments_or_die() {
    if [[ -e "$APPOINTMENTS_FILE" || -L "$APPOINTMENTS_FILE" ]]; then
        die "refusing rollback: $APPOINTMENTS_FILE exists"
    fi
    if [[ -L "$HISTORY_DIR" ]]; then
        die "refusing rollback: $HISTORY_DIR is a symlink"
    fi
    if [[ -d "$HISTORY_DIR" ]]; then
        local hist_entries=()
        local _old_nullglob _old_dotglob
        _old_nullglob="$(shopt -p nullglob || true)"
        _old_dotglob="$(shopt -p dotglob || true)"
        shopt -s nullglob dotglob
        hist_entries=("$HISTORY_DIR"/*)
        eval "$_old_nullglob"
        eval "$_old_dotglob"
        if [[ "${#hist_entries[@]}" -gt 0 ]]; then
            die "refusing rollback: $HISTORY_DIR is not empty (${#hist_entries[@]} entries)"
        fi
    fi
    if [[ -L "$BASE_DIR" ]]; then
        die "refusing rollback: $BASE_DIR is a symlink"
    fi
    if [[ -d "$BASE_DIR" ]]; then
        local base_entries=() e base_name
        local _old_nullglob _old_dotglob
        _old_nullglob="$(shopt -p nullglob || true)"
        _old_dotglob="$(shopt -p dotglob || true)"
        shopt -s nullglob dotglob
        base_entries=("$BASE_DIR"/*)
        eval "$_old_nullglob"
        eval "$_old_dotglob"
        for e in "${base_entries[@]}"; do
            base_name="${e##*/}"
            if [[ "$base_name" != "appointments.d" && "$base_name" != ".appointments.lock" ]]; then
                die "refusing rollback: unexpected entry in $BASE_DIR: $base_name"
            fi
        done
    fi
}

cmd_rollback() {
    require_root
    require_tools

    # Refuse rollback before touching anything if appointments or snapshots exist.
    _check_no_appointments_or_die

    local lock_fd=""
    if [[ -L "$LOCK_FILE" ]]; then
        die "refusing rollback: $LOCK_FILE is a symlink"
    fi
    if [[ -e "$LOCK_FILE" && ! -f "$LOCK_FILE" ]]; then
        die "refusing rollback: $LOCK_FILE is not a regular file"
    fi
    if [[ -d "$BASE_DIR" && ! -L "$BASE_DIR" ]]; then
        if [[ ! -e "$LOCK_FILE" ]]; then
            "$INSTALL_BIN" -o "$EXPECTED_UID" -g "$EXPECTED_GID" -m 0600 /dev/null "$LOCK_FILE"
        fi
        exec {lock_fd}<>"$LOCK_FILE"
        if ! "$FLOCK_BIN" -n "$lock_fd"; then
            exec {lock_fd}>&-
            die "refusing rollback: another process holds $LOCK_FILE"
        fi
        # Re-check under the lock in case a concurrent writer just created appointments.
        _check_no_appointments_or_die
    fi

    trap '' INT TERM HUP PIPE
    set +e

    local pass=0
    local fail=0
    _rpass() { pass=$((pass + 1)); echo "[PASS] $*"; }
    _rfail() { fail=$((fail + 1)); echo "[FAIL] $*" >&2; }

    if [[ -e "$BIN_DST" || -L "$BIN_DST" ]]; then
        if rm -f -- "$BIN_DST"; then
            _rpass "removed $BIN_DST"
        else
            _rfail "failed to remove $BIN_DST"
        fi
    else
        _rpass "$BIN_DST already absent"
    fi

    if [[ -d "$HISTORY_DIR" ]]; then
        if rmdir -- "$HISTORY_DIR"; then
            _rpass "removed empty $HISTORY_DIR"
        else
            _rfail "failed to rmdir $HISTORY_DIR"
        fi
    else
        _rpass "$HISTORY_DIR already absent"
    fi

    if [[ -f "$LOCK_FILE" ]]; then
        if rm -f -- "$LOCK_FILE"; then
            _rpass "removed $LOCK_FILE"
        else
            _rfail "failed to remove $LOCK_FILE"
        fi
    else
        _rpass "$LOCK_FILE already absent"
    fi

    if [[ -n "$lock_fd" ]]; then
        exec {lock_fd}>&-
    fi

    if [[ -d "$BASE_DIR" ]]; then
        if rmdir -- "$BASE_DIR"; then
            _rpass "removed empty $BASE_DIR"
        else
            _rfail "failed to rmdir $BASE_DIR"
        fi
    else
        _rpass "$BASE_DIR already absent"
    fi

    local total=$((pass + fail))
    if [[ "$fail" -eq 0 ]]; then
        echo "RESULT: ALL PASS (${pass}/${total} rollback steps)"
        return 0
    fi
    echo "RESULT: FAIL (${pass}/${total} rollback steps passed, ${fail} failed)" >&2
    return 1
}

main() {
    case "${1:-}" in
        apply)
            [[ "$#" -eq 1 ]] || die "usage: $0 apply|check|rollback"
            cmd_apply
            ;;
        check)
            [[ "$#" -eq 1 ]] || die "usage: $0 apply|check|rollback"
            cmd_check
            ;;
        rollback)
            [[ "$#" -eq 1 ]] || die "usage: $0 apply|check|rollback"
            cmd_rollback
            ;;
        *)
            echo "usage: $0 apply|check|rollback" >&2
            exit 2
            ;;
    esac
}

if [[ "${BASH_SOURCE[0]}" == "$0" ]]; then
    main "$@"
fi
