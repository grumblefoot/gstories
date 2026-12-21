#!/usr/bin/env bash
# Plan E step 7a — P2: Model server (llama.cpp ROCm chat + CPU embeddings) on AMDServer.
#
# Re-runnable script run on AMDServer as root (sudo). Holds no secrets or IP addresses.
#
# Usage (on AMDServer):
#   sudo bash p2_model_server.sh
#
# Optional env vars:
#   ADMIN_HOME  (default: /home/amdserveradmin)
#   STAGE_DIR   (default: /home/amdserveradmin/staging-e7a)
#   CHAT_PORT   (default: 8081)
#   EMBED_PORT  (default: 8082)
#   CTX_SIZE    (default: 262144)
#   MAX_TOKENS  (default: 4096)

set -euo pipefail

if [[ "$(id -u)" -ne 0 ]]; then
  echo "ERROR: run as root (sudo)" >&2
  exit 1
fi

ADMIN_HOME="${ADMIN_HOME:-/home/amdserveradmin}"
STAGE_DIR="${STAGE_DIR:-${ADMIN_HOME}/staging-e7a}"
LLAMA_BUILD="${ADMIN_HOME}/src/llama.cpp/build-rocm/bin"
CHAT_PORT="${CHAT_PORT:-8081}"
EMBED_PORT="${EMBED_PORT:-8082}"
CTX_SIZE="${CTX_SIZE:-262144}"
MAX_TOKENS="${MAX_TOKENS:-4096}"

HAUHAU_FILE="/srv/models/gguf/Gemma4-26B-A4B-QAT-Uncensored-HauhauCS-Balanced-Q4_K_M.gguf"
HAUHAU_SHA256="3c13133469e431312fffb8b1d9c85ae42199e6bb5746ea1da84e8ddf2097d73c"
EMBED_FILE="/srv/models/gguf/Qwen3-Embedding-0.6B-Q8_0.gguf"
EMBED_SHA256="06507c7b42688469c4e7298b0a1e16deff06caf291cf0a5b278c308249c3e439"

echo "[P2] 1/7 Installing gpu-tune.service"
install -o root -g root -m 0755 "${STAGE_DIR}/gpu-tune.sh" /usr/local/sbin/gpu-tune.sh
install -o root -g root -m 0644 "${STAGE_DIR}/gpu-tune.service" /etc/systemd/system/gpu-tune.service
restorecon /usr/local/sbin/gpu-tune.sh /etc/systemd/system/gpu-tune.service 2>/dev/null || true
systemctl daemon-reload
systemctl enable --now gpu-tune.service

echo "[P2] 2/7 Installing llama-server and shared libraries to /usr/local/"
install -d -o root -g root -m 0755 /usr/local/lib64/llama.cpp
install -o root -g root -m 0755 "${LLAMA_BUILD}/llama-server" /usr/local/bin/llama-server
cp -a "${LLAMA_BUILD}"/lib*.so* /usr/local/lib64/llama.cpp/
chown -R root:root /usr/local/lib64/llama.cpp
chmod -R a+rX,go-w /usr/local/lib64/llama.cpp
echo "/usr/local/lib64/llama.cpp" > /etc/ld.so.conf.d/llama-cpp.conf
ldconfig
restorecon -R /usr/local/bin/llama-server /usr/local/lib64/llama.cpp /etc/ld.so.conf.d/llama-cpp.conf 2>/dev/null || true

echo "[P2] 3/7 Staging and verifying read-only model files"
install -d -o root -g root -m 0755 /srv/models /srv/models/gguf
if [[ ! -f "${EMBED_FILE}" ]]; then
  install -o root -g root -m 0644 "${STAGE_DIR}/Qwen3-Embedding-0.6B-Q8_0.gguf" "${EMBED_FILE}"
fi
chown root:root "${HAUHAU_FILE}" "${EMBED_FILE}"
chmod 0644 "${HAUHAU_FILE}" "${EMBED_FILE}"
echo "${EMBED_SHA256}  ${EMBED_FILE}" | sha256sum -c -
echo "${HAUHAU_SHA256}  ${HAUHAU_FILE}" | sha256sum -c -

echo "[P2] 4/7 Generating fresh root-owned API key files (separate for chat and embeddings)"
install -d -o root -g root -m 0700 /etc/gstories /etc/gstories/secrets
chmod 0755 /etc/gstories
for keyname in llm_chat.key llm_embed.key; do
  keypath="/etc/gstories/secrets/${keyname}"
  if [[ ! -f "${keypath}" ]]; then
    (umask 0177 && openssl rand -hex 32 > "${keypath}")
    chown root:root "${keypath}"
    chmod 0600 "${keypath}"
  fi
done

