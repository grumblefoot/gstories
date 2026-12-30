### Findings

1. **should fix** — [st_update.sh](file:///home/osmon/Desktop/Experiments/gstories/amdserver/e8/apps/st_update.sh#L124-L126)
   - **What is wrong:** Under `set -euo pipefail`, `code=$(curl -s -o /dev/null -m 5 -w '%{http_code}' http://127.0.0.1:8000/)` (and `v=$(version_of "${APP}")`) are not guarded against non-zero exit. If `stfront` crashes or times out between step 5 and step 6, `curl` exits non-zero (e.g., 7 or 28) and `set -e` aborts the script before `if (( fail ))` at line 130, skipping automatic rollback.
   - **Fix:** Guard both so `set -e` cannot abort before rollback:
     ```bash
     v=$(version_of "${APP}" 2>/dev/null || true); [[ "${v}" == "${NEW_TAG}" ]] || { log "version ${v}"; fail=1; }
     ...
     code=$(curl -s -o /dev/null -m 5 -w '%{http_code}' http://127.0.0.1:8000/ || true); log "  stfront / -> ${code}"
     ```

2. **should fix** — [st_stage.sh](file:///home/osmon/Desktop/Experiments/gstories/amdserver/e8/apps/st_stage.sh#L34-L45)
   - **What is wrong:** `git get-tar-commit-id` only reads the `comment=` string from the tar PAX global header; it does not hash or authenticate the archive contents. A tampered download or modified cached `SillyTavern-1.20.2.tar.gz` in `STAGE_DIR` can pass the commit check and even supply a modified `package-lock.json` that executes arbitrary install scripts during `npm ci` (line 44) *before* step 3 compares `node_modules`.
   - **Fix:** Pin `ST_TARBALL_SHA256` (as [p0_stage.sh](file:///home/osmon/Desktop/Experiments/gstories/amdserver/e7/p0_stage.sh#L21) did for 1.20.1) and verify it before unpacking. Also verify `build/package-lock.json` matches 1.20.1's lockfile (modulo the version string) *before* running `npm ci`.

3. **should fix** — [st_stage.sh](file:///home/osmon/Desktop/Experiments/gstories/amdserver/e8/apps/st_stage.sh#L50)
   - **What is wrong:** `tree_hash()` runs `find -P . -type f`, which ignores symlinks (such as `node_modules/.bin/*`), file permissions, and empty directories. A changed symlink inside `node_modules` that stays within `build/` passes both `tree_hash` and step 4's escaping-symlink check. `sort -z` without `LC_ALL=C` is also locale-dependent.
   - **Fix:** Compare with `diff -rq --no-dereference old/build/node_modules build/node_modules` (which checks regular files, symlink targets, and directory structure) or include `find -P . -type l -printf '%p -> %l\0'` with `LC_ALL=C sort -z`.

4. **should fix** — [st_update.sh](file:///home/osmon/Desktop/Experiments/gstories/amdserver/e8/apps/st_update.sh#L54-L65)
   - **What is wrong:** Two issues in `do_rollback`:
     1. `--restore-data` checks `[[ -f "${BK}/data.tar" ]]` but does not verify `${BK}/data.tar.sha256` before moving `${DATA}` aside to `${DATA}.failed`.
     2. If automatic rollback (`do_rollback no`) already ran during `install`, `${PREV}` was already moved back to `${APP}`; a subsequent manual `rollback --restore-data` will then be refused at line 54 (`[[ -d "${PREV}" ]]`).
   - **Fix:** Run `sha256sum -c --quiet "${BK}/data.tar.sha256"` before `mv "${DATA}" "${DATA}.failed"`, and optionally allow `--restore-data` when `$(version_of "${APP}") == "${OLD_TAG}"` and `${PREV}` is absent.

5. **nit** — [st_update.sh](file:///home/osmon/Desktop/Experiments/gstories/amdserver/e8/apps/st_update.sh#L74)
   - **What is wrong:** Any unrecognized argument to `rollback` (e.g., a typo like `--restore`) silently falls into `do_rollback no` without restoring data.
   - **Fix:** Accept only `""` or `"--restore-data"`; exit 2 on any other argument.

6. **nit** — [st_update.sh](file:///home/osmon/Desktop/Experiments/gstories/amdserver/e8/apps/st_update.sh#L90-L99)
   - **What is wrong:** `tar -xzf` as root without `--no-same-permissions` preserves mode bits from the archive, and `chmod -R a+rX,go-w` does not strip `u+s`/`g+s`. (Mitigated by non-root build and systemd `NoNewPrivileges=yes` / `RestrictSUIDSGID=yes`.)
   - **Fix:** Add `--no-same-permissions` to `tar -xzf` (or `a-s` to `chmod`).

7. **nit** — [st_stage.sh](file:///home/osmon/Desktop/Experiments/gstories/amdserver/e8/apps/st_stage.sh#L43)
   - **What is wrong:** `grep -q "\"version\": \"${ST_TAG}\""` treats `.` in `1.20.2` as a regex wildcard.
   - **Fix:** Use `grep -Fq` (or a `python3 -I` JSON check matching [st_update.sh](file:///home/osmon/Desktop/Experiments/gstories/amdserver/e8/apps/st_update.sh#L25)).

8. **nit** — [p4_sillytavern_stfront.sh](file:///home/osmon/Desktop/Experiments/gstories/amdserver/e7/p4_sillytavern_stfront.sh#L231)
   - **What is wrong:** The installed `sillytavern.service` unit `Description=` hardcodes `1.20.1` (cosmetic only).
   - **Fix:** Optional; drop the version number when next editing the unit.

---

### Direct Answers to Brief Questions

1. **Update safety, order, labels/ownership, content lock, and rollback:** Stop -> backup -> atomic same-FS swap -> `restorecon -R` -> start -> `st-lock-content.sh` -> restart -> start `stfront` is sound, and ownership/modes (`root:root`, `0755`, `config.yaml` `0644`) match [p4_sillytavern_stfront.sh](file:///home/osmon/Desktop/Experiments/gstories/amdserver/e7/p4_sillytavern_stfront.sh). `set -e` is disabled inside `if ! start_stack` and `start_stack || ...`, which is handled correctly because every line in `start_stack` has `|| return 1` and `wait_http` guards `curl` with `&&`. The rollback gaps are Findings #1 and #4 above.
2. **Supply-chain check:** Not sufficient as written — `git get-tar-commit-id` is unauthenticated metadata, not a content digest, and `tree_hash` misses symlinks (Findings #2 and #3). Pinning `ST_TARBALL_SHA256` plus checking `package-lock.json` before `npm ci` and comparing `node_modules` with `diff -rq --no-dereference` closes both gaps.
3. **`stfront_allowlist.json` and `st-lock-content.sh`:** `st-lock-content.sh` needs no change because `src/constants.js` (`USER_DIRECTORY_TEMPLATE`) is unchanged. The three advisories affect routes/features already blocked or disabled (`stable-diffusion`, `corsProxy`, chat export). Because the 1.20.2 source diff is not in this workspace, confirm from the diff of `server.js`, `src/endpoints/chats.js`, `public/script.js`, and `public/scripts/backgrounds.js` (and a post-update smoke test through `stfront`) that no new `/api/*` endpoint or header stripped/rejected by [stfront.py](file:///home/osmon/Desktop/Experiments/gstories/amdserver/e7/stfront.py) was introduced.
4. **`gs-update` (`--setopt=install_weak_deps=False`):** Correct for `dnf5` in [gs-update](file:///home/osmon/Desktop/Experiments/gstories/amdserver/e8/h1/gs-update#L19) and applied symmetrically to both `--downloadonly` and `--cacheonly` via `REPO`. Already-installed weak dependencies continue to upgrade normally; only *new* `Recommends`/`Supplements` (like re-adding `cockpit-packagekit`) are suppressed, which is desirable on this locked-down host. (Note: manual `dnf` runs outside `gs-update` won't inherit it unless also configured in `/etc/dnf/dnf.conf`.)

Not ready
