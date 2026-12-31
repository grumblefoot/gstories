#!/usr/bin/env bash
# Proving Ground Job 4: stage pinned stack v0.1 sources on aiserver (as osmon, non-root).
#
# Fetches ONLY from pinned upstream GitHub repos, Docker Hub (digest-pinned), and PyPI
# (exact 24 wheels from amdserver/e7/staged_hashes.txt via --require-hashes).
# Never copies from aiserver's ../SillyTavern/SillyTavern/, SPM logs/qa-logs/backups, or AMDServer.
#
# Usage (on aiserver, as osmon):
#   bash nobility/proving_ground/stage_stack.sh
#
# Optional env vars:
#   STAGE_DIR       (default: ~/staging/proving-ground-stack-v01)
#   AISERVER_SPM    (default: ../../SillyTavern/SovereignPersistanceMesh relative to repo root;
#                    read-only git rev-parse ONLY for commit comparison against GitHub v0.6.0)
set -euo pipefail
umask 027

[[ "$(id -u)" -ne 0 ]] || { echo "stage_stack: run as osmon, not root" >&2; exit 1; }

HERE="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
REPO_ROOT="$(cd -- "${HERE}/../.." && pwd -P)"
STAGED_HASHES="${REPO_ROOT}/amdserver/e7/staged_hashes.txt"
AISERVER_SPM="${AISERVER_SPM:-$(cd -- "${REPO_ROOT}/../.." && pwd -P)/SillyTavern/SovereignPersistanceMesh}"
STAGE_DIR="${STAGE_DIR:-${HOME}/staging/proving-ground-stack-v01}"

# --- Pinned upstream sources (ANSWERS.md 2026-12-31) ---
readonly SPM_GIT="https://github.com/grumblefoot/SovereignPersonaMesh.git"
readonly SPM_TAG="v0.6.0"
readonly SPM_COMMIT="6586fa94735f3649463eb731d346b53d6728919e"
readonly SPM_EXT_GIT="https://github.com/grumblefoot/SillyTavern-SPM.git"

readonly ST_GIT="https://github.com/SillyTavern/SillyTavern.git"
readonly ST_TAG="1.20.2"
readonly ST_COMMIT="ee4bd4fd7bcafc58e35bbad0df2af8b8498859e4"
readonly ST_TARBALL_URL="https://github.com/SillyTavern/SillyTavern/archive/refs/tags/${ST_TAG}.tar.gz"
readonly ST_TARBALL_SHA256="f4d373a5b8f4a644e064204d057304051fbcc9da2cb1fe4cb0344a61906c798f"

readonly PG_IMAGE="docker.io/pgvector/pgvector:pg16@sha256:1d533553fefe4f12e5d80c7b80622ba0c382abb5758856f52983d8789179f0fb"
readonly PG_IMAGE_ID="5fa1d4c74299c466a1a051ed66ce7a44b69cf27b66444a202f7e5592963ed596"

# Disable git credential prompts and hooks for unauthenticated HTTPS clones.
export GIT_TERMINAL_PROMPT=0
GIT_SAFE=(-c core.hooksPath=/dev/null -c credential.helper= -c protocol.version=2)

TMP=""
cleanup() { [[ -n "$TMP" ]] && rm -rf -- "$TMP"; return 0; }
trap cleanup EXIT

die() { echo "stage_stack: ERROR: $*" >&2; exit 1; }

for tool in git curl tar sha256sum python3.14 python3 node npm podman diff; do
  command -v "$tool" >/dev/null 2>&1 || die "required tool missing: $tool"
done
[[ -f "${STAGED_HASHES}" ]] || die "missing ${STAGED_HASHES}"

