#!/usr/bin/env bash
# Plan E7b step G2, B0: build and export pinned Bailey OCI images on aiserver only (E-D8).
# AMDServer downloads nothing; these OCI archives + SHA-256 manifest are staged for transfer.
#
# Usage:
#   bash castle/bailey/b0/b0_build_images.sh [--out-dir DIR]
#
# Inputs (on aiserver):
#   - Pinned SillyTavern 1.20.2 archive: ~/staging/amdserver-st-1.20.2/SillyTavern-1.20.2-built-node26.tar.gz
#   - SPM repo tag v0.6.0 (6586fa94735f3649463eb731d346b53d6728919e)
#   - Digest-pinned base images:
#       docker.io/pgvector/pgvector:pg16@sha256:1d533553fefe4f12e5d80c7b80622ba0c382abb5758856f52983d8789179f0fb
#       docker.io/library/python:3.13-slim@sha256:70729b46c69b4f1e97c4822c1af3df53a1476cf5ddc6c087c0c10bc3a5678c2f
#       docker.io/library/node@sha256:a266399daba0040fc86e4be2b4f076df939265fe7f924814e71542bba94f9c9c
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
ST_ARCHIVE="${ST_ARCHIVE:-${HOME}/staging/amdserver-st-1.20.2/SillyTavern-1.20.2-built-node26.tar.gz}"
ST_ARCHIVE_SHA256="b0dbb9594e549987bd5fbdb8f4b78dc36a0f150a20770f77f657e727f5ded3c0"
SPM_REPO="${SPM_REPO:-${HOME}/Desktop/Experiments/SillyTavern/SovereignPersistanceMesh}"
SPM_TAG="v0.6.0"
SPM_COMMIT="6586fa94735f3649463eb731d346b53d6728919e"
PGVECTOR_REF="docker.io/pgvector/pgvector:pg16@sha256:1d533553fefe4f12e5d80c7b80622ba0c382abb5758856f52983d8789179f0fb"
OUT_DIR="${HOME}/staging/amdserver-bailey-b0"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --out-dir)
      [[ $# -ge 2 ]] || { echo "error: --out-dir requires a value" >&2; exit 2; }
      OUT_DIR="$2"
      shift 2
      ;;
    *)
      echo "usage: $0 [--out-dir DIR]" >&2
      exit 2
      ;;
  esac
done

# 1. Verify pinned inputs before building anything.
[[ -f "${ST_ARCHIVE}" ]] || { echo "error: missing ST archive: ${ST_ARCHIVE}" >&2; exit 1; }
ACTUAL_ST_SHA="$(sha256sum "${ST_ARCHIVE}" | awk '{print $1}')"
if [[ "${ACTUAL_ST_SHA}" != "${ST_ARCHIVE_SHA256}" ]]; then
  echo "error: ST archive SHA-256 mismatch: got ${ACTUAL_ST_SHA}, want ${ST_ARCHIVE_SHA256}" >&2
  exit 1
fi

ACTUAL_SPM_COMMIT="$(git -C "${SPM_REPO}" rev-parse "${SPM_TAG}^{commit}")"
if [[ "${ACTUAL_SPM_COMMIT}" != "${SPM_COMMIT}" ]]; then
  echo "error: SPM ${SPM_TAG} commit mismatch: got ${ACTUAL_SPM_COMMIT}, want ${SPM_COMMIT}" >&2
  exit 1
fi

mkdir -p "${OUT_DIR}"
WORKDIR="$(mktemp -d)"
trap 'rm -rf "${WORKDIR}"' EXIT

# 2. Tag pinned pgvector:pg16 image.
echo "[b0] verifying pinned pgvector:pg16..."
podman image exists "${PGVECTOR_REF}" || podman pull "${PGVECTOR_REF}"
podman tag "${PGVECTOR_REF}" localhost/bailey-pgvector:pg16

# 3. Build localhost/bailey-spm:v0.6.0 strictly from git archive of tag v0.6.0 (dev stays out).
echo "[b0] building localhost/bailey-spm:v0.6.0 from git archive ${SPM_COMMIT}..."
mkdir -p "${WORKDIR}/spm"
git -C "${SPM_REPO}" archive --format=tar "${SPM_COMMIT}" | tar -xf - -C "${WORKDIR}/spm"
podman build --pull=missing --no-cache \
  -f "${WORKDIR}/spm/config/Containerfile" \
  -t localhost/bailey-spm:v0.6.0 \
  "${WORKDIR}/spm"

# 4. Build localhost/bailey-st:1.20.2 offline (--network=none) from verified archive + pinned node:26-slim.
echo "[b0] building localhost/bailey-st:1.20.2..."
mkdir -p "${WORKDIR}/st"
tar -xzf "${ST_ARCHIVE}" -C "${WORKDIR}/st"
[[ -d "${WORKDIR}/st/build" && -f "${WORKDIR}/st/build/server.js" ]] || {
  echo "error: unexpected ST archive layout (missing build/server.js)" >&2
  exit 1
}
# Remove upstream .dockerignore/.containerignore: it strips /node_modules and
# /public/scripts/extensions/third-party (SPM-Chat-ID) from the pre-built archive.
rm -f "${WORKDIR}/st/build/.dockerignore" "${WORKDIR}/st/build/.containerignore"
podman build --pull=missing --no-cache --network=none \
  -f "${HERE}/Containerfile.st" \
  -t localhost/bailey-st:1.20.2 \
  "${WORKDIR}/st/build"

# 5. Offline smoke checks on built images (no network, no host mounts).
echo "[b0] smoke-checking built images..."
podman run --rm --network=none --entrypoint /bin/sh localhost/bailey-st:1.20.2 -ceu '
  test "$(id -u)" = "10002"
  test "$(id -g)" = "10002"
  if command -v npm >/dev/null 2>&1; then echo "FAIL: npm still present" >&2; exit 1; fi
  if command -v npx >/dev/null 2>&1; then echo "FAIL: npx still present" >&2; exit 1; fi
  if command -v corepack >/dev/null 2>&1; then echo "FAIL: corepack still present" >&2; exit 1; fi
  test -f /app/server.js
  test -d /app/node_modules/express
  test -f /app/public/scripts/extensions/third-party/SPM-Chat-ID/index.js
  test -f /var/lib/st/data/_errors/url-not-found.html
  test -f /var/lib/st/data/_css/user.css
  test ! -e /app/data
  node --check /app/server.js
'
podman run --rm --network=none --entrypoint /bin/sh localhost/bailey-spm:v0.6.0 -ceu '
  test "$(id -u)" = "10001"
  test "$(id -g)" = "10001"
  test -f /app/proxy/main.py
  test -f /app/evennia_world/app.py
  python -I -c "import fastapi, asyncpg, httpx, uvicorn, pydantic, yaml"
'

# 6. Export OCI archives (removing prior copies cleanly so podman save never fails).
echo "[b0] exporting OCI archives to ${OUT_DIR}..."
rm -f "${OUT_DIR}/bailey-pgvector-pg16.oci.tar" \
      "${OUT_DIR}/bailey-spm-v0.6.0.oci.tar" \
      "${OUT_DIR}/bailey-st-1.20.2.oci.tar"

podman save --format oci-archive -o "${OUT_DIR}/bailey-pgvector-pg16.oci.tar" localhost/bailey-pgvector:pg16
podman save --format oci-archive -o "${OUT_DIR}/bailey-spm-v0.6.0.oci.tar" localhost/bailey-spm:v0.6.0
podman save --format oci-archive -o "${OUT_DIR}/bailey-st-1.20.2.oci.tar" localhost/bailey-st:1.20.2

# 7. Seed library staging copy and write SHA-256 manifests.
echo "[b0] seeding staged curated library..."
rm -rf "${OUT_DIR}/library"
python3 -I "${HERE}/b0_seed_library.py" \
  --archive "${ST_ARCHIVE}" \
  --dest "${OUT_DIR}/library" \
  --manifest "${OUT_DIR}/library_manifest.sha256"

[[ -f "${HERE}/library_manifest.sha256" ]] || {
  echo "error: committed ${HERE}/library_manifest.sha256 is missing" >&2
  exit 1
}
cmp -s "${OUT_DIR}/library_manifest.sha256" "${HERE}/library_manifest.sha256" || {
  echo "error: generated library_manifest.sha256 differs from committed ${HERE}/library_manifest.sha256" >&2
  exit 1
}

(
  cd "${OUT_DIR}"
  sha256sum bailey-pgvector-pg16.oci.tar bailey-spm-v0.6.0.oci.tar bailey-st-1.20.2.oci.tar \
    > images.sha256
)

echo "[b0] image IDs & digests:"
podman inspect --format '{{.RepoTags}} id={{.Id}} digests={{.RepoDigests}}' \
  localhost/bailey-pgvector:pg16 \
  localhost/bailey-spm:v0.6.0 \
  localhost/bailey-st:1.20.2

echo "[b0] archive SHA-256s:"
cat "${OUT_DIR}/images.sha256"
echo "[b0] library files: $(wc -l < "${OUT_DIR}/library_manifest.sha256")"
