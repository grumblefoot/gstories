# W8a security review, round 5 (`gs-aiserver-status`)

## Verdict: **LGTM with minor notes**

All four Round 4 fixes are in the code and do what the brief describes. I found no new security problems. The notes below don't need to hold up deployment.

**[V]** = verified in the repo files. **[E]** = platform knowledge, not checked on this host.

## Blocking findings

None.

## Round 4 fix status

| Note | Status | Evidence [V] |
|---|---|---|
| 1. Early-boot `/dev/kmsg` | Fixed | Both fields are requested (`gs-aiserver-status:545-546`), and the either/or match is at `:595-613`. `SPEC.md:743-753` agrees. Only root can write to `/dev/kmsg` [E], so `osmon` can't forge these entries. |
| 2. Forced-stop fallback | Fixed as specified | The fallback needs a successful, uncapped journal read (`:734, 1098`). An ID-less warning makes any stop in the same window `forced` (`:702-703`). A handled invocation can't return to `graceful` (`:739-756`). Observation 1 covers a remaining edge case. |
| 3. `W8A_NOTES.md` gate | Fixed | `collector_health.status == "ok"` is at `W8A_NOTES.md:37`, and the forced-stop check over two consecutive runs is at `:40-41`. |
| 4. Tests and enriched audit | Fixed | Every listed case is present (`test_w8a.py:543-546, 876-979`), and the docstring is updated (`:8-10`). The regex change is at `gs-aiserver-status:146`. |

- **Handled invocations:** the `timeout_set` and `timeout`/`signal` branches (`:743-749`) can still re-judge one, but only towards `forced`. That is the safe direction.
- **Enriched audit records:** output is split as bytes, so `\x1d` doesn't break a record in two.

## Non-blocking observations

### 1. An ID-less warning is forgotten if the stop lands in the next window
**Where:** `gs-aiserver-status:702, 722-726`

- **Cause [V]:** `pg_timeout_no_inv` isn't saved between runs. If a run lands between the warning and the stop, it reports `forced` but records no invocation ID. The next run then sees a normal "succeeded" event and writes `graceful`, which doesn't correct itself.
- **Likelihood [E]:** very low. journald has to omit the invocation ID, and a run has to land in the short gap before systemd kills what is left (`TimeoutStopSec=90`, warning at about 80 s).
- **Fix:** when an ID-less warning arrives while the unit is in a running state and `pg_invocation` is known, add `pg_invocation` to `merged_timeout_invs`.

### 2. Two of the three Note 2 rules have no test
Only the `journal_clean=False` case is tested (`test_w8a.py:959-979`). Nothing sets `pg_timeout_no_inv=True`, and nothing passes a matching `prev_stop_inv`, so a regression in either rule would go unnoticed. Two short `compute_proving_ground` tests would cover them:
- An ID-less warning plus a "succeeded" event gives `forced`.
- A handled `unknown` invocation stays `unknown` when `Result` later reads `success`.

### 3. The spec doesn't describe the fallback
`SPEC.md:712-721` covers journal events and warnings. It omits the `systemctl show` fallback, its clean-journal condition and the ID-less warning rule. One sentence would fix that.

## Already good enough

These need no more work: polkit scope, file modes, atomic writes, the size limit, fence-file handling, quoted-value spoofing defences and installer rollback. I found no path for raw log text into `status.json`. The guest's serial console goes to a file, not the unit's journal (`proving-ground-run:88`), so the guest can't fake a timeout warning through it.

## Verification basis

- **Read directly:** every file in the brief (for `SPEC.md`, the W8a parts), plus `proving-ground-run` and selected lines of the Proving Ground unit and script. I traced the logic and the new test expectations by hand.
- **Not run:** the tests, installer and collector, because I only have file-reading tools. Run `test_w8a.py` before deploying if that hasn't been done on this version.
- **Not confirmed on aiserver:** real journal and audit output, including how early-boot entries look. The deploy gate covers part of this.
- **Not confirmed:** that these files match commit `28ab3236`, because the worktree has no `.git` entry I can read.
