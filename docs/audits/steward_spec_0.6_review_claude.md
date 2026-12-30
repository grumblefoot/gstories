# D6 round 5: Steward SPEC v0.6 and PLAN v0.5

## 1. Verdict: **LGTM**

All five round 4 items are resolved, and I found no regressions. Nothing needs changing before S1 on design grounds. S1 still needs its listed prerequisites (`PLAN.md:77-79`), including the owner's go.

## 2. Round 4 items

| Item | Status | Evidence |
|---|---|---|
| **R4-1:** clearing command could bypass the lock | Resolved | The command opens the lock file in place, uses `flock -n`, and removes nothing if refused (`PLAN.md:71-73`). Interface 3 (`SPEC.md:529-535`) and contract item 11 (`PLAN.md:386-391`) match. S1 check 4 tests the refusal (`PLAN.md:87-88`). |
| **R4-2:** S3 stub might survive into S4 | Resolved | S4 explicitly replaces the stub (`PLAN.md:276-277`) and runs ST-C10 against both entrypoints (`PLAN.md:289-290`). A live run must reach `gs-update` and return `76` before arming, which the stub can't do (`PLAN.md:330-334`). The test-only gate stays out of `steward.py` (`PLAN.md:218-220`). |
| **R4-3:** at-limit stops inconsistent | Resolved | ST-R16 step 2 includes at-limit stops, and step 3 covers only under-limit restarts (`SPEC.md:439-444`). ST-C15 matches (`SPEC.md:502`), and offline tests cover both `close` and a held `update.lock` (`PLAN.md:293-295`). |
| **Note:** `/var/lib/gs-front` never created | Resolved | `s2_build.sh apply` creates it (`PLAN.md:144`), before the bind-mount test needs it. |
| **Note:** E8 edits not a prerequisite | Resolved | The royal chat must accept both edits before S1 (`PLAN.md:77-78`). |

## 3. Regression check

- **Lock:** the current `gs-update` also opens the lock file in place (`gs-update:13`), so both commands contend for the same lock.
- **Timeout:** the 570 s total still holds. Each of the five stoppable units gets at most one stop per pass, whether requested or at-limit.
- **S4 rollback:** restoring S3's `steward.py` brings the stub back, so updates are refused.
- **Versions:** the SPEC and PLAN cross-references agree.

## 4. Optional test tips (no edit or recheck needed)

- **S1 check 4:** put synthetic mark files in place before testing the refused clear. Otherwise "removes nothing" passes even if there was nothing to remove.
- **S4 check 5:** keep the W7 writer paused for this test. A live pull might report the synthetic mark as an open alert, and the gate would then skip the run. Confirm the synthetic castle mark is present just before starting, because it is what prevents a real update.

## 5. Verified vs. inferred

**Verified by reading:** SPEC, PLAN, the round 4 review, the current `gs-update` and `cells/README.md`. I saw E8's `--pipe` and `3600` lines only as search results.

**Not verified:**
- **Hashes:** I have no shell, so **this review doesn't supply the reviewer hash output the owner needs**. The starting snapshot showed a clean tree at `ec55395`. An independent reviewer with a shell should run:
  ```
  sha256sum cells/steward/SPEC.md cells/steward/PLAN.md && git rev-parse HEAD
  ```
- **Live behaviour:** these still need proving during the build:
  - SSH-drop detection through `sudo`
  - `dnf5 needs-restarting` exit codes
  - how `AllowUsers` lines combine
  - `PerSourcePenaltyExemptList` behaviour
- **Out of scope for this recheck:** the playbook, web documentation, the rest of the plan set, and the state-file contract, which isn't written yet.

This LGTM covers the design only. Each increment still needs its own review and the owner's go.
