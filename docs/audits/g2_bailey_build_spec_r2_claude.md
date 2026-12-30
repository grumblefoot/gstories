# D6 re-check, round 2: Bailey `BUILD_SPEC.md` 0.3

## Verdict: Not ready

There is one new blocking issue: **the SPM proxy as specified refuses to start.** Fixing it changes the pod's topology, so settle it before the B1 scripts are written. The network-wall and account design is sound. Of round 1's 14 findings, 11 are resolved and 3 (4, 9 and 10) are partly resolved.

B0 can continue, provided SPM stays unmodified, as I recommend below.

## Blocking

**1. SPM's tester profile rejects the proxy's TCP transport and event-log settings** (§3 Unit 4, BUILD_SPEC lines 219–221 and 230–231)

- **What's wrong:** the spec keeps `SPM_PROFILE=tester` but drops `SPM_UNIX_SOCKET` and `SPM_EVENT_LOG_NO_CREATE=1`. In SPM's `proxy/main.py`:
  - lines 231–234 require `SPM_UNIX_SOCKET` to be an absolute path;
  - lines 235–236 require `SPM_EVENT_LOG_NO_CREATE` to be exactly `1`;
  - lines 239–240 and 312 require the socket to be bound by SPM's own `run_uvicorn_uds`;
  - line 283 runs the check at import, and any failure raises `RuntimeError`.
- **Failure:** the proxy never starts. Setting a dummy socket path doesn't help, because the main block then binds the socket and never opens TCP 5050 (lines 455–463). The tempting shortcut is to drop `SPM_PROFILE=tester`, which mounts the `/v1/memories` and `/v1/imports` routes and removes the fail-closed checks.
- **Fix:** keep SPM unmodified and add a small relay.
  - **Proxy:** set `SPM_UNIX_SOCKET=/run/bailey/proxy/proxy.sock` and remove `SPM_HOST` and `SPM_PORT`. Mount `%t/bailey/proxy`, created like the engine's directory (`10001:10001`, `0700`). `uds_security.py` refuses a directory that is group- or world-writable or has another owner.
  - **Relay:** add a container in `bailey.pod` that listens on `127.0.0.1:5050` and forwards bytes to that socket. It can reuse the SPM image with a short reviewed script. Give it the same hardening, no secrets, and only the proxy socket directory. SillyTavern still mounts no sockets.
  - **Event log:** restore `SPM_EVENT_LOG_NO_CREATE=1`. Have `inst create` pre-create `events.jsonl` in `bailey_spm_logs` (`10001:10001`, `0600`). If the file is missing, events are lost and only an error counter shows it.
  - **Records:** update the memory total (five containers at 2 GB exceed `MemoryMax=8G`, so give the relay about 64 MB), plan §3 and B4's per-container checks.
- **Alternative:** a reviewed SPM release that allows loopback TCP in the tester profile. That breaks the "strictly `v0.6.0`" decision (Q1), so it needs the owner.

## Should-fix

**2. `CPUWeight=20` doesn't protect the household stack** (§4 drop-in, lines 343 and 347)
- **What's wrong:** CPU weight only counts between siblings in the cgroup tree. `user@<uid>.service` sits inside `user-<uid>.slice`, so it isn't weighed against system services.
- **Failure:** under CPU contention, Bailey can compete at `user.slice`'s full default weight.
- **Fix:** add an absolute `CPUQuota=` to the `user@` drop-in, sized to AMDServer's cores. `MemoryMax` and `OOMScoreAdjust` do work at this level.

**3. Seeding `settings.json` can defeat the data volume's initialisation** (§2.3 lines 56–58 and 74–76; §5 `create` step 6)
- **What's wrong:** the image relies on Podman copying ownership, `_errors/` and `_css/` into a new volume. Podman skips that copy when the volume isn't empty, and `inst` seeds the file before SillyTavern first starts. The spec gives no method, owner or mode for the seed.
- **Failure:** the `EROFS` startup problem returns, or `default-user/` ends up owned by container root and chats can't be saved.
- **Fix:** seed through a one-off, `--network=none` container from the SillyTavern image, running as `10002:10002` with the volume mounted. The copy then happens first. Check the owner and the presence of `_errors/` and `_css/` afterwards.

**4. "Postgres is ready" is undefined, and `spm init` can hit the temporary server** (§3 oneshot, line 250; §5 step 6)
- **What's wrong:** on first start, the Postgres image runs a temporary server on the same Unix socket while init scripts run, then stops it. `pg_isready` can succeed against that server. `spm init` makes one connection attempt with a 10-second timeout.
- **Failure:** login fails because the role doesn't exist yet, or the server stops mid-migration. `LogDriver=none` hides the cause.
- **Fix:** wait, with a time limit, until `postmaster.pid` shows PID 1 **and** `pg_isready` succeeds. Abort `create` if `spm init` returns non-zero.

**5. The units' `[Service]` and `[Install]` lines are missing, and the staging order is unsafe** (§3 Units 1–5; §5 steps 5–6)
- **What's wrong:** the tester units' `Restart=on-failure`, `RestartSec` and `TimeoutStopSec` aren't carried over, and no `WantedBy=` is given.
- **Failure:** without `WantedBy=default.target`, instances don't return after a reboot. With it, step 5 stages the units and enables linger before the secrets and seed exist, so SillyTavern can start early.
- **Fix:** write those lines out. Reorder step 5 to: enable linger, create secrets, stage the units, then run the user's `daemon-reload`. State whether `inst stop` should survive a reboot.

