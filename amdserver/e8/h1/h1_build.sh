#!/usr/bin/env bash
# Plan E step 8, H1 build (owner's go 2026-12-28). Run on AMDServer as root, from this folder:
#   sudo bash h1_build.sh prep       # no network risk: gsmon, locks, masks, HTTPS-only repos, gs-update
#   sudo bash h1_build.sh apply      # 5-min dead-man's switch, then new rules (restarts the stack)
#   sudo bash h1_build.sh cancel     # after a NEW ssh session passes the checks: keep the change
#   sudo bash h1_build.sh rollback   # network part back to 7a (also what the dead-man's switch runs)
#   sudo bash h1_build.sh unprep     # undo prep (masks, locks, override, conncheck); gsmon stays
# Holds no addresses or secrets. Logs to /root/h1_build.log; backups in /root/h1-backup/.
set -euo pipefail
[[ "$(id -u)" -eq 0 ]] || { echo "run as root"; exit 1; }
HERE="$(cd "$(dirname "$0")" && pwd)"
LOG=/root/h1_build.log
exec > >(tee -a "${LOG}") 2>&1
echo "=== $(date -Is) h1_build.sh ${1:-}"

BK=/root/h1-backup
NFT=/etc/nftables/egress.nft
LOCAL=/etc/nftables/egress.local.nft
UNIT=/etc/systemd/system/egress-rules.service
TSDROP=/etc/systemd/system/tailscaled.service.d/20-egress.conf
CONNCHECK=/etc/NetworkManager/conf.d/91-gs-no-conncheck.conf
NMCON="Wired connection 1"
STACK=(llm-chat@hauhau.service llm-embed.service spm-engine.service spm-proxy.service sillytavern.service stfront.service)
LOCKS_FILE=/root/h1-backup/locks-added.txt

rollback_net() {
  echo "rollback: network part"
  [[ -f "${BK}/egress.nft" ]] && cp -a "${BK}/egress.nft" "${NFT}"
  [[ -f "${BK}/egress-rules.service" ]] && cp -a "${BK}/egress-rules.service" "${UNIT}"
  rm -f "${TSDROP}"
  nmcli connection modify "${NMCON}" ipv6.ignore-auto-dns no || true
  nmcli device reapply enp6s0 || true
  systemctl daemon-reload
  systemctl restart egress-rules.service || true
  systemctl start tailscaled.service || true
  systemctl start "${STACK[@]}" || true
  sudo -u spm XDG_RUNTIME_DIR="/run/user/$(id -u spm)" systemctl --user start spm-postgres.service || true
  systemctl stop h1-deadman.timer 2>/dev/null || true
  echo "rollback: done"
}

case "${1:-}" in
  prep)
    mkdir -p "${BK}"
    # gsmon: H2's monitoring account, created now so the rules can name it. No login yet.
    if ! getent passwd gsmon >/dev/null; then
      useradd --system --no-create-home --home-dir /var/lib/gsmon --shell /sbin/nologin gsmon
      usermod -p '*' gsmon
    fi
    install -d -o root -g gsmon -m 0750 /var/lib/gsmon
    # Locks: kernel already; add ROCm and tailscale (offline).
    mapfile -t ROCM < <(rpm -qa --qf '%{NAME}\n' | grep -E '^(rocm|hip|roc|hsa)' | sort -u)
    printf '%s\n' "${ROCM[@]}" tailscale > "${LOCKS_FILE}"
    dnf -C -q versionlock add "${ROCM[@]}" tailscale
    # Background downloads off; package plugin out of Cockpit.
    rpm -q cockpit-packagekit >/dev/null 2>&1 && dnf -C -y -q remove cockpit-packagekit
    systemctl disable --now dnf-makecache.timer fwupd-refresh.timer 2>/dev/null || true
    systemctl stop fwupd.service packagekit.service 2>/dev/null || true
    systemctl mask dnf-makecache.timer fwupd-refresh.timer fwupd.service packagekit.service
    # NetworkManager's connectivity check off.
    printf '[connectivity]\nenabled=false\n' > "${CONNCHECK}"; chmod 0644 "${CONNCHECK}"
    systemctl reload NetworkManager
    # HTTPS-only mirror lists for fedora and updates.
    dnf config-manager setopt \
      'fedora.metalink=https://mirrors.fedoraproject.org/metalink?repo=fedora-$releasever&arch=$basearch&protocol=https' \
      'updates.metalink=https://mirrors.fedoraproject.org/metalink?repo=updates-released-f$releasever&arch=$basearch&protocol=https'
    install -o root -g root -m 0755 "${HERE}/gs-update" /usr/local/sbin/gs-update
    echo "prep: done"
    ;;
  apply)
    mkdir -p "${BK}"
    [[ -f "${BK}/egress.nft" ]] || cp -a "${NFT}" "${BK}/egress.nft"
    [[ -f "${BK}/egress-rules.service" ]] || cp -a "${UNIT}" "${BK}/egress-rules.service"
    cp -a "${HERE}/h1_build.sh" /root/h1_build.sh
    # Router address, from NetworkManager's resolv.conf (H1a), into the untracked local file.
    R=$(awk '/^nameserver /{print $2; exit}' /etc/resolv.conf)
    [[ "${R}" =~ ^(10|192\.168|172\.(1[6-9]|2[0-9]|3[01]))\.[0-9]+\.[0-9]+$ ]] || { echo "router address not a private IPv4; stop"; exit 1; }
    printf 'define ROUTER4 = %s\n' "${R}" > "${LOCAL}"; chmod 0644 "${LOCAL}"
    # Check the new rules before anything is replaced.
    nft -c -f "${HERE}/egress.nft"
    echo "apply: new rules pass nft -c"
    systemd-run --quiet --on-active=5m --unit=h1-deadman /bin/bash /root/h1_build.sh rollback
    echo "apply: dead-man's switch set (rollback in 5 minutes unless cancelled)"
    install -m 0644 "${HERE}/egress.nft" "${NFT}"
    install -m 0644 "${HERE}/egress-rules.service" "${UNIT}"
    install -d -m 0755 "$(dirname "${TSDROP}")"
    install -m 0644 "${HERE}/tailscaled-20-egress.conf" "${TSDROP}"
    nmcli connection modify "${NMCON}" ipv6.ignore-auto-dns yes
    nmcli device reapply enp6s0
    systemctl daemon-reload
    systemctl restart egress-rules.service
    systemctl start tailscaled.service "${STACK[@]}" || true
    sleep 3
    echo "apply: tailscaled_cg: $(nft list set inet egress tailscaled_cg | grep -c elements) set(s) with elements"
    echo "APPLIED. From aiserver open a NEW ssh session, run the checks, then: sudo bash /root/h1_build.sh cancel"
    ;;
  cancel)
    systemctl stop h1-deadman.timer
    echo "dead-man's switch cancelled; H1 kept"
    ;;
  rollback)
    rollback_net
    ;;
  unprep)
    systemctl unmask dnf-makecache.timer fwupd-refresh.timer fwupd.service packagekit.service
    systemctl enable dnf-makecache.timer fwupd-refresh.timer || true
    rm -f "${CONNCHECK}"; systemctl reload NetworkManager
    [[ -f "${LOCKS_FILE}" ]] && xargs -a "${LOCKS_FILE}" dnf -C -q versionlock delete || true
    dnf config-manager unsetopt fedora.metalink updates.metalink || true
    echo "unprep: done (reinstall cockpit-packagekit by hand if wanted; gsmon kept)"
    ;;
  *)
    echo "usage: $0 prep|apply|cancel|rollback|unprep"; exit 1;;
esac
