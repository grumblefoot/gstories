#!/usr/bin/env bash
# Plan E step 7a — P4: SillyTavern 1.20.1 + stfront allowlist filter on AMDServer.
#
# Re-runnable script run on AMDServer as root (sudo). Holds no secrets, IPs, or account names.
#
# Usage (on AMDServer):
#   sudo bash p4_sillytavern_stfront.sh

set -euo pipefail

if [[ "$(id -u)" -ne 0 ]]; then
  echo "ERROR: run as root (sudo)" >&2
  exit 1
fi

ADMIN_HOME="${ADMIN_HOME:-/home/amdserveradmin}"
STAGE_DIR="${STAGE_DIR:-${ADMIN_HOME}/staging-e7a}"
ST_ARCHIVE="${STAGE_DIR}/SillyTavern-1.20.1-built-node26.tar.gz"
ST_ARCHIVE_SHA256="a32d30dca175bb45bf15a4fd2df6e085b8f293e45dfb36f8cb521dd0f8afd3df"

echo "[P4] 1/7 Installing Node.js 26 from Fedora repository (E-D8 interim exception)"
if ! command -v node-26 >/dev/null 2>&1 && ! command -v node >/dev/null 2>&1; then
  dnf -y install nodejs26
fi
NODE_BIN=$(command -v node-26 || command -v node)
echo "  Node binary: ${NODE_BIN} ($("${NODE_BIN}" --version))"

echo "[P4] 2/7 Unpacking verified SillyTavern 1.20.1 archive into /opt/sillytavern (read-only to st)"
echo "${ST_ARCHIVE_SHA256}  ${ST_ARCHIVE}" | sha256sum -c -
install -d -o root -g root -m 0755 /opt/sillytavern
if [[ ! -f /opt/sillytavern/server.js ]]; then
  tar -xzf "${ST_ARCHIVE}" --strip-components=1 -C /opt/sillytavern
fi
# Verify no symlink escapes /opt/sillytavern (S8-R6)
python3 - /opt/sillytavern <<'PYEOF'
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
print(f"  Verified {count} symlinks confined to {root}")
PYEOF
chown -R root:root /opt/sillytavern
chmod -R a+rX,go-w /opt/sillytavern

echo "[P4] 3/7 Writing /opt/sillytavern/config.yaml (127.0.0.1:8001, enableForwardedWhitelist: false)"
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

echo "[P4] 4/7 Installing stfront proxy, allowlist, and Layer-2 content lock script"
install -o root -g root -m 0755 "${STAGE_DIR}/stfront.py" /usr/local/sbin/stfront.py
install -o root -g root -m 0644 "${STAGE_DIR}/stfront_allowlist.json" /etc/gstories/stfront_allowlist.json
if [[ ! -f /etc/gstories/stfront.local.env ]]; then
  cat > /etc/gstories/stfront.local.env <<'EOF'
# Untracked local config for stfront (P5 adds STFRONT_EXTRA_BINDS=<tailnet-ip>)
STFRONT_EXTRA_BINDS=
EOF
  chmod 0644 /etc/gstories/stfront.local.env
fi

cat > /usr/local/sbin/st-lock-content.sh <<'EOF'
#!/usr/bin/env bash
# Plan E7a P4 Layer 2 (fix1): lock every read-only SillyTavern 1.20.1 USER_DIRECTORY_TEMPLATE
# folder read-only to `st`, enforce sticky 1770 parents, and refuse symlinks.
# Re-run after creating any new SillyTavern user account.
set -euo pipefail
DATA_ROOT="/var/lib/st/data"

assert_real_dir() {
  local p="$1"
  if [[ -L "${p}" || ! -d "${p}" ]]; then
    echo "ERROR: refusing non-directory or symlink: ${p}" >&2
    exit 1
  fi
  if [[ "$(realpath -- "${p}")" != "${p}" ]]; then
    echo "ERROR: realpath mismatch (symlink in path): ${p}" >&2
    exit 1
  fi
}

assert_not_symlink() {
  local p="$1"
  if [[ -L "${p}" ]]; then
    echo "ERROR: refusing symlink: ${p}" >&2
    exit 1
  fi
}

lock_tree_ro() {
  local target="$1"
  local dir_mode="$2"
  local file_mode="$3"
  assert_real_dir "${target}"
  # Refuse any symlink anywhere inside target before modifying ownership/mode
  local bad_link
  bad_link=$(find -P "${target}" -type l -print -quit)
  if [[ -n "${bad_link}" ]]; then
    echo "ERROR: refusing symlink inside locked tree: ${bad_link}" >&2
    exit 1
  fi
  find -P "${target}" -type d -exec chown -h amdserveradmin:st -- {} + -exec chmod "${dir_mode}" -- {} +
  find -P "${target}" -type f -exec chown -h amdserveradmin:st -- {} + -exec chmod "${file_mode}" -- {} +
}

