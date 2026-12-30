#!/usr/bin/env bash
# gstories, aiserver interim hardening (admin-seat review round 3, finding G1; rounds 2-3, ptrace).
# Run as root through the root route (copy to /root/run, hash, run). Holds no secrets.
#   bash gs_interim_harden.sh apply      # mask KDE Connect's uinput rule, ptrace_scope=1
#   bash gs_interim_harden.sh check      # show the current state, change nothing
#   bash gs_interim_harden.sh rollback   # undo both
set -euo pipefail
[[ "$(id -u)" -eq 0 ]] || { echo "run as root"; exit 1; }
MASK=/etc/udev/rules.d/40-kdeconnect-uinput.rules
SYSCTL=/etc/sysctl.d/60-gs-ptrace.conf
DESKTOP_USER=osmon

check() {
  echo "--- uinput rule mask: $( [[ -f $MASK && ! -s $MASK ]] && echo 'masked (empty file)' || echo 'NOT masked')"
  echo "--- /dev/uinput ACL:"; getfacl -p /dev/uinput 2>/dev/null | grep -E '^user:' || echo "  (no named user entries)"
  echo "--- ptrace_scope: $(sysctl -n kernel.yama.ptrace_scope)  (file: $( [[ -f $SYSCTL ]] && cat $SYSCTL || echo none))"
}

case "${1:-}" in
  apply)
    install -d -m 0755 /etc/udev/rules.d
    [[ -e $MASK && -s $MASK ]] && { echo "$MASK exists and is not empty; refusing"; exit 1; }
    : > "$MASK"; chmod 0644 "$MASK"; restorecon "$MASK"
    udevadm control --reload
    # Drop the ACL the old rule gave the desktop user now; the mask stops it coming back.
    setfacl -x "u:${DESKTOP_USER}" /dev/uinput 2>/dev/null || true
    printf '%s\n' "# gstories: processes can't attach to each other unless parent/child (admin-seat review)" \
      "kernel.yama.ptrace_scope = 1" > "$SYSCTL"
    chmod 0644 "$SYSCTL"; restorecon "$SYSCTL"
    sysctl -q -p "$SYSCTL"
    logger -t gs-harden "applied: uinput rule masked, ptrace_scope=1"
    check
    echo "--- done. A reboot (any time) confirms both survive: run 'check' after it." ;;
  check) check ;;
  rollback)
    rm -f "$MASK" "$SYSCTL"
    udevadm control --reload
    sysctl -q -w kernel.yama.ptrace_scope=0
    logger -t gs-harden "rolled back"
    check
    echo "--- rolled back. The desktop user's uinput ACL returns at the next login or reboot." ;;
  *) echo "usage: $0 apply|check|rollback"; exit 2 ;;
esac