**6. The init script's mode differs from SPM's instructions** (§1 line 20; §3 Unit 2)
- **What's wrong:** files in `/usr/local/share/bailey/` are `0644`, but SPM's Quadlet README requires `0755` for `postgres-init-role.sh`. The Postgres entrypoint *sources* a non-executable script instead of running it.
- **Failure:** the script's `set -u` and its exported `SPM_DB_PASSWORD` leak into the entrypoint and the first Postgres process.
- **Fix:** install this one file as `0755`.

**7. Commands run "as `bu-<8>`" may escape the account's limits** (§3 oneshot, lines 250–256)
- **What's wrong:** a command started from a root shell with `runuser` stays in root's session cgroup. It misses `user@`'s `IPAddressDeny` and memory cap, although nft still applies. Also, `%t` is a systemd specifier and isn't expanded in a plain `podman run`.
- **Fix:** run every per-user Podman command through the account's own manager (`systemd-run --user --machine=bu-<8>@ --wait --pipe`). Use `/run/user/<uid>` in place of `%t`.

## Notes

**8. Journal cleanup pattern is too broad** (§5 `delete` step 5). `user-<uid>*.journal*` for uid 1001 also matches uid 10010. Use `user-<uid>.journal` and `user-<uid>@*.journal*`, and run `journalctl --rotate` first.

**9. Patch prerequisites** (§4).
- `egress.bailey.nft` must exist before the patch loads, because a missing literal include fails the whole table.
- The `gh-front` account must exist too.
- The `egress.nft` in this branch has no `gh-front` drop yet, so the patch's anchor only exists once G1's D2 lines are in. Make G1 a hard prerequisite.

**10. Failed second `nft -c`** (§4 Safe Rewrite step 3). The new file is already live by then. Keep the previous copy and restore it on failure.

**11. `--spm-only` and `front_ports`** (§5 step 4). Say that no `p_st` is allocated or added in this mode.

**12. Plan text is out of date.** Plan §4 (line 179) still says `IPAddressDeny=` doesn't fit. The spec's `IPAddressAllow=localhost` pairing answers that, so update the plan.

## Round 1 findings

| # | Status | Basis |
|---|---|---|
| 1 | Resolved | No automatic range, base 1000000000, overlap refusal, single-range check |
| 2 | Resolved | `p_sp` is recorded only, with no `PublishPort` or `front_ports` entry |
| 3 | Resolved | `Exec`, `Environment`, capabilities and secrets match the tester unit, plus `LogDriver=none`. See 5 and 6 for the remaining differences |
| 4 | **Partly** | Listed variables, tmpfs, ordering and `pg_spm`-only init are present, but the proxy deltas break startup (1) |
| 5 | Resolved | Candidate tested before rename; `inst check` and bucket P covered (see 10) |
| 6 | Resolved | All requested keys and `noexec` tmpfs are listed. The seed method needs work (3) |
| 7 | Resolved | The drop is correct and sits before `oifname "lo" accept` |
| 8 | Resolved | IP filter, explicit `--no-map-gw`, check on `inst start` |
| 9 | **Partly** | Free-space figures and OOM setting are good; `CPUWeight` is ineffective (2) |
| 10 | **Partly** | `LogDriver=none` and the output rule are good; the journal pattern needs narrowing (8) |
| 11 | Resolved | `/home` label equivalence and `ls -Z` checks |
| 12 | Resolved | Accept line only, plus a rule-order check |
| 13 | Resolved | Restart lists cover every active `user@<uid>` and `gatehouse-front` |
| 14 | Resolved | Secrets via stdin, plaintext storage stated, rotation in the runbook |

## Already good enough

- **nft rules:** by reading, the syntax and order are right. `gh-front` gets only `@front_ports`, Bailey accounts get only 8081 and 8082, and both drops come before the loopback accept.
- **Key isolation:** only the proxy gets the keep's keys, and `pg_admin` stays with Postgres.
- **Owner decisions:** `SPM_MAX_TOKENS_CAP=1024` and `MAX_INSTANCES=4` are both correct.
- **No client key on `/v1/*`:** a search of `proxy/api` found password checks only in the admin code, which supports the spec's statement.

## What I could not verify

- **Hashes:** I had no shell, so the Elephant or owner must check all three.
- **SPM version:** I read the SPM working tree, not the tag. Its `VERSION` is `0.6.0`, its local `main` ref is `6586fa94735f`, and the v0.6 release notes describe the same startup gate. Confirm with `git show v0.6.0:proxy/main.py`.
- **From experience, not tested here:** the Podman volume copy, Postgres entrypoint, cgroup and `useradd` behaviour behind findings 1–7. Test these in B1.
- **Not checked:** the SillyTavern config key names (its source is off limits), `nft -c` on the final patch, and anything live on AMDServer.

**Next step:** make a 0.4 with findings 1–7 and fold in the notes. A re-check limited to the diff is then enough, focused on the relay and the `create` order.
