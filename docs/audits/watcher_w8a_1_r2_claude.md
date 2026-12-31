# W8a.1 Security & D6 Review: Round 2 (Claude Goldfish, final verification)

## Verdict: LGTM with minor notes

The N1 and N2 fixes are both correct. By reading, the new assertions would fail if either fix, or the filter groups they cover, were removed. The one follow-up worth making is a missing regression test (M1).

## Blocking findings

None.

## N1: `pg_timeout_no_inv_pending` — fixed

| Check | Result | Basis (`gs-aiserver-status`) |
|---|---|---|
| Set only on an ID-less warning from `proving-ground.service` | Yes | `:640-652` |
| Cleared by a later succeeded or failed event | Yes | `:665-670` |
| An unprivileged user can't forge the clear | Yes | It needs `init.scope`, `_UID=0` and `UNIT=proving-ground.service` (`:619-624`, `:655`) |
| Only a pending warning pins `pg_invocation` | Yes | `:724-733`; the flag is passed explicitly at `:1143` |
| Run A's own stop is still `"forced"` | Yes | `:743` still uses the uncleared `pg_timeout_no_inv` |
| A genuine later warning for run B is kept | Yes | Entries are handled in order, so a warning after A's stop sets the flag again |
| Early returns match the new 10-value result | Yes | `:580`, `:582`, `:672-683`, unpacked at `:1120-1131` |

The `None` default (`:694`, `:724`) only affects tests that call the function directly. It falls back to the earlier behaviour, which leans towards `"forced"`.

## N2: busy-host test coverage — fixed

- **Group 3** (`test_w8a.py:1184-1232`): the previous run left `"forced"`, and the empty timestamps disable the fallback. Only the `7ad2d189` stop event can produce `"graceful"`, so removing group 3 fails the test.
- **Group 4** (`:1208-1215`, `:1233-1234`): the IP-filter entry has no `UNIT` and doesn't use the kernel path, so only group 4 can match it. Widening group 4 to info level would let in 15,000 noise lines and fail the `lines_capped` assertion.
- **N1 case** (`:1236-1282`): without the clear at `:667`, `inv_b` would be saved and the last assertion would fail.

## Non-blocking observations

**M1. No test covers an ID-less warning that is still pending, end to end**
- **Gap:** the only ID-less warning that goes through `collect_journal` (`test_w8a.py:1243-1251`) is cleared by A's stop. The item 1 test (`:1013-1033`) calls `compute_proving_ground` directly and leaves out the new argument.
- **Consequence:** if `gs-aiserver-status:652` were deleted, every test would still pass. A forced stop split across two runs could then be reported as `"graceful"`. The current code is correct; this is only about catching a future regression.
- **Fix:** add a `run_once` case with A's stop, then an ID-less warning, while B is `deactivating`. Expect `inv_b` in `pg_timeout_invocations`, then `"forced"` after B's clean stop in the next run. A `d9b373ed` variant of the N1 test would also cover the clear at `:670`.

**M2. `SPEC.md:724-726` doesn't mention the pending rule**
- It says the running `InvocationID` is recorded "if known". Add "and no later Proving Ground stop event appears in that window".

**M3. Two rare leftovers, both acceptable**
- **Capped read:** if the cap cuts the window between A's warning and A's stop while B is running, B can still be pinned. This errs towards `"forced"`, and `lines_capped` is true.
- **Failed `systemctl show`:** if it fails in the same run as an ID-less warning, no ID is saved, so a clean stop event in the next run reads `"graceful"`. The run with the warning reports `collector_health` as `degraded`. This gap existed before the N1 fix.

M1 and M2 don't need another review round. M1 changes only the test file and M2 only `SPEC.md`, so the collector's hash stays the same.

## Verification basis

- **Read in full:** the brief, the charter, the Round 1 report and `gs-aiserver-status`.
- **Read in part:** `test_w8a.py` (lines 1-104, 222-386, 577-826 and 975 to the end, plus searches), `ANSWERS.md` (1-100) and `SPEC.md` (660-784).
- **Not run:** I had no shell. The test results above come from reading the code, not from running it.
- **Not confirmed:** I reviewed the working tree and did not check that it matches commit `2e486cad`. I computed no hashes, and did not check that the unit, timer, polkit rule and installer are unchanged.
- **Not re-checked:** Round 1's conclusions about systemd and `journalctl` behaviour, or anything on the live host.
- **Boundaries:** I did not open logs, `.env`, credentials or SillyTavern data, and I changed no files.
