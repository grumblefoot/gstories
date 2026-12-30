# D6 review, round 2: Watcher `SPEC.md` v0.4 and `CONTRACT_state_file.md` v0.3

**Metadata:** the session's git snapshot shows short hash `a123e45`, with only `review_brief_r2.md` untracked. I have no shell, so I computed no file hashes. This review can't serve as the hash check `cells/README.md` asks for.

**[V]** means verified in repo files. **[E]** means experience, not tested here. No live checks were run.

## 1. Verdict: **Not ready**

There are five blocking findings and seven should-fix findings. The architecture holds, and all of them can be fixed with text changes. Don't freeze the contract until R2-B1, R2-B2, R2-B3 and R2-S1 are in it.

## 2. Round 1 disposition

| Item | Status | Where, and what remains |
|---|---|---|
| B1 | **Partly** | Contract §2.2, §3.2; W-R5, W-R8, W-R10. A run in progress is invisible (R2-B1), and an interrupted install breaks the refresh (R2-B2) |
| B2 | **Partly** | W-R10 `s_st_perms`, W-R13. The subuid rule is right, but two other paths remain (R2-B5) |
| B3 | Resolved | W-R10, P/U first and capped children. Follow-up: R2-S4 |
| B4 | Resolved | Contract §1.1, W-R15, W-C9 |
| B5 | **Partly** | Contract Interface 4. Unlatching can't work as written (R2-B3), and deployments still trip the latch later (R2-B2, R2-S1) |
| B6 | Resolved | W-R4, W-R8, contract §1.3. Follow-up: R2-S3 |
| S1 | **Partly** | W-R9, W-R18. The publisher is protected, but the phone's side isn't (R2-S2), and the socket permissions are wrong (R2-B4) |
| S2 | Resolved | Contract §3.2 step 1, §3.3 |
| S3 | Resolved | W-R10, W-R16. One path went into the wrong bucket (R2-B1) |
| S4 | Resolved | Contract §1.3 rule 5, W-R15 |
| S5 | Resolved | W-R12, W-R5, W-R8 |
| S6 | Resolved | W-R18. See note 1 |
| S7 | Resolved | W-R8, W-R9, contract §1.3 `update_gate` |
| S8 | Resolved | W-R1, W-R18 |
| S9 | Resolved | W-R3, W-R16. See note 2 |
| S10 | Resolved | W-R14 |
| S11 | Resolved | W-R5, W-R11, contract §2.2 |
| N1 | Resolved | SPEC §2 |
| N2 | Resolved | Contract §2.2, startup order |
| N3 | Resolved | Contract §2.3 |
| N4 | Resolved | W-R4, W-R5 |
| N5 | Resolved | W-R9, W-C8 |
| N6 | Resolved | W-R16 |
| N7 | Resolved | W-R10, W-R16 |
| N8 | Resolved | W-R6 |
| N9 | Resolved | W-R2, W-C5 |

## 3. New findings

### Blocking

**R2-B1. A weekly update can still close the front door, in two ways**
- **Weakness:**
  - **A run in progress is invisible [V].**
    - W-R8 suppresses the latch when the interval overlaps `run_started_at`–`run_finished_at`, "or while `installing` was set".
    - Those times come from `last-run.json`, which is written only at the end of a run (contract §2.3).
    - `status.json` has no `installing` field. It is merged into `unreviewed` (W-R5).
  - **`/etc/ld.so.conf.d/` is entirely in bucket P [V].** Fedora packages also write there [E]. The project owns one file in it, `llama-cpp.conf` (`p2_model_server.sh:50`).
- **Failure:**
  - A pull lands mid-run after a package script made one DNS attempt. The watcher sees last week's run times and latches `close`.
  - Using `unreviewed` as a stand-in is worse: it would mute `drop_other` for the whole unreviewed week.
  - A package that adds a file to `ld.so.conf.d` closes the front door even in an update week.
- **Fix:**
  - `gs-update` writes `/run/gs-update.running` (with `run_id`) after its startup checks and removes it on exit. A reboot clears it.
  - Add `active_run_started_at` and `installing_since` (UTC or null) to `update` in W-R5.
  - W-R8 suppresses when either is non-null in either snapshot, or when the interval overlaps the finished run.
  - Keep only `/etc/ld.so.conf.d/llama-cpp.conf` and `/etc/ld.so.preload` in P. Move the rest of the folder to a U category.
