#!/usr/bin/env bash
# Plan E step 7a — P1: Host preparation on AMDServer.
#
# Re-runnable script run on AMDServer as root (sudo). Holds no secrets or IP addresses.
#
# Usage (on AMDServer):
#   sudo AISERVER_LAN_IP=<ip> bash p1_host_prep.sh
#
# Optional env vars:
#   LAN_IFACE   (default: enp6s0)
#   LAN_NM_CON  (default: "Wired connection 1")
#   CHAT_PORT   (default: 8081)
#   EMBED_PORT  (default: 8082)

set -euo pipefail

if [[ "$(id -u)" -ne 0 ]]; then
  echo "ERROR: run as root (sudo)" >&2
  exit 1
fi

AISERVER_LAN_IP="${AISERVER_LAN_IP:?Set AISERVER_LAN_IP to the aiserver LAN IPv4 address}"
if [[ ! "$AISERVER_LAN_IP" =~ ^[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+$ ]]; then
  echo "ERROR: AISERVER_LAN_IP must be a valid IPv4 address" >&2
  exit 1
fi

LAN_IFACE="${LAN_IFACE:-enp6s0}"
LAN_NM_CON="${LAN_NM_CON:-Wired connection 1}"
CHAT_PORT="${CHAT_PORT:-8081}"
EMBED_PORT="${EMBED_PORT:-8082}"

echo "[P1] 1/7 Disabling LLMNR and MulticastDNS in systemd-resolved"
install -d -m 0755 /etc/systemd/resolved.conf.d
cat > /etc/systemd/resolved.conf.d/50-no-llmnr.conf <<'EOF'
[Resolve]
LLMNR=no
MulticastDNS=no
EOF
restorecon /etc/systemd/resolved.conf.d/50-no-llmnr.conf 2>/dev/null || true
systemctl restart systemd-resolved

echo "[P1] 2/7 Creating service accounts (llm, spm, st, stfront)"
for acct in llm spm st stfront; do
  if ! id -u "$acct" >/dev/null 2>&1; then
    useradd --system --home-dir "/var/lib/${acct}" --create-home \
      --shell /usr/sbin/nologin --user-group "$acct"
  else
    usermod --shell /usr/sbin/nologin "$acct"
  fi
  # Ensure not in wheel
  gpasswd -d "$acct" wheel >/dev/null 2>&1 || true
done

# Configure subuid/subgid and lingering for spm (rootless podman at boot)
if ! grep -q '^spm:' /etc/subuid 2>/dev/null; then
  usermod --add-subuids 200000-265535 spm
fi
if ! grep -q '^spm:' /etc/subgid 2>/dev/null; then
  usermod --add-subgids 200000-265535 spm
fi
loginctl enable-linger spm
SPM_UID=$(id -u spm)
echo "  spm UID=${SPM_UID}, subuid/subgid configured, lingering enabled"

echo "[P1] 3/7 Hardening sshd (AllowUsers amdserveradmin, no password/root/agent-fwd)"
install -d -m 0755 /etc/ssh/sshd_config.d
cat > /etc/ssh/sshd_config.d/10-e7a-hardening.conf <<'EOF'
AllowUsers amdserveradmin
PermitRootLogin no
PasswordAuthentication no
KbdInteractiveAuthentication no
PubkeyAuthentication yes
AllowAgentForwarding no
AllowTcpForwarding local
GatewayPorts no
EOF
chmod 0600 /etc/ssh/sshd_config.d/10-e7a-hardening.conf
restorecon /etc/ssh/sshd_config.d/10-e7a-hardening.conf 2>/dev/null || true
sshd -t
systemctl reload sshd

echo "[P1] 4/7 Configuring firewalld (FedoraServer restricted to aiserver; tailnet zone; default drop)"
# Keep LAN interface permanently bound to FedoraServer in both NetworkManager and firewalld
if nmcli -t -f NAME con show | grep -Fxq "$LAN_NM_CON"; then
  nmcli con mod "$LAN_NM_CON" connection.zone FedoraServer
fi
firewall-cmd --permanent --zone=FedoraServer --change-interface="$LAN_IFACE"

# Remove broad ssh and cockpit from FedoraServer; replace with aiserver-only rich rules
firewall-cmd --permanent --zone=FedoraServer --remove-service=ssh 2>/dev/null || true
firewall-cmd --permanent --zone=FedoraServer --remove-service=cockpit 2>/dev/null || true

# Remove any stale ssh/cockpit rich rules in FedoraServer before adding current one
while IFS= read -r rule; do
  [[ -n "$rule" ]] && firewall-cmd --permanent --zone=FedoraServer --remove-rich-rule="$rule"
done < <(firewall-cmd --permanent --zone=FedoraServer --list-rich-rules | grep -E 'service name="(ssh|cockpit)"' || true)

firewall-cmd --permanent --zone=FedoraServer \
  --add-rich-rule="rule family=\"ipv4\" source address=\"${AISERVER_LAN_IP}/32\" service name=\"ssh\" accept"
firewall-cmd --permanent --zone=FedoraServer \
  --add-rich-rule="rule family=\"ipv4\" source address=\"${AISERVER_LAN_IP}/32\" service name=\"cockpit\" accept"

# Create tailnet zone for tailscale0: port 8000/tcp only (no ssh, no cockpit)
if ! firewall-cmd --permanent --get-zones | tr ' ' '\n' | grep -Fxq tailnet; then
  firewall-cmd --permanent --new-zone=tailnet
fi
firewall-cmd --permanent --zone=tailnet --set-target=default
for svc in ssh cockpit dhcpv6-client; do
  firewall-cmd --permanent --zone=tailnet --remove-service="$svc" 2>/dev/null || true
done
firewall-cmd --permanent --zone=tailnet --add-port=8000/tcp
firewall-cmd --permanent --zone=tailnet --change-interface=tailscale0

# Reload FedoraServer + tailnet first, then set default zone to drop (S5-R21)
firewall-cmd --reload
firewall-cmd --set-default-zone=drop
# Re-ensure LAN interface is active in FedoraServer after default-zone change
firewall-cmd --zone=FedoraServer --change-interface="$LAN_IFACE"

echo "[P1] 5/7 Installing standalone nftables egress rules (table inet egress)"
# Fedora's nftables.service MUST stay disabled (its reload/stop flushes the whole ruleset)
systemctl disable --now nftables.service 2>/dev/null || true

install -d -m 0755 /etc/nftables
cat > /etc/nftables/egress.nft <<EOF
# Plan E step 7a — per-account outbound ("neighbours only") rules.
# Manages ONLY 'table inet egress'; never flushes firewalld or Tailscale tables.
table inet egress
delete table inet egress

table inet egress {
    chain output {
        type filter hook output priority 0; policy accept;

        # Replies for already-accepted inbound/outbound flows
        ct state established,related accept

        # stfront: only local SillyTavern (8001) and SPM API (5050)
        meta skuid "stfront" ip daddr 127.0.0.1 tcp dport { 8001, 5050 } accept
        meta skuid "stfront" counter drop

        # st (SillyTavern): only stfront's local SPM API-only filter (5051)
        meta skuid "st" ip daddr 127.0.0.1 tcp dport 5051 accept
        meta skuid "st" ip6 daddr ::1 tcp dport 5051 accept
        meta skuid "st" counter drop

        # spm (proxy, engine, rootless Postgres): only engine (4005), Postgres (5432), chat & embed models
        meta skuid "spm" ip daddr 127.0.0.1 tcp dport { 4005, 5432, ${CHAT_PORT}, ${EMBED_PORT} } accept
        meta skuid "spm" ip6 daddr ::1 tcp dport { 4005, 5432, ${CHAT_PORT}, ${EMBED_PORT} } accept
        meta skuid "spm" counter drop

        # llm (chat & embedding model servers): no new outbound connections at all
        meta skuid "llm" counter drop
    }
}
EOF
chmod 0644 /etc/nftables/egress.nft
restorecon /etc/nftables/egress.nft 2>/dev/null || true

echo "[P1] 6/7 Installing egress-rules.service and fail-closed user@${SPM_UID}.service drop-in"
cat > /etc/systemd/system/egress-rules.service <<'EOF'
[Unit]
Description=Plan E7a per-account nftables egress rules (table inet egress)
DefaultDependencies=no
After=local-fs.target
Before=network-pre.target

[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/usr/sbin/nft -f /etc/nftables/egress.nft
ExecReload=/usr/sbin/nft -f /etc/nftables/egress.nft
ExecStop=/usr/sbin/nft delete table inet egress

[Install]
WantedBy=multi-user.target
EOF

# Fail closed for lingered rootless Podman under spm (S5-R8)
install -d -m 0755 "/etc/systemd/system/user@${SPM_UID}.service.d"
cat > "/etc/systemd/system/user@${SPM_UID}.service.d/egress.conf" <<'EOF'
[Unit]
Requires=egress-rules.service
After=egress-rules.service
EOF

restorecon /etc/systemd/system/egress-rules.service "/etc/systemd/system/user@${SPM_UID}.service.d/egress.conf" 2>/dev/null || true
systemctl daemon-reload
systemctl enable --now egress-rules.service

echo "[P1] 7/7 Summary"
firewall-cmd --get-default-zone
firewall-cmd --get-active-zones
nft list table inet egress
echo "[P1] Host preparation complete."

