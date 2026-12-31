#!/usr/bin/env bash
# Proving Ground Job 4: install synthetic stack v0.1 inside the fenced Fedora 45 guest.
#
# Runs INSIDE THE GUEST ONLY as root (never on aiserver or AMDServer).
# Uses amdserver/e7/p3_spm.sh and amdserver/e7/p4_setup_accounts.sh UNCHANGED;
# mirrors p1_host_prep.sh (keeping `rehearsal` in AllowUsers) and p4_sillytavern_stfront.sh
# (using SillyTavern 1.20.2 instead of hardcoded 1.20.1).
#
# Usage (inside guest, as root):
#   sudo STAGE_DIR=/tmp/rehearsal-stack bash /tmp/rehearsal-stack/install_stack_guest.sh
set -euo pipefail

[[ "$(id -u)" -eq 0 ]] || { echo "install_stack_guest: run as root inside guest" >&2; exit 1; }
[[ "$(hostname)" == "amdserver-rehearsal" ]] && systemd-detect-virt --quiet --vm \
  || { echo "install_stack_guest: refusing to run outside amdserver-rehearsal VM" >&2; exit 1; }

STAGE_DIR="${STAGE_DIR:-/tmp/rehearsal-stack}"
ST_TAG="1.20.2"
ST_ARCHIVE="${STAGE_DIR}/SillyTavern-${ST_TAG}-built-node26.tar.gz"
[[ -f "${STAGE_DIR}/SHA256SUMS" ]] || { echo "missing ${STAGE_DIR}/SHA256SUMS" >&2; exit 1; }
(cd "${STAGE_DIR}" && sha256sum -c --quiet SHA256SUMS)

echo "[guest] 1/7 Installing Fedora 45 runtime packages (pre-egress, signed dnf repos)"
dnf install -y --setopt=install_weak_deps=False nodejs26 python3.14 podman sudo openssl nftables logrotate audit
NODE_BIN="$(command -v node-26 || command -v node)"
echo "  Node: ${NODE_BIN} ($("${NODE_BIN}" --version)); Python 3.14: $(python3.14 --version); Podman: $(podman --version)"

echo "[guest] 2/7 Mirroring P1 accounts, subuid/linger, sshd hardening, and per-account egress"
id amdserveradmin >/dev/null 2>&1 || useradd -m -s /bin/bash amdserveradmin
for acct in llm spm st stfront gsmon; do
  if ! id -u "$acct" >/dev/null 2>&1; then
    useradd --system --home-dir "/var/lib/${acct}" --create-home \
      --shell /usr/sbin/nologin --user-group "$acct"
  else
    usermod --shell /usr/sbin/nologin "$acct"
  fi
  gpasswd -d "$acct" wheel >/dev/null 2>&1 || true
done
if ! grep -q '^spm:' /etc/subuid 2>/dev/null; then usermod --add-subuids 200000-265535 spm; fi
if ! grep -q '^spm:' /etc/subgid 2>/dev/null; then usermod --add-subgids 200000-265535 spm; fi
loginctl enable-linger spm
SPM_UID="$(id -u spm)"

install -d -m 0755 /etc/ssh/sshd_config.d
cat > /etc/ssh/sshd_config.d/10-e7a-hardening.conf <<'EOF'
# Proving Ground stand-in for p1_host_prep.sh 10-e7a-hardening.conf (keeps rehearsal for VM SSH)
AllowUsers amdserveradmin rehearsal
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

systemctl disable --now nftables.service 2>/dev/null || true
install -d -m 0755 /etc/nftables
cat > /etc/nftables/egress.nft <<'EOF'
# Proving Ground per-account outbound rules (P1 + gsmon drop + forward drop).
# Leaves `rehearsal` allowed so proving-ground's fence_check internet probe works on start.
table inet egress
delete table inet egress