- **Owner cost:** none.

**R2-B2. The baseline refresh can refuse forever, or approve stale hashes**
- **Weakness [V]:** contract §3.2 step 1 checks hash freshness only when `unreviewed` is true, and only against `installed_at`.
  - **Interrupted install** (power loss, or a dropped SSH session). Only `installing` exists, and `installed_at` belongs to the *previous* run.
    - If it is null, the refresh refuses, and the suggested hash run can't change that.
    - If it is an old date, hashes made before the crash pass the check.
  - **Planned deployment** (W5, W6, WG, S2, model switch). `unreviewed` is false, so nothing is checked. The digests are up to a day old and show no difference.
- **Failure:**
  - Updates stay paused with no documented way out, or old digests are saved and the marks removed.
  - In the second case, and after every deployment, the next daily hash run latches `close` once the hold has ended. That is B5's original failure, delayed by a day.
- **Fix (contract §3.2, §4.2):**
  - The refresh always starts by running `systemctl restart gsmon-hash.service`, then `gsmon-status.service`.
  - It requires `S.hashes.generated_at` to be no older than the refresh's own start time on AMDServer's clock. This replaces the `installed_at` condition.
  - If `installing` exists and no run is active, tell the owner to finish or undo the package transaction first. Then allow the refresh.
- **Owner cost:** a wait for one hash run per refresh.

**R2-B3. Every unlatch request is rejected**
- **Weakness [V]:**
  - Contract §4.3 requires IDs to match `^[a-z0-9:_-]{8,96}$`. Its own examples contain uppercase `T` and `Z`, as in `fd:2026-12-29T12:15:02Z:bucket_p_mismatch`.
  - The ID also omits the hash category, so two categories that fail in one pull share an ID.
- **Failure:** after any real or false trigger, the owner can't reopen the front door through the only supported path. Once the pattern is fixed, clearing one category would also clear the other.
- **Fix:**
  - Use compact lowercase IDs: `fd:<epoch seconds>:<reason>:<category or none>` and `stop:<unit>:<epoch seconds>:<category>`.
  - Keep one latch per reason and category. Interface 3 clears only the accepted categories.
  - Add a check that a generated ID passes the validator and clears exactly one latch.
- **Owner cost:** none.

**R2-B4. `gs-watch` can't open the ntfy socket**
- **Weakness:**
  - W-R9 makes `/run/gs-ntfy/` `ntfy:gs-watch 0750`, without setgid, and the socket `0660` [V].
  - The socket is created by `ntfy`, so its group is `ntfy`. Connecting needs write permission on the socket [E]. This is B4 again in a new place.
- **Failure:** every publish fails and queues forever, so no alert or heartbeat arrives. The likely hand fix is a wider mode, which would let `osmon` in.
- **Fix:**
  - Create the folder with `tmpfiles.d` as `d /run/gs-ntfy 2750 ntfy gs-watch`.
  - Don't use `RuntimeDirectory=`, which resets the group [E].
  - Extend W-C8: `gs-watch` can publish, and `osmon` gets "permission denied".
- **Owner cost:** none.

**R2-B5. A taken-over service account can still close the front door, in two ways**
- **Weakness:**
  - **Kernel-sent multicast reports.**
    - Any account can join a multicast group with one unprivileged socket call. The kernel then sends an IGMP or MLD report with no owning socket, so `meta skuid` doesn't match it [E].
    - `egress.nft` has no IGMP rule and accepts MLDv2 only off `tailscale0` (line 52) [V]. The report therefore reaches the unconditional `drop_other` of W-R13.
    - The stack's units don't restrict address families or system calls [V].
  - **Overlapping permission categories [V].**
    - `p_perms` covers "root/admin-owned … locked directories".
    - SillyTavern's locked content folders are owned by `amdserveradmin` (`p4_sillytavern_stfront.sh:137-144`). By ownership they fall in P; by the `s_st_perms` row they fall in S.
