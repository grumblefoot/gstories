# S1 Round 5: final D6 recheck

## Verdict: LGTM

Round 4 notes 1–3 are resolved, and I found no regression in `gs-update` or the deploy script. Nothing below needs a code change or another review round.

I only read files. I did not run the tests, compute any hashes or check AMDServer. Besides the listed files, I read the relevant parts of the contract, SPEC and PLAN, the Round 2 and 3 reviews, and searched W1's `gsmon-status` for its `hauhau` fallback.

## Round 4 notes

| Note | Status | Evidence |
|---|---|---|
| **1. Clearing warning** | Resolved | `HANDOFF.md:39-42` tells the owner to confirm no `dnf` or `rpm` process is running. It also says to check `installing` with or without `unreviewed`, and to finish or undo the transaction first. |
| **1. Contract confirmation** | Recorded, **answer still open** | `HANDOFF.md:44-48` asks the owner/Royalty to confirm that `installing` may stay after `unreviewed` is written. It correctly says Contract §3.2 checks `installing` either way (`CONTRACT_state_file.md:438-440`). |
| **2. Docstring** | Resolved | `gs-update:387-389` now names `cfg.install_term_grace_sec` (default 300 s), matching `:105` and `:421`. |
| **3. Signal tests** | Resolved | `test_s1.py:748` fails if the handler's `dl_started` check is removed. `:763` fails if a signal no longer aborts the download, because it asserts exit `78` and no install. |

Round 4's note 4, on the 5100 s worst case against the 3900 s SSH timeout, is also recorded for S3 (`HANDOFF.md:51-53`). The file contains 26 tests, matching the count in the hand-off.

## No regressions found

- **Marks:** `unreviewed` is still written before `last-run.json`, and `installing` is removed only after both (`gs-update:974-1013`). It stays after a timeout, a signal kill or a failed second `rpm -qa`.
- **Signals:** a refused run cannot stop another run's download. The final cleanup kill still happens before the lock is released (`:1034-1043`).
- **Deploy script:** `rollback` still refuses while the `gsstew` sudoers file exists, and still preserves real marks.

## Optional observations

1. **PLAN still has the narrower clearing advice.** `PLAN.md:80-86` holds the clearing command, but mentions checking for an interrupted install only when `installing` exists alone. Someone working from PLAN could miss the hand-off warning, so add a pointer at PLAN's next revision.
2. **One assertion proves little.** `assertTrue(dl_killed)` at `test_s1.py:774` would pass even without the handler's own kill, because the abort path and the final cleanup also kill the unit. Those two paths also mean the behaviour is safe.

## Before deploy

1. Get the owner/Royalty answer on the `installing` rule. The code already takes the stricter, safer reading.
2. Run the test suite and check the three SHA-256 values in `HANDOFF.md:26-28`.
3. Save this report as `docs/audits/steward_s1_r5_claude.md`, which `HANDOFF.md:38` links to.
4. In the Titan window, run PLAN's S1 live checks. The most important are:
   - the SSH drop with and without a terminal
   - zero `egress` drops during `needs-restarting`
   - the real `dnf5` exit codes