table inet egress {
    chain output {
        type filter hook output priority 0; policy accept;
        ct state established,related accept
        meta skuid "stfront" ip daddr 127.0.0.1 tcp dport { 8001, 5050 } accept
        meta skuid "stfront" counter drop
        meta skuid "st" ip daddr 127.0.0.1 tcp dport 5051 accept
        meta skuid "st" ip6 daddr ::1 tcp dport 5051 accept
        meta skuid "st" counter drop
        meta skuid "spm" ip daddr 127.0.0.1 tcp dport { 4005, 5432, 8081, 8082 } accept
        meta skuid "spm" ip6 daddr ::1 tcp dport { 4005, 5432, 8081, 8082 } accept
        meta skuid "spm" counter drop
        meta skuid "llm" counter drop
        meta skuid "gsmon" counter drop
    }
    chain forward {
        type filter hook forward priority 0; policy drop;
        counter
    }
}
EOF
chmod 0644 /etc/nftables/egress.nft
cat > /etc/systemd/system/egress-rules.service <<'EOF'
[Unit]
Description=Proving Ground per-account nftables egress rules (table inet egress)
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
install -d -m 0755 "/etc/systemd/system/user@${SPM_UID}.service.d"
cat > "/etc/systemd/system/user@${SPM_UID}.service.d/egress.conf" <<'EOF'
[Unit]
Requires=egress-rules.service
After=egress-rules.service
EOF
restorecon /etc/nftables/egress.nft /etc/systemd/system/egress-rules.service \
  "/etc/systemd/system/user@${SPM_UID}.service.d/egress.conf" 2>/dev/null || true
systemctl daemon-reload
systemctl enable egress-rules.service
systemctl reload-or-restart egress-rules.service
nft_live="$(nft list table inet egress)"
for acct in stfront st spm llm gsmon; do
  uid="$(id -u "${acct}")"
  grep -qE "^[[:space:]]*meta skuid (\"${acct}\"|${uid}) counter packets [0-9]+ bytes [0-9]+ drop" <<<"${nft_live}" \
    || { echo "ERROR: egress table missing drop rule for ${acct}" >&2; exit 1; }
done
grep -q 'chain forward' <<<"${nft_live}" && grep -q 'policy drop' <<<"${nft_live}" \
  || { echo "ERROR: egress table missing forward drop chain" >&2; exit 1; }

echo "[guest] 3/7 Installing synthetic LLM stubs (llm-chat@hauhau:8081, llm-embed:8082)"
install -d -o root -g root -m 0700 /etc/gstories/secrets
for sec in llm_chat.key llm_embed.key; do
  p="/etc/gstories/secrets/${sec}"
  if [[ ! -s "${p}" ]]; then
    tmp_sec="$(mktemp "/etc/gstories/secrets/.${sec}.XXXXXX")"
    (umask 0177 && openssl rand -hex 24 > "${tmp_sec}")
    chown root:root "${tmp_sec}"
    chmod 0600 "${tmp_sec}"
    mv -f -- "${tmp_sec}" "${p}"
  fi
done
install -o root -g root -m 0755 "${STAGE_DIR}/llm_stub.py" /usr/local/sbin/llm_stub.py

cat > /etc/systemd/system/llm-chat@.service <<'EOF'
[Unit]
Description=Proving Ground synthetic LLM chat stub (%i) on 127.0.0.1:8081
Requires=egress-rules.service
After=egress-rules.service network.target

[Service]
Type=simple
User=llm
Group=llm
LoadCredential=llm_chat_key:/etc/gstories/secrets/llm_chat.key
ExecStart=/usr/bin/python3 -IB /usr/local/sbin/llm_stub.py --mode chat --host 127.0.0.1 --port 8081 --model gstories-chat --cred-name llm_chat_key
Restart=on-failure
RestartSec=3
PrivateDevices=yes
NoNewPrivileges=yes
PrivateTmp=yes
ProtectSystem=strict
ProtectHome=yes
ProtectKernelTunables=yes
ProtectKernelModules=yes
ProtectControlGroups=yes
RestrictNamespaces=yes
LockPersonality=yes
RestrictSUIDSGID=yes
CapabilityBoundingSet=
AmbientCapabilities=
UMask=0077

