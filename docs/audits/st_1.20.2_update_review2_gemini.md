### Round 1 Finding Verification

1. **Fixed** — [st_update.sh](file:///home/osmon/Desktop/Experiments/gstories/amdserver/e8/apps/st_update.sh#L141-L145): Both `version_of` and `curl` (as well as the `journalctl | grep` count) are now guarded with `|| true`, so `set -e` cannot abort step 6 before `if (( fail ))` runs `do_rollback no`.
2. **Fixed** — [st_stage.sh](file:///home/osmon/Desktop/Experiments/gstories/amdserver/e8/apps/st_stage.sh#L20-L65): `ST_TARBALL_SHA256` and the 1.20.1 `OLD_BUILD` SHA-256 are pinned and verified; the unpacked tarball is diffed against `git archive` of the pinned `ST_COMMIT`; and `package-lock.json` is compared against 1.20.1's (modulo version fields) before `npm ci`.
3. **Fixed** — [st_stage.sh](file:///home/osmon/Desktop/Experiments/gstories/amdserver/e8/apps/st_stage.sh#L69-L79): `tree_hash()` is replaced by `LC_ALL=C diff -r --no-dereference -x .package-lock.json` across `node_modules` (covering regular files, symlink targets, and directories), with `node_modules/.package-lock.json` compared separately by JSON modulo its `version` key.
4. **Fixed** — [st_update.sh](file:///home/osmon/Desktop/Experiments/gstories/amdserver/e8/apps/st_update.sh#L51-L79): `do_rollback` now verifies `${BK}/data.tar.sha256` before moving `${DATA}` aside, and allows `rollback --restore-data` with `swap=no` when an earlier automatic rollback already restored `${OLD_TAG}` to `${APP}` and removed `${PREV}`.
5. **Fixed** — [st_update.sh](file:///home/osmon/Desktop/Experiments/gstories/amdserver/e8/apps/st_update.sh#L81-L89): `rollback` now accepts only `""` or `--restore-data` and exits `2` on any other argument.
6. **Fixed** — [st_update.sh](file:///home/osmon/Desktop/Experiments/gstories/amdserver/e8/apps/st_update.sh#L106-L115): Unpacking now passes `--no-same-permissions` and `chmod -R a+rX,go-w,a-s` strips setuid/setgid while preserving executable bits.
7. **Fixed** — [st_stage.sh](file:///home/osmon/Desktop/Experiments/gstories/amdserver/e8/apps/st_stage.sh#L51): Replaced regex `grep` with exact JSON comparison via `python3 -I`.
8. **Deferred (intentional)** — [p4_sillytavern_stfront.sh](file:///home/osmon/Desktop/Experiments/gstories/amdserver/e7/p4_sillytavern_stfront.sh#L231): Unit `Description=` still mentions `1.20.1` (cosmetic only).

---

### New Findings

None. Re-checked [st_stage.sh](file:///home/osmon/Desktop/Experiments/gstories/amdserver/e8/apps/st_stage.sh), [st_update.sh](file:///home/osmon/Desktop/Experiments/gstories/amdserver/e8/apps/st_update.sh), and [gs-update](file:///home/osmon/Desktop/Experiments/gstories/amdserver/e8/h1/gs-update) for regressions from the Round 1 fixes:
- `tar --no-same-permissions` + `chmod -R a+rX,go-w,a-s` preserves needed execute bits regardless of root's umask while stripping `go-w` and `a-s`.
- `${BK}/data.tar.sha256` records the absolute path `/root/st-update-1.20.2/data.tar`, so `sha256sum -c --quiet "${BK}/data.tar.sha256"` works from any working directory.
- With the Round 2 confirmation that no new routes or headers were added in 1.20.2 outside `src/middleware/corsProxy.js` (disabled in `config.yaml`) and that `src/constants.js` is unchanged, neither [stfront_allowlist.json](file:///home/osmon/Desktop/Experiments/gstories/amdserver/e7/stfront_allowlist.json) nor `st-lock-content.sh` requires changes.
- `--setopt=install_weak_deps=False` in [gs-update](file:///home/osmon/Desktop/Experiments/gstories/amdserver/e8/h1/gs-update#L19) is valid for `dnf5` and applied identically to both `--downloadonly` and `--cacheonly`.

LGTM
