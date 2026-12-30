# D6 review, round 1: Watcher `SPEC.md` v0.3 and `CONTRACT_state_file.md` v0.2

## 1. Header metadata: not computed

This session has no shell, only file read and search, so I could not run `git rev-parse HEAD` or `sha256sum`. I won't supply values I didn't compute.

- **Commit:** the session's git snapshot shows short hash `6ef5261`. The only untracked file is `review_brief_r1.md`, and neither target file shows as modified.
- **Consequence:** `cells/README.md` has the owner check file hashes against the reviewer's own output. **This review can't serve as that check.** A reviewer with a shell must run:

```
git rev-parse HEAD
sha256sum cells/watcher/SPEC.md cells/CONTRACT_state_file.md
```

## 2. Verdict: **Not ready**

There are six blocking findings. All can be fixed with text changes, and the architecture holds. Don't freeze the contract until B1, B4 and B5 are in it.

In the findings, **[V]** means I verified it in repo files. **[E]** means experience, not tested here. No live checks were run.

## 3. Findings

### Blocking

**B1. A weekly update can still close the front door by itself**
- **Weakness:** Seed §4 says no update can close the front door by itself. Four gaps break that:
  - **Mark written too late [V].** The contract (§2.2) writes `unreviewed` *after* the offline install. A hash run during the install, or a crash before the mark, shows bucket U changed with `unreviewed == false`. Also, `gs-update:40` is a pipeline under `set -euo pipefail`, so a failed install exits before any code placed after it.
  - **Hash time is ambiguous [V].** `hashes.generated_at` isn't defined as start or end. If the daily run is already going, `systemctl start` joins it [E]. Half-old digests then pass the `>= installed_at` check, and the next daily run raises a false trigger.
  - **`installed_at` is out of reach [V].** Interface 3 compares against it, but neither `status` nor `detail update_packages` carries it.
  - **Update side effects.** Package scripts run as root outside `update_cg`, so one DNS attempt counts in `drop_other` [V from `egress.nft`]. An `nftables` upgrade can also change the text format behind `p_egress_live` [E].
- **Failure:** a routine update latches `front_door = "close"`, and the household loses chat until the owner acts.
- **Fix (contract §2.2, §3.2; W-R5, W-R8, W-R10):**
  - Before the install, atomically write `/var/lib/gs-update/installing`. Report `unreviewed: true` if either file exists, and refuse to run if either exists. `gs-update` may remove only `installing`, and only once `unreviewed` is written or no package changed.
  - Define `hashes.generated_at` as the time before the first file is read. Use `systemctl restart gsmon-hash.service` after the install.
  - Add `installed_at`, `run_started_at` and `run_finished_at` to `status.json`.
  - A `drop_other` rise that overlaps a run raises `drop_other_during_update`, which alerts without latching.
  - Build `p_egress_live` from canonical JSON without handles, counters or version information.
- **Owner cost:** none at runtime. S1 grows slightly.

**B2. A taken-over service account can trigger a host-level close**
- **Weakness:** Seed 2d says one taken-over service must not be able to shut out the household. Two paths allow it:
  - **Subordinate UIDs.** `spm` owns UIDs 200000–265535 and has lingering on [V, `p1_host_prep.sh:55-62`]. `meta skuid "spm"` doesn't match those UIDs; `planC_rev4_audit_B_containment.md:34` already says so. Their traffic skips rule 2, gets the general loopback accept, and otherwise lands in `drop_other`.
  - **Permission checks.** `st` can create entries under its data root (mode `1770`) [V, `p4_sillytavern_stfront.sh:141-144`]. A new user folder with unlocked content folders gives `perm_checks_ok = false`, which latches a close. Creating a real user before re-running `st-lock-content.sh` does the same.
- **Attack path:** the `spm` services set `RestrictNamespaces=yes`, so the attacker plants a user unit instead. It runs outside that sandbox when the user manager restarts, opens a socket under a subordinate UID, and closes the front door at will.
- **Fix:**
  - **W-R13:** in rule 2, before the loopback accept, add `meta skuid 200000-265535 counter name "spm" goto drop_service`. Test that Postgres still works.
  - **W-R10:** split `p_perms`. Secret files and objects owned by root or `amdserveradmin` stay in P. Anything owned by `st` goes to a new bucket-S category that stops only `sillytavern`.
