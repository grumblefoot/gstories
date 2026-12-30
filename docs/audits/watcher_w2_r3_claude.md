# D6 Security Review: Watcher W2 (Round 3, Claude)

## Verdict: **LGTM with changes**

**There are no blocking findings.** B1's root takeover path is closed. Five should-fix items remain, all in `w2_install.sh`; fix S1–S3 before the first deploy. The puller, validator, liveness check and unit files need no changes.

I had no shell, so I did **not** check the SHA-256 values or commit `387c3d47`, and I did not run pytest or `bash -n`. Royalty's inspection needs to cover those.

## Blocking

None.

## Should-fix

### S1. `check` passes on the failures it is meant to catch
**Where:** `w2_install.sh:529`, `:539` (Round 2 S4 is only partly fixed)

**Weakness:** the check accepts these as proof that the services work under systemd:
- **Any `ssh_failed` line.** This includes `reason=spawn_error`, which is what you would see if SELinux or the sandbox stopped `ssh` from starting.
- **`pull_state_missing`.** `apply` has already seeded that file, so this can mean the service cannot read it.
- **Runs that also log a write failure.** `pull_state_write_failed`, `history_write_failed` and `history_dir_error` are ignored if an accepted line is also present.

**Failure path:** SELinux blocks `ssh`, `check` prints OK, and the owner looks for the fault on AMDServer.

**Fix:**
- Fail on `spawn_error`, `pull_state_missing` and the three write or directory errors. Keep accepting `nonzero_exit` and `ssh_timeout` until the key is installed on AMDServer.
- Run `journalctl --sync` before reading, so a slow journal doesn't cause a false failure.

**Cost:** a few lines.

### S2. Root still changes files inside `data/` and `ssh/`
**Where:** `w2_install.sh:409`

**Weakness:** `restorecon -R` on `$STATE_ROOT` makes root rewrite SELinux labels inside folders `gs-watch` controls. SPEC W-R3 (`SPEC.md:134-135`) says root never writes inside `data/`.

**Attack path:** a taken-over `gs-watch` swaps `history/` for a symlink to `/etc` during the walk. If `restorecon` works by path, root could relabel a file in `/etc`. That could break logins or weaken SELinux, but it does not change ownership or modes.

**Fix:** keep `-R` for `$LIB_DIR` and `$ETC_DIR`. Label `$STATE_ROOT` and its four direct subfolders without `-R`. New files should inherit the right label.

**Cost:** none in use.

### S3. Root prints a public key file that `gs-watch` controls
**Where:** `w2_install.sh:421`

**Weakness:** `cat` runs as root, well after the last symlink check at `:332`, and nothing checks the content.

**Attack path:** a taken-over `gs-watch` can do either of these before a re-apply finishes:
- **Swap in a symlink:** a late swap to `/etc/shadow` prints that file on the owner's terminal.
- **Add a second key line:** the owner prefixes only the first line with `restrict,from=...`, so the second reaches AMDServer without it.

W1 limits the second case through `AllowUsers`, `ForceCommand`, and a check that flags unrestricted key lines (`w1_build.sh:353`).

**Fix:** read the file through `runuser -u gs-watch`. Print it only if it is exactly one well-formed `ssh-ed25519` line.

**Cost:** none in use.

### S4. A late failure on a first install leaves timers behind
**Where:** `w2_install.sh:237-240`, `:304`, `:416` (gap in the Round 2 S2 fix)

**Weakness:** a mid-apply rollback uses `last-apply/`, but timers are disabled only when rolling back from `initial/`. If `enable --now` partly succeeds or is interrupted, the unit files are deleted while the timers may stay enabled or running.

**Fix:** before restoring, disable any timer whose backup record is `.absent`.

**Cost:** a few lines.

### S5. Test overrides work in real root runs
**Where:** `w2_install.sh:15-27`, `:250`, `:553`

**Weakness:**
- The `W2_*` path variables are always honoured. With `PURGE_DATA=1`, a stray `W2_STATE_ROOT` decides what root deletes with `rm -rf`.
- `W2_TEST_LIB=1` makes `apply`, `check` and `rollback` do nothing and exit 0, which looks like success.

**Attack path:** a compromised `osmon` would need its environment to reach root. Default `sudo` strips it, but `sudo -E` or plain `su` may not.

