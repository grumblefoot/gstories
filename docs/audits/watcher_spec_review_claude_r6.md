# D6 review, round 6 (LGTM check): Watcher `SPEC.md` v0.8 and `CONTRACT_state_file.md` v0.7

## 1. Verdict: **LGTM**

`R5-S1` and Notes 1–2 are cleanly resolved, and I found no regressions or new blocking or should-fix findings.

This was a text review. I read both documents in full against the Round 5 findings, but I had no shell, so I did not view the commit diff or run anything.

## 2. Round 5 disposition

| Item | Status | Where verified |
|---|---|---|
| **R5-S1** | **Resolved** | **SPEC §4, W-R8, "Bounded update-overlap guard"** (`cells/watcher/SPEC.md:276-282`): the two contradictory conditions are now the single bound `-60 <= status.generated_at - mark < 10800`. `update_stuck` covers marks `>= 10800` s old or `> 60` s ahead, so every non-null mark is either active or stuck, with no gap or overlap.<br>**SPEC §5, W-C7** (`cells/watcher/SPEC.md:628`): a mark 30 s ahead must count as active, and both stuck cases are tested.<br>**Contract §1.3** (`cells/CONTRACT_state_file.md:88-91`): the 3-hour cap still agrees. |
| **Note 1** | **Resolved** | **Contract §4.2, "Removal"** (`cells/CONTRACT_state_file.md:383-388`): the pull that releases the hold must show `drops.egress_rules_active == true`, with `status.generated_at` strictly later than the change and any refresh. Its counters are therefore compared while the hold is still active, which absorbs a planned reset.<br>This fits the skip rule in **SPEC W-R8** (`cells/watcher/SPEC.md:270-275`). The owner can see the field because **SPEC W-R15** exports the latest validated status (`cells/watcher/SPEC.md:516-519`). |
| **Note 2** | **Resolved** | **Contract §3.2, step 1** (`cells/CONTRACT_state_file.md:304-313`): the refresh tool carries its own fixed list of expected `s_st_perms` rules, "NEVER derived from the pulled `detail` file". It accepts the category only if every expected rule is present with its pass digest.<br>**SPEC §5, W-C11** (`cells/watcher/SPEC.md:632`) tests refusal of failed and missing rules. |

**Regression check:** the version references agree (SPEC v0.8 cites contract v0.7 at `cells/watcher/SPEC.md:56`), and the v0.8 changelog matches the changes in the text.

## Optional wording note (not a condition of the LGTM)

The add-user steps in SPEC W-R10 (`cells/watcher/SPEC.md:405`) summarise the hold release without repeating the new `egress_rules_active == true` condition. The contract states the full rule, so this isn't a conflict. Adding "per contract §4.2" there would stop someone following the short version alone.

This LGTM covers the D6 review only. The steward chat's review, your freeze of the contract as v1.0 and your go for each build increment are still needed.