- **Owner cost:** one more check in the W6 window.

**B3. A service account can blind the whole daily hash run**
- **Weakness [V]:** W-R10 has root hash service-writable folders with only a "don't follow symlinks" rule. It sets no size cap, entry cap, timeout or privilege drop, and gives no rule for pipes or devices. W-R16 already has most of these protections on aiserver.
- **Attack path:** `st` makes a huge sparse `~/.bashrc`, or millions of files in a watched folder. `gsmon-hash` never finishes, so P and U go unchecked too. The only sign is `hashes_stale` after 30 hours. A symlinked parent folder such as `~/.config` also redirects root's reads.
- **Fix (W-R10):**
  - Hash P and U first and publish them. Then run each S category in its own process under that service's UID.
  - Open each path component with `O_NOFOLLOW | O_NONBLOCK`.
  - Cap each S category, for example at 1 MiB per file, 2,000 entries and 10 seconds.
  - Going over a cap yields a fixed marker digest, which mismatches and stops only that service.
- **Owner cost:** none.

**B4. The steward can't read `state.json` with the specified permissions**
- **Weakness [V]:** the folder is `gs-watch:gs-steward 0750` with no setgid bit. A file created by `gs-watch` gets group `gs-watch`, and `gs-watch` isn't stated to be in group `gs-steward`.
- **Failure:** the steward fails closed on every read. There are no updates, and **the front door never closes on a real trigger**.
- **Fix (contract §1.1, W-R15):** make the folder `2750`. State that `gs-watch` is not in group `gs-steward`. Add a check that `gs-steward` can read a freshly replaced file.
- **Owner cost:** none.

**B5. Planned changes trip the latch, and unlatching has no interface**
- **Weakness [V]:**
  - Once armed, W5, W6, WG and S2 all change P or U files. So does `llm-switch.sh`, which changes enablement links in `p_units`.
  - `systemctl restart egress-rules` lowers counters within the same boot.
  - W-R14 latches on "unexplained" rises, but nothing defines "explained".
  - A new status field sent before aiserver's validator knows it is `status_schema_invalid`, which also latches.
  - The unlatch command has no path, format or locking. Latches live in `data/`, which `gs-watch` owns, so a root edit there races the watcher. It also puts root inside a folder a taken-over cell controls.
- **Failure:** every approved deployment closes the front door. The owner learns to unlatch by reflex, which defeats the control.
- **Fix:** add Interface 4 to the contract:
  - **Hold:** an owner-only, root-owned hold file that expires, for example after 4 hours. While it is valid, hash, counter and schema triggers alert as `change_window` without latching, the update gate stays blocked, and no restarts are sent. The heat guard and Gatehouse alerts are unaffected.
  - **Unlatch:** root writes the latch IDs to a root-owned `control/` folder. `gs-watch` clears only those IDs, then re-evaluates.
  - Interface 3 offers to unlatch hash triggers the owner has just accepted.
  - State that unlatching lets the steward restart `stfront`.
  - Schema changes go to aiserver's validator first.
- **Owner cost:** one command before and one after each deployment.

**B6. Losing the egress table is only a soft alert, and may not show for a day**
- **Weakness [V]:**
  - `egress_rules_active == false` only alerts. It has no `front_door_reason`.
  - The live rules are hashed once a day.
  - `egress-rules` is a oneshot unit with `RemainAfterExit=yes`, so it stays "active" if something else removes the table.
  - The spec doesn't say what to report when the counters can't be read.
  - Every stack unit has `Requires=egress-rules`, so a `"restart"` also starts a unit on the "never allowed" list.
- **Failure:** the table is flushed by mistake. Counters read 0, everything looks green, and services run with no outbound block for up to a day.
- **Fix (W-R4, W-R5, W-R8, contract §1.3):**
  - Compute `p_egress_live` in the 5-minute status job.
  - `egress_rules_active` means the unit is active **and** the table and both hooks exist.
  - `false` is a host-level trigger with reason `live_rules_mismatch`.
  - Emit no `"restart"` while it is false.
  - Normalise `tailscaled_cg` as well as `update_cg`, since systemd fills both [V, `egress.nft:11-13`]. Allow each to hold only its expected cgroup or nothing. Otherwise a stopped `tailscaled` closes the front door.