echo "[P2] 5/7 Writing hauhau profile and systemd units"
install -d -o root -g root -m 0755 /etc/gstories/llm-profiles
cat > /etc/gstories/llm-profiles/hauhau.env <<EOF
MODEL_PATH=${HAUHAU_FILE}
MODEL_ALIAS=gstories-chat
CTX_SIZE=${CTX_SIZE}
MAX_TOKENS=${MAX_TOKENS}
EXTRA_ARGS=
EOF
chmod 0644 /etc/gstories/llm-profiles/hauhau.env

cat > /etc/systemd/system/llm-chat@.service <<EOF
[Unit]
Description=llama-server chat profile (%i) on 127.0.0.1:${CHAT_PORT}
Requires=egress-rules.service gpu-tune.service
After=egress-rules.service gpu-tune.service

[Service]
Type=simple
User=llm
Group=llm
EnvironmentFile=/etc/gstories/llm-profiles/%i.env
LoadCredential=api_key:/etc/gstories/secrets/llm_chat.key
ExecStart=/usr/local/bin/llama-server \\
  --host 127.0.0.1 \\
  --port ${CHAT_PORT} \\
  --alias \${MODEL_ALIAS} \\
  --no-webui \\
  --api-key-file %d/api_key \\
  --fit off \\
  --parallel 1 \\
  -fa on \\
  -ctk q8_0 \\
  -ctv q8_0 \\
  -ngl 99 \\
  -m \${MODEL_PATH} \\
  -c \${CTX_SIZE} \\
  -n \${MAX_TOKENS} \\
  \$EXTRA_ARGS
Restart=on-failure
RestartSec=5
TimeoutStartSec=180

# Device confinement (S2-R9, S5-R6): only /dev/kfd and both RX 6800 XT render nodes
DevicePolicy=closed
DeviceAllow=/dev/kfd rw
DeviceAllow=/dev/dri/renderD128 rw
DeviceAllow=/dev/dri/renderD129 rw

# Process confinement (S2-R7, S2-R10)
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

cat > /etc/systemd/system/llm-embed.service <<EOF
[Unit]
Description=llama-server CPU embeddings (Qwen3-Embedding-0.6B) on 127.0.0.1:${EMBED_PORT}
Requires=egress-rules.service
After=egress-rules.service

[Service]
Type=simple
User=llm
Group=llm
LoadCredential=api_key:/etc/gstories/secrets/llm_embed.key
ExecStart=/usr/local/bin/llama-server \\
  --host 127.0.0.1 \\
  --port ${EMBED_PORT} \\
  --alias Qwen3-Embedding-0.6B \\
  --embeddings \\
  --no-webui \\
  --api-key-file %d/api_key \\
  --device none \\
  -ngl 0 \\
  -c 8192 \\
  -m ${EMBED_FILE}
Restart=on-failure
RestartSec=5
TimeoutStartSec=60

# No GPU device access at all (S2-R9)
PrivateDevices=yes

# Process confinement (S2-R7, S2-R10)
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

echo "[P2] 6/7 Installing profile switch script (/usr/local/sbin/llm-switch.sh)"
cat > /usr/local/sbin/llm-switch.sh <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
PROFILE="${1:?Usage: llm-switch.sh <profile>}"
if [[ ! -f "/etc/gstories/llm-profiles/${PROFILE}.env" ]]; then
  echo "ERROR: unknown profile '${PROFILE}'" >&2
  exit 1
fi
for unit in $(systemctl list-units --plain --type=service --all --no-legend 'llm-chat@*.service' | awk '{print $1}'); do
  systemctl stop "$unit" || true
  systemctl disable "$unit" 2>/dev/null || true
done
systemctl enable --now "llm-chat@${PROFILE}.service"
systemctl is-active "llm-chat@${PROFILE}.service"
EOF
chmod 0755 /usr/local/sbin/llm-switch.sh
restorecon /etc/systemd/system/llm-chat@.service /etc/systemd/system/llm-embed.service /usr/local/sbin/llm-switch.sh 2>/dev/null || true

echo "[P2] 7/7 Enabling and starting llm-embed.service and llm-chat@hauhau.service"
systemctl daemon-reload
systemctl enable --now llm-embed.service
/usr/local/sbin/llm-switch.sh hauhau

echo "[P2] Waiting for /health on ${CHAT_PORT} and ${EMBED_PORT}..."
for port in "${EMBED_PORT}" "${CHAT_PORT}"; do
  ok=0
  for _ in $(seq 1 90); do
    if curl -fsS "http://127.0.0.1:${port}/health" >/dev/null 2>&1; then
      ok=1
      break
    fi
    sleep 1
  done
  if [[ "$ok" -ne 1 ]]; then
    echo "ERROR: llama-server on port ${port} did not become healthy" >&2
    journalctl -u "llm-chat@hauhau.service" -u llm-embed.service -n 40 --no-pager >&2
    exit 1
  fi
  echo "  port ${port}: healthy"
done
echo "[P2] Model server setup complete."

