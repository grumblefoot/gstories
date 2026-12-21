#!/usr/bin/env bash
# Plan E step 7a — P3: Clean offline install of SPM + rootless Postgres (pgvector) on AMDServer.
#
# Re-runnable script run on AMDServer as root (sudo). Holds no secrets or IP addresses.
#
# Usage (on AMDServer):
#   sudo bash p3_spm.sh

set -euo pipefail

if [[ "$(id -u)" -ne 0 ]]; then
  echo "ERROR: run as root (sudo)" >&2
  exit 1
fi

ADMIN_HOME="${ADMIN_HOME:-/home/amdserveradmin}"
STAGE_DIR="${STAGE_DIR:-${ADMIN_HOME}/staging-e7a}"
SPM_ARCHIVE="${STAGE_DIR}/spm-6586fa94735f.tar.gz"
PG_OCI_TAR="${STAGE_DIR}/pgvector-pg16.oci.tar"
EXPECTED_PG_IMAGE_ID="5fa1d4c74299c466a1a051ed66ce7a44b69cf27b66444a202f7e5592963ed596"
CHAT_PORT="${CHAT_PORT:-8081}"
EMBED_PORT="${EMBED_PORT:-8082}"
CTX_SIZE="${CTX_SIZE:-262144}"

SPM_UID=$(id -u spm)
SPM_GID=$(id -g spm)
SPM_RUNTIME_DIR="/run/user/${SPM_UID}"

as_spm_systemd() {
  (cd /var/lib/spm && sudo -u spm -H env HOME=/var/lib/spm XDG_RUNTIME_DIR="${SPM_RUNTIME_DIR}" DBUS_SESSION_BUS_ADDRESS="unix:path=${SPM_RUNTIME_DIR}/bus" "$@")
}

echo "[P3] 1/8 Extracting pinned SPM archive to /opt/spm (read-only to spm)"
install -d -o root -g root -m 0755 /opt/spm
install -d -o spm -g spm -m 0750 /var/lib/spm/logs /var/lib/spm/reports /var/lib/spm/state /var/lib/spm/run

if [[ ! -f /opt/spm/VERSION ]]; then
  tar -xzf "${SPM_ARCHIVE}" --strip-components=1 -C /opt/spm
fi
chown -R root:root /opt/spm
chmod -R a+rX,go-w /opt/spm

for d in logs reports state run; do
  rm -rf "/opt/spm/${d}"
  ln -sfn "/var/lib/spm/${d}" "/opt/spm/${d}"
done

echo "[P3] 2/8 Creating Python 3.14 virtualenv and installing offline hashed wheels"
if [[ ! -x /opt/spm/.venv/bin/python ]]; then
  python3.14 -m venv /opt/spm/.venv
fi
/opt/spm/.venv/bin/pip install --no-index --find-links "${STAGE_DIR}/wheels" \
  --require-hashes -r "${STAGE_DIR}/requirements-py314.lock"
chown -R root:root /opt/spm/.venv
chmod -R a+rX,go-w /opt/spm/.venv

echo "[P3] 3/8 Generating fresh root-owned SPM secrets (DB password & admin password)"
install -d -o root -g root -m 0700 /etc/gstories/secrets
for sec in spm_db.password spm_admin.password; do
  p="/etc/gstories/secrets/${sec}"
  if [[ ! -f "${p}" ]]; then
    (umask 0177 && openssl rand -hex 24 > "${p}")
    chown root:root "${p}"
    chmod 0600 "${p}"
  fi
done

echo "[P3] 4/8 Loading pgvector OCI image into spm rootless Podman and verifying image ID"
systemctl start "user@${SPM_UID}.service"
# Copy OCI archive to a temp path readable by spm, then remove
install -o spm -g spm -m 0600 "${PG_OCI_TAR}" /var/lib/spm/pgvector-pg16.oci.tar
trap 'rm -f /var/lib/spm/pgvector-pg16.oci.tar' EXIT
load_out=$(as_spm_systemd podman load -i /var/lib/spm/pgvector-pg16.oci.tar)
echo "  ${load_out}"
rm -f /var/lib/spm/pgvector-pg16.oci.tar
loaded_id=$(as_spm_systemd podman image inspect "${EXPECTED_PG_IMAGE_ID}" --format '{{.Id}}')
if [[ "${loaded_id}" != "${EXPECTED_PG_IMAGE_ID}" ]]; then
  echo "ERROR: loaded Postgres image ID mismatch: ${loaded_id} != ${EXPECTED_PG_IMAGE_ID}" >&2
  exit 1
