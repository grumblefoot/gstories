# D6 re-check, round 5: Bailey `BUILD_SPEC.md` 0.6

## Verdict: LGTM with changes

There are no blockers. Six of the eight Round 4 findings are fully resolved, and #2 and #4 are mostly resolved. The new `state` handling leaves three gaps in `stop`, `start` and a retried `delete`. Each needs only a line or two in §5. **B0 can go ahead**; fix these before B1's `inst` is written.

## Should-fix

**1. `stop` can turn a half-made or half-deleted instance into a startable one** (§5, lines 524–529)
- **Weakness:** `start` refuses `creating` and `deleting`, but `stop` doesn't. It sets `state: "stopped"` whatever the row says.
- **Failure path:**
  - `delete` is interrupted after step 3, so the drop-in is gone but the uid is still in `bailey_uids`.
  - The owner runs `stop`, then `start`. The row is now `stopped`, and `check-egress.sh` passes.
  - The instance runs without its fail-closed guard, `IPAddressDeny` or the memory, task and CPU caps. The nft rules still apply.
  - A stuck `creating` row can be activated the same way, which breaks the rule that only `inst delete` clears it.
- **Fix:** `stop` accepts only `active` and `stopped` rows. `start` also checks that the drop-in exists.
- **Cost:** two checks and a test.

**2. A failed `start` can leave the row `active`** (§5, lines 530–536)
- **Weakness:** `start` sets `active`, then regenerates `front.json` and restarts `front`. If either of those fails, the rollback stops the instance but doesn't reset the row or `front.json`. Running `start` on an already active row has the same problem at any later step.
- **Failure path:** the row says `active`, so `front` may still route to a free port. That is Round 4's finding 5 again: a compromised local account could bind the port and receive that user's requests. An `egress-rules` restart would also bring the instance back.
- **Fix:** the rollback also sets `state: "stopped"` and regenerates `front.json`. `start` on a healthy active instance should change nothing.
- **Cost:** two lines and a test.

**3. A retried `delete` can hit another user's instance** (§5, lines 547–557)
- **Weakness:** after `userdel`, the row still holds the old uid until step 6. Steps 2–5 use that number.
- **Failure path:**
  - Deleting A fails after `userdel`, for example at the journal clean-up. A's row stays `deleting`.
  - The owner creates B, and `useradd` reuses A's uid.
  - Re-running `delete` on A stops B and removes B's drop-in, `bailey_uids` entry and journal files.
  - B's row is still `active` with linger on. At the next reboot B starts with no guard and falls through to `oifname "lo" accept` (`egress.nft:43`). That opens most of the host's loopback services to it.
- **Fix:**
  - Before any step that uses the uid, confirm that it belongs to `bu-<8>` or to no account. Otherwise skip those steps.
  - `create` refuses a uid that is already in another row.
  - Do the journal clean-up before `userdel`.
- **Cost:** one helper check, a reorder and a test.

## Notes for the B1 script review

**4. `front` can fail without `inst` noticing.** `gatehouse-front.service` is `Type=exec` and doesn't retry exit code 78 (bad configuration). `try-restart` can therefore succeed just before `front` exits and stays down for everyone. Check `is-active` after a short wait, and restore the previous `front.json` on failure.

**5. A `front` failure shouldn't block `stop` or `delete`.** Both restart `front` before stopping the instance. If that fails, record it, still stop the instance, and exit non-zero at the end.

**6. Write `instances.json` atomically.** The spec requires this for `front.json` and the nft include, but not for the authoritative table. Use a temporary file and rename, and refuse to run if the table can't be parsed.

**7. An interrupted `create` can look finished.** If it dies in step 8 after setting `active` but before updating `front.json`, a re-run returns `0` and repairs nothing. Have `inst check` compare the `active` rows with `front.json` and both nft sets.

## Round 4 findings

| # | Status | Basis |
|---|---|---|
| 1 | Resolved | Guard, cleanup condition and explicit-delete rule (478–485) |
| 2 | Mostly resolved | State first, home before `userdel`, row last (544–557); `check` flags (541–543). Gaps: 1 and 3 above |
| 3 | Resolved | Lock on all four commands, unlocked helper (465–467, 538) |
| 4 | Mostly resolved | Refusal and rollback are there (530–536). Gap: 2 above |
| 5 | Resolved as asked | `active` rows only, regenerated on `stop` and `start` (519–529, 534). The failure case is 2 above |
| 6 | Resolved | Connection cap, flush and abort rules (280–285) |
| 7 | Resolved | Whole assignment quoted, with a B1 check of the generated unit (163) |
| 8 | Resolved | Optional id and whole-host scan (463–464, 541–543) |

**`HANDOFF.md`:** the 0.6 entry, hashes, report list and plan flag are present (lines 93–102). Plan §3 and line 179 are still out of date, as flagged. The flag should also mention that `TasksMax=1152` and `CPUQuota=200%` replace the `TasksMax=1024` and `CPUWeight=20` in `ANSWERS.md`.

## Already good enough

- **Slot reuse:** the slot stays taken until the row is removed, so an unfinished delete can't pass its subuid range to someone else.
- **Network rules:** the planned placement in section 2 comes before the loopback accept, and replies to `front` pass through the established-connections rule.
- **No active instances:** `front`'s configuration code accepts an empty upstream list.
- **Key isolation:** the relay and SillyTavern containers get no secrets.

## What I could not verify

- **Hashes:** I had no shell. The `BUILD_SPEC.md` hash matches between the brief and `HANDOFF.md` as text only, so the Elephant or owner must compute it. I also didn't confirm that the files match commit `8cea71b`.
- **SPM source:** I didn't recheck the "carried verbatim" claims.
- **Runtime behaviour:** nothing was run. Uid reuse and Quadlet quoting are from experience. The `front` and nft points come from the repo files, not from AMDServer.

**Next step:** put 1–3 into §5 and record the new hash. These are local wording fixes, so a check of the diff is enough, not another full round. B1's tests should cover `stop` on `creating` and `deleting` rows, a `front` failure during `start`, and a retried `delete` after its uid has been reused.
