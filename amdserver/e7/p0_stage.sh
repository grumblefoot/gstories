#!/usr/bin/env bash
# Plan E step 7a — P0: Stage and verify all artifacts on aiserver, then copy to AMDServer.
#
# Re-runnable staging script. Holds no secrets, IPs, MACs, serials or household hostnames.
# Usage:
#   AMDSERVER_HOST=<lan-host> SSH_KEY=~/.ssh/amdserver_test bash amdserver/e7/p0_stage.sh [--copy-only]
#
# Optional env vars:
#   STAGE_DIR       (default: ~/staging/amdserver-e7a)
#   SPM_REPO        (default: ../SillyTavern/SovereignPersistanceMesh)
#   AMDSERVER_USER  (default: amdserveradmin)
#   REMOTE_STAGE    (default: ~/staging-e7a)
#   HASH_MANIFEST   (default: amdserver/e7/staged_hashes.txt)

set -euo pipefail

# --- Pinned inputs ---
SPM_COMMIT="6586fa94735f3649463eb731d346b53d6728919e"
ST_TAG="1.20.1"
ST_TARBALL_URL="https://github.com/SillyTavern/SillyTavern/archive/refs/tags/${ST_TAG}.tar.gz"
ST_TARBALL_SHA256="1b017901a81ced36926172a1636a95f5647e9fcb9ac11d468ce5c3cf5ac2e08d"

PG_IMAGE="docker.io/pgvector/pgvector:pg16@sha256:1d533553fefe4f12e5d80c7b80622ba0c382abb5758856f52983d8789179f0fb"
PG_IMAGE_ID="5fa1d4c74299c466a1a051ed66ce7a44b69cf27b66444a202f7e5592963ed596"

EMBED_URL="https://huggingface.co/Qwen/Qwen3-Embedding-0.6B-GGUF/resolve/main/Qwen3-Embedding-0.6B-Q8_0.gguf"
EMBED_SHA256="06507c7b42688469c4e7298b0a1e16deff06caf291cf0a5b278c308249c3e439"

HAUHAU_REMOTE_PATH="/srv/models/gguf/Gemma4-26B-A4B-QAT-Uncensored-HauhauCS-Balanced-Q4_K_M.gguf"
HAUHAU_URL="https://huggingface.co/HauhauCS/Gemma4-26B-A4B-QAT-Uncensored-HauhauCS-Balanced-MTP/resolve/main/Gemma4-26B-A4B-QAT-Uncensored-HauhauCS-Balanced-Q4_K_M.gguf"
HAUHAU_SHA256="3c13133469e431312fffb8b1d9c85ae42199e6bb5746ea1da84e8ddf2097d73c"

TS_VERSION="1.98.9"
TS_RPM="tailscale_${TS_VERSION}_x86_64.rpm"
TS_RPM_URL="https://pkgs.tailscale.com/stable/fedora/x86_64/${TS_RPM}"
TS_RPM_SHA256="8e25a1f87c468a04f345af04127a1575a6884551405f3e005f4b76837a84dd05"
TS_GPG_URL="https://pkgs.tailscale.com/stable/fedora/repo.gpg"
TS_GPG_SHA256="53c6f7dfbd774839d9f37e6c5022ba952108aba9a0e556a56f292a9eb605d7cf"

STAGE_DIR="${STAGE_DIR:-${HOME}/staging/amdserver-e7a}"
SPM_REPO="${SPM_REPO:-../SillyTavern/SovereignPersistanceMesh}"
AMDSERVER_USER="${AMDSERVER_USER:-amdserveradmin}"
REMOTE_STAGE="${REMOTE_STAGE:-~/staging-e7a}"
HASH_MANIFEST="${HASH_MANIFEST:-amdserver/e7/staged_hashes.txt}"
SSH_KEY="${SSH_KEY:-${HOME}/.ssh/amdserver_test}"
COPY_ONLY=0

if [[ "${1:-}" == "--copy-only" ]]; then
  COPY_ONLY=1
fi

verify_sha256() {
  local file="$1"
  local expected="$2"
  local actual
  actual=$(sha256sum "$file" | awk '{print $1}')
  if [[ "$actual" != "$expected" ]]; then
    echo "ERROR: SHA-256 mismatch for $file: expected $expected, got $actual" >&2
    exit 1
  fi
}