fi
as_spm_systemd podman tag "${EXPECTED_PG_IMAGE_ID}" localhost/pgvector-pg16:e7a
echo "  Verified AMDServer Postgres image ID: ${loaded_id}"

echo "[P3] 5/8 Creating Podman secret and rootless Postgres Quadlet under spm"
if ! as_spm_systemd podman secret inspect spm_db_password >/dev/null 2>&1; then
  as_spm_systemd podman secret create spm_db_password - < /etc/gstories/secrets/spm_db.password
fi

install -d -o spm -g spm -m 0750 /var/lib/spm/.config/containers/systemd
cat > /var/lib/spm/.config/containers/systemd/spm-postgres.container <<'EOF'
[Unit]
Description=SPM PostgreSQL 16 + pgvector (rootless Podman, 127.0.0.1:5432 only)
After=network-online.target

[Container]
Image=localhost/pgvector-pg16:e7a
Pull=never
ContainerName=spm-postgres
PublishPort=127.0.0.1:5432:5432
NoNewPrivileges=true
DropCapability=ALL
AddCapability=CHOWN DAC_OVERRIDE FOWNER SETGID SETUID
PidsLimit=256
PodmanArgs=--memory=2g

Environment=POSTGRES_INITDB_ARGS=--auth-local=scram-sha-256 --auth-host=scram-sha-256
Environment=POSTGRES_DB=spm
Environment=POSTGRES_USER=spm_user
Environment=POSTGRES_PASSWORD_FILE=/run/secrets/spm_db_password
Secret=spm_db_password,type=mount,target=/run/secrets/spm_db_password,uid=999,gid=999,mode=0400

Volume=spm_pgdata:/var/lib/postgresql/data

[Service]
Restart=on-failure
RestartSec=5
TimeoutStopSec=30

[Install]
WantedBy=default.target
EOF
chown spm:spm /var/lib/spm/.config/containers/systemd/spm-postgres.container
chmod 0640 /var/lib/spm/.config/containers/systemd/spm-postgres.container
restorecon -R /var/lib/spm/.config 2>/dev/null || true

as_spm_systemd systemctl --user daemon-reload
as_spm_systemd systemctl --user start spm-postgres.service

echo "[P3] Waiting for Postgres on 127.0.0.1:5432..."
for i in $(seq 1 60); do
  if as_spm_systemd podman exec spm-postgres pg_isready -U spm_user -d spm >/dev/null 2>&1; then
    echo "  Postgres ready."
    break
  fi
  if [[ "$i" -eq 60 ]]; then
    echo "ERROR: Postgres did not become ready" >&2
    as_spm_systemd systemctl --user status spm-postgres.service --no-pager >&2 || true
    exit 1
  fi
  sleep 1
done

echo "[P3] 6/8 Writing /etc/gstories/spm.env (non-secret config + LoadCredential *_FILE names)"
cat > /etc/gstories/spm.env <<EOF
PYTHONUTF8=1
SPM_HOST=127.0.0.1
SPM_PORT=5050
SPM_LAN_ACCESS=0
SPM_ADMIN_ENABLED=1
SPM_ADMIN_PASSWORD_FILE=spm_admin_password
SPM_ENGINE_HOST=127.0.0.1
SPM_ENGINE_PORT=4005
SPM_ENGINE_URL=http://127.0.0.1:4005
SPM_WORLD_DB=1
SPM_DB_CONTAINER=
SPM_RELOAD=0
SPM_REWRITE_LOCALHOST=0

BACKEND_LLM_URL=http://127.0.0.1:${CHAT_PORT}/v1
BACKEND_API_KEY_FILE=llm_chat_key
SPM_DEFAULT_MODEL=gstories-chat
SPM_LOCK_MODEL=1
SPM_CONTEXT_WINDOW_OVERRIDE=${CTX_SIZE}
SPM_MAX_TOKENS_CAP=4096

EMBEDDING_PROVIDER=openai_compat
EMBEDDING_URL=http://127.0.0.1:${EMBED_PORT}/v1
EMBEDDING_MODEL=Qwen3-Embedding-0.6B
EMBEDDING_API_KEY_FILE=llm_embed_key

POSTGRES_HOST=127.0.0.1
POSTGRES_PORT=5432
POSTGRES_DB=spm
POSTGRES_USER=spm_user
POSTGRES_PASSWORD_FILE=spm_db_password

SPM_SHADOW_ENABLED=false
SPM_CONTENT_LOG_LEVEL=INFO
SPM_CONFIG_PATH=/var/lib/spm/state/config.local.json
EOF
chmod 0644 /etc/gstories/spm.env