[Install]
WantedBy=multi-user.target
EOF

cat > /etc/systemd/system/llm-embed.service <<'EOF'
[Unit]
Description=Proving Ground synthetic LLM embed stub on 127.0.0.1:8082
Requires=egress-rules.service
After=egress-rules.service network.target

[Service]
Type=simple
User=llm
Group=llm
LoadCredential=llm_embed_key:/etc/gstories/secrets/llm_embed.key
ExecStart=/usr/bin/python3 -IB /usr/local/sbin/llm_stub.py --mode embed --host 127.0.0.1 --port 8082 --model Qwen3-Embedding-0.6B --cred-name llm_embed_key
Restart=on-failure
RestartSec=3
PrivateDevices=yes
NoNewPrivileges=yes
PrivateTmp=yes
ProtectSystem=strict
ProtectHome=yes
ProtectKernelTunables=yes
ProtectKernelModules=yes
ProtectControlGroups=yes
RestrictNamespaces=yes
LockPersonality=yes
RestrictSUIDSGID=yes
CapabilityBoundingSet=
AmbientCapabilities=
UMask=0077

[Install]
WantedBy=multi-user.target
EOF
restorecon /usr/local/sbin/llm_stub.py /etc/systemd/system/llm-chat@.service /etc/systemd/system/llm-embed.service 2>/dev/null || true
systemctl daemon-reload
systemctl enable llm-chat@hauhau.service llm-embed.service
systemctl restart llm-chat@hauhau.service llm-embed.service
for port in 8081 8082; do
  ok=0
  for _ in $(seq 1 20); do
    if body="$(curl -fsS "http://127.0.0.1:${port}/health" 2>/dev/null)"; then
      ok=1; break
    fi
    sleep 0.5
  done
  [[ "$ok" -eq 1 ]] || { echo "ERROR: llm stub on :${port} did not become healthy" >&2; exit 1; }
  echo "  stub :${port}: ${body}"
done

echo "[guest] 4/7 Running amdserver/e7/p3_spm.sh UNCHANGED"
STAGE_DIR="${STAGE_DIR}" bash "${STAGE_DIR}/p3_spm.sh"

echo "[guest] 5/7 Installing SillyTavern ${ST_TAG}, stfront, and Layer-2 content lock"
install -d -o root -g root -m 0755 /opt/sillytavern
if [[ ! -f /opt/sillytavern/server.js ]]; then
  tar -xzf "${ST_ARCHIVE}" --strip-components=1 -C /opt/sillytavern
fi
python3 -I - /opt/sillytavern <<'PYEOF'
import os, sys
root = os.path.realpath(sys.argv[1])
count = 0
for dp, dns, fns in os.walk(root, followlinks=False):
    for n in dns + fns:
        p = os.path.join(dp, n)
        if os.path.islink(p):
            count += 1
            t = os.path.realpath(p)
            if not (t == root or t.startswith(root + os.sep)):
                raise SystemExit(f"ERROR: escaping symlink {p} -> {t}")
print(f"  verified {count} symlinks confined to {root}")
PYEOF
chown -R root:root /opt/sillytavern
chmod -R a+rX,go-w /opt/sillytavern

install -d -o st -g st -m 0750 /var/lib/st /var/lib/st/data
cat > /opt/sillytavern/config.yaml <<'EOF'
dataRoot: /var/lib/st/data
listen: true
listenAddress:
  ipv4: 127.0.0.1
  ipv6: '[::1]'
protocol:
  ipv4: true
  ipv6: false
port: 8001
browserLaunch:
  enabled: false
whitelistMode: true
enableForwardedWhitelist: false
whitelistDockerHosts: false
whitelist:
  - 127.0.0.1
basicAuthMode: false
enableUserAccounts: true
enableDiscreetLogin: false
disableCsrfProtection: false
securityOverride: false
thumbnails:
  enabled: true
extensions:
  enabled: true
  autoUpdate: false
enableCorsProxy: false
EOF
chown root:root /opt/sillytavern/config.yaml
chmod 0644 /opt/sillytavern/config.yaml

