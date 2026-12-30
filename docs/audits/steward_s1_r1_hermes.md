Review complete. All five brief items checked against SPEC.md v0.10 (ST-R9/R10, ST-C7/C8), Contract v1.0 Interface 2, and the security-architect criteria. Per the brief I read files only — no shell, no test execution; everything below is verified-from-source, with beliefs flagged as such.

## Verdict: LGTM with minor notes

Nothing found that should block an S1 deploy behind the owner's go. No must-fix findings. Notes below in priority order.

## Item 1 — Lock, mark ordering, crash safety (ST-R9, M6, M8): conformant

Verified in `amdserver/e8/h1/gs-update`:
- Lock opened in place `O_WRONLY|O_CREAT|O_APPEND|O_NOFOLLOW|O_CLOEXEC` with `umask 077`, `S_ISREG` check, `fchmod 0600` **before** `flock LOCK_EX|LOCK_NB` (gs-update:714-725). Symlink/FIFO lock fails closed to `REFUSED_LOCKED`/75. Test asserts inode preservation + 0644→0600 tightening (test_s1.py:262-275).
- Stale `running` removed immediately under lock (gs-update:735); contention path touches nothing (test_s1.py:277-293 confirms sentinel `last-run.json` and `running` untouched).
- Mark refusal uses `os.path.lexists`, which is an lstat of the final component — semantically equal to the contract's `lstat` requirement including the dangling-symlink case; checked **before** egress (gs-update:744-757), and the test explicitly asserts `check_egress` never ran (test_s1.py:322).
- `installing` written after cg-empty, before offline dnf (gs-update:863-869); removed only after `unreviewed` (if needed) + `last-run.json` are atomically renamed+fsynced (file+dir), then `running` removed, then gsmon refresh (gs-update:894-931). `atomic_write_json` is O_EXCL+random token, fsync file, `os.replace`, fsync dir — crash-safe per R3-1.
- `finally` deletes only flags this run set (`created_running`/`created_installing`); a pre-existing `installing`/`unreviewed` can never be deleted by this code — the refusal gate plus flags gives the ST-C8 property. A crash mid-install leaves `installing` on disk and future runs refuse at 76 — correct fail-closed.

## Item 2 — Download isolation & SSH-drop (E8 rev 0.13): conformant

- `systemd-run` carries exactly `RuntimeMaxSec=3000`, `TimeoutStopSec=10s`, `KillMode=control-group`, `StandardOutput=journal`, `StandardError=journal`, `NFTSet=cgroup:inet:egress:update_cg` (gs-update:770-794); no `| logger` pipeline, so `--wait` returns `systemd-run`'s own rc.
- Polling loop checks `interrupted or stdout_disconnected(fd 1)` every `poll_interval_sec=5.0` and again immediately before offline install (gs-update:805-859); on trip it `systemctl kill -s SIGKILL`s the unit, waits for `update_cg` empty, journals, writes `failed_download`, prints `FAILED_DOWNLOAD`/78. Tests cover both pipe (no-tty) and PTY drop (test_s1.py:350-390). SIGINT/TERM/HUP handlers also kill the dl unit; handlers restored in `finally`.
- Zero raw dnf on stdout: download child is DEVNULL×3; install child stdout is piped into `logger -t gs-update`, with dnf's rc captured independently of logger (gs-update:376-426). All `journal_log`/`run_cmd` calls route to journal or `/dev/null`.

## Item 3 — Schemas, exit codes, gsmon refresh (Contract §2.2–2.5, ST-R10): conformant

- Exit-code table matches §2.5 word-for-word (gs-update:38-46, emit sites). Stdout words all ≤64 B.
- `unreviewed`: NEVRA regex `^[A-Za-z0-9._+:~^-]{1,128}$`, sorted, ≤500 entries, ≤65536 B via trim loop; `last-run.json`: exact §2.3 field set, ≤4096 B. Verified against the test's direct `gsmon_status.collect_update()` wire-compat call (test_s1.py:457-475).
- `needs-restarting`: strictly `dnf -C --repo=fedora --repo=updates` for both plain (M4 reboot rule) and `-s`; non-zero `-s` rc with empty output counts as 1; stack scan takes PIDs strictly from `cgroup.procs`, counts only `/usr/… (deleted)` lines, enforces 4 MiB/file and 10 s wall caps; `llm-chat@*` selection ranks `active` first over other ACTIVE_STATES, falls back to exactly-one-enabled, never guesses (gs-update:429-629).
- gsmon refresh: `systemctl cat` existence probe, independent per unit, `timeout 120 systemctl restart`, outer `timeout=135`, failures only logged; runs only on `ok_installed`/`failed_install`, after `running` removal (test asserts `running_exists=False` and gsmon-status still runs when gsmon-hash fails).

