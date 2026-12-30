#!/usr/bin/bash
# Rehearsal VM, host step (root route on aiserver).
#
# Installs the two packages the rehearsal VM needs (qemu-kvm-core, qemu-img) and nothing else: no
# libvirt, no bridge, no daemon, no firewall or port change. The VM itself runs as osmon through
# aiserver/rehearsal/rehearsal-vm, with passt user-mode networking (SSH on 127.0.0.1:2222 only).
#
# Usage (as root, from the copy in /root/run/, after checking its SHA-256):
#   rehearsal_host_setup.sh apply     install the packages; record what this script installed
#   rehearsal_host_setup.sh check     report package versions, /dev/kvm access, and that nothing listens or runs
#   rehearsal_host_setup.sh rollback  remove only the packages this script installed
set -euo pipefail
umask 077

readonly PKGS=(qemu-kvm-core qemu-img)
readonly STATE_DIR=/var/lib/gs-rehearsal
readonly INSTALLED_LIST="${STATE_DIR}/installed-by-setup.list"

die() { echo "rehearsal_host_setup: $*" >&2; exit 1; }
[[ "$(id -u)" -eq 0 ]] || die "run as root (root route)"
[[ -e /etc/fedora-release ]] || die "Fedora only"

cmd_apply() {
    install -d -o root -g root -m 0700 "$STATE_DIR"
    local missing=()
    for p in "${PKGS[@]}"; do rpm -q "$p" >/dev/null 2>&1 || missing+=("$p"); done
    if [[ ${#missing[@]} -eq 0 ]]; then
        echo "apply: all packages already present; nothing installed"
    else
        dnf install -y --setopt=install_weak_deps=False "${missing[@]}"
        # Record only what this run installed, so rollback never removes packages that were already here.
        printf '%s\n' "${missing[@]}" >>"$INSTALLED_LIST"
        sort -u -o "$INSTALLED_LIST" "$INSTALLED_LIST"
        echo "apply: installed ${missing[*]}"
    fi
    cmd_check
}

cmd_check() {
    local ok=1
    for p in "${PKGS[@]}"; do
        if rpm -q "$p" >/dev/null 2>&1; then echo "check: $(rpm -q "$p")"; else echo "check: MISSING $p"; ok=0; fi
    done
    if [[ -c /dev/kvm ]] && [[ "$(stat -c %a /dev/kvm)" == 666 ]]; then
        echo "check: /dev/kvm usable by unprivileged users (0666)"
    else
        echo "check: /dev/kvm missing or not 0666 (the VM runs as osmon and needs it)"; ok=0
    fi
    local bin=""
    for b in /usr/bin/qemu-kvm /usr/bin/qemu-system-x86_64 /usr/libexec/qemu-kvm; do
        [[ -x "$b" ]] && { bin="$b"; break; }
    done
    if [[ -n "$bin" ]]; then echo "check: emulator $bin"; else echo "check: no qemu emulator binary found"; ok=0; fi
    # These packages must add no services and no listeners.
    if systemctl list-unit-files --no-legend 'libvirt*' 'virtqemud*' 2>/dev/null | grep -q .; then
        echo "check: WARNING libvirt units are present (not installed by this script)"
    fi
    if ss -Htlnp 2>/dev/null | grep -q -E 'qemu|passt'; then
        echo "check: a qemu/passt listener exists (expected only while a rehearsal VM runs, on 127.0.0.1:2222)"
    fi
    [[ "$ok" -eq 1 ]] && echo "check: OK" || { echo "check: FAILED"; return 1; }
}

cmd_rollback() {
    if [[ ! -s "$INSTALLED_LIST" ]]; then
        echo "rollback: this script installed nothing; nothing to remove"
        return 0
    fi
    mapfile -t pkgs <"$INSTALLED_LIST"
    dnf remove -y "${pkgs[@]}"
    rm -f -- "$INSTALLED_LIST"
    echo "rollback: removed ${pkgs[*]}"
}

case "${1:-}" in
    apply) cmd_apply ;;
    check) cmd_check ;;
    rollback) cmd_rollback ;;
    *) echo "usage: $0 apply|check|rollback" >&2; exit 64 ;;
esac
