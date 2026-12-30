# D6 round 2: Steward SPEC v0.3 and PLAN v0.2

## 1. Verdict: **Not ready**

Most round 1 findings are resolved, and the privilege design holds. Two containment gaps still need closing: one comes from the new persistent mark, the other from the new action ordering. Both are small text edits, as are the six Should-fix items, so a recheck of the changed lines is enough.

| # | Severity | Finding | Blocks |
|---|---|---|---|
| R2-B1 | Blocking | If the `closed` mark can't be written, the front door may never be stopped | S2 |
| R2-B2 | Blocking | Unit stops are skipped while the front door is closed | S4 |
| R2-F1 | Should fix | A leftover `installing` survives the owner's review and can erase the package list | S1, contract |
| R2-F2 | Should fix | An SSH drop doesn't stop the download, so ST-C7(f) would fail | S1 |
| R2-F3 | Should fix | A refused restart uses up the 24 h budget | S4 |
| R2-F4 | Should fix | The 360 s service limit is below the worst case of about 510 s | S4 |
| R2-F5 | Should fix | S2's own test leaves the door closed, and its rollback can reopen a real closure | S2 |
| R2-F6 | Should fix | `gs-svc` and `gs-stop-front` have no complete exit-code table | S2, S4 |

## 2. Round 1 findings

### Claude

| Finding | Status | Reason |
|---|---|---|
| B1 | Resolved | Mark, assert drop-in, refusal and owner-only clearing are all in. Side effects: R2-B1, R2-F5 |
| B2 | **Partly** | Both pre-run marks exist, but `installing` has lifecycle gaps (R2-F1) |
| B3 | Resolved | The dependency guard is correct. Side effect: R2-F3 |
| F1 | Resolved | Exemption list and gap G6 added |
| F2 | Resolved | Closure no longer depends on `pull_id` order or readable local state. See note 1 |
| F3 | **Partly** | Ordering and re-reads are in, but the service limit is too short (R2-F4) and the ordering causes R2-B2 |
| F4 | **Partly** | Exit code is now direct, but SSH-drop handling isn't (R2-F2) |
| F5 | Resolved | Stack scan and known-positive test added. See note 4 |
| F6 | Resolved | Interim clearing defined; rollback keeps a real mark and refuses if `gsstew` is live |
| F7 | Resolved | The steward stops a unit at its limit; `stfront` is a stated exception |
| F8 | Resolved | Both alerts are in the contract checklist (item 11) |
| F9 | **Partly** | The `gs-update` table is good, but has no outcome for "caller gone". The other wrappers are incomplete (R2-F6) |
| F10 | Resolved | Pre-install checks, hash guard and `userdel` order are right. Separate rollback issue: R2-F5 |
| N1, N2, N5, N6 | Resolved | |
| N3 | Resolved | See note 3 |
| N4 | Resolved | See note 2 |
| N7 | Resolved | Written as a proposal; the E8 edit is still pending with the royal chat |

### Hermes

The brief says five Should-fix items. The review text has eight, which its closing list groups together.

| Item | Status |
|---|---|
| `dnf` exclude carried over | Resolved; `amdserver/AGENT.md:26` names `50-gs-exclude` |
| `log()` and `--pipe` stdout leaks | Resolved, but dropping `--pipe` causes R2-F2 |
| Update timeout budget | Resolved (3000 / 3900 / 4500 s) |
| `needs-restarting` plugin check and raw exit code | Resolved |
| `visudo` before install | Resolved |
| Watcher's explicit `chmod 0640` | Resolved |
| Check for ST-R18 | Resolved (ST-C14) |
| Check for restart deferral | Resolved (ST-C15) |

## 3. Remaining and new findings

### R2-B1. Blocking: closing the door now depends on a disk write
- **Weakness:** ST-R7 (`SPEC.md:181`) says to write the mark first, then stop `stfront`. It doesn't say what happens if the write fails.
- **Failure mode:** the disk is full or read-only. A script using this repo's usual `set -euo pipefail` exits before the stop. A taken-over service that can fill the disk could therefore block containment.
- **Fix:**
  - Add to ST-R7: "A failed mark write MUST NOT prevent the stop. The wrapper always attempts the stop."
  - Report `gs-stop-front state=<word> mark=<ok|failed>`.
  - ST-R14 counts a closure as confirmed only with `inactive` or `failed` **and** `mark=ok`; otherwise it retries.
  - Add a failed-write test to ST-C11.

