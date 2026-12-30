# D6 round 4: Steward SPEC v0.5 and PLAN v0.4

## 1. Verdict: **LGTM with minor notes**

All seven round 3 items are addressed in the text, and nothing blocks the design. However, the R3-4 edit introduced one regression: the owner's new interim clearing command can bypass the update lock. Fix that one-liner before S1. Two smaller gaps need fixing before S4.

`cells/README.md:122` sends any review that isn't a clean LGTM back to the owner, so this one goes back.

| # | Severity | Finding | Fix before |
|---|---|---|---|
| R4-1 | Should fix | The interim clearing command replaces the lock file, so it can bypass a running update's lock | S1 |
| R4-2 | Minor | S4 never explicitly removes S3's "always refuse" stub, and no check would notice | S4 |
| R4-3 | Minor | At-limit stops are allowed in ST-R15 but missing from ST-R16's order, and they conflict with ST-C15 | S4 |

## 2. Round 3 items

| Item | Status | Evidence |
|---|---|---|
| R3-1 failed-mark test order | Resolved | The test now runs first, with `closed` absent and `stfront` active. It expects exit `81` and `stfront` inactive, then undoes the mount (`PLAN.md:167-176`) |
| R3-2 reader before frozen contract | Resolved for S3 | S3 always refuses with `skip_state_missing`; ST-R13 and ST-C10 move to S4 (`PLAN.md:210-217`). The S4 side is incomplete (R4-2) |
| R3-3 traps and E8 drift | Resolved | Traps are kept and the E8 edits are proposed (`SPEC.md:265-270`). The SSH drop is tested with and without a terminal (`PLAN.md:92`) |
| R3-4 lock mode | **Resolved in `gs-update`; regression in the clearing step** | `chmod` runs before `flock`, and an existing `0644` file is tested (`SPEC.md:247-250`, `PLAN.md:81`). See R4-1 |
| Note: `gs-svc` states | Resolved | `SPEC.md:205-208` |
| Note: existing mark | Resolved | An existing `closed` counts as `mark=ok` (`SPEC.md:184-186`) |
| Note: at-limit stops | Resolved in ST-R15 | `SPEC.md:429-430`; not carried through elsewhere (R4-3) |

## 3. New findings

### R4-1. Should fix: the clearing command can bypass the lock
- **Weakness:** `PLAN.md:72` runs `install -m 0600 /dev/null /run/gs-update.lock` before `flock`. GNU `install` removes an existing destination and creates a new file. A running `gs-update` still holds its lock on the old file, so `flock` on the new one succeeds at once.
- **Failure mode:** if the owner clears during an update, the command deletes `installing`, `rpm-before.txt` or a package list nobody has reviewed yet. A second `gs-update` could also start alongside the first.
- **Likelihood:** low, because the timer stays off until S4 and runs before then are started by hand.
- **Fix:** open the existing file in place, and refuse if it is locked:
  ```
  sudo bash -c 'umask 077; exec 9>>/run/gs-update.lock; chmod 0600 /run/gs-update.lock; flock -n 9 || { echo "update running; nothing cleared"; exit 75; }; rm -f /var/lib/gs-update/unreviewed /var/lib/gs-update/installing /var/lib/gs-update/rpm-before.txt'
  ```
  - `-n` matters: a waiting clear would delete the mark the running update had just written.
  - Add "open in place, never replace; refuse if locked" to Interface 3 (`SPEC.md:529-530`) and contract item 11 (`PLAN.md:372`).
  - Add an S1 check that clearing during a run is refused and removes nothing.

### R4-2. Minor: S4 doesn't say to replace the S3 stub
- **Weakness:** PLAN S4 only adds the `act` entrypoint and extends the tests "for `act`" (`PLAN.md:271-286`). Wiring the gate into `run-update` appears only in the S3 text and in `SPEC.md:549`.
- **Failure mode:** if the stub stays, weekly updates never run. S4's live check expects `gs-steward-update` to refuse (`PLAN.md:309`), which the stub also does. The first sign would be the watcher's 8-day alert.
- **Fix:**
  - Add to S4's file list: "replace the `skip_state_missing` stub in `run-update` with the ST-R13 reader and the ST-R12 gate".
  - Run the ST-C10 cases against both entrypoints.
  - Before arming, do one live `run-update` with a clear state file. A synthetic castle `unreviewed` makes it end harmlessly in `76`; the owner then clears both marks.
  - Keep S3's test-only gate in the test code, never as a flag or environment variable in `steward.py`.

### R4-3. Minor: at-limit stops are inconsistent
- **Weakness:** ST-R15 says at-limit stops run during `close` and while `update.lock` is held. ST-R16 step 2 lists only "requested" stops, and step 3 skips restart handling in both cases (`SPEC.md:439-443`). ST-C15 expects 0 SSH calls for any restart request under the lock (`SPEC.md:501`).
- **Failure mode:** code that follows ST-R16 leaves a crash-looping unit running during containment, and the tests still pass.
- **Fix:**
  - Make step 2 "all requested **and at-limit** unit stops".
  - Limit ST-C15's zero-call case to units still under their limit.
  - Add at-limit test cases for `close` and for a held `update.lock`.
  - The 570 s timeout sum still holds.

### Small notes (no recheck needed)
- **S2 mark folder:** no S2 step creates `/var/lib/gs-front`, but the first closure test bind-mounts it. Have `s2_build.sh apply` create it (`root:root 0755`).
- **E8 edits:** E8 still specifies `--pipe` and 3600 s (`09_plan_E8_controls_v0.1.md:146-149`). List the royal chat's acceptance of both edits as an S1 prerequisite.

## 4. Verified vs. inferred

**Hashes: not computed.** This session has no shell. The starting snapshot showed a clean tree at `b36b258`, which I did not verify independently. **This review therefore doesn't supply the reviewer hash output that Plan E rev 0.5 section 8 gap 2 needs.** After the edits, an independent reviewer with a shell should check the diff and run:

```
sha256sum cells/steward/SPEC.md cells/steward/PLAN.md && git rev-parse HEAD
```

**Verified by reading repo files:** the cited SPEC and PLAN text, the round 3 review, the current `gs-update`, `cells/README.md`, and E8's H1 section and most of H2.

**From experience, not tested here:** that GNU `install` replaces the destination file (R4-1). To confirm, compare `ls -i` on a scratch file before and after.

**Still to prove on the machine:**
- detecting an SSH drop through `sudo`
- `dnf5 needs-restarting` exit codes
- how `AllowUsers` lines combine
- how `PerSourcePenaltyExemptList` behaves

**Not checked:** anything live, web documentation, the playbook, or the state-file contract, which doesn't exist yet.