- **Attack path:** code running as `st` joins a multicast group on the LAN interface, and one packet latches `close` for the household. It can repeat this after every unlatch.
- **Fix:**
  - **W-R13:** before the final `goto drop_other`, drop `ip protocol igmp` and the ICMPv6 listener report and done types under a named counter `kernel_mcast`. It alerts only and never latches. Add it to W-R5.
  - **W-R14:** during the arming week, join a group as `st` on both interfaces and confirm `drop_other` doesn't move. Record any other packets without an owner.
  - **W-R10:** give `p_perms` an explicit path list, and state that nothing under `/var/lib/{st,spm,llm,stfront}` is ever in bucket P.
- **Owner cost:** one more test in the W6 window.

### Should fix

**R2-S1. The hold's rules contradict each other**
- **Weakness [V]:**
  - Contract §1.3 sets `front_door = "close"` when a trigger is "active **or** latched". During a hold, an active trigger would still close it.
  - §4.2 lists "hash, counter, and schema triggers". `egress_rules_active == false` and `perm_checks_ok == false` aren't clearly included, yet W6 restarts the rules.
  - `issued_at` may be in the future, so a mistyped date gives a hold that is valid from now until that date plus 4 hours.
  - Counters are compared with the last pull. If the owner removes the hold before the next pull, the drop from a rules restart looks unexplained.
- **Fix:**
  - Say "every host-level trigger and Bucket-S stop" in §4.2, and "outside a valid hold" in the §1.3 row.
  - Require `issued_at <= now + 60 s`.
  - Remove a hold only after one accepted pull newer than the change, as shown in `latest_status.json`.
- **Owner cost:** up to 15 minutes before closing a window.

**R2-S2. `osmon` can still silence the phone** (treat as blocking for W3 if a test confirms it)
- **Weakness:** the phone arrives through `systemd-socket-proxyd`, so ntfy sees it as `127.0.0.1` [V, by design]. ntfy limits failed logins per address [E], and `osmon` can use that address.
- **Attack path:** `osmon` floods bad tokens on loopback, and the phone's subscription is refused. `gs-watch` still gets HTTP 200, so it marks alerts as delivered. The only sign is a missing heartbeat, up to a day later. W-C8 tests publishing only.
- **Fix:**
  - Drop the proxy and the loopback listener. Bind ntfy to the tailnet address plus the Unix socket, with `After=tailscaled.service` and `Restart=on-failure`. The phone then has its own address.
  - Extend W-C8: flood as `osmon`, then confirm the alert reaches the phone.
- **Owner cost:** one test, and one less service to run.

**R2-S3. No rule for when `nft` itself fails**
- **Weakness [V]:** W-R4 doesn't say what to write if `nft` errors or a cgroup set holds an unexpected value. A missing `p_egress_live` is a schema failure, and one bad sample latches.
- **Failure:** the 5-minute job runs while an update replaces `nftables` or its libraries, or while `tailscaled` restarts and its set briefly holds a stale entry [E]. The front door closes.
- **Fix:**
  - Retry once after 10 seconds. If it still fails, write a fixed marker digest and `egress_rules_active = false`.
  - While an update run is active, alert without latching. The next pull after the run decides.
  - Order `gsmon-status` after `egress-rules.service`.
- **Owner cost:** none.

**R2-S4. Bucket-S marker digests block the baseline refresh**
- **Weakness [V]:**
  - The refresh needs `sha256(detail)` to equal the digest for every differing category. A `CAP_EXCEEDED` marker can never satisfy that, or the line format.
  - Acceptance is all or nothing.
  - W-R10 covers exceeded caps only, not a child that crashes or is killed. The service account can kill a child running under its own UID [E].
- **Attack path:** `st` writes a 2 MiB `.bashrc`. The owner can't refresh anything, so security updates stay paused. If the child is killed instead, an old digest may stay in place looking fresh.
- **Fix:**
  - Any child result other than a clean finish writes the marker.
  - A marker can never be accepted as a baseline.
  - Let the owner accept P and U while leaving an S category unaccepted and its stop latched.
- **Owner cost:** one extra prompt in that case.

**R2-S5. Gatehouse alerts can be buried or lost**
- **Weakness [V]:**
  - Above 20 messages, W-R18 sends only a count. `session_wrong_device` and `ticket_wrong_device` share the channel with `key_new_device` and `passkey_approved`.
  - The sink "MUST NEVER raise", but the collector counts an alert as delivered once the sink returns (`watcher_collector.py:54-56`).