assert_real_dir "${DATA_ROOT}"
# Sticky, no setgid: st cannot rename locked folders aside, but can manage its own entries
chown -h amdserveradmin:st -- "${DATA_ROOT}"
chmod 1770 -- "${DATA_ROOT}"

# Block multipart upload staging directory (multer)
UPLOADS_DIR="${DATA_ROOT}/_uploads"
assert_not_symlink "${UPLOADS_DIR}"
if [[ ! -d "${UPLOADS_DIR}" ]]; then
  install -d -o amdserveradmin -g st -m 0550 -- "${UPLOADS_DIR}"
fi
lock_tree_ro "${UPLOADS_DIR}" 0550 0440

# Every folder in SillyTavern 1.20.1 USER_DIRECTORY_TEMPLATE (src/constants.js)
# minus the explicit writable set:
#   chats, group chats, backups,
#   thumbnails, thumbnails/bg, thumbnails/avatar, thumbnails/persona
# (`vectors` stays read-only: SPM handles memory, not ST vectors.)
RO_SUBDIRS=(
  "worlds"
  "User Avatars"
  "groups"
  "characters"
  "backgrounds"
  "NovelAI Settings"
  "KoboldAI Settings"
  "OpenAI Settings"
  "TextGen Settings"
  "themes"
  "movingUI"
  "extensions"
  "instruct"
  "context"
  "QuickReplies"
  "assets"
  "vectors"
  "sysprompt"
  "reasoning"
  "user"
  "user/files"
  "user/images"
  "user/workflows"
)

shopt -s nullglob
for entry in "${DATA_ROOT}"/*; do
  base=$(basename -- "${entry}")
  # Skip all system/underscore entries (_uploads, _storage, _cache, _webpack, _errors, _css, ...) and backups
  case "${base}" in
    _*|backups) continue ;;
  esac
  assert_not_symlink "${entry}"
  [[ -d "${entry}" ]] || continue
  assert_real_dir "${entry}"

  # Sticky 1770 user root (no setgid): st cannot rename locked subdirs, can still atomically replace settings.json
  chown -h amdserveradmin:st -- "${entry}"
  chmod 1770 -- "${entry}"

  for sub in "${RO_SUBDIRS[@]}"; do
    target="${entry}/${sub}"
    parent=$(dirname -- "${target}")
    assert_real_dir "${parent}"
    assert_not_symlink "${target}"
    if [[ ! -e "${target}" ]]; then
      install -d -o amdserveradmin -g st -m 0750 -- "${target}"
    fi
    lock_tree_ro "${target}" 0750 0640
  done
done
echo "[st-lock-content] Locked data root (1770), _uploads (0550), and all per-user template RO folders."
EOF
chmod 0755 /usr/local/sbin/st-lock-content.sh

echo "[P4] 5/7 Installing sillytavern.service and stfront.service"
cat > /etc/systemd/system/sillytavern.service <<EOF
[Unit]
Description=SillyTavern 1.20.1 on 127.0.0.1:8001 (behind stfront)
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

echo "[P4] 6/7 Starting SillyTavern (first seed), locking content folders, and starting stfront"
systemctl enable --now sillytavern.service
for _ in $(seq 1 45); do
  if curl -fsS http://127.0.0.1:8001/csrf-token >/dev/null 2>&1; then
    break
  fi
  sleep 1
done

# Generate fresh admin password for default-user if not yet set
if [[ ! -f /etc/gstories/secrets/st_admin.password ]]; then
  (umask 0177 && openssl rand -hex 20 > /etc/gstories/secrets/st_admin.password)
  chown root:root /etc/gstories/secrets/st_admin.password
  chmod 0600 /etc/gstories/secrets/st_admin.password
fi

# Lock Layer 2 content folders read-only to st, then restart SillyTavern to verify clean boot
/usr/local/sbin/st-lock-content.sh
systemctl restart sillytavern.service
for _ in $(seq 1 45); do
  if curl -fsS http://127.0.0.1:8001/csrf-token >/dev/null 2>&1; then
    break
  fi
  sleep 1
done

systemctl enable --now stfront.service
for _ in $(seq 1 20); do
  if curl -fsS http://127.0.0.1:8000/csrf-token >/dev/null 2>&1; then
    break
  fi
  sleep 1
done

echo "[P4] 7/7 SillyTavern and stfront active"
systemctl is-active sillytavern.service stfront.service

