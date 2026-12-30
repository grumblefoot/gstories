# D6 recheck: Steward SPEC v0.8 and PLAN v0.7

## 1. Verdict: **LGTM with minor notes**

B1, B2, S1, S2, S4, N1, N2, N4 and N5 are resolved in SPEC and PLAN. S3 is resolved there too, but still needs an E8 edit. N3 is only partly done. I found no blocking issues or design regressions.

**Before the contract is frozen:** fix note 1. The contract review still approves behaviour that SPEC v0.8 now forbids.

## 2. Status of prior findings

| Finding | Status | Evidence |
|---|---|---|
| **B1** S1 checks | Resolved | `PLAN.md:90-120`: every requested change is in, including `installing` staying untouched and the new `gsmon` cases |
| **B2** stale names | Resolved | A search of SPEC and PLAN finds none of the listed names in live text; some remain in the changelog as history |
| **S1** restart then stop | Resolved | `SPEC.md:429-449`; ST-C12 asserts 0 stop calls in all three cases (see note 3) |
| **S2** `gsmon` and `running` | Resolved | `SPEC.md:252`, `:291-301`, `:551-557`; `PLAN.md:64-70`, `:82`, `:115-118` |
| **S3** `installing` mark | Resolved in SPEC and PLAN; **E8 edit still open** | `SPEC.md:225-229`, ST-C8, `PLAN.md:75-82`, `:125` (see note 2) |
| **S4** live gate check | Resolved | `PLAN.md:336`, `:354-361`: W7 stays paused until both marks are cleared |
| **N1** timestamps | Resolved | `SPEC.md:389-393` |
| **N2** M1 and containment | Resolved | Contract review M1 gives the reason and stays blocking |
| **N3** one contract review | **Partly** | The duplicate is gone and SPEC and PLAN name one authority, but `HANDOFF.md` still links to the deleted file (see note 4) |
| **N4** S3 stub reason | Resolved | `PLAN.md:233-235` |
| **N5** S3 rollback | Resolved | `PLAN.md:289-290` |

## 3. Minor notes, in priority order

**1. The contract review still approves the old `gsmon` chain. Fix before the v1.0 freeze.**
- **Weakness:** `contract_state_file_0.7_review_steward.md:144-145` lists `restart gsmon-hash && restart gsmon-status` under "No changes needed". ST-R9 (`SPEC.md:295-301`) forbids `&&`, yet cites Contract §2.2 as its source.
- **Failure mode:** The owner freezes a contract that contradicts SPEC. A builder following the contract brings back the skipped refresh that S2 fixed.
- **Fix:** Add an **M8** to the review asking the contract to:
  - restart each unit separately, with `timeout 120`, after `running` is removed;
  - have Interface 3 clear a stale `/run/gs-update.running`;
  - define `source_status_at` as the time of the status pull, not of the file write, because ST-R15's guard depends on it.
- Also change "7 mismatches" at `PLAN.md:380-381` and in the review, and update the review's old version references (`:9-10`, `:14-15`, `:135`).

**2. E8 H2 doesn't cover `installing` yet. Land this before update-drift checks go live (W4).**
- **Weakness:** `09_plan_E8_controls_v0.1.md:314` relaxes drift only for `unreviewed`. `SPEC.md:542-543` says H2 already treats `installing` the same way, while `:276-278` correctly calls it a proposal.
- **Failure mode:** This can affect normal updates too. `unreviewed` is written only after the install, so a hash check during it could see changed bucket-U files and close the front door.
- **Fix:** Have the royal chat add "or `installing`" to E8. Until then, reword `SPEC.md:542` to "must treat (E8 edit pending)", and make the E8 edit a prerequisite of S4.

**3. The 60 s guard is shorter than the 150 s restart timeout (`SPEC.md:441-443`, `:480`).**
- **Failure mode:** The restart time is recorded before SSH starts. A status pulled 61–150 s later could catch a slow unit still `activating`. If the watcher then asks for another restart, the steward stops a unit that was recovering.
- **Origin:** The 60 s figure came from the previous review, so this isn't a drafting error.
- **Fix:** Use `180 s` in ST-R15, ST-C12 and `PLAN.md:346`, or confirm real startup times in S2 before arming S4.

**4. `HANDOFF.md:22-35` is out of date.**
- It lists v0.7/v0.6, their old hashes, "5 requested updates" and two links to the deleted review. It also doesn't mention the v0.7 "Not ready" verdict.
- **Why it matters:** The owner is told to check hashes against this file. Update it once the text is final.

**5. Small wording points**
- `PLAN.md:86` marks the D6 LGTM as "done". Name the version and review it refers to.
- `PLAN.md:208-209` audits the S2 wrappers for `unreviewed` and `closed`; add `installing` to match ST-C8.
- `nobility/README.md:87` and `nobility/watcher/HANDOFF.md:62` still cite E8 rev 0.12. Those belong to the royal and watcher chats.

## 4. Verified vs. inferred

**Verified by reading:** SPEC, PLAN, the contract review, the v0.7 review, `ANSWERS.md`, `HANDOFF.md`, `nobility/README.md`, the relevant E8 H1/H2 sections and the current `gs-update`. The current script still has none of the S1 changes, as expected.

**Not verified:**
- **The contract:** `nobility/CONTRACT_state_file.md` isn't in this worktree, so SPEC's links to it are broken here. Note 1 relies on the contract review's description of it.
- **Hashes:** I have no shell, so **this review doesn't supply the reviewer hashes the owner needs**.
- **Live behaviour:** SSH-drop detection through `sudo`, `dnf5` exit codes, `sshd` directive merging and unit startup times still need proving during the build.

**Inferred:** that a hash check can run mid-install (note 2), and that the watcher may ask to restart a unit that is still `activating` (note 3).
