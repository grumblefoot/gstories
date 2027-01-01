# Security review: Watcher W2.1 (Round 4, Claude D6 final confirmation)

**Verdict: LGTM.** All three Round 3 fixes are clean, and I found no new privilege-escalation or secret-exposure path. No code changes are needed, but the SELinux-enforcing guest rehearsal must still pass before the aiserver retry.

This was a read-only review. I did not run the tests or inspect a live host. The worktree has no readable `.git`, so I reviewed the files on disk and could not confirm they match `4beb52fc`. **[belief]** marks claims from experience rather than files I read.

## Blocking or significant findings

None.

## Round 3 fixes checked

| Item | Status | Evidence |
|---|---|---|
| **Note 1:** false failure when a run is already in flight | Fixed | `w2_install.sh:843-845` and `856-858` start each service once, record `check_ts`, then start it again. Both units are `Type=oneshot` without `RemainAfterExit`, so the first start waits for any active run and the second launches a new one **[belief]**. |
| **Note 3:** backup guard tested through a copy | Fixed | `snapshot_w2_files()` (`w2_install.sh:521-552`) is called by `do_apply` at line 589, before the rollback trap and any change to installed files. `test_w2.py:853` calls the same function, and the assertions at 854-856 would catch a lost guard. |
| **Note 3:** `main()` output untested | Fixed | `test_w2.py:900-913` covers both programs. It stubs the domain reader, which has its own tests at 890-897. |
| **Note 4:** symlink not recorded | Fixed | `SPEC.md:1241-1244` and `W2_NOTES.md:31-32` match the code (`gs-watch-pull:33-39`, `gs-watch-liveness:22-28`). |

The extra start does not weaken the check. Both runs happen after the audit start time is recorded (`w2_install.sh:750-751`), so the denial search covers them both.

## Optional notes

1. **The two runs can share a second.** `check_ts` has one-second resolution, so a fast first run may also appear in the measured output. If the second start then failed, `check` could pass on the first run's lines. The impact is negligible, because that first run is also a real run under systemd. A journal cursor would make it exact.
2. **Repeated checks could hit systemd's start limit.** Each `check` now starts each service twice. Several checks within about 10 seconds could reach the default limit of 5 starts **[belief]**. It should fail closed with "no expected journal line found"; wait and rerun.
3. **Some installer paths are still untested offline.** These are `do_apply` end to end, plus the first-start sequence and the `auditd`/`ausearch` branches in `do_check`. The guest rehearsal should cover the normal path.

## Required before the aiserver retry

Run `apply`, `check` and `rollback` in the SELinux-enforcing Fedora 45 guest, and confirm:

- Both units report `unconfined_service_t`.
- `ssh` starts with no `spawn_error`. This is Round 3 Note 2, which is still open because the offline tests use a fake `ssh`.
- There are 0 SELinux denials.
- Running `check` immediately after `apply` passes, which exercises the Note 1 fix.
- `rollback` finishes cleanly.

The `IPAddressDeny`/`IPAddressAllow` hardening from Round 3 Note 5 can still wait until after W2.1.

## Final verdict

**LGTM**