- **Owner cost:** none.

### Should fix

**S1. Any local process may be able to silence ntfy** (treat as blocking for W3 if a test confirms it)
- **Weakness:** ntfy limits requests and failed logins per source address [E]. Loopback clients and everything arriving through `systemd-socket-proxyd` look like `127.0.0.1`. The spec also doesn't say what happens when a publish fails [V].
- **Attack path:** a compromised `osmon` sends bad tokens in a loop, and the watcher's own alerts get refused. A flood of Gatehouse `single` events could use up the same allowance.
- **Fix (W-R9, W-R18):**
  - Publish over a Unix socket that only `gs-watch` can open.
  - Mark an alert as sent only on HTTP 200, and queue and retry the rest.
  - Cap `GH-SINGLE` messages and send a count above the cap.
  - Add a W3 check: flood bad logins as `osmon`, then confirm an alert still arrives.
- **Owner cost:** one extra test.

**S2. The baseline refresh can save digests the owner never saw**
- **Weakness [V]:** `status` and `detail` are separate pulls, and a hash run can land between them.
- **Fix (contract §3.2):** use one saved `status` snapshot. Require `sha256(detail file)` to equal that snapshot's category digest, and write exactly those digests.
- **Owner cost:** none.

**S3. Hash coverage gaps**
- **User unit paths:** `s_*` omits `~/.local/share/systemd/user/`, `~/.config/systemd/user.control/` and `~/.config/environment.d/`. systemd reads all three [E], and `spm` has lingering, so a planted unit survives reboots unseen.
- **Entry types:** folder owner and mode aren't recorded, so a world-writable `/usr/local/sbin` goes unnoticed. Pipes, sockets and devices have no rule. Add `DIR` and `OTHER` entries.
- **AMDServer paths:** E8 says `/usr/local/lib*`, but the spec omits `/usr/local/libexec/`. Add `/etc/ld.so.conf.d/` (the project writes there, `p2_model_server.sh:50`), `/etc/ld.so.preload` and `/etc/logrotate.d/gs-*`.
- **aiserver:** add `/usr/local/lib/gatehouse/` to the self-watch, since `gs-watch` runs that code.
- **Owner cost:** a slightly longer first baseline review.

**S4. `"restart"` fires too easily**
- **Weakness [V]:** any state other than `"active"` triggers it. That includes `activating`, and units the owner stopped on purpose.
- **Fix (contract §1.3, rule 5):** require `failed` or `inactive` on two fresh pulls in a row, with no hold active.
- **Owner cost:** recovery comes up to 15 minutes later.

**S5. The heat guard can fail quietly**
- **Weakness [V]:** the spec doesn't say whether an unreadable sample resets the 60-second count. A guard stuck reading a hung GPU still shows as `active`.
- **Fix (W-R12):** a failed read must not reset the count. Add `last_sample_at` to `status.json` and alert when it is over 60 seconds old at status time. Set `Restart=always`.
- **Owner cost:** none.

**S6. Gatehouse loop error handling**
- **False tampering alert [V]:** `check_prefix` treats an iterator that ends early as tampering (`watcher_collector.py:122-138`). A network failure partway through paging would raise a false `copy_tampered`. The pager must raise its own transport error, and the daemon must catch it and retry later.
- **Blocked alerts [V]:** `check_liveness` delivers pending alerts first (lines 142-151). One record the sink can't format would block `watcher_stopped` indefinitely. The formatter must never raise on a validated record.
- **Restart loop [V]:** a damaged mirror alerts on every start. Add a restart limit.
- **Owner cost:** none.

**S7. Contained drops can hold back updates indefinitely**
- **Weakness [V]:** each `drop_service` rise alerts once per pull, and any open alert blocks the update. The spec doesn't say when such an alert closes. A tester's repeated link imports could cause up to 96 alerts a day and stop security updates.
- **Fix (W-R9, contract `update_gate`):** define counter alerts as events that close on the next pull without a rise. Send `drop_service` as a 4-hour summary, and don't let it hold the gate.
- **Owner cost:** decide whether contained drops may hold updates.

