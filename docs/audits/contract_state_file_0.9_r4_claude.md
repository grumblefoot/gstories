# D6 review: contract v0.9 and watcher SPEC v0.10 (round 4, Claude)

## 1. Verdict: **LGTM with changes**

There are no blockers. The contract has no should-fix items. Two remain in the SPEC, both short text edits:

- **R4-1:** as written, the new liveness timer queues `pull_missed` but never sends it.
- **R4-2:** the new write order doesn't say what happens when a write fails. An alert or a latch can then be lost.

I had no shell, so I **did not verify the SHA-256 hashes or commit `1873670d`**. Royalty's inspection must do that.

## 2. Disposition of round 3

| Item | Status | Where / gap |
|---|---|---|
| R3-1 | Resolved | Contract l.26–33, l.58–69; SPEC l.321–322, l.564–576; W-C2. The rule now covers every writer. A save that fails for another reason is R4-2. |
| R3-2 | Resolved for a hung ntfy | SPEC l.379–383, l.562–569; W-C3. Failed writes are R4-2. |
| R3-3 | Locking resolved, new gap | SPEC l.270–275, l.374–380. The new wording causes R4-1. |
| Note 1 | Resolved | Contract l.192–197. |
| Note 2 | Resolved | Contract l.363–370; SPEC l.338–342, l.391–393. |
| Note 3 | Resolved | SPEC l.270–275, l.398–408. |
| Note 4 | Resolved | Contract l.65–69; SPEC l.319–322, l.573–576; W-C2. |
| Note 5 | Resolved here, pending steward | Contract l.145–149, l.608–609; SPEC l.767–770. See note 2 below. |

**N1 (`llm-chat@*` profiles)** is tracked in both files (contract l.601–603, SPEC l.771–774) and correctly left to the owner.

**Earlier requirements:** I found no regression in M1–M8, S1–S7, F1–F4 or R2-1–R2-2.

## 3. Blocking findings

None.

## 4. Should-fix findings

### R4-1: the liveness timer queues `pull_missed` but isn't told to send it
SPEC W-R8 l.270–275, W-R9 l.374–383, W-C3 l.709.

The timer "ONLY checks `last_accepted_pull_at` and queues `pull_missed`". The only delivery step in the SPEC is step 5 of the pull cycle (l.568–569), which is the job that has died in this case.

**Failure path:**
1. The pull timer is disabled, or the pull job crashes or is killed on every run.
2. After 60 minutes, the liveness timer puts `pull_missed` in the queue.
3. Nothing sends the queue. The owner hears nothing until the 08:00 heartbeat, up to a day later.
4. Meanwhile `state.json` goes stale after 40 minutes, and the steward stops enforcing any latched close or stop.

**Fix:** replace the text in parentheses at l.273–274 with something like:

> which checks `last_accepted_pull_at`, queues `pull_missed` under the H2 queue `flock`, and then **delivers the H2 queue itself** within the 5 s budget; it NEVER writes `latches.json` or `state.json`

In W-C3, require that `pull_missed` **reaches the phone** while the pull timer is disabled.

**Cost:** one sentence and one check.

### R4-2: the write order doesn't cover a failed write
SPEC W-R15 l.562–569, W-R8 l.292–300 and l.321–322. The contract's "aborting on failure" (l.61–62) could also be read as ending the whole job.

**Failure path 1, the alert is lost:**
1. `/var` on aiserver fills up, so steps 1 to 4 all fail.
2. The job raises `state_file_write_failed`, but the alert can't be saved to the queue.
3. If the job stops at the first error, or sends only what is on disk, the owner is never told. The W-R8 disk thresholds cover AMDServer, not aiserver.

**Failure path 2, the latch is lost:**
1. `drop_other` rises once, and saving `latches.json` fails.
2. The SPEC requires an alert and a blocked gate. It doesn't say to keep the old counter baseline.
3. On the next pull the save works. The counter hasn't risen again, so there is no trigger and no stored latch.
4. `front_door` returns to `"normal"` and the gate can clear. That breaks the contract's rule that a clean pull never clears a close (l.122–123).

