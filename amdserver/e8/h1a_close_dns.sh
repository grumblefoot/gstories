#!/usr/bin/env bash
# Plan E step 8, H1a (owner's go 2026-12-28): close the DNS path out of AMDServer's service accounts.
#
# Today every account can resolve internet names through systemd-resolved's Unix socket (0666) and
# D-Bus, which nftables can't see, so a taken-over service account could send data out in DNS
# lookups. With systemd-resolved masked, nsswitch's `resolve [!UNAVAIL=return] dns` falls through to
# plain DNS: a lookup becomes an ordinary packet from the account that makes it, and 7a P1's
# per-account egress rules already drop it for llm, spm, st and stfront. Root and the admin account
# keep DNS until H1 proper.
#
# Run on AMDServer as root:
#   sudo bash h1a_close_dns.sh apply      # sets a 5-minute dead-man's switch, then makes the change
#   sudo bash h1a_close_dns.sh cancel     # after a NEW ssh session works: keep the change
#   sudo bash h1a_close_dns.sh rollback   # put systemd-resolved back
# Holds no addresses or secrets. Logs to /root/h1a_close_dns.log.

set -euo pipefail
[[ "$(id -u)" -eq 0 ]] || { echo "run as root"; exit 1; }

LOG=/root/h1a_close_dns.log
exec > >(tee -a "${LOG}") 2>&1
echo "=== $(date -Is) h1a_close_dns.sh ${1:-}"

NM_CONF=/etc/NetworkManager/conf.d/90-gs-dns.conf
UNITS=(systemd-resolved.service systemd-resolved-varlink.socket systemd-resolved-monitor.socket)
ROLLBACK=/root/h1a_rollback.sh

write_rollback() {
  cat > "${ROLLBACK}" <<'RB'
#!/usr/bin/env bash
# H1a rollback: systemd-resolved back, NetworkManager back to its default DNS handling.
set -u
echo "=== $(date -Is) h1a rollback" >> /root/h1a_close_dns.log
rm -f /etc/NetworkManager/conf.d/90-gs-dns.conf
systemctl unmask systemd-resolved.service systemd-resolved-varlink.socket systemd-resolved-monitor.socket
systemctl enable --now systemd-resolved-varlink.socket systemd-resolved-monitor.socket systemd-resolved.service
ln -sfn ../run/systemd/resolve/stub-resolv.conf /etc/resolv.conf
systemctl reload NetworkManager
systemctl stop h1a-deadman.timer 2>/dev/null || true
echo "rolled back" >> /root/h1a_close_dns.log
RB
  chmod 0700 "${ROLLBACK}"
}

case "${1:-}" in
  apply)
    write_rollback
    echo "resolv.conf was: $(readlink /etc/resolv.conf || echo '<regular file>')"
    systemd-run --quiet --on-active=5m --unit=h1a-deadman /bin/bash "${ROLLBACK}"
    echo "Dead-man's switch set: rollback in 5 minutes unless cancelled."

    printf '[main]\ndns=default\nrc-manager=file\n' > "${NM_CONF}"
    chmod 0644 "${NM_CONF}"
    systemctl disable --now "${UNITS[@]}"
    systemctl mask "${UNITS[@]}"
    rm -f /etc/resolv.conf
    systemctl reload NetworkManager
    for _ in $(seq 1 20); do
      [[ -f /etc/resolv.conf && ! -L /etc/resolv.conf ]] && grep -q '^nameserver ' /etc/resolv.conf && break
      sleep 0.5
    done
    if ! { [[ -f /etc/resolv.conf && ! -L /etc/resolv.conf ]] && grep -q '^nameserver ' /etc/resolv.conf; }; then
      echo "FAIL: NetworkManager did not write /etc/resolv.conf; rolling back now"
      bash "${ROLLBACK}"; exit 1
    fi
    echo "resolv.conf now: regular file, $(grep -c '^nameserver ' /etc/resolv.conf) nameserver line(s)"
    echo "systemd-resolved: $(systemctl is-active systemd-resolved.service || true) / $(systemctl is-enabled systemd-resolved.service || true)"
    echo "APPLIED. Open a NEW ssh session, check, then run: sudo bash $0 cancel"
    ;;
  cancel)
    systemctl stop h1a-deadman.timer
    echo "Dead-man's switch cancelled; change kept."
    ;;
  rollback)
    [[ -x "${ROLLBACK}" ]] || write_rollback
    bash "${ROLLBACK}"
    echo "Rolled back."
    ;;
  *)
    echo "usage: $0 apply|cancel|rollback"; exit 1;;
esac