## Item 4 — Deploy script: conformant

All six required behaviors verified in `s1_gs_update_deploy.sh`: root check (line 27-31), syntax check before install (51), pre-S1 backup preserved on re-apply (54-60), `0755 root:root` via mktemp+chmod+chown+atomic `mv` + `restorecon` (71-80), rollback refused when `/etc/sudoers.d/gsstew` exists incl. symlink (134-136), rollback SHA-256 verified, and neither rollback nor any path touches `/var/lib/gs-update/{unreviewed,installing}` (test_s1.py:589-663 proves both the refusal and mark preservation). `check`'s live `REFUSED_ARGS` probe is safe: arg validation happens before any state write in gs-update.

## Item 5 — Minor notes (no blockers)

1. **`update_cg_is_empty` substring heuristic** (gs-update:299): `"elements" not in stdout` is crude — any comment/string containing the word "elements" would yield a false `FAILED_CG_NOT_EMPTY`/79. Error direction is fail-closed (never installs), so security-safe; consider parsing `elements = {` instead later.
2. **Uncaught exception mid-run prints no status word**: e.g. `snapshot_rpms` raising post-install (gs-update:862/874) or ENOSPC in `atomic_write_json` produces a Python traceback (stderr only — fine per §2.5 since stderr is discarded by the steward) and a nonzero non-table exit; `installing` persists and the steward's fail-closed grammar writes its own `unreviewed`. Behavior is safe, but a try/except that still emits `FAILED_INSTALL` would make the channel cleaner. Belief: acceptable as-is given ST-R12's fail-closed rule; verified the fail-closed consequence, not the steward code itself (out of scope).
3. **`packages_truncated` superset** (gs-update:201,221): code sets `true` also on byte-cap trim or regex-filtered count >500, while Contract §2.2 states the rule only as `packages_count > 500`. If `gsmon-status` ever enforces strict equality this breaks; the existing wire test only exercises the non-truncated path. Worth a one-line confirmation against W1's validator (not in review scope).
4. **No timeout on the offline `dnf upgrade` Popen** (gs-update:379): an rpm-db lock wedge would hold the lock indefinitely; bounded only by the steward's 3900 s SSH timeout. `--cacheonly` makes this unlikely (belief), and blocking is fail-safe, but a generous `timeout` wrapper would tighten it.
5. **Pathological nft hangs** could stretch `wait_for_update_cg_empty` to ~5 min (20 attempts × 15 s subprocess timeout) plus repeated 15 s `kill_dl_unit`s — still inside the 3900 s budget; noting only because it stacks with note 4 in the worst case.
6. **RPM snapshot format deviates from ST-R9's literal command** (`%{NAME}.%{ARCH}\t%{NEVRA}` pairs vs `%{NEVRA}\n | sort`) but implements the spec's actual intent (distinct `NAME.ARCH` changed count) more directly. Fine.
7. **PATH/env hygiene**: `LC_ALL=C` + fixed PATH set, all binaries absolute; but ambient env (e.g. dnf's `DNF_*`/`RELEASEVER` variables) isn't scrubbed. Reachable only via the root forced-command SSH channel, so theoretical. `S1_SKIP_ROOT_CHECK` in the deploy script is a test backdoor, default off — operational note only: never export it on AMDServer.
8. **Coverage gap vs ST-C7(i)**: tests exercise "gsmon-hash failing" and "only gsmon-status present", but the "neither present" variant is only implicit (in OK_NONE runs). One extra assertion would close it.

Overall: the implementation is unusually disciplined — every refuse path preserves prior state, every write is atomic, and the failure directions are consistently fail-closed. The notes above are polish, not gates.
