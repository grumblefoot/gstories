I've finished reading and am writing up the verdict. I made no changes and ran nothing.

# D6 review: Bailey B1, round 1 (`3a5236c`)

## Verdict: Not ready

There are three blockers, all small fixes. The isolation design is sound: rule order, key separation, uid-reuse guard and input validation. The problems are in failure handling and one wrong path.

## Blocking

**1. `create` reads the keep's keys from a path the host doesn't have** (`inst:167`, `977-980`)
- **Weakness:** it wants `/etc/gstories/keys/backend_key` and `embedding_key`. The repo's AMDServer scripts use `/etc/gstories/secrets/llm_chat.key` and `llm_embed.key` (`p2_model_server.sh:98,154`; `p3_spm.sh:189-190`).
- **Effect:** every `create` fails at step 6 and cleans up. The spec has the same error (`BUILD_SPEC.md:504`), and the test fixture creates the wrong path, hiding it.
- **Fix:** use the real paths, and check both files before `useradd`. Don't make a second copy of the keys: rotation would miss it.

**2. A bad `front.json` can take Gatehouse down for everyone, unnoticed** (`inst:425-436`; Round 5 item 4)
- **No wait:** `gatehouse-front` is `Type=exec` and exits 78 on bad configuration, without retrying. `is-active` runs immediately, so it can pass before `front` exits. Round 5 asked for a short wait.
- **No recovery:** `try-restart` does nothing to a failed unit, so restoring the old file doesn't bring `front` back.
- **Hidden by the test:** its stub revives a stopped unit on any `systemctl` call naming `front` (`test_b1.py:361-362`).
- **Fix:**
  - Record whether `front` was running beforehand.
  - Poll for several seconds, checking that the unit stays active with a stable `MainPID` and `NRestarts`.
  - Recover with `reset-failed` and `restart`, then check again.

**3. The dead-man's rollback can stop before restoring access** (`b1_build.sh:52-78`, `242-250`)
- **Aborts early:** under `set -e`, a failed `systemctl restart egress-rules` ends the rollback before `tailscaled` and the stack are started. H1 has `|| true` here (`h1_build.sh:34`), so the "identical to h1" comment is wrong.
- **Second abort:** an unparseable `instances.json` also ends it, before `front` is handled.
- **Gatehouse is left out:** `gatehouse-home` and `gatehouse-watcher` also require `egress-rules` but aren't in the restart list. `front` only gets `try-restart`. The G1 plan says these units are stopped and need explicit starts (`12_plan…:115`).
- **Fix:** make every rollback step tolerant, and exit non-zero at the end if any failed. Start the Gatehouse units that were running before.

## Should-fix

**4. `stop` can report success while the instance still runs** (`inst:1115-1124`)
- Failures of `disable-linger` and `systemctl stop` are ignored, then `stop_ok` is logged.
- State, `front.json` and log writes come first. On a full disk they raise an error, so the instance is never stopped. Disk quotas are deferred, so a tester may be able to cause this if `/etc` or `/var/log` shares the filesystem.
- **Fix:** always attempt the stop, confirm the unit is inactive, and exit non-zero on any failure. `delete` needs the same tolerance for write errors.

**5. A `front` failure during `stop` or `delete` restores the removed user's route and exits 0** (`inst:427-436`)
- The restored file points at a freed port, which another local account could bind to receive that user's requests.
- Round 5 also asked for a non-zero exit at the end.
- **Fix:** on `stop` and `delete`, keep the reduced file and retry `front`. This departs from the `ANSWERS.md` wording ("old `front.json` restored"), so confirm it with the Royal chat.

**6. `start` calls an instance healthy when only its user manager is up** (`inst:1153-1157`)
- With Postgres or the proxy dead, `start` returns 0 and repairs nothing.
- **Fix:** check every expected service, and start only what's missing.

**7. One hung command blocks emergency `stop` and `delete`** (`inst:221-232`, `1336`)
- `run_cmd` has no timeout and the lock waits forever. The 60 s Postgres limit is only checked between calls.
- **Fix:** add timeouts to every command and to the lock. Handle `TimeoutExpired` as a normal failure.

**8. Rollback can restore an outdated firewall** (`b1_build.sh:156`)
- The backup is taken only once. After apply, rollback, a Gatehouse rule change and a second apply, rollback would undo the Gatehouse change.
- **Fix:** take a fresh backup on each apply. This is safe because apply refuses an already patched file.
- Rollback should also fail loudly if the backup is missing. It currently prints "complete".

