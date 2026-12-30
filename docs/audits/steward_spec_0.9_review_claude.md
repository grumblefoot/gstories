I've read all the files and finished cross-checking them, so here is the review.

# D6 final recheck: Steward SPEC v0.9 and PLAN v0.8

## 1. Verdict: **LGTM**

Notes 1–5 from the v0.8 review are resolved in the steward's own documents, and I found no regressions. The follow-ups in section 3 need no SPEC or PLAN edits and no further D6 round. This meets the "clean LGTM" prerequisite at `PLAN.md:86`. The other S1 gates still apply: the contract freeze, your hash check and your go.

## 2. Status of the v0.8 notes

| Note | Status | Evidence |
|---|---|---|
| **1.** Contract review approved the old `gsmon` chain | Resolved | M8 (`contract_state_file_0.7_review_steward.md:39`, `:133-150`) covers all three requests. The old chain is gone from "Already aligned". The count is eight there and in `PLAN.md:382` and `HANDOFF.md:25`. |
| **2.** E8 H2 doesn't cover `installing` | Resolved here; **E8 edit still open** | `SPEC.md:543-545` now says "must" and "pending". It is an S4 prerequisite in `SPEC.md:576` and `PLAN.md:326`. |
| **3.** Fresh-status guard too short | Resolved | `180 s` in ST-R15 (`SPEC.md:442-443`), ST-C12, `PLAN.md:347` and M8. `60 s` survives only as changelog history. |
| **4.** `HANDOFF.md` out of date | Resolved | Versions, links, the M1–M8 count and the "Not ready" verdict are all current (`HANDOFF.md:22-37`). |
| **5.** Small wording points | Resolved here | `PLAN.md:86` names the versions, and `PLAN.md:208-209` includes `installing`. The E8 rev 0.12 references at `nobility/README.md:87` and `nobility/watcher/HANDOFF.md:62` remain; they belong to the other chats. |

**On the 180 s guard:** the repo's unit files support it. The longest scripted startup wait is `spm-proxy`'s, at 90 s (`p3_spm.sh:266-267`). Real stop and start times still need recording in S2, as SPEC section 9 already plans.

## 3. Follow-ups for others

**1. Watcher chat, before the v1.0 freeze: settle what `source_status_at` means.**
- **Weakness:** M8's table says "snapshot/pull timestamp", but its detail says AMDServer's `status.json` `generated_at`. The detailed version is the right one. It does mean ST-R15 compares AMDServer's clock with aiserver's.
- **Failure mode:** if AMDServer's clock runs minutes ahead, an old status could look fresh, and the steward could stop a unit that is still recovering. This is unlikely, because AMDServer's firewall rules allow for `chrony` time sync.
- **Fix:** use the detailed definition. Have the watcher raise an alert and send `null` when the snapshot is more than 60 s ahead of its own clock. The steward already takes no at-limit stop on `null`.

**2. Royal chat, before W4: make the E8 `installing` edit.**
- **Weakness:** `09_plan_E8_controls_v0.1.md:314` still names only `unreviewed`. W4 goes live before S4, but the watcher hand-off's W4 row (`nobility/watcher/HANDOFF.md:153`) doesn't list this edit.
- **Failure mode:** a hash check during an install could be treated as a host-level trigger and close the front door.
- **Fix:** make the edit and add it to W4's prerequisites.

**3. Owner: save this review and check the hashes.**
- `HANDOFF.md:33` already refers to `docs/audits/steward_spec_0.9_review_claude.md`, which doesn't exist yet. Save this text there.
- Check the three hashes at `HANDOFF.md:23-25` yourself. I couldn't.

## 4. Verified vs. inferred

**Verified by reading:** the five files in the brief, the v0.7 review, `ANSWERS.md`, the relevant E8 H1/H2 sections, the SPM and model unit files, and the current `gs-update`. That script still has none of the S1 changes, as expected.

**Not verified:**
- **Hashes:** I have no shell, so this review supplies no reviewer hashes.
- **Exact v0.8 to v0.9 diff:** I checked for regressions by reading the current text against the earlier reviews.
- **The contract:** `nobility/CONTRACT_state_file.md` isn't in this worktree, so I relied on the steward's review of it.
- **Live behaviour:** SSH-drop detection through `sudo`, `dnf5` exit codes, `sshd` directive merging and unit timings must be proven during the build.

**Inferred:** the clock-skew case, and that a hash check can run during an install.
