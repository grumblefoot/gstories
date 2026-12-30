# D6 review: Watcher W1.1, round 3

## 1. Verdict: **LGTM**

R2-B1 and round 2 notes 1, 2 and 4 are resolved. I found no blocking or should-fix issues and no regressions. The three notes below are optional and don't need another review round.

**What I could not check:** I only had file reading and search.
- I did not run the tests, the scripts, `sshd -T` or `journalctl`. "37 passed" is the brief's claim, though I do count 37 test cases.
- I could not run `git diff`, so I reviewed the current files and did not confirm that only these three changed since `0730b03`.

`[V]` means verified by reading the repo. `[E]` means shell, kernel or tool behaviour I know from experience. Paths are under `nobility/watcher/`; "build" is `w1/w1_build.sh`, "status" is `w1/gsmon-status`, "tests" is `tests/test_w1.py`.

## 2. Round 2 items

| Item | State | Evidence |
|---|---|---|
| **R2-B1** | Resolved | The validator has no backslashes or inner single quotes, and its `%` formatting handles the dict values correctly (build:116-130) `[V]`. `do_check` calls the same helper the tests source (build:386). `pipefail` means a `gsmon-dump` failure also fails the check. Good, stale and egress-off cases are tested (tests:879-911). |
| **Note 1** | Resolved for the reported cause | `tee` now ignores `HUP`, `INT` and `TERM` (build:440), so it survives a dropped terminal session and the rollback can log and run. Notes 1 and 2 below cover what remains. |
| **Note 2** | Resolved | `-q` is set, and exit code 1 counts as "no matches" only if stdout and stderr are both empty (status:1172, 1185). Other failures carry the old counts forward. Both cases are tested (tests:527-543). |
| **Note 3** | Still open, as agreed | An AER flood can still hide later errors. Round 2 said this could wait. |
| **Note 4** | Resolved | Each non-blank line must start with `restrict,from="<ip>" ` (build:353). The trailing space also stops extra options such as `,pty` being added. This matches `SPEC.md`:113-114. |

**Stderr reader (status:346-391):** I looked for new hangs or leaks and found none `[V]`. It drains both pipes, keeps at most 4096 bytes of stderr, and still enforces the deadline. Both pipes are closed on every path. The `spm-postgres` query still discards stderr.

## 3. Notes (optional)

1. **The `PIPE` guard in the `apply` trap doesn't fully work** (build:228).
   - **Weakness:** `set -e` is still on when the trap runs. If `tee` is already dead, the first `echo` fails with a write error, and the script exits before `do_rollback` `[E]`.
   - **When it matters:** mainly if `apply` runs without a terminal, for example `ssh host 'sudo ...'`, and the connection drops. The documented Titan window is not affected.
   - **Impact:** a partial install with no timer armed. sshd has not been reloaded at that point, so this is not a lockout.

2. **A second signal can interrupt the rollback** (build:165).
   - **Weakness:** `trap - ERR INT TERM HUP` restores the default actions, so a second Ctrl-C or hangup kills the rollback partway `[E]`. This was already there in round 2, and I missed it.
   - **Impact:** the sshd drop-in is restored first, so SSH access stays safe. Other files may be left in place. If the timer is already armed, it will finish the job.
   - **Fix for notes 1 and 2:**
     ```bash
     # build:228
     trap 'set +e; trap "" PIPE HUP INT TERM; echo "ERROR: apply failed or interrupted mid-run; rolling back" >&2; do_rollback; exit 1' ERR INT TERM HUP
     # build:164-165
     trap '' PIPE HUP INT TERM
     trap - ERR
     ```
   - **Cost to owner:** two small edits. If a rollback hangs, Ctrl-C will no longer stop it.

3. **The real stderr capture has no test.** The journal tests use fake runners, so nothing runs `_default_runner(capture_stderr=True)` against a real child process `[V]`. A child that writes to stderr and exits 1 would cover it, plus one that writes over 4096 bytes.

**For step 9b:** `HANDOFF.md`:93 plans `from=` with aiserver's tailnet *addresses*, plural. `check` accepts exactly one address for both the key line and `AllowUsers`, so it will fail safely until it is updated.

## 4. Already good enough

- **Lockout protection:** `sshd -t` runs first, the timer is armed before the reload, and rollback restores sshd first.
- **`cancel`:** it needs a full passing `check` and a timer that is still active, and it checks again after stopping the timer.
- **`gsmon-dump`, the service sandbox and kernel-line matching:** no further work needed.

**Next step:** W1.1 is ready for the owner's separate deploy decision. Run the test suite once on the exact commit being deployed. During deployment, `check` must end with `CHECK: ALL PASS` and a fresh Titan login must work before you run `cancel`.
