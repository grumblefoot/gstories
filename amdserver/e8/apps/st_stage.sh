#!/usr/bin/env bash
# Plan E8 app update: stage SillyTavern 1.20.2 on aiserver, then copy it to AMDServer (E-D8: the box
# downloads nothing itself). Same build recipe as E7a P0 step 5. Holds no secrets, IPs or hostnames.
#
# Usage (on aiserver, as osmon):
#   AMDSERVER_HOST=<user@lan-host> bash amdserver/e8/apps/st_stage.sh
#   bash amdserver/e8/apps/st_stage.sh --no-copy     # build and check only, copy nothing
# Optional: STAGE_DIR (default ~/staging/amdserver-st-1.20.2), SSH_KEY, SPM_REPO, OLD_BUILD
#
# Checks (review round 1, docs/audits/st_1.20.2_update_review_gemini.md):
#  - the archive matches a pinned SHA-256, and its contents equal `git archive` of the pinned tag
#    commit fetched from GitHub (git checks object hashes, so the commit id pins the content);
#  - package-lock.json equals 1.20.1's apart from the version string, checked BEFORE `npm ci`;
#  - node_modules equals the running 1.20.1 build (files, symlink targets, directories: diff -r);
#  - no symlink leaves the tree; the SPM-Chat-ID extension comes from the same SPM commit as 1.20.1.
set -euo pipefail

ST_TAG="1.20.2"
ST_COMMIT="ee4bd4fd7bcafc58e35bbad0df2af8b8498859e4"   # tag 1.20.2 (GitHub API, 2026-12-29)
ST_URL="https://github.com/SillyTavern/SillyTavern/archive/refs/tags/${ST_TAG}.tar.gz"
ST_TARBALL_SHA256="f4d373a5b8f4a644e064204d057304051fbcc9da2cb1fe4cb0344a61906c798f"  # fetched 2026-12-29
ST_GIT="https://github.com/SillyTavern/SillyTavern.git"
SPM_COMMIT="6586fa94735f3649463eb731d346b53d6728919e"  # same as E7a P0
HERE="$(cd "$(dirname "$0")" && pwd)"
STAGE_DIR="${STAGE_DIR:-${HOME}/staging/amdserver-st-${ST_TAG}}"
SPM_REPO="${SPM_REPO:-$(cd "${HERE}/../../../.." && pwd)/SillyTavern/SovereignPersistanceMesh}"
OLD_BUILD="${OLD_BUILD:-${HOME}/staging/amdserver-e7a/SillyTavern-1.20.1-built-node26.tar.gz}"
SSH_KEY="${SSH_KEY:-${HOME}/.ssh/amdserver_test}"
OUT="SillyTavern-${ST_TAG}-built-node26.tar.gz"

NO_COPY=0; [[ "${1:-}" == "--no-copy" ]] && NO_COPY=1
(( NO_COPY )) || [[ -n "${AMDSERVER_HOST:-}" ]] || { echo "set AMDSERVER_HOST=user@host" >&2; exit 1; }
[[ -f "${OLD_BUILD}" ]] || { echo "missing 1.20.1 build ${OLD_BUILD}" >&2; exit 1; }
# The 1.20.1 build exactly as staged in E7a P0 (amdserver/e7/staged_hashes.txt)
echo "a32d30dca175bb45bf15a4fd2df6e085b8f293e45dfb36f8cb521dd0f8afd3df  ${OLD_BUILD}" | sha256sum -c --quiet -
git -C "${SPM_REPO}" cat-file -e "${SPM_COMMIT}^{commit}"
mkdir -p "${STAGE_DIR}"
cd "${STAGE_DIR}"

