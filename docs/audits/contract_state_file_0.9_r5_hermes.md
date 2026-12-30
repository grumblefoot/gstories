Review complete. Report follows (read-only session; per repo convention this belongs at `docs/audits/contract_state_file_0.9_r5_claude.md` — I did not save it).

# D6 review: watcher SPEC v0.10 Round 5 (R4-1 / R4-2 verification, goldfish)

## 1. Verdict: **LGTM** (clean)

R4-1 and R4-2 are both resolved in `nobility/watcher/SPEC.md` with wording that matches the Round 4 fix text essentially verbatim. Round 4 Notes 1, 3, 4, 5 are all in. I found no contradiction introduced between the SPEC and the unchanged contract, and no new should-fix findings. Three housekeeping notes below; none block.

## 2. Item-by-item

**Item 1 — R4-1 (liveness timer delivers `pull_missed`): resolved.**
- W-R8, SPEC.md:270-276: the 10-minute liveness timer "checks `last_accepted_pull_at`, queues `pull_missed` under the H2 queue `flock`, and then **delivers the H2 queue itself** within the 5 s budget; it NEVER writes `latches.json` or `state.json`". This is the Round 4 requested sentence, all four clauses present (queue under flock, self-delivery, 5 s budget, never writes latches/state).
- W-R9, SPEC.md:376-384: the liveness timer is explicitly enumerated as one of the three H2 jobs sharing `alert_queue_h2.json` under the single flock with the 5 s wait limit, and the "NEVER hold the lock during socket/network I/O" rule therefore covers its delivery step too.
- W-C3, SPEC.md:717: requires `pull_missed` "**reaches the phone** while the pull timer is disabled (via the 10-minute liveness timer delivering the H2 queue itself; R4-1)". Matches the requested check.
- Heartbeat backstop intact: `HEARTBEAT: all_green` is barred when `last_pull_age_min > 60` (SPEC.md:276, 402-403).

**Item 2 — R4-2 (non-aborting write order & failure handling): resolved.**
- W-R15, SPEC.md:562-576: the five-step order (latches → state.json → export → queue under flock → 5 s bounded delivery) is followed by the "**Failure handling across steps (R4-2):**" paragraph — failure in any step MUST NOT skip later steps; queue save/lock failure still delivers from memory; failed `latches.json` save builds `state.json` from stored + new latches and does not advance the counter baseline or processed unlatch `issued_at` until `latches.json` is saved. All three Round 2 failure-path elements are covered.
- W-C2, SPEC.md:716 (tail): both requested cases are present — "if saving `latches.json` fails once during a `drop_other` rise, the latch is still present after the next clean pull, and if all disk writes fail, the alert still reaches the phone from memory (R4-2)".
- Consistency with contract §4.3 ("records `issued_at`"): no conflict — `issued_at` is recorded inside `latches.json` itself, so the SPEC's "advance only after `latches.json` is saved" is exactly the persistence discipline the contract's storage implies.
- The contract's "aborting on failure" (contract:61-62) reads naturally against the SPEC's clarified wording as aborting the write, not the job; the contract needed no change (Round 4 already cleared it forward as-is).

**Item 3 — Round 4 Notes 1, 3, 4, 5: all in.**
- Note 1 (`TimeoutStartSec=60s`): SPEC.md:259-261, tagged "R4 Note 1"; worst-case budget 20 s SSH + 5 s lock + 5 s delivery = 30 s, now comfortably under the kill limit.
- Note 3 (5 s budget on `gs-watch-gh`): W-R18, SPEC.md:698-699 — GH sink "delivers via `/run/gs-ntfy/ntfy.sock` within the same 5-second total delivery budget per cycle (R4 Note 3)". A hung ntfy can no longer stall the collector daemon past 5 s per cycle, and the 60 s cycle retry keeps the alert.
- Note 4 (fail-closed unreadable `latches.json`): W-R15, SPEC.md:566-567 — "an unreadable, malformed, or post-setup missing `latches.json` likewise alerts and keeps `update_gate = "blocked"`, never treated as 'no latches'". Matches the contract's `latches_write_failed` rule (contract:68-69).
- Note 5 (draft contract wording): SPEC.md:584 now says "`nobility/CONTRACT_state_file.md` (once frozen as v1.0; R4 Note 5)" — the false "frozen" claim is gone; all other freeze references (SPEC.md:749, 775-778) are correctly prospective.

**Item 4 — Consistency and verdict.**
- The changelog (SPEC.md:803-810) accurately describes exactly the Round 4-scoped diff — consistent with "keep the edit small".
- Cross-checked the touched areas against the contract (Interface 1 write rules, §2.4 alert lists, §4.3 unlatch processing): no new divergence. Timeout arithmetic, queue/lock rules, and the fail-closed latches rule now agree in both documents.
- Changelog 0.10 claims full R4 coverage; verified the four named items are actually in the body, not just claimed in the changelog.

## 3. Notes (non-blocking, fix at the v1.0 freeze pass if convenient)

1. **Liveness-timer queue-save fallback.** The R4-2 in-memory delivery fallback is worded inside W-R15 ("Every pull cycle"). The liveness timer is not a pull cycle, so if its flock wait times out and the `pull_missed` queue write fails, no sentence explicitly tells it to deliver from memory. Exposure is small (flock wait is capped at 5 s and pull never holds it across network I/O, and the 08:00 heartbeat remains as backstop), so this is a one-clause polish item, not a finding.
2. **Contract l.600** still names "SPEC v0.10 (Round 4)". Already agreed in Round 4 §7 to correct at the v1.0 freeze; no action needed now.
3. **Hash/commit verification not performed.** This goldfish session had no shell available, so I could not verify the SHA-256 `99acecc8…`, commit `6176cc10`, or that the contract file is byte-unchanged since Round 4 (`c46b61fc…`). Per Round 4 §7, Royalty's inspection must do this before freeze.

## 4. Verified vs. believed

Verified from files (this session): SPEC v0.10 Round 5 body and changelog, contract v0.9 Round 4 full text, the Round 4 review, the reviewer criteria, and the brief — line citations above are from direct reads.

Believed from experience, not verified: that the builder will read the liveness-timer "then delivers … itself" as sequential queue-then-send outside the lock (the global W-R9 rule makes this the only compliant reading); that `pull_missed` repeats are suppressed by the shared H2 alert-state de-dup table (W-R9 serializes alert state under the same flock, and the 1 h/4 h repeat rules apply).

Bottom line: both R4 findings are fixed as specified and all four carried Notes landed. The pair is ready to move to steward confirmation and owner v1.0 freeze, subject to Royalty verifying the two hashes and the commit, and the owner's still-open N1 answer on `llm-chat@*` profiles.