**9. `delete` stops working after a B1 rollback** (`inst:358-359`, `850-851`)
- The restored `egress.nft` has no `include` line, so `delete` raises an error before removing the home directory and its keys.
- **Fix:** without the `include` line, `delete` should write the reduced file and continue.

**10. The relay doesn't abort when a client disconnects** (`uds-relay.py:114-121`)
- A closed client looks like end-of-input, so the relay waits for the proxy to finish. Prompt cancellation then depends on how the proxy treats a half-closed socket.
- **Fix:** close the proxy side on client end-of-input, if SillyTavern never half-closes. Otherwise, prove cancellation with a test against the real proxy.

**11. `inst check` misses leftovers** (`inst:1305-1315`)
- It finds missing set entries but not extra ones, and `delete` ignores `nft delete element` failures. It also doesn't compare `egress.bailey.nft` with the table.
- **Fix:** compare both sets and the file exactly, counting `stopped` rows as expected.

**12. The tests aren't safe as root and miss required cases**
- **Root safety:** as root, `inst` and `b1_build.sh` ignore `BAILEY_TEST_ROOT`, so the suite would write to real host paths. Refuse to run when `geteuid() == 0`.
- **Not covered:**
  - `create` refusing a uid recorded on another row
  - journal cleanup happening before `userdel`
  - `stop` with `front` failing
  - each mismatch `inst check` should report
  - failed-`create` cleanup
  - both `nft -c` failure paths
  - the active-only restart list, and the dead-man's switch being armed
  - relay client disconnect
- `ANSWERS.md` requires a test for each Round 5 item.

## Notes

- **Pasta syntax:** I recall `-T` rejecting an address prefix, so `-T,127.0.0.1/8081` may fail. The plan's example is `-T,8081`. Test it on the pinned version before deploying.
- **Missing `instances.json`** is treated as empty (`inst:236`). After B1 is installed, it should be an error.
- **Interrupted `create`:** Ctrl-C or a dropped SSH session skips cleanup, because `except Exception` misses `KeyboardInterrupt` and signals. `inst check` does flag the row.
- **Interpreter:** use `#!/usr/bin/python3 -I` for this root tool.
- **Directory mode:** `install -d -m 0755` also changes an existing `/etc/nftables`. Leave its mode alone.
- **Two patch sources:** `b1_build.sh` embeds its own edit and never uses `egress.nft.patch`. Choose one, or test that they match.
- **Event log:** unknown commands are logged as typed (sanitised), not as fixed words.

## Round 5 items

| Item | Status |
|---|---|
| 1. `stop` states, drop-in check | Done |
| 2. `start` rollback and no-op | Rollback is there; the no-op check is too weak (6) |
| 3. Uid reuse, journal order | Code done; two cases untested (12) |
| 4. `front` check and restore | Not effective (2) |
| 5. `front` failure doesn't block `stop`/`delete` | Partly done (4, 5) |
| 6. Atomic table, refuses bad JSON | Done |
| 7. `inst check` comparison | Active rows compared; extras missed (11) |

## Already good enough

- **Owner decisions:** `MAX_INSTANCES = 4` and `SPM_MAX_TOKENS_CAP = 1024` are single constants. `p_sp` is only recorded, never published.
- **Network rules:** Bailey's drop and the port wall come before the loopback accept. `check-egress.sh` fails closed. Gatehouse's own check should still pass with the new accept rule.
- **Include rewrite:** it is validated before and after an atomic rename, with the previous file restored.
- **Secrets:** they travel over stdin, never in arguments or error output. Only the proxy gets the keep's keys, and only Postgres gets `pg_admin`.
- **Input and paths:** ids are strictly matched, no shell is used, and root ignores the test-path variable.
- **Relay:** the connection cap, backpressure, end-of-reply flush and lack of traffic logging look right.

## Not verified

- **No shell:** I didn't run tests, compute hashes or confirm that the files match `3a5236c`. The Elephant or owner must do that.
- **Init script:** I didn't compare `postgres-init-role.sh` with the SPM original.
- **From experience, not tested:** systemd, Quadlet, pasta and uvicorn behaviour. The missing key path comes from repo scripts, not from the live host.

**Next step:** fix 1–12, then run round 2 on the new commit.
