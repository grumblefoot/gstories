# D6 Security Review: Watcher W2 (Round 4, Claude)

## Verdict: **LGTM with changes**

**There are no blocking findings, and nothing here needs to hold the first deploy.** S1, S2, S4 and S5 from Round 3 are resolved. S3 is mostly resolved, with one low-severity should-fix to make before any *re-apply*. I found no serious regressions.

I had no shell, so I did **not** check the SHA-256 values, commit `3cc47140`, the "byte-identical" claim, the 60/60 pytest result or `bash -n`.

## Blocking

None.

## Should-fix

### S1. The public key is validated by a process `gs-watch` can tamper with
**Where:** `w2_install.sh:528-548`; unused helper at `:221-249`

**Weakness:**
- The read correctly runs as `gs-watch`, but so do the format check and the `print`. Root never checks what reaches the owner's terminal.
- `do_apply` uses an inline copy of the validator. The tests cover `read_and_validate_pubkey`, which `do_apply` never calls, so the copies can drift apart unnoticed.

**Attack path:** during a re-apply, a taken-over `gs-watch` attaches to the short-lived Python process with `ptrace`, since both have the same user ID. It then prints a second key line or terminal escape codes. This needs a won race and a permissive `ptrace_scope`. W1's `AllowUsers` and `ForceCommand` still limit a stray key. A first install is not exposed, because the account is only created during that run.

**Fix:** read at most 1025 bytes as `gs-watch`, capture them, then validate and print as root. Use one shared function for both `do_apply` and the tests.

**Cost:** a few lines, with no change in use.

## Notes

- **N1. A broken output pipe can stop a rollback:** `SIGPIPE` is not handled. With `apply 2>&1 | tee log`, Ctrl-C may kill `tee`, and the next `echo` (`:411` or `:314`) could then kill the script before it restores anything. Start the trap with `trap '' INT TERM HUP PIPE; set +e`.
- **N2. `check` says OK when the pull failed:** `nonzero_exit` is accepted by design, but the message is "executed cleanly" (`:669`), even after the key is installed. Print the matched line, and a `WARN` unless it is `EVENT=pull_ok`. Until then, `W2_NOTES.md` step 4 is the real live test.
- **N3. Rollback checks `is-active` but not `is-enabled`:** a hidden `disable` failure could leave a dangling enable link (`:326-331`). Also, if the owner had disabled the timers before a failed re-apply, they may stay enabled afterwards.
- **N4. `validate_ip` and `HOST_RE` still differ slightly:** `::1` and other addresses starting with `:` pass the installer but fail in the puller. This fails closed, and `check` reports `config_invalid`.
- **N5. Test gaps:**
  - No test has `is-active` report a timer still running.
  - No test shows that a failed *re-apply* leaves existing timers alone.
  - No test covers rejecting `config_invalid` or accepting `ssh_timeout`.
  - The direct-run test stops at the root check, so it proves `W2_TEST_LIB` is gone but not that the `W2_*` paths are ignored.
  - That test should be skipped when pytest runs as root, because it would then run the real `check`.
  - `do_apply`, its error trap and `do_check` still have no end-to-end test.

## Round 3 findings

| Item | Status | Basis |
|---|---|---|
| S1 | **Resolved** | The rejected strings match what the puller and liveness check log, and a rejected line wins over an accepted one. `journalctl --sync` runs before both reads. |
| S2 | **Resolved** | `-R` covers only `$LIB_DIR` and `$ETC_DIR`. The other labelled folders sit under root-owned parents, so `gs-watch` cannot swap them. |
| S3 | **Mostly resolved** | The symlink, file-type, size and single-line checks are correct. S1 above remains. |
| S4 | **Resolved** | Timers with an `.absent` record are disabled and stopped before their unit files are removed. The failed-first-install case is tested. |
| S5 | **Resolved** | Direct runs hardcode every path and require root. `W2_TEST_LIB` is gone from the installer. |
| N1 | **Resolved** | The host-key file is read once and the validated line is reused. |
| N2 | **Resolved** | Scoped IPv6 is rejected and a changed address prints a warning. N4 above is a tiny leftover. |
| N3 | **Mostly resolved** | `set +e` comes before the first `echo`. `trap ''` is inside `do_rollback`, so it runs *after* that `echo`, not before as the brief says. I see no harm from that gap, but N1 above remains. |
| N4 | **Mostly resolved** | An active timer now fails the rollback. N3 above remains. |
| N5 | **Unchanged, acceptable** | `write_config_file` still only checks for a JSON object. The brief lists no fix for this, but `check` explicitly rejects `config_invalid`. |
| N6 | **Resolved** | The new temp name matches `TMP_FILE_RE`. |

Round 3's N7 (GPU readings) and N8 (installer tests) were not in this brief's list. N7 still matters before W3, and N5 above updates N8.

## Already good enough
- **Backup order:** all inputs are validated and both snapshots are taken before anything changes.
- **Ownership:** file changes inside `ssh/` and `data/` run as `gs-watch`.
- **Failure direction:** a missing or late journal line makes `check` fail, not pass.

## What I verified and what I believe

**Verified by reading the files:** all cited code and test logic. Beyond the brief's list, I also read the puller, liveness check, unit files, `W2_NOTES.md` and parts of `SPEC.md` to compare log lines and permissions.

**Believed from experience, not run here:**
- A same-user process can `ptrace` the key reader under Fedora's usual defaults (S1).
- Bash dies on `SIGPIPE` when its output pipe closes. How Ctrl-C reaches `tee` depends on `sudo`'s terminal settings (N1).
- SELinux blocking `ssh` from starting would show up as `spawn_error`. Only a real run will confirm it.

## Next step
The first deploy can go ahead once the hashes, `bash -n` and pytest are confirmed independently. Fix S1 before the first re-apply, and add `PIPE` to the trap in the same edit. This report does not authorize a merge or deploy.
