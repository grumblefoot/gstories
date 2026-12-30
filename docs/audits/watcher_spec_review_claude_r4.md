# D6 review, round 4 (diff check): Watcher `SPEC.md` v0.6 and `CONTRACT_state_file.md` v0.5

**[V]** means verified in repo files. **[E]** means experience, not tested. I had no shell, so I couldn't view the commit diff, run checks or compute hashes. I compared the current text with the Round 3 findings and read `watcher_collector.py`.

## 1. Verdict: **LGTM with changes**

There are no blocking findings. Two should-fix findings remain, both leftovers of Round 3 fixes. Each needs only a few lines of text. Put both in before freezing the contract; after that, checking those lines is enough.

## 2. Round 3 disposition

| Item | Status | Where, and what remains |
|---|---|---|
| R3-B1 | **Partly resolved** | W-R4, W-R10, W-C11; contract §3.2 step 1. The line format, `p_egress_live.txt` and interrupted-install path are fixed. A failed `s_st_perms` rule still can't be recognized (R4-S1) |
| R3-S1 | Resolved | W-R8 (3-hour limit, `update_stuck`); contract §3.2 step 1 (lock held through step 4, stale `running` removed). See notes 1 and 2 |
| R3-S2 | **Partly resolved** | Contract §1.3 now has both exemptions. A brief `nft` failure during an update can still close the front door through the counter rules (R4-S2) |
| R3-S3 | Resolved | W-R9, W-R18 (separate queues, first of each critical event sent, repeats counted). See note 3 |
| R3-S4 | Resolved | W-R8 (`gh_collector_stale`), W-R18, W-C13. See note 4 |
| R3-S5 | Resolved | Contract §4.2; W-R10 `s_st_perms` new-user steps |
| Note 1 | Resolved | Contract §4.3 (4,096 bytes) |
| Note 2 | Resolved | Contract §4.3 (`issued_at <= now_utc + 60`) |
| Note 3 | Resolved | W-R10 `p_perms` |
| Note 4 | Resolved | W-R10 `p_containers_cron` (a discovery task, as asked) |
| Note 5 | Resolved | W-R4, W-R10; contract §2.2, §3.2 |
| Note 6 | Resolved | W-R8 (`forward` evaluated separately) |

## 3. New findings

### Blocking

None.

### Should fix

**R4-S1. The refresh must reject a failed `s_st_perms` rule, but can't recognize one**
- **Weakness [V]:**
  - Contract §3.2 says a detail file with a failed rule can never become a baseline.
  - Each line is only `<64-hex>  /check/st_perms/<rule>`, and neither document says which hash means pass or fail. The other two markers are defined exactly.
  - AMDServer writes these lines and the aiserver-side refresh reads them, so this value belongs in the contract.
- **Failure:** a content folder is writable by `st` when the first W4 baseline is taken. The owner sees a hash and a rule name, with no sign of failure, and accepts. The weak permission then matches the baseline on every later check.
- **Fix:** in W-R10 and contract §3.2, define the hash as `SHA256("ST_PERMS_PASS:<rule>")` or `SHA256("ST_PERMS_FAIL:<rule>")`. The refresh accepts the category only if every expected rule is present with its pass value. Add a failed-rule and a missing-rule case to W-C11.
- **Owner cost:** none.

**R4-S2. A brief `nft` failure during an update can still close the front door**
- **Weakness [V]:**
  - W-R5 reports all counters as `0` when `egress_rules_active == false`.
  - W-R8 exempts only a *rise* in `drop_other` during an update. A same-boot decrease latches, and `forward` is never exempt.
  - Contract §1.3 likewise lists only a hold as the exception for `counter_reset_same_boot`.
- **Failure:** this needs armed counters and a non-zero earlier value.
  - `drop_other` stands at 5 when an update briefly breaks `nft`. The next pull sees 5 → 0 and latches `counter_reset_same_boot`, although `live_rules_mismatch` itself is correctly alert-only.
  - If the first good pull after recovery falls outside `update_active`, 0 → 5 also latches as a new rise.
- **Fix:** in W-R8, skip all counter comparisons for a snapshot with `egress_rules_active == false`, and compare the next good snapshot with the last good one. Add the same exception to `counter_reset_same_boot` in contract §1.3, and a case to W-C7. A real reset is still caught, because the comparison resumes from the last good values.
- **Owner cost:** none.

### Notes (optional)

1. **Future-dated update marks [V]:** "under 3 hours old" is also true of a mark dated in the future, for example after a clock correction. Treat a mark more than 60 seconds ahead of `status.generated_at` as `update_stuck`.
2. **Missing tests [V]:** no check covers `update_stuck`, or a refresh refused because `/run/gs-update.lock` is held. Add them to W-C7 and W-C11.
3. **"H2 alerts always drain first" (W-R9) [V]:** with two processes and two queues, nothing enforces this order. The Gatehouse message cap gives the real protection, so drop the phrase or call it best effort.
4. **"Completed cycle" (W-R18) [V]:** say that a cycle with a caught sink failure does *not* update `last_cycle_at`. Otherwise a queue that never saves would look healthy.
5. **Pseudo-path names [V]:** W-R13 has both a `forward` chain and a `forward` counter, so `/live/nft/<chain_or_set>/<n>` is ambiguous. Include the object type, such as `/live/nft/chain/forward/<n>`.
6. **Leftover wording [V]:**
   - The `front_door` row in contract §1.3 and W-R15 item 1 mention only the hold, not the `update_active` exemptions.
   - The WG row in SPEC §7 still says "exempt-list".

## 4. What is already good enough

- **Refresh order and locking:** the lock, the fresh hash run and "baseline first, marks second" work together, including after an interrupted install.
- **Hold release:** tying it to AMDServer's own `generated_at` closes the old-data gap.
- **Collector error handling:** it matches the code. In normal cycles the sink is called outside `_guarded()`, so a sink failure isn't mistaken for a damaged mirror (`watcher_collector.py:265-292`). `pull_once()` absorbs fetch failures, so `check_liveness()` still runs (`watcher_collector.py:94-97`).