### R2-B2. Blocking: unit stops are skipped while `close` is active
- **Weakness:** ST-R16 (`SPEC.md:391`) says "(stop run if active)" after the front-door step. ST-R14 forbids only restarts and updates, and ST-R15 says stops are never blocked.
- **Failure mode:** the door stays closed for days while the owner investigates. The watcher asks to stop a tampered `sillytavern` or `spm-proxy`, and the steward never does.
- **Fix:**
  - Replace the phrase with "if `close` is active, still run all unit stops, then skip restarts."
  - State that a failed `gs-stop-front` doesn't skip the unit stops either.
  - Add a `close` plus unit `stop` case to ST-C11 and the offline tests.

### R2-F1. Should fix: `installing` lifecycle
- **Weaknesses:**
  - Interface 3 (`SPEC.md:470`) clears both `unreviewed` marks but not `installing`.
  - Promotion (`SPEC.md:226`) doesn't handle the case where `unreviewed` already exists.
  - ST-R7 (`SPEC.md:203`) forbids any `gsstew` wrapper to delete or modify `installing`, yet ST-R9 requires `gs-update` to do that.
- **Failure modes:**
  - **After an interrupted install:** the owner reviews and clears both marks, but `installing` remains. H2 keeps downgrading bucket-U changes to alerts for up to a week. The next run then refuses and needs a second review.
  - **After a crash between writing `unreviewed` and removing `installing`:** promotion replaces the real package list with `interrupted_install`.
- **Fix:**
  - Interface 3 takes `/run/gs-update.lock`, refreshes the baselines, then clears `installing` as well. Update the interim clearing step and contract items 7 and 10 to match.
  - If `unreviewed` already exists, promotion only removes `installing`.
  - Save the pre-install package list on disk so an interrupted run can still produce a diff.
  - Reword ST-R7: "No wrapper may remove or overwrite an existing `unreviewed` or `closed`. Only `gs-update` may create or remove `installing`." This also preserves the original closure time.

### R2-F2. Should fix: an SSH drop doesn't stop the download
- **Weakness:** ST-R9 (`SPEC.md:234`) removes `--pipe` and relies on traps plus one check before the install. E8 round 4 (finding 3) already recorded that no hang-up signal arrives without a terminal.
- **Failure mode:** the steward disconnects and the download continues for up to 50 minutes. That breaks E8 H1's rule, and ST-C7(f) can't pass. The connectivity check also has no defined method or result word.
- **Fix:**
  - While the download runs, poll stdout every few seconds for `POLLERR` or `POLLHUP`. On either, kill the unit and exit. Repeat the check just before the install.
  - Report this as `download_failed` (`78`), which avoids a new word in the contract.
  - Add `ClientAliveInterval 30` and `ClientAliveCountMax 3` to `Match User gsstew`, so AMDServer also notices a silent network loss.

### R2-F3. Should fix: a refused restart uses up the budget
- **Weakness:** ST-R15 records the restart before SSH, and refusals `77`, `78` and `79` still count. The spec also doesn't say which unit restarts first.
- **Failure mode:** engine and proxy are both down.
  1. The proxy goes first and is refused because the engine is down.
  2. The engine is restarted.
  3. On the next pull the proxy is "at its limit" and gets stopped.

  Chat then stays down for a day, although the proxy was never restarted.
- **Fix:**
  - On a schema-valid refusal with the matching exit code, remove that timestamp but keep the `pull_id`. Timeouts and unclear results still count.
  - Restart `spm-engine` before `spm-proxy`.
  - Add this pair to ST-C12.

### R2-F4. Should fix: act service timeout
- **Weakness:** `TimeoutStartSec=360` (`SPEC.md:409`) is below the spec's own worst case: five stops (300 s), one restart (150 s) and a final close (60 s), about 510 s.
- **Failure mode:** systemd kills the run before the final re-read, which is the step that catches a late `close`.
- **Fix:** set `TimeoutStartSec=600` in ST-R17 and PLAN S4, and show the sum.

