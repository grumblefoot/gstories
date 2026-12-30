# D6 review: Bailey B1, round 5 (`84f8c392`)

## Verdict: LGTM with changes

The round 4 blocker is fixed, and nothing here needs a redesign. Make the three small `inst` changes below before deploying. Two are gaps in the new `delete` guard, and one is a regression in `delete` after a B1 rollback.

## Should-fix

**1. The `delete` guard treats "couldn't check" as "stopped"** (`inst:1100-1108`)

- **Weakness:** only exit code 0 from `systemctl is-active` counts as running. A timeout (124) or a systemd/D-Bus error is nonzero too, so it reads as stopped.
- **Attack path:** a hostile container stalls shutdown and overloads the host, so the stop and both checks time out. `delete` then removes the drop-in, nft entry, home and ID ranges while processes may still be running.
- **Related gap:** `deactivating` also returns nonzero. The slice check should catch that case, but it can time out the same way.
- **Fix:** read `ActiveState` with `systemctl show`, as you now do for `front`. Continue only if both units are explicitly `inactive` or `failed`, and treat anything else as still running. Add a test where the status check fails.
- **Cost:** a few lines, with no usability impact.

**2. A normal `delete` may fail because the slice is checked too soon** (`inst:1093-1111`)

- **Weakness:** as I know systemd, `user-<uid>.slice` stops shortly after `user@<uid>.service`, once `user-runtime-dir@<uid>.service` has finished. `inst` checks it once, immediately.
- **Effect:**
    - `delete` can report `instance_still_running` for an instance that is shutting down normally.
    - Cleanup after a failed `create` can leave a `deleting` row that holds a slot.
    - The immediate `SIGKILL` can also hit the runtime-directory cleanup.
    - This fails safely, and a retry should work.
- **Why the tests miss it:** the stub never marks the slice active.
- **Fix:** poll both units for about 10 s after the stop. Send `SIGKILL` only if something is still up, then poll again. Make the stub's slice go inactive after a short delay.

**3. `delete` after a B1 rollback now exits with an error (regression of R1-9)** (`inst:1031-1036`)

- **Weakness:** a real rollback removes the `bailey_uids` and `front_ports` sets. Listing a missing set fails, so `_nft_delete_if_present` returns `False`.
- **Effect:** cleanup still completes and the row is dropped, but `delete` reports `nft_delete_uid_failed` and `nft_delete_port_failed`.
- **Why the tests miss it:** the rollback test removes the include line, but the stub's sets still exist (`test_b1.py:856-858`).
- **Fix:** if `nft list table inet egress` succeeds and the set isn't in it, count the element as absent. Keep real nft errors as failures, and make the stub drop the sets in that test.

## Notes

- **A stuck `deleting` row loses its saved isolation:** `render_egress_bailey` leaves out `deleting` rows (`inst:374`). After an aborted `delete`, the next `create` or `delete` for another user writes the file without that uid. The live set still protects it until the rules reload. Keep the uid for `deleting` rows, but still omit the port, and make `inst check` match.
- **Small gap in `start` rollback:** `started_anything` is set only after `enable-linger` returns (`inst:1512-1513`). An interruption or timeout during that call skips the rollback, although the instance may have started. Set the flag first.
- **`cancel` can still mislead:** it prints "B1 kept" if the timer has already fired and B1 was rolled back (`b1_build.sh:289-294`). A `systemctl` error also reads as inactive. Check that `b1-deadman.service` isn't running and that the live `egress.nft` still contains `set bailey_uids`.
- **A slow `delete` can block an emergency `stop`:** the stop limit is now 150 s, but the lock wait is 30 s. Stopping another user can return `lock_timeout`, so the runbook should say to retry.
- **Untested fixes:** I found no tests for unreadable `front` status, a missing loopback rule, `cancel`, an interrupted `start`, or a second signal during cleanup.

## Status of round 4 items

| Item | Status |
|---|---|
| Blocker 1: `front` status and restart | **Resolved.** It parses `Key=Value`, and unreadable status is a failure. The stub order is right, and the tests check that `front_pid` rises on `create`, `stop` and `delete`. |
| 2: `delete` and `stop` | **Mostly resolved.** The 150 s limit, `SIGKILL` and kept isolation are in place, and a refused stop is tested. Findings 1 and 2 remain. |
| 3: `SIGHUP` and protected cleanup | **Resolved.** `SIGHUP` during `create` is tested. |
| 4: interrupted `start` | **Resolved**, apart from the small gap noted above. |
| Note 1: `cancel` | **Resolved as asked**, with the remaining case noted above. |
| Note 2: atomic rollback copy | **Resolved** |
| Note 3: `reset-failed` before arming | **Resolved** |
| Note 4: nft errors vs absent | **Resolved, but caused finding 3** |
| Note 5: missing loopback rule | **Resolved** |

## Already good enough

- **`front` recovery:** `stop` and `delete` never restore a freed port, while `create` and `start` restore the previous file.
- **Aborted `delete`:** it returns before removing the drop-in, nft entry, home or ID ranges, and the row keeps its slot reserved.
- **Rollback:** the temporary file is in the same directory as the live one, so the replacement is atomic. If the copy fails, the live file is untouched and the script exits nonzero.

## Not verified

- **No shell:** I ran no tests or hashes, and didn't confirm that the files match `84f8c392`.
- **Finding 2:** the slice timing is from experience. I tried to read the stock systemd unit files, but access outside the worktree was denied.
- **Findings 1 and 3:** these come from reading the code, not from a run.

**Next step:** fix 1–3 and correct the stubs. A check of that diff is enough, without another full round. Before going live on AMDServer:
- Run `create`, `stop`, `start` and `delete`, and confirm that `front`'s `MainPID` changes each time.
- Delete an instance while it is running, to test finding 2.
