#!/usr/bin/env bash
# Plan E step 7a — P5: Tailscale offline RPM install, tailscale0 zone re-bind, and stfront tailnet bind.
#
# Re-runnable script run on AMDServer as root (sudo). Holds no secrets, auth keys, or IP addresses.
#
# Usage (on AMDServer, as root):
#   Phase 1 (before owner runs `tailscale up` at console):
#     sudo bash p5_tailscale.sh --install
#   Phase 2 (after owner runs `tailscale up` at console):
#     sudo bash p5_tailscale.sh --post-join

set -euo pipefail

if [[ "$(id -u)" -ne 0 ]]; then
  echo "ERROR: run as root (sudo)" >&2
  exit 1
fi

MODE="${1:---install}"
ADMIN_HOME="${ADMIN_HOME:-/home/amdserveradmin}"
STAGE_DIR="${STAGE_DIR:-${ADMIN_HOME}/staging-e7a}"
TS_RPM="${STAGE_DIR}/tailscale/tailscale_1.98.9_x86_64.rpm"
TS_RPM_SHA256="8e25a1f87c468a04f345af04127a1575a6884551405f3e005f4b76837a84dd05"
TS_GPG="${STAGE_DIR}/tailscale/repo.gpg"
TS_GPG_SHA256="53c6f7dfbd774839d9f37e6c5022ba952108aba9a0e556a56f292a9eb605d7cf"

if [[ "${MODE}" == "--install" ]]; then
  echo "[P5] 1/3 Verifying staged Tailscale RPM SHA-256 and GPG signature"
  echo "${TS_GPG_SHA256}  ${TS_GPG}" | sha256sum -c -
  echo "${TS_RPM_SHA256}  ${TS_RPM}" | sha256sum -c -
  tmpdb=$(mktemp -d)
  trap 'rm -rf "$tmpdb"' EXIT
  rpmkeys --dbpath="$tmpdb" --import "${TS_GPG}"
  rpmkeys --dbpath="$tmpdb" --checksig "${TS_RPM}"

  echo "[P5] 2/3 Installing Tailscale RPM offline (no internet)"
  if ! rpm -q tailscale >/dev/null 2>&1; then
    rpm --import "${TS_GPG}"
    dnf --disablerepo='*' -y install "${TS_RPM}"
  else
    echo "  tailscale already installed: $(rpm -q tailscale)"
  fi

  echo "[P5] 3/3 Installing tailscale0 zone re-bind helper and tailscaled.service drop-in"
  cat > /usr/local/sbin/tailscale-bind-zone.sh <<'EOF'
#!/usr/bin/env bash
# Wait for unmanaged TUN device tailscale0 to appear, then bind it to firewalld zone `tailnet`.
set -euo pipefail
for _ in $(seq 1 40); do
  if ip link show tailscale0 >/dev/null 2>&1; then
    /usr/bin/firewall-cmd --zone=tailnet --change-interface=tailscale0 >/dev/null
    exit 0
  fi
  sleep 0.5
done
echo "WARNING: tailscale0 did not appear within 20s" >&2
exit 0
EOF
  chmod 0755 /usr/local/sbin/tailscale-bind-zone.sh

  install -d -m 0755 /etc/systemd/system/tailscaled.service.d
  cat > /etc/systemd/system/tailscaled.service.d/10-tailnet-zone.conf <<'EOF'
[Service]
ExecStartPost=/usr/local/sbin/tailscale-bind-zone.sh
EOF
  restorecon /usr/local/sbin/tailscale-bind-zone.sh /etc/systemd/system/tailscaled.service.d/10-tailnet-zone.conf 2>/dev/null || true

  systemctl daemon-reload
  systemctl enable --now tailscaled.service
  echo "[P5 --install] tailscaled active. Ready for OWNER console 'tailscale up'."

elif [[ "${MODE}" == "--post-join" ]]; then
  echo "[P5] 1/3 Disabling Tailscale auto-update and verifying tailnet join"
  tailscale set --auto-update=false
  TS_IP=$(tailscale ip -4 | head -n1)
  if [[ ! "${TS_IP}" =~ ^100\. ]]; then
    echo "ERROR: AMDServer does not appear joined to a tailnet (no 100.x IP)" >&2
    exit 1
  fi

  echo "[P5] 2/3 Binding tailscale0 to tailnet zone and configuring stfront untracked local config"
  /usr/local/sbin/tailscale-bind-zone.sh
  cat > /etc/gstories/stfront.local.env <<EOF
# Untracked local config for stfront (IP_FREEBIND enabled)
STFRONT_EXTRA_BINDS=${TS_IP}
EOF
  chmod 0644 /etc/gstories/stfront.local.env
  systemctl restart stfront.service

  echo "[P5] 3/3 Verifying stfront active and tailscale0 zone"
  systemctl is-active stfront.service tailscaled.service
  echo "tailscale0 zone: $(firewall-cmd --get-zone-of-interface=tailscale0)"
  echo "[P5 --post-join] Complete."
else
  echo "Usage: sudo bash p5_tailscale.sh [--install|--post-join]" >&2
  exit 1
fi

