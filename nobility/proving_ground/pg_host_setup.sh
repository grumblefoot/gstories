#!/usr/bin/bash
# Proving Ground, host step (root route on aiserver). Version 0.3.
#
# Sets up a disposable rehearsal VM that runs as its own system account in its own unit, fenced off
# from the tailnet and the LAN by the unit's address rules (systemd ignores those rules in user units,
# which is why this is a system unit). Installs:
#   - packages qemu-kvm-core and qemu-img (no libvirt, no bridge, no daemon);
#   - the gs-proving account (no login) and /var/lib/proving-ground (2770 gs-proving:gs-proving);
#   - /usr/local/libexec/proving-ground/run and /etc/systemd/system/proving-ground.service (not enabled);
#   - /etc/polkit-1/rules.d/50-proving-ground.rules: osmon may start/stop/restart that unit, nothing else;
#   - osmon added to the gs-proving group (for the disk files; takes effect at osmon's next login).
# No firewall change and no port: the VM's only listener is SSH on 127.0.0.1:2222, owned by the unit.
#
# Usage (as root, from the copy of this folder in /root/run/proving_ground/, after checking its SHA-256s):
#   pg_host_setup.sh apply | check | rollback
set -euo pipefail
umask 022

readonly PKGS=(qemu-kvm-core qemu-img)
readonly NEEDED_TOOLS=(passt mkfs.vfat mcopy gpg gpgv python3)
readonly ACCT=gs-proving OPERATOR=osmon
readonly BASE=/var/lib/proving-ground
readonly STATE_DIR=/var/lib/proving-ground-setup
readonly INSTALLED_LIST="$STATE_DIR/packages-installed-by-setup.list"
readonly MARK_ACCT="$STATE_DIR/account-created" MARK_GROUP="$STATE_DIR/operator-added-to-group"
readonly RUN_DST=/usr/local/libexec/proving-ground/run
readonly UNIT_DST=/etc/systemd/system/proving-ground.service
readonly RULE_DST=/etc/polkit-1/rules.d/50-proving-ground.rules
SRC_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
readonly SRC_DIR

die() { echo "pg_host_setup: $*" >&2; exit 1; }
[[ "$(id -u)" -eq 0 ]] || die "run as root (root route)"
[[ -e /etc/fedora-release ]] || die "Fedora only"

src() {
    local f="$SRC_DIR/$1"
    [[ -f "$f" && ! -L "$f" ]] || die "missing or symlinked source file: $f"
    [[ "$(stat -c %u "$f")" -eq 0 ]] || die "$f must be root-owned (copy the folder to /root/run first)"
    echo "$f"
}