echo "[stage] 1/6 download ${ST_TAG} and check it against the pinned commit"
[[ -f "SillyTavern-${ST_TAG}.tar.gz" ]] || curl -fsSL -o "SillyTavern-${ST_TAG}.tar.gz" "${ST_URL}"
echo "${ST_TARBALL_SHA256}  SillyTavern-${ST_TAG}.tar.gz" | sha256sum -c --quiet -
rm -rf src fromgit build old && mkdir fromgit build old
git init -q src
git -C src fetch -q --depth 1 "${ST_GIT}" "${ST_COMMIT}"
[[ "$(git -C src rev-parse FETCH_HEAD)" == "${ST_COMMIT}" ]]
git -C src archive FETCH_HEAD | tar -x -C fromgit
tar -xzf "SillyTavern-${ST_TAG}.tar.gz" -C build --strip-components=1
diff -r --no-dereference fromgit build >/dev/null || { echo "archive differs from commit ${ST_COMMIT}" >&2; exit 1; }
echo "  archive content equals commit ${ST_COMMIT}"
rm -rf src fromgit
python3 -I -c 'import json,sys;v=json.load(open(sys.argv[1]))["version"];sys.exit(v!=sys.argv[2])' build/package.json "${ST_TAG}"

echo "[stage] 2/6 lockfile equals 1.20.1's apart from the version (before npm ci)"
tar -xzf "${OLD_BUILD}" -C old build/package-lock.json build/node_modules
python3 -I - old/build/package-lock.json build/package-lock.json <<'PYEOF'
import json, sys
a, b = (json.load(open(p)) for p in sys.argv[1:3])
for d in (a, b):
    d.pop("version", None)
    d.get("packages", {}).get("", {}).pop("version", None)
if a != b:
    raise SystemExit("package-lock.json differs from 1.20.1 beyond the version; stop and review")
print("  lockfile matches 1.20.1")
PYEOF

echo "[stage] 3/6 build (npm ci --omit=dev, Node $(node --version)); node_modules must equal 1.20.1's"
(cd build && npm ci --no-audit --no-fund --omit=dev)
# npm's own node_modules/.package-lock.json carries the root version; compared apart, without it.
if ! LC_ALL=C diff -r --no-dereference -x .package-lock.json old/build/node_modules build/node_modules >/dev/null; then
  echo "node_modules differ from 1.20.1; stop and review" >&2; exit 1
fi
python3 -I - old/build/node_modules/.package-lock.json build/node_modules/.package-lock.json <<'PYEOF'
import json, sys
a, b = (json.load(open(p)) for p in sys.argv[1:3])
for d in (a, b):
    d.pop("version", None)
if a != b:
    raise SystemExit("node_modules/.package-lock.json differs beyond the version; stop and review")
PYEOF
echo "  node_modules identical to 1.20.1 (files, symlinks, directories; npm's hidden lockfile bar its version)"
rm -rf old

echo "[stage] 4/6 symlink check (S8-R6)"
python3 -I - build <<'PYEOF'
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

echo "[stage] 5/6 SPM-Chat-ID extension from ${SPM_COMMIT:0:12}"
EXT=build/public/scripts/extensions/third-party/SPM-Chat-ID
mkdir -p "${EXT}"
git -C "${SPM_REPO}" archive "${SPM_COMMIT}" st_extension/SPM-Chat-ID | tar -x --strip-components=2 -C "${EXT}"
tar -czf "${OUT}" build
sha256sum "${OUT}" | tee "${OUT}.sha256"

(( NO_COPY )) && { echo "[stage] --no-copy: done, nothing copied"; exit 0; }
echo "[stage] 6/6 copy to AMDServer ~/staging-st/"
K=(-i "${SSH_KEY}" -o ForwardAgent=no -o BatchMode=yes)
ssh "${K[@]}" "${AMDSERVER_HOST}" 'mkdir -p ~/staging-st'
scp -q "${K[@]}" "${OUT}" "${HERE}/st_update.sh" "${AMDSERVER_HOST}:staging-st/"
ssh "${K[@]}" "${AMDSERVER_HOST}" "cd ~/staging-st && sha256sum ${OUT}"
echo "[stage] done. On AMDServer: sudo bash ~/staging-st/st_update.sh install --sha256 $(cut -d' ' -f1 "${OUT}.sha256")"
