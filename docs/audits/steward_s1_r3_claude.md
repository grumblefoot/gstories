# S1 Round 3: focused D6 recheck

## Verdict: LGTM with minor notes

Notes 1–3 and 5–10 from Round 2 are resolved in the code, with no regression that blocks deploy. The remaining notes are optional, though I'd make the one-line fix in note A first. No further review round is needed.

I only read files. I did not run the tests or check anything on AMDServer. Besides the listed files, I read the relevant parts of the contract, SPEC, PLAN and W1's `collect_update()`. Points marked *(belief)* come from general knowledge.

## Round 2 notes

| Note | Status | Evidence |
|---|---|---|
| **1. Install timeout** | Resolved; see A and B | `gs-update:410-420` sends `SIGTERM`, waits 60 s, then uses `SIGKILL`. `:995` keeps `installing` after a timeout. Tested. |
| **2. Lost results** | Resolved | `:621-665` turns check errors into "reboot/restart waiting". `:938-945` handles a failed second `rpm -qa`, still writes `unreviewed` and keeps `installing`. `:1014-1016` journals the exception type and exits `1` with no status word, which the steward treats as a mismatch and fails closed. |
| **3. `umask`** | Resolved | `:760-772` restores it in a `finally` straight after the lock is opened. A newly created state directory is set to `0755` (`:794-796`). |
| **4. Lock close-on-exec** | Kept as intended | `O_CLOEXEC` is still set (`:758`). See D. |
| **5. FIFO lock path** | Resolved | `O_NONBLOCK` (`:757`) makes this `REFUSED_LOCKED`. If the FIFO has a reader, `S_ISREG` refuses it. Tested. |
| **6. Last disconnect check** | Resolved | The RPM snapshot (`:913`) now runs before the check (`:914`). |
| **7. Mark recheck** | Resolved | `:920-923` rechecks both marks just before `installing` is written and leaves `last-run.json` untouched, as the contract requires. |
| **8. Dropped names** | Resolved | The number dropped is journalled (`:971-972`). |
| **9. Deploy script** | Resolved | `check` fails if the source is missing (`:110`). `rollback` warns about preserved marks (`:162-164`). |
| **10. Command flags** | Resolved | `test_s1.py:610-653` asserts the isolation, GPG and offline flags. |

## Remaining notes, in priority order

**A. An install killed by something else still loses its "interrupted" mark.** `gs-update:995`
- **Weakness:** only the script's own timeout keeps `installing`. If the out-of-memory killer or an operator kills `dnf`, `install_rc` is negative but `install_timed_out` is false, so the mark is removed.
- **Consequence:** the owner loses the Interface 3 prompt to finish or undo the transaction. `unreviewed` is still written, so updates stay paused.
- **Fix:** also keep `installing` when `install_rc < 0`.
- **Contract:** §2.2 doesn't describe keeping `installing` after `unreviewed` is written. This is the stricter, safer reading, but the contract owner should confirm it, as Round 2 asked.

**B. The 60 s grace period may be short.** `gs-update:415`
- Kernel or initramfs scriptlets can run longer than that *(belief)*. The marks now survive, so this affects recovery effort, not safety.
- **Fix:** consider 300 s.

**C. Several fixes have no regression test.** `test_s1.py`
- **`gs-update`:**
  - failed second `rpm -qa`
  - top-level error handler
  - `umask` restore
  - disconnect during the snapshot
  - mark recheck
  - `SIGKILL` fallback
- **Deploy script:**
  - missing source in `check`
  - `rollback` warning
- **Fix:** cover the failed `rpm -qa` and the mark recheck first, because they protect the marks.

**D. The accepted Note 4 risk needs a runbook line.** `PLAN.md:79-86`
- If `gs-update` itself is `SIGKILL`ed during an install, `dnf` can continue while the lock is free. The interim clearing command would then succeed.
- **Fix:** tell the owner to confirm that no `dnf` or `rpm` process is running before clearing.

**E. A refused second run can cancel the first run's download.** `gs-update:738-749`
- Signal handlers are installed before the lock is held, and they always kill the shared download unit. A second run signalled in that brief window would stop the first run's download.
- Nothing would be installed, so this fails closed.
- **Fix:** call `kill_dl_unit` in the handler only when `dl_started` is true.

## Before relying on it

Run the test suite, then the live checks in PLAN S1. The most important are the SSH drop with and without a terminal, zero `egress` drops during `needs-restarting`, and the real `dnf5` exit codes.