[[ "${STAGE_DIR}" == /* ]] || { echo "stage_stack: ERROR: STAGE_DIR must be an absolute path" >&2; exit 1; }
node_ver="$(node --version 2>/dev/null || true)"
[[ "${node_ver}" == v26.* ]] || { echo "stage_stack: ERROR: expected Node v26.x, got '${node_ver}'" >&2; exit 1; }

mkdir -p "${STAGE_DIR}"
rm -f -- "${STAGE_DIR}/SHA256SUMS"
TMP="$(mktemp -d)"

# ---------------------------------------------------------------------------
# 1. SPM from GitHub (tag v0.6.0, commit 6586fa94...) + compare vs aiserver
# ---------------------------------------------------------------------------
echo "[stage] 1/6 Fetching SPM ${SPM_TAG} from GitHub (${SPM_GIT})"
git "${GIT_SAFE[@]}" clone --quiet --depth 1 --branch "${SPM_TAG}" "${SPM_GIT}" "${TMP}/spm-repo"
gh_spm_commit="$(git -C "${TMP}/spm-repo" rev-parse "refs/tags/${SPM_TAG}^{commit}")"
echo "  GitHub ${SPM_TAG} commit: ${gh_spm_commit}"

if [[ -d "${AISERVER_SPM}/.git" ]]; then
  local_spm_commit="$(git -C "${AISERVER_SPM}" rev-parse "${SPM_TAG}^{commit}" 2>/dev/null || echo "MISSING")"
  echo "  aiserver ${SPM_TAG} commit: ${local_spm_commit}"
  printf 'github_tag=%s\ngithub_commit=%s\naiserver_commit=%s\nmatch=%s\n' \
    "${SPM_TAG}" "${gh_spm_commit}" "${local_spm_commit}" \
    "$([[ "${gh_spm_commit}" == "${local_spm_commit}" ]] && echo true || echo false)" \
    > "${STAGE_DIR}/spm_commit_compare.txt"
  if [[ "${gh_spm_commit}" != "${local_spm_commit}" ]]; then
    die "FINDING: GitHub ${SPM_TAG} (${gh_spm_commit}) != aiserver ${SPM_TAG} (${local_spm_commit}); report without picking"
  fi
  echo "  GitHub ${SPM_TAG} matches aiserver ${SPM_TAG}"
elif [[ "${SKIP_AISERVER_SPM_COMPARE:-0}" == "1" ]]; then
  printf 'github_tag=%s\ngithub_commit=%s\naiserver_commit=SKIPPED\nmatch=skipped\n' \
    "${SPM_TAG}" "${gh_spm_commit}" > "${STAGE_DIR}/spm_commit_compare.txt"
  echo "  NOTE: skipped aiserver SPM comparison (SKIP_AISERVER_SPM_COMPARE=1)"
else
  die "aiserver SPM checkout not found at ${AISERVER_SPM} (set AISERVER_SPM or SKIP_AISERVER_SPM_COMPARE=1)"
fi

[[ "${gh_spm_commit}" == "${SPM_COMMIT}" ]] \
  || die "GitHub ${SPM_TAG} commit ${gh_spm_commit} != expected ${SPM_COMMIT}"

git -C "${TMP}/spm-repo" archive --format=tar.gz --prefix=spm/ "${SPM_COMMIT}" \
  -o "${STAGE_DIR}/spm-${SPM_COMMIT:0:12}.tar.gz"
git -C "${TMP}/spm-repo" show "${SPM_COMMIT}:requirements.txt" > "${STAGE_DIR}/requirements.txt"

# ---------------------------------------------------------------------------
# 2. Compare separate SillyTavern-SPM repo vs SPM's st_extension/SPM-Chat-ID
#    (record hash comparison only; NEVER install the separate repo)
# ---------------------------------------------------------------------------
echo "[stage] 2/6 Comparing ${SPM_EXT_GIT} against SPM's st_extension/SPM-Chat-ID (not installed)"
mkdir -p "${TMP}/ext-from-spm"
git -C "${TMP}/spm-repo" archive "${SPM_COMMIT}" st_extension/SPM-Chat-ID \
  | tar -x --strip-components=2 -C "${TMP}/ext-from-spm"

git "${GIT_SAFE[@]}" clone --quiet --depth 1 "${SPM_EXT_GIT}" "${TMP}/ext-separate"
ext_sep_commit="$(git -C "${TMP}/ext-separate" rev-parse HEAD)"
echo "  SillyTavern-SPM HEAD: ${ext_sep_commit}"

python3 -I - "${TMP}/ext-from-spm" "${TMP}/ext-separate" "${STAGE_DIR}/spm_extension_compare.txt" <<'PYEOF'
import hashlib, os, sys

dir_a, dir_b, out_path = sys.argv[1:4]

def hash_tree(root):
    res = {}
    for dp, dns, fns in os.walk(root):
        dns[:] = sorted(d for d in dns if d != ".git")
        for fn in sorted(fns):
            p = os.path.join(dp, fn)
            rel = os.path.relpath(p, root)
            if os.path.islink(p):
                res[rel] = f"SYMLINK:{os.readlink(p)}"
            else:
                h = hashlib.sha256()
                with open(p, "rb") as f:
                    for chunk in iter(lambda: f.read(65536), b""):
                        h.update(chunk)
                res[rel] = h.hexdigest()
    return res

a = hash_tree(dir_a)
b = hash_tree(dir_b)
all_keys = sorted(set(a) | set(b))
lines = [
    f"spm_commit_ext_files={len(a)} separate_repo_files={len(b)}",
    f"exact_match={a == b}",
]
for k in all_keys:
    va = a.get(k, "<missing>")
    vb = b.get(k, "<missing>")
    status = "MATCH" if va == vb else "DIFF"
    lines.append(f"{status}\t{k}\tspm={va}\tseparate={vb}")
with open(out_path, "w", encoding="utf-8") as f:
    f.write("\n".join(lines) + "\n")
print(f"  extension comparison: exact_match={a == b} (spm={len(a)} files, separate={len(b)} files)")
PYEOF

# ---------------------------------------------------------------------------
# 3. Python 3.14 wheels (exact 24 wheels from amdserver/e7/staged_hashes.txt)
# ---------------------------------------------------------------------------
echo "[stage] 3/6 Downloading exact 24 Python 3.14 wheels pinned in staged_hashes.txt"
python3 -I - "${STAGED_HASHES}" "${STAGE_DIR}/requirements-py314.lock" "${TMP}/expected_wheels.sha256" <<'PYEOF'
import re, sys

manifest, lock_out, sha_out = sys.argv[1:4]
lock_lines = ["# Generated deterministically from amdserver/e7/staged_hashes.txt\n"]
sha_lines = []
count = 0
with open(manifest, "r", encoding="utf-8") as f:
    for line in f:
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split("\t")
        if len(parts) < 3 or not parts[0].startswith("wheels/"):
            continue
        whl = parts[0].split("/", 1)[1]
        digest = parts[2]
        m = re.match(r"^([A-Za-z0-9_]+)-([A-Za-z0-9_.+!]+)-", whl)
        if not m:
            raise SystemExit(f"Cannot parse wheel filename: {whl}")
        pkg = m.group(1).replace("_", "-")
        ver = m.group(2)
        lock_lines.append(f"{pkg}=={ver} \\\n    --hash=sha256:{digest}\n")
        sha_lines.append(f"{digest}  {whl}\n")
        count += 1

if count != 24:
    raise SystemExit(f"Expected 24 wheels in staged_hashes.txt, found {count}")
with open(lock_out, "w", encoding="utf-8") as f:
    f.writelines(lock_lines)
with open(sha_out, "w", encoding="utf-8") as f:
    f.writelines(sha_lines)
print(f"  wrote {count} pinned wheel entries to requirements-py314.lock")
PYEOF

rm -rf -- "${STAGE_DIR}/wheels"
mkdir -p "${STAGE_DIR}/wheels"
python3.14 -m pip download \
  --quiet \
  --dest "${STAGE_DIR}/wheels" \
  --python-version 3.14 \
  --platform manylinux_2_28_x86_64 \
  --platform manylinux_2_17_x86_64 \
  --platform manylinux2014_x86_64 \
  --implementation cp \
  --only-binary=:all: \
  --require-hashes \
  -r "${STAGE_DIR}/requirements-py314.lock"

(cd "${STAGE_DIR}/wheels" && sha256sum -c --quiet "${TMP}/expected_wheels.sha256")
echo "  all 24 wheels verified against staged_hashes.txt"

# ---------------------------------------------------------------------------
# 4. Postgres pgvector OCI archive (digest + image ID pinned)
# ---------------------------------------------------------------------------
echo "[stage] 4/6 Pulling digest-pinned Postgres pgvector image"
podman pull --quiet "${PG_IMAGE}" >/dev/null
actual_pg_id="$(podman image inspect "${PG_IMAGE}" --format '{{.Id}}')"
[[ "${actual_pg_id}" == "${PG_IMAGE_ID}" ]] \
  || die "Postgres image ID mismatch: expected ${PG_IMAGE_ID}, got ${actual_pg_id}"
podman tag "${PG_IMAGE_ID}" localhost/pgvector-pg16:e7a
rm -f -- "${STAGE_DIR}/pgvector-pg16.oci.tar"
podman save --quiet --format oci-archive -o "${STAGE_DIR}/pgvector-pg16.oci.tar" localhost/pgvector-pg16:e7a
echo "  verified pgvector image ID ${actual_pg_id}"

# ---------------------------------------------------------------------------
# 5. SillyTavern 1.20.2 from GitHub + tarball cross-check + npm ci + SPM-Chat-ID
# ---------------------------------------------------------------------------
echo "[stage] 5/6 Fetching and building SillyTavern ${ST_TAG} (Node $(node --version))"
curl -fsSL --proto '=https' --tlsv1.2 --max-filesize 134217728 \
  -o "${TMP}/SillyTavern-${ST_TAG}.tar.gz" "${ST_TARBALL_URL}"
echo "${ST_TARBALL_SHA256}  ${TMP}/SillyTavern-${ST_TAG}.tar.gz" | sha256sum -c --quiet -

git "${GIT_SAFE[@]}" init --quiet "${TMP}/st-git"
git "${GIT_SAFE[@]}" -C "${TMP}/st-git" fetch --quiet --depth 1 "${ST_GIT}" "refs/tags/${ST_TAG}:refs/tags/${ST_TAG}"
actual_st_commit="$(git -C "${TMP}/st-git" rev-parse "refs/tags/${ST_TAG}^{commit}")"
[[ "${actual_st_commit}" == "${ST_COMMIT}" ]] \
  || die "SillyTavern ${ST_TAG} commit ${actual_st_commit} != expected ${ST_COMMIT}"

mkdir -p "${TMP}/st-fromgit" "${TMP}/st-build"
git -C "${TMP}/st-git" archive "${ST_COMMIT}" | tar -x -C "${TMP}/st-fromgit"
tar -xzf "${TMP}/SillyTavern-${ST_TAG}.tar.gz" -C "${TMP}/st-build" --strip-components=1
diff -r --no-dereference "${TMP}/st-fromgit" "${TMP}/st-build" >/dev/null \
  || die "SillyTavern ${ST_TAG} release tarball differs from git commit ${ST_COMMIT}"
python3 -I -c 'import json,sys; v=json.load(open(sys.argv[1]))["version"]; sys.exit(v != sys.argv[2])' \
  "${TMP}/st-build/package.json" "${ST_TAG}"

(cd "${TMP}/st-build" && npm_config_userconfig=/dev/null npm_config_cache="${TMP}/npm-cache" npm ci --no-audit --no-fund --omit=dev)

# Install SPM-Chat-ID extension from the GitHub SPM commit (never from separate repo)
mkdir -p "${TMP}/st-build/public/scripts/extensions/third-party/SPM-Chat-ID"
cp -a "${TMP}/ext-from-spm/." "${TMP}/st-build/public/scripts/extensions/third-party/SPM-Chat-ID/"

# Verify no symlink escapes the build tree (S8-R6, covering both npm_modules and SPM-Chat-ID)
python3 -I - "${TMP}/st-build" <<'PYEOF'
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
                raise SystemExit(f"Escaping symlink: {p} -> {t}")
print(f"  verified {count} symlinks confined to SillyTavern build tree")
PYEOF

mv "${TMP}/st-build" "${TMP}/build"
tar -czf "${STAGE_DIR}/SillyTavern-${ST_TAG}-built-node26.tar.gz" -C "${TMP}" build
echo "  built SillyTavern-${ST_TAG}-built-node26.tar.gz"

# ---------------------------------------------------------------------------
# 6. Copy reviewed repo helper files into STAGE_DIR and write manifest
# ---------------------------------------------------------------------------
echo "[stage] 6/6 Copying repo scripts and writing SHA-256 manifest"
for f in \
  amdserver/e7/p3_spm.sh \
  amdserver/e7/p4_setup_accounts.sh \
  amdserver/e7/stfront.py \
  amdserver/e7/stfront_allowlist.json \
  amdserver/e7/probe_stfront_live.py \
  amdserver/e8/h1/egress.nft \
  nobility/proving_ground/stack_stubs/llm_stub.py \
  nobility/proving_ground/stack_stubs/install_stack_guest.sh; do
  cp -- "${REPO_ROOT}/${f}" "${STAGE_DIR}/$(basename "${f}")"
done

(
  cd "${STAGE_DIR}"
  sha256sum \
    "spm-${SPM_COMMIT:0:12}.tar.gz" \
    "requirements.txt" \
    "requirements-py314.lock" \
    "pgvector-pg16.oci.tar" \
    "SillyTavern-${ST_TAG}-built-node26.tar.gz" \
    "spm_commit_compare.txt" \
    "spm_extension_compare.txt" \
    "stfront.py" \
    "stfront_allowlist.json" \
    "p3_spm.sh" \
    "p4_setup_accounts.sh" \
    "probe_stfront_live.py" \
    "egress.nft" \
    "llm_stub.py" \
    "install_stack_guest.sh" > "${STAGE_DIR}/.SHA256SUMS.tmp"
  mv -f -- "${STAGE_DIR}/.SHA256SUMS.tmp" "${STAGE_DIR}/SHA256SUMS"
)
echo "[stage] Done. Manifest: ${STAGE_DIR}/SHA256SUMS"

