# S1 Round 4: final D6 recheck

## Verdict: LGTM with minor notes

Notes A, B, C and E are correctly applied, and I found no regression in the code. It isn't a clean LGTM because **the Note D deferral isn't in `HANDOFF.md`**, and Note A makes that runbook text more important. Both fixes are documentation, so no further review round is needed.

I only read files: I did not run the tests, compute any hashes or check AMDServer. Besides the listed files, I read the steward `HANDOFF.md`, the Round 2 review, and the relevant parts of the contract, SPEC and PLAN.

## Round 3 notes

| Note | Status | Evidence |
|---|---|---|
| **A. Signal-killed install** | Resolved | `gs-update:1005-1012` removes `installing` only if there was no timeout, the second `rpm -qa` worked and `install_rc >= 0`. `unreviewed` is still written first (`:957-987`). |
| **B. Grace period** | Resolved | The default is `300.0` (`:105`) and is used at `:420`. The docstring is out of date (note 2). |
| **C. Regression tests** | Resolved for all six listed cases | `test_s1.py:695` (signal kill), `:703` (failed `rpm -qa`), `:713` (mark recheck), `:729` (`umask`), `:793-802` (missing source), `:831` (rollback warning). From reading them, each would fail if its fix were reverted. |
| **E. Signal handler** | Resolved | `:749` checks `dl_started`, which is set only once the lock is held and just before launch (`:862`). A refused run can no longer stop another run's download. The final cleanup kill also runs before the lock is released (`:1034-1040`). |
| **D. Runbook line** | **Not found** | The steward `HANDOFF.md` has no S1 code entry and no such warning. A search of the other `HANDOFF.md` files found nothing either. |

## Remaining notes, in priority order

**1. Add the interim clearing warning to `nobility/steward/HANDOFF.md` before deploy.**
- **Original risk (D):** if `gs-update` itself is `SIGKILL`ed, `dnf` can keep running while the lock is free. The clearing command would then succeed mid-install.
- **New effect of Note A:** an interrupted install now leaves both marks. `PLAN.md:80-86` mentions checking for an interrupted install only when `installing` exists alone. An owner who sees both could review the package list and clear both, missing the unfinished transaction.
- **Scope:** this affects only the interim procedure. Contract §3.2 checks `installing` whether or not `unreviewed` exists.
- **Suggested text:** "Before clearing, confirm no `dnf` or `rpm` process is running. If `installing` exists, with or without `unreviewed`, check `dnf history info last` and `journalctl -t gs-update`, and finish or undo the transaction first."
- **Also record:** the contract owner's confirmation that `installing` may stay after `unreviewed` is written. Rounds 2 and 3 asked for this, and I found no record of it.

**2. The docstring still says "60 s grace period".** `gs-update:387-388`
- Change it to 300 s, or refer to `install_term_grace_sec`.

**3. Note E has no test (optional).**
- No test sends a signal, so neither the new check nor the signal-abort path during download is covered.
- Two cases would cover it: a signal before the lock is held must not kill the download unit, and a signal during download must.

**4. The longest possible run exceeds the steward's SSH timeout (no S1 change needed).**
- Download, install and grace limits total 5100 s (3000 + 1800 + 300), while `SPEC.md:380` sets the SSH timeout at 3900 s. This was already true with the 60 s grace.
- It fails closed, because the steward marks a timeout as unreviewed. Consider it when building S3.

## Before relying on it

Run the test suite, then the live checks in PLAN S1. The most important are still:
- the SSH drop with and without a terminal
- zero `egress` drops during `needs-restarting`
- the real `dnf5` exit codes