**S8. `python3 -sP` doesn't block `PYTHONPATH`**
- **Weakness [V]:** W-R1 says it does, but `gatehouse-watcher.service:15-16` relies on `PYTHONPATH` working with `-sP`.
- **Fix:** use `#!/usr/bin/python3 -IB`, and add the Gatehouse path in code (`/usr/local/lib/gatehouse/src`, not its parent).
- **Owner cost:** none.

**S9. aiserver ownership details**
- **Parent folder [V]:** `/var/lib/gs-watch/` has no stated owner. If `gs-watch` owns it, it can rename `baselines/` and substitute its own. Make it `root:gs-watch 0750`.
- **Self-watch process [E]:** a program started with `runuser` can be tampered with by other `osmon` processes. Fork and call `setresuid` without a new exec instead.
- **Owner cost:** none.

**S10. An idle week won't show the benign drops that matter**
- **Fix (W-R14):** before arming, the week must include one reboot, one `egress-rules` restart, one `tailscaled` restart, one `gs-update` run and one model switch.
- **Owner cost:** one quiet window.

**S11. Validation gaps**
- **Missing categories [V]:** the schema doesn't say a missing hash category is an error, so one could vanish silently. After W4, require the exact expected set.
- **Package names:** the pattern lacks `^`, which Fedora snapshot versions use [E]. Add it in W-R11 and contract §2.2.
- **Owner cost:** none.

### Notes

- **N1.** Differences from E8 to fold back or confirm: `detail` cap of 8 MiB (E8: 2 MB), and an armed `forward` counter closing the front door (E8: alert only).
- **N2.** Check `unreviewed` before checking `egress-rules`. Otherwise a refusal overwrites `last-run.json`.
- **N3.** Say how the owner clears a malformed `last-run.json`. Today it blocks updates with no exit.
- **N4.** Count kernel errors from kernel-sourced journal entries only, so a service can't fake them.
- **N5.** SELinux may block `systemd-socket-proxyd` on port 2586 until a boolean is set [E]. Check this at W3.
- **N6.** Expect churn in `.claude/settings.local.json` and `~/.local/bin/` [E]. Record it during discovery.
- **N7.** Set `Persistent=true` on daily timers. A fixed 04:00 check can be evaded by restoring files just beforehand, so consider a random delay.
- **N8.** Give `gh-tail` a time limit, because `output.jsonl` is never rotated.
- **N9.** `Match all` is harmless, but I believe sshd already limits a `Match` block to its included file [E]. Keep the W-C5 check.

## 4. What is already good enough

- **The `gh-watcher` group exception is sound; keep it.**
  - `output.jsonl` is created `0640` under `UMask=0027`, and `state.json` is `0600` [V].
  - The event logs belong to `gh-logs`, which `gsmon` doesn't join [V].
  - I expect no SELinux problem [E].
  - Its one side effect is the `/etc/group` change, which B5's hold covers.
- **`gsmon` confinement:** the forced command, exact allowlist, root-owned keys, no `sudo` and no outbound access.
- **`gh-tail`:** `TRUNCATED` and overlong lines both fail `parse_record`, so they raise `copy_tampered` as intended [V].
- **Text-leak prevention (E-D4):** numbers and fixed words, fixed error codes, and an owner-only `detail`.
- **Fail-closed steward reads and the blast-radius statement:** these match Seed 2f.
- **Latch and precedence model:** a clean pull can't reopen the front door, and `"stop"` beats `"restart"`.
- **Heat guard order:** trip file first, then stop. Standalone log rules with an unconditional final drop are also right.
- **Honest limits:** a taken-over root is stated as out of scope, and the pre-wipe gaps are listed with what closes them.
- **Deferring W9:** correct, and nothing else depends on it.

## 5. Suggested order

1. Fix B1, B4, B5, S2 and S4 in the contract, then send it to the steward chat.
2. Fix B2, B3, B6 and the remaining items in `SPEC.md`.
3. Run round 2 with a reviewer who has a shell, so the commit and file hashes are in its own output.
