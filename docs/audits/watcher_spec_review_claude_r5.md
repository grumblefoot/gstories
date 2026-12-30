# D6 review, round 5 (final sign-off check): Watcher `SPEC.md` v0.7 and `CONTRACT_state_file.md` v0.6

**[V]** means verified in the repo files, and **[E]** means judgement, not tested. I had no shell, so I compared the current text with the Round 4 findings and did not view the commit diff or run anything.

## 1. Verdict: **LGTM with changes**

There are no blocking findings. `R4-S1`, `R4-S2` and Notes 2–6 are cleanly resolved. The Note 1 fix contradicts itself for marks 1–60 seconds in the future, which leaves one should-fix (`R5-S1`). It needs one changed condition in W-R8 and no contract change. Once that line is corrected, I see no need for another full round.

## 2. Round 4 disposition

| Item | Status | Where verified |
|---|---|---|
| R4-S1 | **Resolved** | The pass and fail digests are defined identically in SPEC W-R10 (`s_st_perms`) and contract §3.2 step 1. The refresh accepts the category only if every expected rule is present with its pass digest. W-C11 covers failed and missing rules. |
| R4-S2 | **Resolved** | W-R8 skips counter comparisons while `egress_rules_active == false`, then compares against the last good snapshot. Contract §1.3 (`counter_reset_same_boot`) matches, and W-C7 tests it. |
| Note 1 | **Partly resolved** | W-R8 now raises `update_stuck` for marks more than 60 s ahead, but the 1–60 s range is contradictory (`R5-S1`). |
| Note 2 | **Resolved** | W-C7 covers `update_stuck`. W-C11 covers refusal when `/run/gs-update.lock` is held. |
| Note 3 | **Resolved** | W-R9 no longer claims that H2 alerts drain first. It relies on separate queues and the Gatehouse message cap. |
| Note 4 | **Resolved** | W-R18 updates `last_cycle_at` only when a cycle has no caught sink or queue failure. W-R8 raises `gh_collector_stale` after 10 minutes. |
| Note 5 | **Resolved** | `/live/nft/<type>/<name>/<n>` is used consistently in W-R4, W-R10 and contract §3.2. |
| Note 6 | **Resolved** | Contract §1.3 (`front_door`) and W-R15 item 1 both include the `update_active` exemptions. The WG row in SPEC §7 no longer says "exempt-list". |

## 3. New findings

### Blocking

None.

### Should fix

**R5-S1. A mark 1–60 seconds in the future is neither active nor stuck (SPEC W-R8, lines 276–280)**
- **Weakness [V]:**
  - A mark is active only if `0 <= status.generated_at - mark < 10800` **and** `mark <= status.generated_at + 60`.
  - The first condition already rejects every future mark, so the 60-second tolerance never applies.
  - `update_stuck` starts only above 60 seconds, so marks 1–60 seconds ahead get neither treatment.
- **Failure [E]:**
  - The spec doesn't say when in the run `generated_at` is recorded. If it is recorded at the start, the 10-second `nft` retry (W-R4) gives an update time to start and write a mark a few seconds later.
  - That snapshot doesn't count as `update_active`. An `nft` failure or armed `drop_other` rise in it could then latch `front_door = "close"` until the owner clears it.
  - This is a narrow race and it fails closed, so it isn't blocking.
- **Fix:** replace both conditions with `-60 <= status.generated_at - mark < 10800`. Keep `update_stuck` for marks `>= 10800` s old or `> 60` s ahead. Add a mark 30 seconds ahead to W-C7, expecting it to count as active.
- **Owner cost:** none.

### Notes (optional, not conditions for sign-off)

1. **Hold release after R4-S2 [V]:** contract §4.2 lets the owner remove the hold after any later accepted pull. If that pull has `egress_rules_active == false`, its counters are skipped and the planned reset isn't absorbed. The next good pull could then latch `counter_reset_same_boot`. Require `egress_rules_active == true` in the pull that releases the hold.
2. **Source of the expected rules [V]:** contract §3.2 requires "every expected rule" but doesn't say where the refresh gets that list. State that the refresh tool carries its own fixed list and never derives it from the pulled `detail` file. Otherwise a missing rule could go unnoticed.