cmd_apply() {
    install -d -o root -g root -m 0700 "$STATE_DIR"
    for t in "${NEEDED_TOOLS[@]}"; do command -v "$t" >/dev/null || die "required tool missing: $t"; done
    local run unit rule
    run="$(src proving-ground-run)"; unit="$(src proving-ground.service)"; rule="$(src 50-proving-ground.rules)"

    local missing=()
    for p in "${PKGS[@]}"; do rpm -q "$p" >/dev/null 2>&1 || missing+=("$p"); done
    if [[ ${#missing[@]} -gt 0 ]]; then
        dnf install -y --setopt=install_weak_deps=False "${missing[@]}"
        printf '%s\n' "${missing[@]}" >>"$INSTALLED_LIST"
        sort -u -o "$INSTALLED_LIST" "$INSTALLED_LIST"
    fi

    if ! getent passwd "$ACCT" >/dev/null; then
        useradd --system --user-group --home-dir "$BASE" --no-create-home --shell /usr/sbin/nologin "$ACCT"
        touch "$MARK_ACCT"
    fi
    install -d -o "$ACCT" -g "$ACCT" -m 2770 "$BASE"
    if ! id -nG "$OPERATOR" | tr ' ' '\n' | grep -qx "$ACCT"; then
        usermod -aG "$ACCT" "$OPERATOR"
        touch "$MARK_GROUP"
    fi

    install -d -o root -g root -m 0755 "$(dirname "$RUN_DST")"
    install -o root -g root -m 0755 "$run" "$RUN_DST"
    install -o root -g root -m 0644 "$unit" "$UNIT_DST"
    install -o root -g root -m 0644 "$rule" "$RULE_DST"
    restorecon -RF "$(dirname "$RUN_DST")" "$UNIT_DST" "$RULE_DST" "$BASE" || echo "apply: warning: restorecon failed" >&2
    systemctl daemon-reload
    echo "apply: done (osmon must log out and in once for the group to apply)"
    cmd_check
}

cmd_check() {
    local ok=1
    for p in "${PKGS[@]}"; do
        rpm -q "$p" >/dev/null 2>&1 && echo "check: $(rpm -q "$p")" || { echo "check: MISSING $p"; ok=0; }
    done
    [[ -c /dev/kvm && "$(stat -c %a /dev/kvm)" == 666 ]] && echo "check: /dev/kvm 0666" || { echo "check: /dev/kvm missing or not 0666"; ok=0; }
    getent passwd "$ACCT" >/dev/null && echo "check: account $ACCT exists" || { echo "check: no account $ACCT"; ok=0; }
    [[ "$(stat -c '%a %U %G' "$BASE" 2>/dev/null)" == "2770 $ACCT $ACCT" ]] && echo "check: $BASE 2770" || { echo "check: $BASE wrong mode/owner"; ok=0; }
    id -nG "$OPERATOR" | tr ' ' '\n' | grep -qx "$ACCT" && echo "check: $OPERATOR in $ACCT group" || { echo "check: $OPERATOR not in group"; ok=0; }
    local f mode srcname
    for pair in "$RUN_DST:755:proving-ground-run" "$UNIT_DST:644:proving-ground.service" "$RULE_DST:644:50-proving-ground.rules"; do
        IFS=':' read -r f mode srcname <<<"$pair"
        if [[ -f "$f" && "$(stat -c '%a %U %G' "$f")" == "$mode root root" ]]; then
            if [[ -f "$SRC_DIR/$srcname" ]] && ! cmp -s "$SRC_DIR/$srcname" "$f"; then
                echo "check: $f DIFFERS from $SRC_DIR/$srcname"; ok=0
            else
                echo "check: $f ($mode) $(sha256sum "$f" | cut -c1-16)…"
            fi
        else
            echo "check: missing or wrong mode/owner: $f"; ok=0
        fi
    done
    local deny
    deny="$(systemctl show -p IPAddressDeny --value proving-ground.service 2>/dev/null || true)"
    if grep -q '100.64.0.0/10' <<<"$deny" && grep -q '::/0' <<<"$deny"; then
        echo "check: unit address rules loaded"
    else
        echo "check: unit address rules NOT loaded"; ok=0
    fi
    [[ "$(systemctl is-enabled proving-ground.service 2>/dev/null || true)" != enabled ]] \
        && echo "check: unit not enabled at boot" || { echo "check: unit is enabled at boot (it shouldn't be)"; ok=0; }
    [[ "$ok" -eq 1 ]] && echo "check: OK" || { echo "check: FAILED"; return 1; }
}

cmd_rollback() {
    local rc=0
    systemctl stop proving-ground.service 2>/dev/null || true
    if [[ "$(systemctl is-active proving-ground.service 2>/dev/null || true)" =~ ^(active|activating|deactivating|reloading)$ ]]; then
        die "proving-ground.service is still running; stop it before rollback"
    fi
    rm -f -- "$UNIT_DST" "$RULE_DST" "$RUN_DST"
    rmdir --ignore-fail-on-non-empty "$(dirname "$RUN_DST")" 2>/dev/null || true
    systemctl daemon-reload
    if [[ -e "$MARK_GROUP" ]]; then
        if id -nG "$OPERATOR" 2>/dev/null | tr ' ' '\n' | grep -qx "$ACCT"; then
            gpasswd -d "$OPERATOR" "$ACCT" >/dev/null || { echo "rollback: warning: failed to remove $OPERATOR from $ACCT" >&2; rc=1; }
        fi
        if ! id -nG "$OPERATOR" 2>/dev/null | tr ' ' '\n' | grep -qx "$ACCT"; then
            rm -f -- "$MARK_GROUP"
        fi
    fi
    if [[ -e "$MARK_ACCT" ]]; then
        rm -rf -- "$BASE"
        if getent passwd "$ACCT" >/dev/null; then
            userdel "$ACCT" || { echo "rollback: warning: userdel $ACCT failed" >&2; rc=1; }
        fi
        if ! getent passwd "$ACCT" >/dev/null; then
            rm -f -- "$MARK_ACCT"
        fi
    fi
    if [[ -s "$INSTALLED_LIST" ]]; then
        mapfile -t pkgs <"$INSTALLED_LIST"
        local to_remove=() p
        for p in "${pkgs[@]}"; do rpm -q "$p" >/dev/null 2>&1 && to_remove+=("$p"); done
        if [[ ${#to_remove[@]} -gt 0 ]]; then dnf remove "${to_remove[@]}" || rc=1; fi
        local still=()
        for p in "${pkgs[@]}"; do rpm -q "$p" >/dev/null 2>&1 && still+=("$p"); done
        if [[ ${#still[@]} -eq 0 ]]; then
            rm -f -- "$INSTALLED_LIST"
        else
            printf '%s\n' "${still[@]}" >"$INSTALLED_LIST"
            echo "rollback: warning: packages still installed: ${still[*]}" >&2
            rc=1
        fi
    fi
    rmdir "$STATE_DIR" 2>/dev/null || true
    if [[ "$rc" -eq 0 ]]; then
        echo "rollback: done (removed only what apply created)"
    else
        echo "rollback: incomplete (see warnings above)" >&2
        return "$rc"
    fi
}

case "${1:-}" in
    apply) cmd_apply ;;
    check) cmd_check ;;
    rollback) cmd_rollback ;;
    *) echo "usage: $0 apply|check|rollback" >&2; exit 64 ;;
esac
