# S1 Round 2: final D6 security review

## Verdict: LGTM with minor notes

I found no blocker. An unprivileged account has no path to influence this script, and every failure I traced leaves updates paused, not falsely clear. I recommend fixing notes 1–3 before deploy: each is small, and they affect what happens on the root host when something goes wrong.

I only read files. I did not run the tests, and nothing here was checked on the live AMDServer. Points marked *(belief)* come from general knowledge of rpm/dnf, not from these files.

## Findings, in priority order

### Fix before deploy (recommended)

**1. A timed-out install is killed mid-transaction, then its "interrupted" mark is removed.** `gs-update:398-404`, `929-931`
- **Weakness:** after 1800 s, `dnf` gets an immediate `SIGKILL`. That can leave packages half-installed, and package scriptlets it started may keep running.
- **Consequence:** the run is then treated as an ordinary `failed_install`. `installing` is removed and the lock released. Contract §3.2 uses `installing` to tell the owner to finish or undo an interrupted transaction, so that warning is lost. `unreviewed` still blocks the next run.
- **Fix:**
  - Send `SIGTERM`, allow a generous grace period, and use `SIGKILL` only as a last resort.
  - On timeout, write `unreviewed` and `last-run.json` but leave `installing` in place. This is stricter than the §2.2 wording, so confirm that reading.
- **Test gap:** no test covers this branch.

**2. An error in the post-install checks loses the run's result.** `gs-update:602-621`, `881`, `916`
- **Weakness:** both `needs-restarting` calls have a 60 s timeout, and nothing catches `TimeoutExpired`. An advisory check can therefore abort the run after a successful install.
- **Consequence:**
  - `last-run.json` keeps the previous run's result.
  - The `gsmon` refresh is skipped and no status word is printed.
  - The traceback goes only to stderr, which the steward discards, so the journal has no record of the cause.
  - A failed second `rpm -qa` does the same, and also skips `unreviewed`.
- **Safety:** `installing` stays on disk, so this fails closed.
- **Fix:**
  - Catch errors in `check_needs_restarting` and use `needs_reboot=True` and at least 1 service waiting.
  - Add a top-level handler that journals the exception type and exits non-zero without a status word.

**3. `umask 077` stays in force for the whole run, including the root `dnf` install.** `gs-update:700`, `958`
- **Weakness:** the umask is only needed to create the lock, but the offline `dnf` inherits it.
- **Consequence:**
  - rpm sets its own `022` during transactions *(belief)*, so package files should be fine.
  - Files `dnf5` writes itself, such as its system state, could become root-only and break non-root `dnf` queries *(belief)*.
  - Line 745 would create a missing `/var/lib/gs-update` as `0700`, although its comment and the contract say `0755`.
- **Fix:** restore the umask straight after the lock is opened. `atomic_write_json` already sets modes explicitly. Also `chmod` the directory if it was just created.

### Low priority

**4. The lock does not outlive a killed `gs-update`.** `gs-update:722`, `380`
- The lock is close-on-exec. If `gs-update` itself is `SIGKILL`ed during install, `dnf` continues but the lock is free.
- The PLAN's interim clearing command would then succeed and remove `installing` while packages are still changing.
- **Fix:** pass the lock descriptor to the install `dnf` with `pass_fds`. Check that scriptlet-started daemons don't inherit it.

**5. A FIFO at the lock path hangs the script.** `gs-update:721-725`
- Opening a FIFO write-only blocks before the `S_ISREG` check runs. Round 1 said this case fails closed; it does not.
- Only root can plant one in `/run`, so this is robustness only.
- **Fix:** add `O_NONBLOCK`, which turns it into `REFUSED_LOCKED`.

**6. The last disconnect check is not quite last.** `gs-update:862-879`
- The RPM snapshot (up to 120 s) runs between the check and the install. A disconnect or `SIGTERM` in that gap is ignored, while ST-R9 says "immediately before".
- **Fix:** take the snapshot before the check.

**7. Marks are not rechecked before being written.** `gs-update:751`, `870`, `908`
- The refusal check can be 50 minutes old by then, and `os.replace` would overwrite a mark the owner placed by hand meanwhile.
- **Fix:** repeat the `lexists` check just before writing `installing`.

**8. Some package names can vanish from the owner's list.** `gs-update:201-202`
- Names failing the NEVRA pattern are dropped, with no log line and `packages_truncated` still false. An imported signing key (`gpg-pubkey-….(none)`) would be one example *(belief)*.
- **Fix:** journal the number dropped.

**9. Deploy script gaps.** `s1_gs_update_deploy.sh`
- **`check` (110-114):** it skips the hash comparison if the source file is missing, but still prints `PASS`. It should say so or fail.
- **`rollback` (163-164):** it keeps real marks, but E8 H1 suggests the older script does not honour them. Print a warning when either mark exists.

**10. Security-critical command flags are untested.** `test_s1.py:589-597`
- Only the `needs-restarting` flags are asserted. Dropping `NFTSet=`, `RuntimeMaxSec=3000`, `KillMode=`, `pkg_gpgcheck=1` or the install's `--cacheonly` would still pass.
- **Fix:** assert the full download and install commands.

## What is already good enough

| Brief item | Result |
|---|---|
| **1. Root and crash safety** | Conforms, apart from notes 1–7. The lock is opened in place with `O_NOFOLLOW` and set to `0600` before `flock`. Marks are checked before `egress-rules`. The order is `unreviewed` → `last-run.json` → remove `installing` → remove `running` → `gsmon` refresh. No path deletes a pre-existing mark. |
| **2. Download isolation** | The unit properties match E8 rev 0.13. Disconnects are polled every 5 s, and `update_cg` must be empty before install. No raw `dnf` output reaches stdout. |
| **3. Contract and W1 compatibility** | Status words, exit codes, caps and field types match the contract and W1's `collect_update()`. The process scan uses only `cgroup.procs` and has byte and time caps. `gsmon` refreshes are independent and bounded. |
| **4. Deploy script** | The install is atomic and the first backup is preserved. Rollback verifies the backup's hash, refuses if the `gsstew` sudoers file exists (even as a symlink), and keeps real marks. |

Round 1's notes on `update_cg` parsing, the missing install timeout, environment cleaning and the "neither `gsmon` unit" test are resolved. The timeout fix introduced note 1.

## Outside S1, for the watcher chat

W1 still falls back to `llm-chat@hauhau.service` (`gsmon-status:520`), and it can select an inactive instance. Contract §1.3 forbids guessing, so W1 and `gs-update` can disagree about which chat unit they are inspecting.

## Before relying on it

The live checks in PLAN S1 still matter. The most important are the SSH drop through `sudo` with and without a terminal, zero `egress` drops during `needs-restarting`, and the real `dnf5` exit codes. If notes 1–3 are fixed, a review of that diff and a test run are enough; a full new round isn't needed.