echo "[P3] 7/8 Running SPM database schema init and migrations (as spm, via LoadCredential)"
systemd-run --wait --pipe --collect \
  -p User=spm -p Group=spm \
  -p WorkingDirectory=/opt/spm \
  -p EnvironmentFile=/etc/gstories/spm.env \
  -p LoadCredential=spm_db_password:/etc/gstories/secrets/spm_db.password \
  -p LoadCredential=llm_chat_key:/etc/gstories/secrets/llm_chat.key \
  -p LoadCredential=llm_embed_key:/etc/gstories/secrets/llm_embed.key \
  -p LoadCredential=spm_admin_password:/etc/gstories/secrets/spm_admin.password \
  -p PrivateDevices=yes \
  /opt/spm/.venv/bin/python -m spm init --existing --yes --no-setup

echo "[P3] 8/8 Installing spm-engine.service and spm-proxy.service"
cat > /usr/local/sbin/wait-for-tcp.py <<'EOF'
#!/usr/bin/env python3
import socket, sys, time
host, port, timeout_s = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
deadline = time.monotonic() + timeout_s
while time.monotonic() < deadline:
    try:
        with socket.create_connection((host, port), timeout=1.0):
            sys.exit(0)
    except OSError:
        time.sleep(0.5)
sys.stderr.write(f"Timed out waiting for {host}:{port}\n")
sys.exit(1)
EOF
chmod 0755 /usr/local/sbin/wait-for-tcp.py

cat > /etc/systemd/system/spm-engine.service <<'EOF'
[Unit]
Description=SPM World Engine on 127.0.0.1:4005
Requires=egress-rules.service
After=egress-rules.service network.target

[Service]
Type=simple
User=spm
Group=spm
WorkingDirectory=/opt/spm
EnvironmentFile=/etc/gstories/spm.env
LoadCredential=spm_db_password:/etc/gstories/secrets/spm_db.password
ExecStartPre=/usr/bin/python3 /usr/local/sbin/wait-for-tcp.py 127.0.0.1 5432 60
ExecStart=/opt/spm/.venv/bin/python -m evennia_world.app
Restart=on-failure
RestartSec=5

PrivateDevices=yes
NoNewPrivileges=yes
PrivateTmp=yes
ProtectSystem=strict
ReadWritePaths=/var/lib/spm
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

cat > /etc/systemd/system/spm-proxy.service <<'EOF'
[Unit]
Description=SPM Proxy on 127.0.0.1:5050
Requires=egress-rules.service spm-engine.service
After=egress-rules.service spm-engine.service llm-chat@hauhau.service llm-embed.service

[Service]
Type=simple
User=spm
Group=spm
WorkingDirectory=/opt/spm
EnvironmentFile=/etc/gstories/spm.env
LoadCredential=spm_db_password:/etc/gstories/secrets/spm_db.password
LoadCredential=spm_admin_password:/etc/gstories/secrets/spm_admin.password
LoadCredential=llm_chat_key:/etc/gstories/secrets/llm_chat.key
LoadCredential=llm_embed_key:/etc/gstories/secrets/llm_embed.key
ExecStartPre=/usr/bin/python3 /usr/local/sbin/wait-for-tcp.py 127.0.0.1 5432 60
ExecStartPre=/usr/bin/python3 /usr/local/sbin/wait-for-tcp.py 127.0.0.1 4005 30
ExecStart=/opt/spm/.venv/bin/python -m proxy.main
Restart=on-failure
RestartSec=5

PrivateDevices=yes
NoNewPrivileges=yes
PrivateTmp=yes
ProtectSystem=strict
ReadWritePaths=/var/lib/spm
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

restorecon /etc/systemd/system/spm-engine.service /etc/systemd/system/spm-proxy.service /usr/local/sbin/wait-for-tcp.py 2>/dev/null || true
systemctl daemon-reload
systemctl enable --now spm-engine.service spm-proxy.service

echo "[P3] Waiting for SPM engine (4005) and proxy (5050) /health..."
for port in 4005 5050; do
  ok=0
  for _ in $(seq 1 45); do
    if curl -fsS "http://127.0.0.1:${port}/health" >/dev/null 2>&1; then
      ok=1
      break
    fi
    sleep 1
  done
  if [[ "$ok" -ne 1 ]]; then
    echo "ERROR: SPM port ${port} did not become healthy" >&2
    journalctl -u spm-engine.service -u spm-proxy.service -n 40 --no-pager >&2
    exit 1
  fi
  echo "  port ${port}: $(curl -fsS "http://127.0.0.1:${port}/health")"
done
echo "[P3] SPM setup complete."