### R2-F5. Should fix: S2 steps don't account for the persistent mark
- **Weakness and failure modes:**
  - PLAN S2 check 5 cleans up after closing the door. Check 6 (`PLAN.md:162`) then runs `stop-front` again with no cleanup, so the household stays locked out even after a reboot.
  - S2 rollback removes the assert drop-in and starts the stack. During a real closure, that reopens the door.
- **Fix:**
  - Clean up after check 6, and end S2 by confirming that `closed` is absent and `stfront` is active.
  - If `closed` exists, rollback keeps the drop-in and leaves `stfront` stopped until the owner clears the mark.

### R2-F6. Should fix: incomplete wrapper exit codes
- **Weakness:** ST-R7 defines only the `gs-svc` refusals. There is no code for `result=failed`, for a wrong argument count, or for any `gs-stop-front` outcome. Only `gs-update` replies are checked against their exit code.
- **Failure mode:** the wrapper and `steward.py` disagree about whether a stop was confirmed.
- **Fix:** add a second table covering every `gs-svc` and `gs-stop-front` result. Apply the same mismatch rule: not confirmed, so retry stops and never retry restarts.

### Notes

| # | Note | Fix |
|---|---|---|
| 1 | After a watcher reinstall resets `pull_id`, restarts and at-limit stops stay blocked until it passes the old value | Contract: `pull_id = max(previous + 1, current epoch)`; use "different `pull_id`" for at-limit stops |
| 2 | S4 rollback leaves the 12 action keys live on AMDServer | Reinstall the S3 keys file as part of rollback |
| 3 | ST-R18 writes the drop-in path as `gs-steward-*.service.d`, which systemd doesn't expand | Name both unit folders, as PLAN does |
| 4 | `restart_waiting` relies on the exit code of `needs-restarting -s` | Also set it when the output is non-empty |
| 5 | Interface 1 allows `stfront: "stop"`, but no such job exists. Only PLAN item 4 excludes it | Exclude it in SPEC section 6 |
| 6 | The watcher can't tell a deliberate closure from a failed `stfront`, so it may keep asking for restarts | Report `front_closed` and the age of `installing` in the status file |
| 7 | ST-C11 accepts a manual start test instead of a reboot | Require one real reboot while closed |
| 8 | S2's live ST-C2 doesn't name the test key's job. If it is `update`, a real update could run | Use a synthetic `unreviewed`, as S3 does; remove the mark and test key afterwards |
| 9 | `run-update` ships in S3, but its offline tests arrive in S4 | Move those tests to S3 |
| 10 | A default-mode `/run/gs-update.lock` lets any local account hold the lock | Create it `0600` |

## 4. Verified vs. inferred

**Hashes: not computed.** This session has no shell, so `sha256sum` was unavailable. The session's starting snapshot showed a clean tree at `6b1c346`, which I did not verify. **This review therefore doesn't meet Plan E rev 0.5 section 8 gap 2.** Someone with a shell needs to run this on the final version:

```
sha256sum cells/steward/SPEC.md cells/steward/PLAN.md && git rev-parse HEAD
```

**Verified by reading repo files:**
- All SPEC and PLAN text cited above, and both round 1 reviews.
- `spm-proxy` requires `spm-engine`, with 60 s + 30 s of pre-start waits (`p3_spm.sh:253,266-267`).
- `stfront` is enabled at boot and has no start limit in its unit file.
- E8 H1 requires a closed SSH session to end the download, and explains why `--pipe` was used.
- The current `gs-update` script and the rule order in `egress.nft`.

**Inferred, to confirm on the machine:**
- Polling stdout detects a closed SSH session through `sudo` (R2-F2).
- A service account can fill the filesystem that holds `/var/lib/gs-front` (R2-B1). The missing failure rule matters either way.
- The exit code of dnf5 `needs-restarting -s`, and the default mode of the lock file.
- `PerSourcePenalties` behaviour and how `AllowUsers` lines combine; ST-C1 covers both.

**Not checked:** anything live on either machine, web documentation, or the playbook.
