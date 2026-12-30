# D6 re-check, round 4: Bailey `BUILD_SPEC.md` 0.5

## Verdict: LGTM with changes

There are no blockers, and all seven Round 3 findings are resolved as written. However, 0.5's new automatic cleanup creates two data-handling gaps in `create` and `delete`. Both are small wording or ordering fixes. They don't change the topology, so they can go into the spec now and be confirmed in B1's script review.

## Should-fix

**1. Automatic cleanup could delete a live user's data** (§5, lines 465 and 471–478)
- **Weakness:** `create` is described as "idempotent", but step 1 doesn't say what happens when the user already has a row. Any error in steps 2–8 now runs `delete`.
- **Failure path:** the owner re-runs `create` for an active user. If the builder reads "idempotent" as "run the steps again", one transient failure, such as the `gatehouse-front` restart, wipes that user's chats and database.
- **Fix:**
  - If a row exists in any state, or a `bu-<8>` account or home exists without one, step 1 exits before changing anything.
  - Cleanup runs only if this invocation wrote the `creating` row.
  - A stuck `creating` row is cleared only by an explicit `inst delete`.
- **Cost:** a few lines in `inst` and one test.

**2. `delete` drops its record before the data is gone** (§5 `delete` steps 4–5, lines 526–530)
- **Weakness:** the row goes in step 4, `userdel` runs in step 5, and the home folder is removed last.
- **Failure path:**
  - If `userdel` succeeds but `rm -rf` fails or is interrupted, the home folder remains with the chats and both keep keys.
  - `inst check` misses it, because it looks only for `bu-*` accounts without a row and stuck `creating` rows.
  - A later `useradd` may reuse the uid, and the slot's subuid range is reused by design. The new user's account could then own the old user's files.
- **Fix:**
  - Mark the row `state: "deleting"` first, and leave it out of `front.json`.
  - Remove the home folder **before** `userdel`, then purge the subuid and subgid entries.
  - Remove the row **last**, only after every earlier step has succeeded.
  - Have `inst check` also flag `deleting` rows and home folders without a row.
- **Cost:** a reorder and one extra state word.

## Notes for the B1 script review

**3. Locking:** only `create` mentions the root lock. `start`, `stop` and `delete` also rewrite `instances.json` and the nft include, so they need it too. The cleanup inside `create` must reuse the held lock, or it will deadlock.

**4. `start` failure:** `start` enables linger first and sets `active` last. If it fails in between, the row says `stopped` but the instance returns at reboot. On failure, disable linger and stop the user manager. `start` should also refuse `creating` and `deleting` rows.

**5. Stopped instances stay in `front.json`:** the spec regenerates upstreams only on `create` and `delete`. While A is stopped, A's port is free, and a compromised local account could bind it and receive A's requests. Generate upstreams from `active` rows only, and regenerate on `stop` and `start`. This restarts `front`, which signs everyone out.

**6. Relay shutdown:** "closes/aborts promptly" (line 281) could cut off the end of a reply. When the proxy closes normally, flush the remaining bytes to the client before closing. When the client leaves or an error occurs, abort at once. Also define what happens to connection 33; I suggest closing it immediately.

**7. Quoting in the Postgres unit:** `POSTGRES_INITDB_ARGS` (line 162) contains a space. Quadlet should need the whole assignment in quotes, or `--auth-host=reject` may be lost. `Network=none` limits the impact. Check it in the generated unit.

**8. `inst check` scope:** the command is `check <u_id>`, but finding orphans needs a scan of the whole host. Allow `check` with no id, which the periodic B5 timer also needs.

## Round 3 findings

| # | Status | Basis |
|---|---|---|
| 1 | Resolved | Container name (line 171); both `podman exec` checks and the 60 s abort (499–502). The socket path matches the mount (178) |
| 2 | Resolved as asked | States and uid recording (24, 478, 480, 507), cleanup (471), partial deletes and orphan flags (518–520). Follow-ups are 1 and 2 above |
| 3 | Resolved | Restart lists start only `active` rows (449–453); `stop` sets `stopped` first (511) |
| 4 | Resolved | Blocking start and `is-active` check in `create` (486–489) and `start` (514–516) |
| 5 | Resolved | `HealthCmd=none` (273) and all four behaviour rules (276–283). See 6 for a refinement |
| 6 | Resolved | `TasksMax=1152` in §3 and the drop-in (431). Sums are correct: 8128 MiB and 1024 PIDs. Memory still has only 64 MiB spare until B3 |
| 7 | Resolved | `HANDOFF.md` 93–102 has the 0.5 entry, hashes, reports and plan flag. Plan §3 and line 179 are still out of date, as flagged |

## Already good enough

- **Readiness check:** requiring PID 1 and `pg_isready` together closes the temporary-server race.
- **Network rules:** Bailey's rules go in section 2 of `egress.nft`, ahead of the loopback accept (line 43). Replies to `front` pass through the established-connections rule (line 26).
- **Empty instance table:** `front`'s config code accepts an empty upstream list, so deleting the only instance doesn't break it on that point.
- **Key isolation:** the relay has no secrets, and only the proxy receives the keep's keys.

## What I could not verify

- **Hashes:** I had no shell. The `BUILD_SPEC.md` hash in the brief matches the one in `HANDOFF.md` as text, but the Elephant or owner must compute it.
- **SPM source:** it is outside this session's allowed directory. I didn't recheck the "carried verbatim" claims or SPM's startup checks, and rely on Round 3 for those.
- **Runtime behaviour:** my points about Quadlet quoting, uid reuse and linger come from experience, not tests. Nothing was run, and nothing on AMDServer was checked.

**Next step:** fix 1 and 2 in the spec, fold in the notes, and record the new hash. B1's review should then test a repeated `create` on an active user, a failure at each `create` step, and an interrupted `delete`.