if [[ "$COPY_ONLY" -eq 0 ]]; then
  mkdir -p "$STAGE_DIR/wheels" "$STAGE_DIR/tailscale" "$STAGE_DIR/sillytavern"

  echo "[P0] 1/6 SPM git archive (${SPM_COMMIT})"
  git -C "$SPM_REPO" cat-file -e "${SPM_COMMIT}^{commit}"
  git -C "$SPM_REPO" archive --format=tar.gz --prefix=spm/ "$SPM_COMMIT" \
    -o "$STAGE_DIR/spm-${SPM_COMMIT:0:12}.tar.gz"
  git -C "$SPM_REPO" show "${SPM_COMMIT}:requirements.txt" > "$STAGE_DIR/requirements.txt"

  echo "[P0] 2/6 Python 3.14 hashed lock & manylinux_2_28_x86_64 wheels"
  if [[ ! -f "$STAGE_DIR/requirements-py314.lock" ]]; then
    uv pip compile "$STAGE_DIR/requirements.txt" \
      --python-version 3.14 \
      --python-platform x86_64-manylinux_2_28 \
      --generate-hashes \
      --no-emit-index-url \
      -o "$STAGE_DIR/requirements-py314.lock"
  fi
  rm -rf "$STAGE_DIR/wheels" && mkdir -p "$STAGE_DIR/wheels"
  python3.14 -m pip download \
    --dest "$STAGE_DIR/wheels" \
    --python-version 3.14 \
    --platform manylinux_2_28_x86_64 \
    --platform manylinux_2_17_x86_64 \
    --platform manylinux2014_x86_64 \
    --implementation cp \
    --only-binary=:all: \
    --require-hashes \
    -r "$STAGE_DIR/requirements-py314.lock"

  echo "[P0] 3/6 Postgres pgvector OCI archive"
  podman pull "$PG_IMAGE"
  actual_pg_id=$(podman image inspect "$PG_IMAGE" --format '{{.Id}}')
  if [[ "$actual_pg_id" != "$PG_IMAGE_ID" ]]; then
    echo "ERROR: Postgres image ID mismatch: expected $PG_IMAGE_ID, got $actual_pg_id" >&2
    exit 1
  fi
  if [[ ! -f "$STAGE_DIR/pgvector-pg16.oci.tar" ]]; then
    podman tag "$PG_IMAGE_ID" localhost/pgvector-pg16:e7a
    podman save --format oci-archive -o "$STAGE_DIR/pgvector-pg16.oci.tar" localhost/pgvector-pg16:e7a
  fi

  echo "[P0] 4/6 Embedding model (Qwen3-Embedding-0.6B-Q8_0.gguf)"
  if [[ ! -f "$STAGE_DIR/Qwen3-Embedding-0.6B-Q8_0.gguf" ]]; then
    curl -fsSL -o "$STAGE_DIR/Qwen3-Embedding-0.6B-Q8_0.gguf" "$EMBED_URL"
  fi
  verify_sha256 "$STAGE_DIR/Qwen3-Embedding-0.6B-Q8_0.gguf" "$EMBED_SHA256"

  echo "[P0] 5/6 SillyTavern ${ST_TAG} + SPM-Chat-ID extension (Node $(node --version))"
  if [[ ! -f "$STAGE_DIR/sillytavern/SillyTavern-${ST_TAG}.tar.gz" ]]; then
    curl -fsSL -o "$STAGE_DIR/sillytavern/SillyTavern-${ST_TAG}.tar.gz" "$ST_TARBALL_URL"
  fi
  verify_sha256 "$STAGE_DIR/sillytavern/SillyTavern-${ST_TAG}.tar.gz" "$ST_TARBALL_SHA256"

  if [[ ! -f "$STAGE_DIR/SillyTavern-${ST_TAG}-built-node26.tar.gz" ]]; then
    rm -rf "$STAGE_DIR/sillytavern/build"
    mkdir -p "$STAGE_DIR/sillytavern/build"
    tar -xzf "$STAGE_DIR/sillytavern/SillyTavern-${ST_TAG}.tar.gz" \
      -C "$STAGE_DIR/sillytavern/build" --strip-components=1
    (cd "$STAGE_DIR/sillytavern/build" && npm ci --no-audit --no-fund --omit=dev)
    # Verify no symlink escapes the build tree (S8-R6)
    python3 - "$STAGE_DIR/sillytavern/build" <<'PYEOF'
import os, sys
root = os.path.realpath(sys.argv[1])
for dp, dns, fns in os.walk(root, followlinks=False):
    for n in dns + fns:
        p = os.path.join(dp, n)
        if os.path.islink(p):
            t = os.path.realpath(p)
            if not (t == root or t.startswith(root + os.sep)):
                raise SystemExit(f"Escaping symlink: {p} -> {t}")
