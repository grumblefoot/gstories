# D6 review: Bailey B1, round 4 (`2068b8dc`)

## Verdict: Not ready

There is one blocker, with a fix of a few lines. The Gatehouse stability check probably never works on a real host, and the test stub hides that. There are also three should-fix items. Everything else from rounds 1 and 2 is resolved.

## Blocking

**1. `gatehouse-front` is probably never restarted, but `inst` reports success** (`inst:459-477`, `538-539`, `561-562`)

- **Weakness:** `_get_front_status` runs `systemctl show --property=ActiveState,MainPID,NRestarts --value` and reads the lines in the order requested. As I know systemd, it prints properties in its own order, with service properties before unit ones: `MainPID`, `NRestarts`, `ActiveState`.
    - `int("active")` then raises `ValueError`, and the function returns `None`.
    - `None` is treated as "front wasn't running", so `update_front_upstreams` writes the file and returns `True` without restarting `front`.
- **Effect:** `front` reads its config from `--config` at start, and I found no reload path in `gatehouse/`.
    - **`create` and `start`:** they return 0, but the user's route isn't live.
    - **`stop`:** it logs `stop_ok` while `front` still routes that user to the stopped port. The port stays in `front_ports`, so another local account could bind it and receive that user's requests.
    - **`delete`:** the route is stale too, but removing the port from `front_ports` blocks new connections.
    - **Bad `front.json`:** it goes unnoticed until the next `front` restart, then takes Gatehouse down for everyone.
    - **`inst check`:** it can't see any of this, because it compares only the file (`inst:1596-1606`).
- **Why the tests pass:** the stub prints the values in the requested order (`test_b1.py:458-460`).
- **Fix:**
    - Drop `--value` and parse `Key=Value` lines into a dict.
    - Treat an unreadable status as a failure, not as "inactive".
    - Make the stub print `MainPID=`, `NRestarts=`, `ActiveState=` in that order.
    - Assert that a normal `create`, `stop` and `delete` each restart `front`.
- **Confirm on any systemd host:** `systemctl show -p ActiveState,MainPID,NRestarts --value sshd.service`

## Should-fix

**2. `delete` removes the isolation even if the instance hasn't stopped** (`inst:1052-1107`)

- **Weakness:** `systemctl stop user@<uid>` is limited to 30 s. The units stop in sequence, with limits adding up to 110 s (20+20+20+20+30), so a slow or hostile container can outlast it. `delete` records the error but still does all of this:
    - removes the drop-in and the uid from `bailey_uids`
    - deletes the home directory
    - purges the subordinate ID ranges
    - drops the row
- **Effect:**
    - Leftover processes fall through to `oifname "lo" accept` (`egress.nft:43`), so they can reach other local services. The final drop still blocks the internet, and pasta limits what containers can reach.
    - The slot and its subordinate ID range can go to a new user while the old processes are still running.
- **Fix:**
    - Allow about 150 s for this stop, then send `SIGKILL` to the slice and confirm that it is empty.
    - If it isn't empty, keep the drop-in, nft entry, ID ranges and `deleting` row, and exit non-zero so `delete` can be retried.
    - Use the longer limit in `cmd_stop` too (`inst:1390`).
    - Add a test where the stop fails.

**3. A dropped SSH session still skips `create` cleanup** (`inst:1677`)

- **Weakness:** only `SIGTERM` is handled. `SIGHUP` kills Python immediately, so the `BaseException` cleanup never runs. A second signal can also interrupt the cleanup.
- **Fix:** handle `SIGHUP` the same way, and ignore `SIGHUP`, `SIGINT` and `SIGTERM` during cleanup. Add a signal test, as none exists.

**4. An interrupted `start` skips its rollback** (`inst:1467`)

- **Weakness:** it catches `Exception`, so Ctrl-C and `SIGTERM` bypass it. The instance can be left running with linger enabled while its row says `stopped`. Egress rules still apply.
- **Fix:** catch `BaseException`, as `create` does.

## Notes

- **`cancel` can mislead:** it ignores a failed timer stop and still prints "cancelled" (`b1_build.sh:286-287`). Check that the timer is inactive first.
- **Rollback copy isn't atomic:** `cp -a` onto the live `egress.nft` can truncate it on a full disk (`b1_build.sh:312`). Copy to a temporary file, then `mv`.
- **Re-apply after a failed rollback:** a failed `b1-deadman.service` may block reuse of that unit name. Apply would stop before changing the firewall. Run `reset-failed` before arming.
- **nft errors read as "absent":** any `nft get` failure, including a timeout, counts as already removed (`inst:998-999`). `inst check` would catch the leftover.
- **`check-egress.sh` without a loopback rule:** it passes if the `lo accept` line isn't found (`check-egress.sh:36`). Failing would be safer.

## Status of earlier findings

| Item | Status |
|---|---|
| R1-1 key paths, checked before `useradd` | Resolved |
| R1-2 `front` stability and recovery | **Not effective (1)** |
| R1-3 rollback resilience | Resolved |
| R1-4 `stop` reports failures | Resolved, but the time limit is too short (2) |
| R1-5 keep the reduced `front.json` | File logic done, but **`front` isn't restarted (1)** |
| R1-6 `start` checks every service | Resolved |
| R1-7 command and lock timeouts | Resolved, with a side effect (2) |
| R1-8 fresh backup, loud failure | Resolved |
| R1-9 `delete` after a B1 rollback | Resolved |
| R1-10 relay client disconnect | Resolved |
| R1-11 `inst check` extras and exact file | Resolved |
| R1-12 tests | Root guard and scratch paths good; **`systemctl` stub inaccurate (1)** |
| R1 notes | Resolved, except interrupted `create` (3) |
| R2 hardening (all three) | Resolved |

## Already good enough

- **Firewall:** Bailey's drop and the port wall come before the loopback accept. The final rule drops everything else.
- **Secrets:** they travel over stdin and don't appear in arguments or errors. Only the proxy gets the keep's keys.
- **Injection and symlinks:** ids are strictly matched and `inst` uses no shell for them. I found no practical symlink or privilege-escalation path, because no tester-controlled code runs while root writes to the home directory.
- **Uid reuse:** the guard protects another row's drop-in and journal, and this is tested.

## Not verified

- **Finding 1:** the output order is from experience, not a run. The fix is worth making either way.
- **No shell:** I ran no tests or hashes, and didn't confirm that the files match `2068b8dc`.
- **Pasta:** I took the brief's word that `-T,8081,-T,8082` was checked on aiserver.
- **Extra files read:** to check findings 1 and 2, I also read `egress.nft`, `egress-rules.service` and `gatehouse-front.service`, and searched the repo, mainly `gatehouse/` and `nobility/watcher/`.

**Next step:** fix 1–4 and correct the stub, then run a short round 5 on that diff. Before deploying, run one real `create`, `stop` and `delete` on AMDServer and confirm that `front`'s `MainPID` changes each time.