Path 2 has a second layer: `/var/lib/gs-front/closed` keeps the door shut if the steward acted in time. Hash mismatches also fire again on the next pull, but counter rises don't.

**Fix:** add to W-R15 after the five steps:

> A failure in any step MUST NOT skip the later steps. If the queue cannot be saved or its lock times out, still try to deliver this cycle's alerts from memory. If saving `latches.json` fails, build `state.json` from the stored latches plus any new ones, and do not advance the counter baseline or the processed unlatch `issued_at`. Advance them only after `latches.json` is saved.

Add a W-C2 case where saving `latches.json` fails once during a `drop_other` rise. The latch must still be present after the next clean pull. Add a case where all writes fail and the alert still reaches the phone.

**Cost:** one paragraph and two checks.

## 5. Notes

None of these block a clean LGTM. Notes 1 and 3 fit in the same SPEC edit.

1. **Time limits add up to the kill limit.** SSH (20 s), lock wait (5 s) and delivery (5 s) total 30 s, which equals `TimeoutStartSec=30s`. `state.json` is already written by then, so the likely effect is only repeated alerts. Setting `TimeoutStartSec=60s` removes the problem.
2. **Golden examples for a close plus a `"restart"`:**
   - Contract l.95 makes the steward reject any `"restart"` when `source_status_at` is `null`. L.145–149 says to honour the close and ignore the restart. Decide which wins when both apply. I'd honour the close.
   - Decide whether the watcher's own check before the rename rejects this combination. If it does, the close is lost on the watcher's side instead.
3. **Gatehouse delivery timeout.** The 5 s limit sits in the H2 paragraph. Say that it also covers the `gs-watch-gh` sink (l.686–691), or a hung ntfy could stall that daemon.
4. **Unreadable `latches.json`.** Neither file names this case. At W7, treat a missing file after first setup, or a malformed one, as an alert with the gate blocked, never as "no latches".
5. **"Frozen" contract.** SPEC l.576–577 calls the contract frozen, but it is still a draft.

## 6. Good enough as written

- The shared atomic-write rule, which matches the random names W1.1 already uses.
- The separate H2 lock, never held during network calls.
- `state.json` before the export, and both before delivery.
- The single re-apply rule and the front-door reopen order.
- The `llm-chat` rules, including the new tie-break.
- The non-blocking alerts and their close rules.
- The blast-radius statement. I found no new path for a lower-privilege process to steer a root action.

## 7. Is it ready?

**Not yet as a pair.** The contract can go forward as it stands. Its l.600 names "SPEC v0.10 (Round 4)", which can be corrected at the v1.0 freeze.

Fix R4-1 and R4-2 in the SPEC only, then send that diff to a fresh goldfish. That is round 5, the last one `AGENTS.md` allows before the work returns to Royalty with open findings, so keep the edit small. The owner's N1 answer can be collected in parallel.

## 8. Verified vs. believed

**Verified from files:**
- Both target documents, the brief, the reviewer criteria, `AGENTS.md`, and all four earlier contract reviews.
- W1.1 uses a random temp suffix with `O_EXCL` (`nobility/watcher/w1/gsmon-status:269-270`).
- W1.1 still falls back to `hauhau` (l.520) and uses `lexists` (l.1301–1302, l.1572). SPEC §8 lists both as follow-ups.
- The recorded allowlist names `llm-chat@hauhau` (`nobility/steward/ANSWERS.md:18-19`).

**Not verified:**
- The two hashes, the commit and any test results.
- The steward's SPEC, which isn't in this worktree.

**Believed from experience, not run:**
- A full disk makes all of these writes fail together, because they share `/var` on aiserver.
- A builder could read "ONLY checks … and queues" literally, or stop the job at the first failed write.

I didn't save this report, because the review is read-only. By the repo's convention it belongs at `docs/audits/contract_state_file_0.9_r4_claude.md`.