- **Attack path:** an attacker causes 20 noisy events and then the one that matters. The owner sees "overflow count=1".
- **Fix:**
  - The overflow message lists counts per event name, which are fixed words.
  - Exempt `copy_tampered`, `watcher_stopped`, `log_tampered`, `passkey_approved` and `key_new_device` from the cap.
  - The sink returns only after the alert is saved to the queue. It raises if saving fails, and the collector then offers it again.
- **Owner cost:** none.

**R2-S6. `s_st_perms` isn't defined tightly enough**
- **Weakness [V]:** the spec doesn't say whether the digest covers folders only or files too. Adding a card with `st_add_content.sh`, or creating a user, could change the digest or pass the 2,000-entry cap. Either one stops SillyTavern for everyone.
- **Fix:**
  - Check folders only, against the fixed list in `st-lock-content.sh`.
  - Digest the *result* (each rule passed or failed), not the list of folders. A correctly locked new user then changes nothing.
  - Write down the new-user steps: hold, create, lock, check, release.
- **Owner cost:** a hold when adding a user.

**R2-S7. Secret files fall in two categories**
- **Weakness [V]:** `p_gstories` covers all of `/etc/gstories/`, which includes `secrets/`. `p_perms` says secret files are checked with "no contents read".
- **Failure:** content-derived hashes of passwords and keys go into a `detail` file and on to aiserver. The values I found are long and random, so the risk is low today. A short one added later could be guessed offline.
- **Fix:** exclude `/etc/gstories/secrets/`, and any Gatehouse secret folder, from `p_gstories`. Leave them to `p_perms`.
- **Owner cost:** none.

### Notes

1. **`TransportError` must not derive from `OSError`.** `_guarded()` turns any `OSError` into "the local copy can't be read" (`watcher_collector.py:162-167`) [V]. `ConnectionError` and `TimeoutError` are both subclasses.
2. **Forked children** should also call `setgroups([])` before `setresgid` and `setresuid` (W-R10, W-R16).
3. **Detection time:** W-C2 says "within 5 min", but the pull runs every 15 minutes. Expect up to about 20 minutes. Two of every three snapshots are never pulled, so consider a "last bad at" time in the status.
4. **Alerts that never close:** say when `cpu_high_60s_at` and `kernel_errors` alerts close. Otherwise they can block updates indefinitely, as in S7.
5. **Reboot while latched:** `stfront` is enabled at boot, so it comes back up. The steward must stop it again on every cycle that says `close`.
6. **Overwritten unlatch:** a second `unlatch.json` within 15 minutes replaces the first unprocessed one. The owner's tool should merge or refuse.
7. **Subuid file:** add `/etc/subuid` and `/etc/subgid` to `u_accounts_sudo`, since the W-R13 rule depends on that range.
8. **Podman settings:** add `~/.config/containers/*.conf` to `s_spm`. It can change how the Postgres container starts [E].
9. **`nftables` upgrades** could still change the JSON rendering, and `p_egress_live` is in P even in update weeks [E]. Record the digest before and after an install during discovery.

## 4. What is already good enough

- **`spm` subuid rule against rootless Postgres:** I expect it to be safe. The container-egress test shows its outbound traffic is caught by the `spm` rules through `pasta` (`expression_record.md:38`) [V]. Traffic inside the container's own network never meets this table [E]. Keep the W6 check.
- **Hashing order and caps:** P/U first, then capped children under each service's UID.
- **`2750` state folder,** with a check that reads a freshly replaced file.
- **Canonical JSON for live rules:** the right approach, including the cgroup set handling.
- **One snapshot plus `sha256(detail)`:** closes the race in the refresh.
- **Root-owned `control/` folder:** root never writes in the cell's own data folder.
- **Heat guard, two-pull restart rule and `gsmon` confinement:** no further work needed.
- **Accepted limits and deferrals:** root compromise out of scope, the `gh-watcher` group exception, and W9 deferred.

## 5. Suggested order

1. Fix R2-B1, R2-B2, R2-B3 and R2-S1 in the contract, with the matching `SPEC.md` text, then send the contract to the steward chat.
2. Fix R2-B4, R2-B5 and the remaining items in `SPEC.md`.
3. Limit round 3 to these changes, with a reviewer who has a shell to record the commit and file hashes.
