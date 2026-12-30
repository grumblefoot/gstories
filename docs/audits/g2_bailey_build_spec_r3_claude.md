# D6 re-check, round 3: Bailey `BUILD_SPEC.md` 0.4

## Verdict: LGTM with changes

Nothing is blocking. Round 2's blocker is fixed: the proxy now meets every SPM tester startup check I could trace, and the relay adds no secret and no new route off the pod. Fix the two should-fix items in the spec or in the B1 scripts. Neither changes the topology, so I don't think they need another full design review.

## Should-fix

**1. The Postgres readiness check uses a path that doesn't exist where `pg_isready` can run** (§5 `create` step 7, line 485)
- **What's wrong:** the spec runs `pg_isready -h /run/bailey/pg`. That path exists only inside the SPM containers, whose `python:3.13-slim` image installs no Postgres client. The Postgres container mounts the same folder at `/var/run/postgresql` (line 177).
- **Failure:** run in the Postgres container, the check can never succeed. `create` times out after 60 s every time. It fails safely, but a builder may be tempted to drop the check, which brings back the temporary-server race.
- **Fix:** name the container and the paths, with both commands going through `systemd-run --user --machine=…`:
  - `podman exec <postgres container> head -n1 /var/lib/postgresql/data/postmaster.pid` returns `1`;
  - `podman exec <postgres container> pg_isready -h /var/run/postgresql -U postgres` succeeds.
- Also state that a timeout aborts `create`.

**2. A failed `create` leaves an untracked account holding the keep's keys** (§5 `create` steps 2–8)
- **What's wrong:** the row in `instances.json` is written only in step 8. Step 7 now aborts on failure, but no cleanup is defined. By then the account, linger, nft elements and Podman secrets all exist, including both keep keys.
- **Failure:**
  - The leftover account comes back at every reboot. If the abort comes after the units are staged, its containers start too.
  - The `MAX_INSTANCES` count, the restart lists and key rotation all miss it, because they work from the table.
  - The next `create` may pick the same slot and be refused for a subuid overlap.
- **Fix:**
  - Write the row in step 1 with `state: creating`, add the uid once the account exists, and set `active` in step 8.
  - On any failure, run the `delete` cleanup.
  - Make `delete` work on a partial instance, and have `inst check` report any `bu-*` account with no row.

## Notes

**3. Restart lists can revive stopped instances** (§4 lines 441–444). `inst stop` should now survive reboots, but the table has no state field (line 23). Restarting `egress-rules` stops every instance, so "each active" can't be worked out afterwards. Record `active` or `stopped` in the table, or start only accounts that have linger enabled.

**4. Wait for the user manager** (§5 step 5). `loginctl enable-linger` may return before `user@<uid>.service` is ready, so the first `systemd-run` could fail. Follow it with a blocking `systemctl start user@<uid>.service` and check that it is active. This also shows at once if `check-egress.sh` refused.

**5. The relay's behaviour needs a few fixed rules** (§3 Unit 5). Add these to the spec for the script review:
- open a new Unix connection for each client, so proxy restarts don't matter;
- apply backpressure (`drain()`) and a connection cap, given the 64 MB limit;
- when either side disconnects, close the other promptly. Otherwise a cancelled chat may keep using the shared GPUs;
- log nothing from the traffic.

Set `HealthCmd=none` on the relay too. The SPM image defines a health check that starts a second Python process, which could exceed 64 MB if the image format keeps it.

**6. The resource totals leave almost no overhead** (§3 lines 131–133). The sums are correct: 8128 MiB and 1024 PIDs. But the pod's infra container, `conmon`, `pasta`, `fuse-overlayfs` and the user manager also count, with only 64 MiB and no PIDs spare. This matters only if every container nears its cap at once. Raise `TasksMax` slightly (for example to 1152), and set the memory caps from B3's measurements.

**7. `HANDOFF.md` has no 0.4 entry** (§6, Round 2 row 12). The spec says the plan updates are "Flagged in `HANDOFF.md`", but the newest entry there is 0.3. The 0.4 hash appears only in the review brief. Add the entry, the hash and the flag. Plan §3 (topology) and §4 line 179 (`IPAddressDeny=`) are still out of date.

## Round 2 findings

| # | Status | Basis |
|---|---|---|
| 1 | Resolved | The socket and log settings satisfy `proxy/main.py:231-240`. The `10001:10001`, `0700` folder satisfies `uds_security.py`. `events.jsonl` is pre-created, and the relay has no secrets and only the proxy's socket folder |
| 2 | Resolved | `CPUQuota=200%` is an absolute cap on the account |
| 3 | Resolved | The seed runs in the SillyTavern image as `10002:10002`, then checks ownership, `_errors/` and `_css/` |
| 4 | **Partly** | The logic and the `spm init` exit check are right, but the `pg_isready` path is wrong (1) |
| 5 | Resolved | Unit lines, staging order and `stop` behaviour are defined. See 2–4 for follow-ups |
| 6 | Resolved | `0755` in both §1 and Unit 2 |
| 7 | Resolved | Podman commands run through the account's own manager, with `/run/user/<uid>` |
| 8 | Resolved | Exact journal names, after a rotate |
| 9 | Resolved | G1 and the include file are hard prerequisites |
| 10 | Resolved | The previous file is kept and restored on failure |
| 11 | Resolved | No `p_st` is allocated or added with `--spm-only` |
| 12 | **Partly** | The promised flag isn't in `HANDOFF.md` (7) |

## Already good enough

- **Relay mount:** a read-only folder mount doesn't stop `connect()` to a Unix socket, and the relay's uid matches the `0660` socket's owner.
- **Network walls:** `egress.nft` accepts established connections first, so replies to `front` get through. Bailey's drops come before the loopback accept.
- **Key isolation:** only the proxy gets the keep's keys, and `pg_admin` stays with Postgres.
- **`spm init`:** with `--existing` it needs only the `pg_spm` role, and it returns non-zero on the connection and schema errors it handles.

## What I could not verify

- **Hashes:** I had no shell, so the Elephant or owner must check them.
- **Versions:** I read the working trees, not commit `1cb7732` or tag `v0.6.0`. SPM's `VERSION` file says `0.6.0`.
- **From experience, not tested:** Podman, systemd, `pasta` and cgroup behaviour, including the effects in 4–6. B1 should test these.
- **Not checked:** SillyTavern's config keys, `nft -c` on the final patch, and anything live on AMDServer.

**Next step:** fix 1 and 2, fold in the notes, and record the new hash in `HANDOFF.md`. B1's script review can then confirm them, focusing on the relay script and `create`'s failure path.
