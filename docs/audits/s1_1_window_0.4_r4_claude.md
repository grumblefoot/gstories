**Verdict: LGTM with changes.** Round 3's blocking finding is fixed, and I found no new blocking issue. Two small should-fix edits remain. Make them before the rehearsal, so the text rehearsed is the text that runs.

I read the four files in the brief, plus other parts of `gs-update` to check its helpers, and ran nothing. Points marked **(belief)** come from experience, not from the files.

## Blocking

None.

## Should-fix

**1. C2.2: an unconfirmed backstop can be followed by "repeat that mode" (lines 424–450, 497–499, 560–575)**
- **Weakness:** `guard_and_kill_backstop()` uses `check=False` and ignores the exit code. If SSH or `sudo` fails, the status is empty or just an error message. A timeout in `finally` prints only `backstop_on_exit_error`. The runbook's stop rule covers only the three `STOP_*` words.
- **Failure path:** The connection breaks while the driver waits for `active`. It reports `INCONCLUSIVE_NEVER_SAW_ACTIVE … guard=`, and the operator is told to clean the cache and repeat. Nobody has confirmed that the first run was stopped. The lock and the pre-check limit the damage, but the operator should stop here.
- **Fix:** Return `GUARD_UNCONFIRMED` unless the exit code is 0 and the last line is one of the four known words. Then change the rule to: *"Repeat only if every guard line says exactly `NO_INSTALL_DETECTED`; anything else means stop."*

**2. C2.2 and C5: a command timeout on aiserver can skip the backstop or cut the live update (lines 346, 749)**
- **Weakness:** Python doesn't run `finally` on SIGTERM or SIGHUP. If the tool running the block times out, the backstop is skipped. In `no_tty` mode the `ssh` child can also survive, so the remote run never sees a disconnect and can go on to a real install.
- **C5 has the same exposure:** a timeout during the download aborts it. During the install, the operator loses the result while the install continues.
- **Fix:** Add this near the top of the driver:
  ```python
  import signal
  for s in (signal.SIGTERM, signal.SIGHUP):
      signal.signal(s, lambda n, _f: sys.exit(128 + n))
  ```
  Also state a minimum command timeout: 10 minutes for C2.2. For C5, allow at least 100 minutes or run it in a terminal without a limit. `gs-update` itself allows 50 minutes for the download and 35 for the install.

## Notes

3. **A1's test override probably doesn't work (lines 113, 123).** `sudo` normally drops `EXPECTED_LOCK_NAMES` **(belief)**, so a guest without exactly 40 locked names would stop at A1. Use `sudo EXPECTED_LOCK_NAMES="${EXPECTED_LOCK_NAMES:-40}" bash -s <<'EOF'`.
4. **The 15 s settle limit is tight (line 503).** A healthy `gs-update` can take 5 s to notice the disconnect and about 10 s more waiting for `update_cg` to empty. 25 s avoids a false failure, and a slow result fails safely either way.
5. **Repeating `no_tty` leaves `pty` unrun (lines 573–575).** Say that after `no_tty` passes on a repeat, `pty` must still be run. Both pass lines are required.
6. **An early refusal is invisible.** `no_tty` discards the client's output, so `REFUSED_LOCKED` also shows as "never saw active". Read `journalctl -t gs-update` before repeating.

## Answers to the questions

| # | Answer |
|---|---|
| 1 | **Yes.** The blocking read and the local stdout pipe are gone, and `no_tty` uses `DEVNULL`. The remaining SSH calls have 10 s or 60 s timeouts, so an open `ControlMaster` copy can't hang the driver. |
| 2 | **Yes for the five should-fix findings; the notes are resolved except part of 11.** See the table below. |
| 3 | **No new deadlock or unredacted output path found.** Findings 1 and 2 are remaining gaps in the exit handling. Calling the guard twice is safe: each call releases the lock when its subshell exits. The second call also helps, because it kills a download that started after the first. |
| 4 | **Ready for rehearsal once 1 and 2 are applied.** Checking the diff for those edits is enough; I don't see a need for another full review. P2 asks for a clean `LGTM`, so the owner decides whether that diff check satisfies it. |

| Round 3 finding | Status in 0.4 |
|---|---|
| 2: backstop timing | Resolved. It waits up to 30 s for the lock in place, and runs on every Python exit that isn't a pass. |
| 3: loop and evidence | Resolved. `set -e` stops before `pty`, and the pre-check refuses any result other than `failed_download`. |
| 4: false pass | Resolved. The abort string matches `gs-update` line 869. An ordinary download failure lacks that string in `no_tty`, and should lack the SIGKILL evidence in both modes **(belief; confirm the wording in rehearsal)**. |
| 5: transport | Resolved. All driver SSH calls use `SSH_BASE_CMD`. |
| 6: C5 command | Resolved. It uses `-n -T`, with stderr in a `0600` file that is redacted before display. |
| 7–10 | Resolved. The "before offline install" string matches line 918. |
| 11 | Resolved for P0's scope and for uninstalled names. The override needs note 3. |

## Verified and good enough

- **The backstop can't interrupt an install.** It kills only `gs-update-dl.service`; the offline install runs outside that unit.
- **Lock wait:** `gs-update` holds the lock until after it has written its marks and `last-run.json`, so waiting for it is the right check.
- **Cache cleaning:** `needs-restarting` uses only `fedora` and `updates`, which C3 refreshes before C4 needs them.
- **C5 disconnect guard:** stdout isn't captured on AMDServer, so the download-phase check stays active.

The rehearsal should still use a multiplexed connection and the disconnect-ignoring stub, as P0 requires. This review doesn't authorize a deploy; only the owner does.