**Fix:** honour `W2_*` only when the script is sourced (`"${BASH_SOURCE[0]}" != "$0"`), and use that test in place of `W2_TEST_LIB`.

**Cost:** none in use.

## Notes

- **N1. Host key is read twice:** it is validated at `:283`, then read again without validation at `:352`. This is safe from `/root/run/`, but not from a folder `osmon` can write to. Reuse the validated line.
- **N2. Changed server address:** a re-apply with a new `AMDSERVER_IP` and no host-key file keeps the old pin, so pulls fail with only `nonzero_exit`. Print a warning. Also, `validate_ip` may accept scoped IPv6 (`fe80::1%eth0`), which the puller's `HOST_RE` rejects.
- **N3. Rollback can be interrupted:** `trap -` restores default signal handling, so a second Ctrl-C stops the rollback halfway. Use `trap '' INT TERM HUP`, and run `set +e` before the first `echo` in the trap.
- **N4. Rollback can overstate success:** `systemctl disable` errors are hidden at `:238-239`, so it can still print "finished cleanly". Check that the timers are inactive.
- **N5. Config check is thin:** `write_config_file` only checks that the old config is a JSON object. A bad one is kept, though `check` does then fail on `config_invalid`.
- **N6. One temp name is never pruned:** the seed step (`:385`) creates `pull_state.json.<hex>.tmp`, but `TMP_FILE_RE` needs a leading dot.
- **N7. New limits meet W3:** `gsmon-status` doesn't clamp GPU readings, so one absurd sensor value now rejects the whole snapshot. From W3, W-R8 makes that close the front door. Have W1 send `null` for out-of-range readings.
- **N8. Installer tests are still partial:** they test helper functions, not `do_apply`, the error trap, `do_rollback` or `do_check`. S1 and S4 above are in that untested code.

## Round 2 findings

| Item | Status | Basis |
|---|---|---|
| B1 | **Resolved** | Ownership and mode changes inside `ssh/` and `data/` run as `gs-watch`, so winning the race after `check_no_symlinks` gains nothing there. `ssh/` and `data/` sit in a root-owned parent. S2 and S3 above are smaller leftovers. |
| S1 | **Resolved** | `-E` is set and traps are cleared first. No test covers it; see N3. |
| S2 | **Mostly resolved** | The host key is validated before any change, and a failed re-apply restores the previous version. S4 above remains. |
| S3 | **Resolved** | Existing settings are kept and only the host changes. |
| S4 | **Partly resolved** | Both services now start through systemd, but the accepted lines are too broad (S1 above). |
| S5 | **Resolved** | Spawn errors get a fixed code and a state update. `mkdir` errors are caught. |
| S6 | **Resolved** | The clock is read after the SSH call. |
| N1, N2, N3, N5, N7 | **Resolved** | Confirmed in the code, units and notes. |
| N4 | **Mostly resolved** | Restore failures and missing backups are reported, and the key reminder is there. N4 above remains. |
| N6 | **Mostly resolved** | Works for the puller's own temp files. N6 above remains. |
| N8 | **Partly resolved** | Symlink, host-key, config and restore helpers are tested. N8 above remains. |

## Already good enough
- **SSH command:** options are strict, the remote command is fixed, and remote error text is discarded.
- **Validator:** I found no bypass, and the new number limits are applied consistently.
- **Liveness check:** it is independent of the pull job, has no network, and cannot reach the SSH key.
- **`write_config_file`:** it uses a random temp name in a root-owned folder, and the real install always sets ownership.

## What I verified and what I believe

**Verified by reading the files:** all cited code locations and logic, the W-R3 and W-R8 text, W1's SSH restrictions, and the lack of clamping in W1's GPU readings.

**Believed from experience, not run here:**
- `restorecon -R` works by path and can be raced (S2). This may depend on the `libselinux` version.
- SELinux may block `ssh` when systemd starts the script (S1). Only a real run will show this.
- Journal lines can arrive slightly after a service exits (S1).
- `sudo` strips `W2_*` by default, while `sudo -E` and plain `su` may not (S5).

## Next step
Fix S1–S5, add tests for a failed first install and for `check` rejecting `spawn_error`, then send new hashes for a short review of the changes. This report does not authorize a merge or deploy.