install -o root -g root -m 0755 "${STAGE_DIR}/stfront.py" /usr/local/sbin/stfront.py
install -o root -g root -m 0644 "${STAGE_DIR}/stfront_allowlist.json" /etc/gstories/stfront_allowlist.json
cat > /etc/gstories/stfront.local.env <<'EOF'
STFRONT_EXTRA_BINDS=
EOF
chmod 0644 /etc/gstories/stfront.local.env

# Condensed copy of p4_sillytavern_stfront.sh Layer-2 lock script (same logic, modes, exclusions, 23 RO folders)
cat > /usr/local/sbin/st-lock-content.sh <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
DATA_ROOT="/var/lib/st/data"
assert_real_dir() {
  local p="$1"
  [[ ! -L "${p}" && -d "${p}" ]] || { echo "ERROR: non-dir or symlink: ${p}" >&2; exit 1; }
  [[ "$(realpath -- "${p}")" == "${p}" ]] || { echo "ERROR: realpath mismatch: ${p}" >&2; exit 1; }
}
assert_not_symlink() { [[ ! -L "$1" ]] || { echo "ERROR: symlink: $1" >&2; exit 1; }; }
lock_tree_ro() {
  local target="$1" dir_mode="$2" file_mode="$3" bad_link
  assert_real_dir "${target}"
  bad_link=$(find -P "${target}" -type l -print -quit)
  [[ -z "${bad_link}" ]] || { echo "ERROR: symlink inside locked tree: ${bad_link}" >&2; exit 1; }
  find -P "${target}" -type d -exec chown -h amdserveradmin:st -- {} + -exec chmod "${dir_mode}" -- {} +
  find -P "${target}" -type f -exec chown -h amdserveradmin:st -- {} + -exec chmod "${file_mode}" -- {} +
}
assert_real_dir "${DATA_ROOT}"
chown -h amdserveradmin:st -- "${DATA_ROOT}"
chmod 1770 -- "${DATA_ROOT}"
UPLOADS_DIR="${DATA_ROOT}/_uploads"
assert_not_symlink "${UPLOADS_DIR}"
[[ -d "${UPLOADS_DIR}" ]] || install -d -o amdserveradmin -g st -m 0550 -- "${UPLOADS_DIR}"
lock_tree_ro "${UPLOADS_DIR}" 0550 0440
RO_SUBDIRS=(
  "worlds" "User Avatars" "groups" "characters" "backgrounds"
  "NovelAI Settings" "KoboldAI Settings" "OpenAI Settings" "TextGen Settings"
  "themes" "movingUI" "extensions" "instruct" "context" "QuickReplies"
  "assets" "vectors" "sysprompt" "reasoning"
  "user" "user/files" "user/images" "user/workflows"
)
shopt -s nullglob
for entry in "${DATA_ROOT}"/*; do
  base=$(basename -- "${entry}")
  case "${base}" in _*|backups) continue ;; esac
  assert_not_symlink "${entry}"
  [[ -d "${entry}" ]] || continue
  assert_real_dir "${entry}"
  chown -h amdserveradmin:st -- "${entry}"
  chmod 1770 -- "${entry}"
  for sub in "${RO_SUBDIRS[@]}"; do
    target="${entry}/${sub}"
    assert_real_dir "$(dirname -- "${target}")"
    assert_not_symlink "${target}"
    [[ -e "${target}" ]] || install -d -o amdserveradmin -g st -m 0750 -- "${target}"
    lock_tree_ro "${target}" 0750 0640
  done
done
echo "[st-lock-content] Locked data root (1770), _uploads (0550), and all per-user template RO folders."
EOF
chmod 0755 /usr/local/sbin/st-lock-content.sh

cat > /etc/systemd/system/sillytavern.service <<EOF
[Unit]
Description=SillyTavern ${ST_TAG} on 127.0.0.1:8001 (behind stfront)
Requires=egress-rules.service
After=egress-rules.service network.target

[Service]
Type=simple
User=st
Group=st
WorkingDirectory=/opt/sillytavern
Environment=NODE_ENV=production
ExecStart=${NODE_BIN} /opt/sillytavern/server.js
Restart=on-failure
RestartSec=5
PrivateDevices=yes
NoNewPrivileges=yes
PrivateTmp=yes
ProtectSystem=strict
ReadWritePaths=/var/lib/st
ProtectHome=yes
ProtectKernelTunables=yes
ProtectKernelModules=yes
ProtectControlGroups=yes
RestrictNamespaces=yes
LockPersonality=yes
RestrictSUIDSGID=yes
CapabilityBoundingSet=
AmbientCapabilities=
UMask=0027

[Install]
WantedBy=multi-user.target
EOF

cat > /etc/systemd/system/stfront.service <<'EOF'
[Unit]
Description=stfront allowlist reverse proxy (8000->8001, 5051->5050)
Requires=egress-rules.service
After=egress-rules.service network.target sillytavern.service spm-proxy.service

[Service]
Type=simple
User=stfront
Group=stfront
EnvironmentFile=-/etc/gstories/stfront.local.env
Environment=STFRONT_ALLOWLIST=/etc/gstories/stfront_allowlist.json
ExecStart=/usr/bin/python3 /usr/local/sbin/stfront.py
Restart=on-failure
RestartSec=3
PrivateDevices=yes
NoNewPrivileges=yes
PrivateTmp=yes
ProtectSystem=strict
ProtectHome=yes
ProtectKernelTunables=yes
ProtectKernelModules=yes
ProtectControlGroups=yes
RestrictNamespaces=yes
LockPersonality=yes
RestrictSUIDSGID=yes
CapabilityBoundingSet=
AmbientCapabilities=
UMask=0077

[Install]
WantedBy=multi-user.target
EOF

restorecon /usr/local/sbin/stfront.py /usr/local/sbin/st-lock-content.sh \
  /etc/systemd/system/sillytavern.service /etc/systemd/system/stfront.service \
  /etc/gstories/stfront_allowlist.json /etc/gstories/stfront.local.env 2>/dev/null || true
systemctl daemon-reload
systemctl enable sillytavern.service
systemctl restart sillytavern.service
st_ok=0
for _ in $(seq 1 45); do
  if curl -fsS http://127.0.0.1:8001/csrf-token >/dev/null 2>&1; then st_ok=1; break; fi
  sleep 1
done
[[ "$st_ok" -eq 1 ]] || { echo "ERROR: sillytavern did not answer on :8001" >&2; exit 1; }

echo "[guest] 6/7 Running amdserver/e7/p4_setup_accounts.sh UNCHANGED (--admin admin pguser1)"
bash "${STAGE_DIR}/p4_setup_accounts.sh" --admin admin pguser1

systemctl enable stfront.service
systemctl restart stfront.service
sf_ok=0
for _ in $(seq 1 20); do
  if curl -fsS http://127.0.0.1:8000/csrf-token >/dev/null 2>&1; then sf_ok=1; break; fi
  sleep 1
done
[[ "$sf_ok" -eq 1 ]] || { echo "ERROR: stfront did not answer on :8000" >&2; exit 1; }

echo "[guest] 7/7 Summary"
for u in egress-rules llm-chat@hauhau llm-embed spm-engine spm-proxy sillytavern stfront; do
  systemctl is-active --quiet "${u}.service" || { echo "ERROR: ${u}.service is not active" >&2; exit 1; }
  echo "  [ACTIVE] ${u}.service"
done
sudo -u spm -H env HOME=/var/lib/spm XDG_RUNTIME_DIR="/run/user/${SPM_UID}" \
  DBUS_SESSION_BUS_ADDRESS="unix:path=/run/user/${SPM_UID}/bus" \
  systemctl --user is-active --quiet spm-postgres.service \
  || { echo "ERROR: spm-postgres.service (user Quadlet) is not active" >&2; exit 1; }
echo "  [ACTIVE] spm-postgres.service (user@${SPM_UID} Quadlet)"
echo "[guest] Stack v0.1 install complete."

