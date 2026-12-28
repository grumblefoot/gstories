#!/usr/bin/env bash
# Plan E step 7a, P7: close SillyTavern's tailnet opening on aiserver (root; the owner runs it).
#
# Run on aiserver (the owner types the sudo password):
#   konsole --noclose -e bash amdserver/e7/p7_aiserver_firewall.sh            # cut over
#   konsole --noclose -e bash amdserver/e7/p7_aiserver_firewall.sh --rollback # re-open 8000
#
# Changes only the firewalld `tailnet` zone (tailscale0): removes 8000/tcp, keeps ssh and
# 8443/tcp (Personal Agent, until it moves to AMDServer; owner, 2026-12-28).
# Saves the zone file first. Logs to ~/.cache/p7_aiserver_firewall.log. Holds no addresses.

set -euo pipefail

LOG="${HOME}/.cache/p7_aiserver_firewall.log"
mkdir -p "$(dirname "${LOG}")"
exec > >(tee -a "${LOG}") 2>&1
echo "=== $(date -Is) p7_aiserver_firewall.sh ${1:-cutover}"

ZONE=tailnet
ZONE_XML=/etc/firewalld/zones/${ZONE}.xml
BACKUP_DIR="${HOME}/.cache/p7-firewall-backup"

sudo -v
mkdir -p "${BACKUP_DIR}"
if [[ -f "${ZONE_XML}" ]]; then
  sudo cat "${ZONE_XML}" > "${BACKUP_DIR}/${ZONE}.xml.$(date +%Y%m%d_%H%M%S)"
  echo "Saved ${ZONE_XML} to ${BACKUP_DIR}/"
fi

echo "Before:"
sudo firewall-cmd --zone="${ZONE}" --list-services
sudo firewall-cmd --zone="${ZONE}" --list-ports

if [[ "${1:-}" == "--rollback" ]]; then
  sudo firewall-cmd --permanent --zone="${ZONE}" --add-port=8000/tcp
else
  if sudo firewall-cmd --permanent --zone="${ZONE}" --query-port=8000/tcp; then
    sudo firewall-cmd --permanent --zone="${ZONE}" --remove-port=8000/tcp
  else
    echo "8000/tcp was not open in ${ZONE}; nothing to remove."
  fi
fi
sudo firewall-cmd --reload

echo "After:"
SERVICES=$(sudo firewall-cmd --zone="${ZONE}" --list-services)
PORTS=$(sudo firewall-cmd --zone="${ZONE}" --list-ports)
IFACES=$(sudo firewall-cmd --zone="${ZONE}" --list-interfaces)
echo "  interfaces: ${IFACES}"
echo "  services:   ${SERVICES}"
echo "  ports:      ${PORTS:-<none>}"

if [[ "${1:-}" == "--rollback" ]]; then
  [[ " ${PORTS} " == *" 8000/tcp "* ]] && echo "CHECK: PASS (8000/tcp re-opened)" || { echo "CHECK: FAIL"; exit 1; }
else
  if [[ "${SERVICES}" == "ssh" && "${PORTS}" == "8443/tcp" && " ${IFACES} " == *" tailscale0 "* ]]; then
    echo "CHECK: PASS (tailnet zone on tailscale0 lists only ssh and 8443/tcp)"
  else
    echo "CHECK: FAIL (expected services=ssh, ports=8443/tcp, interface tailscale0)"; exit 1
  fi
fi
