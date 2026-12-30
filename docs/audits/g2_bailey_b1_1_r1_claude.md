# D6 final review: Bailey B1.1 (`08e9cbc0`)

## Verdict: LGTM

All three round 5 should-fix items and all three code notes are fixed in the code. I found no blockers, no security regressions, and nothing that needs another round. The notes below are optional.

## Round 5 items

| Item | Status | Evidence |
|---|---|---|
| **R5-1:** fail-closed `delete` guard | **Resolved** | `_wait_units_stopped` accepts only `inactive` or `failed` for both units. Errors, timeouts, missing output and `deactivating` all count as running (`inst:1031-1060`). An aborted delete returns before any isolation is removed (`inst:1158-1161`). |
| **R5-2:** poll, `SIGKILL`, poll | **Resolved** | It polls for 10 s, sends `SIGKILL` only if a unit is still up, then polls again (`inst:1148-1156`). Both the delayed-stop and `SIGKILL` cases are tested (`test_b1.py:863-882`). |
| **R5-3:** `delete` after rollback | **Resolved** | A set counts as absent only if the table lists successfully without it (`inst:1077-1088`). Both outcomes are tested (`test_b1.py:948-977`). |
| **Note 1:** `deleting` rows keep their uid | **Resolved** | The renderer and `inst check` agree: the uid is kept and `p_st` is omitted (`inst:384-385`, `inst:1728-1729`). |
| **Note 2:** `start` rollback flag | **Resolved** | The flag is set before `enable-linger` (`inst:1562-1563`) and tested (`test_b1.py:884-894`). |
| **Note 3:** `cancel` | **Resolved** | It checks the timer, the service and the installed `egress.nft` file (`b1_build.sh:289-303`). A running service and an earlier rollback are both tested. |

## Optional notes

1. **The delayed-stop test may be flaky** (`test_b1.py:602`, `863-872`).
   - The poll window is 0.15 s, and the test needs two full rounds of two Python stub calls to finish inside it.
   - By my estimate, it fails if each stub call takes more than about 28 ms, because `SIGKILL` is then sent.
   - Pass a longer `BAILEY_TEST_DELETE_POLL_S`, such as 2 s, for that one call.
2. **Some claimed coverage is missing.**
   - The comment at `test_b1.py:842` mentions timeouts and `deactivating`, but only a nonzero exit from `systemctl show` is tested. The `show_state_override` stub hook is never used.
   - `cancel` has no test for a timer that won't stop or for a `systemctl` error.
   - The code handles the `delete` cases correctly by inspection.
3. **`cancel` can fail without a message** (`b1_build.sh:290`, `295`).
   - With `set -e` and `pipefail`, a failing `systemctl show` exits the script before the error is printed.
   - It still exits nonzero and never prints "B1 kept", so this is safe but confusing.
   - Adding `|| true` inside each substitution would let the existing "unknown" message appear.

## Already good enough

- **Retrying `delete`:** the row is dropped last, and a retry still works if the account is already gone.
- **UID reuse:** uids kept on `deleting` rows are still covered by the checks in `create` and `delete`.
- **Failure direction:** if the slice takes longer than both polls to stop, `delete` aborts with isolation intact and can be retried.

## Not verified

- **No shell:** I ran no tests or hashes, and did not confirm that these files match `08e9cbc0`.
- **Real systemd and nft behaviour:** the tests use stubs, so slice timing and the real `nft` output still need the live check.

**Before going live on AMDServer:** keep the planned deploy-window checks. In particular, delete a running instance and confirm that it exits 0. Also confirm that `gatehouse-front`'s `MainPID` changes on `create`, `stop`, `start` and `delete`.