PYEOF
    mkdir -p "$STAGE_DIR/sillytavern/build/public/scripts/extensions/third-party/SPM-Chat-ID"
    git -C "$SPM_REPO" archive "$SPM_COMMIT" st_extension/SPM-Chat-ID \
      | tar -x --strip-components=2 \
        -C "$STAGE_DIR/sillytavern/build/public/scripts/extensions/third-party/SPM-Chat-ID"
    tar -czf "$STAGE_DIR/SillyTavern-${ST_TAG}-built-node26.tar.gz" \
      -C "$STAGE_DIR/sillytavern" build
  fi

  echo "[P0] 6/6 Tailscale ${TS_VERSION} RPM & GPG signature check"
  if [[ ! -f "$STAGE_DIR/tailscale/repo.gpg" ]]; then
    curl -fsSL -o "$STAGE_DIR/tailscale/repo.gpg" "$TS_GPG_URL"
  fi
  verify_sha256 "$STAGE_DIR/tailscale/repo.gpg" "$TS_GPG_SHA256"
  if [[ ! -f "$STAGE_DIR/tailscale/${TS_RPM}" ]]; then
    curl -fsSL -o "$STAGE_DIR/tailscale/${TS_RPM}" "$TS_RPM_URL"
  fi
  verify_sha256 "$STAGE_DIR/tailscale/${TS_RPM}" "$TS_RPM_SHA256"
  tmpdb=$(mktemp -d)
  trap 'rm -rf "$tmpdb"' EXIT
  rpmkeys --dbpath="$tmpdb" --import "$STAGE_DIR/tailscale/repo.gpg"
  rpmkeys --dbpath="$tmpdb" --checksig "$STAGE_DIR/tailscale/${TS_RPM}"
fi

if [[ -n "${AMDSERVER_HOST:-}" ]]; then
  echo "[P0] Copying staged files to AMDServer (${REMOTE_STAGE}) and verifying SHA-256..."
  SSH_OPTS=(-i "$SSH_KEY" -o ForwardAgent=no -o BatchMode=yes)
  ssh "${SSH_OPTS[@]}" "${AMDSERVER_USER}@${AMDSERVER_HOST}" \
    "mkdir -p ${REMOTE_STAGE}/wheels ${REMOTE_STAGE}/tailscale"
  rsync -av --checksum -e "ssh ${SSH_OPTS[*]}" \
    "$STAGE_DIR/spm-${SPM_COMMIT:0:12}.tar.gz" \
    "$STAGE_DIR/requirements.txt" \
    "$STAGE_DIR/requirements-py314.lock" \
    "$STAGE_DIR/pgvector-pg16.oci.tar" \
    "$STAGE_DIR/Qwen3-Embedding-0.6B-Q8_0.gguf" \
    "$STAGE_DIR/SillyTavern-${ST_TAG}-built-node26.tar.gz" \
    "${AMDSERVER_USER}@${AMDSERVER_HOST}:${REMOTE_STAGE}/"
  rsync -av --checksum -e "ssh ${SSH_OPTS[*]}" \
    "$STAGE_DIR/wheels/" \
    "${AMDSERVER_USER}@${AMDSERVER_HOST}:${REMOTE_STAGE}/wheels/"
  rsync -av --checksum -e "ssh ${SSH_OPTS[*]}" \
    "$STAGE_DIR/tailscale/${TS_RPM}" \
    "$STAGE_DIR/tailscale/repo.gpg" \
    "${AMDSERVER_USER}@${AMDSERVER_HOST}:${REMOTE_STAGE}/tailscale/"

  # Build remote sha256sum check list from local staged files + HauhauCS on AMDServer
  (
    cd "$STAGE_DIR"
    sha256sum \
      "spm-${SPM_COMMIT:0:12}.tar.gz" \
      "requirements.txt" \
      "requirements-py314.lock" \
      "pgvector-pg16.oci.tar" \
      "Qwen3-Embedding-0.6B-Q8_0.gguf" \
      "SillyTavern-${ST_TAG}-built-node26.tar.gz" \
      "tailscale/${TS_RPM}" \
      "tailscale/repo.gpg" \
      wheels/*.whl
  ) | ssh "${SSH_OPTS[@]}" "${AMDSERVER_USER}@${AMDSERVER_HOST}" \
    "cd ${REMOTE_STAGE} && sha256sum -c -"

  echo "[P0] Verifying HauhauCS model on AMDServer..."
  ssh "${SSH_OPTS[@]}" "${AMDSERVER_USER}@${AMDSERVER_HOST}" \
    "echo '${HAUHAU_SHA256}  ${HAUHAU_REMOTE_PATH}' | sha256sum -c -"
  echo "[P0] All remote SHA-256 checks PASSED."
else
  echo "[P0] AMDSERVER_HOST not set; skipping remote copy/verify."
fi

