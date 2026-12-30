# D6 review: Steward cell SPEC v0.2 and PLAN v0.1

## 1. Verdict: **Not ready**

The privilege design is sound. Three gaps break guarantees the spec itself makes, and each has a small fix. I recommend a v0.3, then a recheck of the changed sections only.

| # | Severity | Finding | Blocks |
|---|---|---|---|
| B1 | Blocking | A closed front door reopens on reboot, and the steward's own key can reopen it | S2, S4 |
| B2 | Blocking | Both `unreviewed` marks are written after the fact, so an interruption loses them | S1, S3 |
| B3 | Blocking | `restart spm-proxy` starts a contained or limit-reached `spm-engine` | S2, S4 |
| F1 | Should fix | `osmon` can probably lock aiserver out of AMDServer's SSH, blocking containment | S2 |
| F2 | Should fix | Containment depends on `pull_id` order and a readable `acted.json` | S4, contract |
| F3 | Should fix | Act timeouts and serialization can delay or kill containment | S4 |
| F4 | Should fix | Rerouting download output loses SSH-drop detection and may hide a failed download | S1 |
| F5 | Should fix | `restart_waiting` probably never covers this project's own services | S1 |
| F6 | Should fix | S1 has no interim way to clear the mark, and its rollback deletes it | S1 |
| F7 | Should fix | At the restart limit, a looping unit is never stopped | S4, contract |
| F8 | Should fix | Nobody is told when the steward itself fails | Contract |
| F9 | Should fix | Exit codes are incomplete | S1, S3 |
| F10 | Should fix | S2 deployment and rollback ordering | S2 |

## 2. Reviewed file hashes

**Not computed.** This session has no shell, so I could not run `sha256sum`, and I won't supply values I didn't compute. **Plan E rev 0.5 section 8 gap 2 is not met by this review.**

The session's starting snapshot showed a clean tree at short commit `dcddb38`, which I did not verify. The v0.3 recheck needs a reviewer session with a shell that runs this itself:

```
sha256sum cells/steward/SPEC.md cells/steward/PLAN.md && git rev-parse HEAD
```

## 3. Findings

### B1. Blocking: the front-door closure doesn't hold
- **Weakness:** `gs-stop-front` only stops the unit (ST-R7). `stfront.service` is enabled at boot (`p4_sillytavern_stfront.sh:283,318`). The ban on restarting it during a trigger exists only on aiserver (ST-R14) and ends when the state file returns to `none`.
- **Failure modes:**
  - A power cut or reboot reopens a possibly compromised castle until a later pull notices and the steward acts.
  - A taken-over `gs-steward` uses `restart-stfront` to reopen the door at any time.
  - A trigger clears by itself, such as a counter reset by a reboot. A `restart` request then reopens the door without the owner.
- **Change:**
  - `gs-stop-front` first writes a persistent root-owned mark, e.g. `/var/lib/gs-front/closed`, then stops the unit.
  - Add an `AssertPathExists=!` drop-in on `stfront.service`, in bucket P. This is the pattern E8 already uses for the heat guard.
  - `gs-svc restart stfront` refuses while the mark exists.
  - No `gsstew` wrapper can clear the mark; only the owner can.
  - Add checks for a reboot while closed and for a direct `restart-stfront` while closed.
- **Owner cost:** one deliberate step to reopen after a closure.

### B2. Blocking: update marks are lost if a run is interrupted
- **Weakness:** the castle mark is written only after `dnf` returns (ST-R9). The aiserver mark is written only after SSH returns (ST-R12).
- **Failure modes:**
  - AMDServer loses power or the script is killed mid-install. Packages have changed but there is no castle mark, and `last-result.json` still shows the previous run.
  - H2 hashes `/etc` during a normal install, before the mark exists. It sees unexplained bucket-U changes, raises a host-level trigger and closes the front door.
  - aiserver reboots, or systemd kills the steward at 4200 s. The download alone may take 3600 s. No local mark is written.
- **Change:**
  - **Castle:** write `/var/lib/gs-update/installing` before the offline install. If it exists at the next start, create `unreviewed` and refuse.
  - **Castle:** remove `installing` only after the final mark and result are safely on disk.
  - **Castle:** set `unreviewed` whenever the install step returns non-zero, even with `changed=0`, because package scripts may have run.
  - **aiserver:** write `update-inflight` before SSH. A leftover file becomes `unreviewed`.
  - **aiserver:** give the SSH call its own timeout, below the unit's.
  - **Contract:** H2 treats `installing` like `unreviewed` for update drift.
  - Add kill-mid-install and kill-steward tests.
- **Owner cost:** an occasional extra review after an interrupted run.

### B3. Blocking: unit dependencies bypass containment and the restart limit
- **Weakness:** `spm-proxy` has `Requires=spm-engine.service` (`p3_spm.sh:253`). The spec treats the two units as independent.
- **Failure modes:**
  - The engine is stopped for containment or at its limit, which also stops the proxy. The watcher then asks for a proxy restart, and systemd starts the engine too. That breaks ST-R15's "the unit stays stopped".
  - Restarting the engine also restarts a running proxy, outside the proxy's own count.
  - After an engine stop and restart, the proxy stays down and chat is broken.
- **Change:**
  - Document the coupling in ST-R6.
  - `gs-svc restart spm-proxy` refuses with a fixed word, e.g. `refused_dependency`, unless the engine is already active.
  - State whether an engine restart also counts against the proxy.
  - Add this pair to ST-C12. The current test uses only `llm-embed`, which has no such dependency.
- **Owner cost:** none in normal use.

### F1. Should fix: a local account can suppress containment
- **Weakness:** AMDServer's OpenSSH is recorded as 10.6p1. Since 9.8, `sshd` penalises source addresses by default (`PerSourcePenalties`). All aiserver accounts share one address.
- **Attack path:** a tricked agent as `osmon`, or the goldfish web cell, repeatedly fails authentication against port 22. AMDServer then refuses new connections from aiserver for up to about 10 minutes at a time. The front-door close, the watcher's pull and the owner's Titan login all fail.
- **Change:**
  - Check `sshd -T | grep -i persource`.
  - Add `PerSourcePenaltyExemptList <aiserver-addr>` to the global part of `25-gsstew.conf`.
  - Add a gap G6 for connection flooding (`MaxStartups`), closed by B1 step 2.
- **Owner cost:** none. Login is key-only and the firewall admits only aiserver on that port.

### F2. Should fix: containment shouldn't depend on deduplication state
- **Weakness:** once confirmed, `gs-stop-front` is re-sent only for a *newer* `pull_id` that shows `stfront_active == true`. Behaviour with a corrupt `acted.json` or `restarts.json` is undefined.
- **Failure mode:** the watcher is reinstalled and `pull_id` restarts at 1. Every later close looks old and is ignored.
- **Change:**
  - Send `gs-stop-front` once for every *different* `pull_id` while `close` is active, and on every `none` to `close` change. Repeating a stop is harmless.
  - Require a strictly newer `pull_id` only for restarts.
  - Unreadable local state blocks restarts but never blocks stops.
  - A restart timestamp in the future counts as inside the cooldown.
- **Owner cost:** none; a few extra SSH calls while the door is closed.

### F3. Should fix: act timing
- **Weakness:** the service limit is 180 s and each SSH call may take 120 s, so two slow actions exceed it. A proxy restart can wait 90 s in `ExecStartPre` alone, plus stop time.
- **Failure mode:** a `close` arriving during a slow restart waits behind `act.lock`. systemd probably doesn't replay a `PathChanged=` event that lands while the service is running, so the close may wait for the 5-minute timer.
- **Change:**
  - Order the work as front door, stops, then at most one restart per run.
  - Re-read the state file before each action and again before exit.
  - Set the service limit above the worst-case total.
  - Test a `close` arriving mid-restart.
- **Owner cost:** none.

### F4. Should fix: rerouted download output
- **Weakness:** E8 H1 uses `--pipe` so that a closed SSH session ends the download, and its checks require this. Sending that output to `logger` removes the link. If built as `systemd-run … | logger &`, `wait "$!"` may also report `logger`'s status instead of the download's.
- **Failure mode:** the steward disconnects but AMDServer carries on and installs unattended. Or a failed download proceeds to the install step.
- **Change:**
  - Let the transient unit log straight to the journal, so its exit code stays direct.
  - Then either add an explicit check that the caller is still connected before installing, or amend E8 to say the run continues.
  - Test an SSH drop and a forced download failure.
- **Owner cost:** none, or one E8 decision.

### F5. Should fix: `restart_waiting` may give false reassurance
- **Weakness:** as I recall, `dnf5 needs-restarting -s` considers only services whose unit files belong to an RPM. This project's units are hand-written in `/etc/systemd/system/`. I'm also unsure that `-s` returns 1 when it finds something. dnf5 uses exit 1 for ordinary errors too, so the `rc > 1` branch may never run.
- **Failure mode:** an update replaces Node.js, Python or TLS libraries. SillyTavern and SPM keep running the old code while the status says `false`.
- **Change:**
  - Add a direct check for the stack units, such as counting processes that still map deleted files under `/usr`. Emit only the true/false result.
  - Prove it with a known-positive test before freezing Interface 2.
- **Owner cost:** none. Open Decision 4 relies on this value being right.

### F6. Should fix: S1's mark has no interim owner path
- **Weakness:** S1 can ship before watcher W4 provides the baseline refresh, so the first hand-run update blocks all later ones with no defined way to clear it. S1's rollback deletes `/var/lib/gs-update/`, including a real mark. It also restores the unguarded script, which `gsstew` could still run if S2 is live.
- **Change:**
  - Define an interim owner-only clearing step, recorded in `AGENT.md`.
  - Rollback preserves a real mark, and refuses while `/etc/sudoers.d/gsstew` exists.
  - The synthetic-mark test first confirms that no real mark is present.
- **Owner cost:** one manual clear per update until W4.

### F7. Should fix: a crash loop is never stopped
- **Weakness:** the units use `Restart=on-failure` with `RestartSec=5` (`stfront` uses 3), and none sets a start limit. systemd's default of 5 starts in 10 s is therefore not reached. At its own limit, the steward only declines to restart.
- **Failure mode:** a broken unit loops indefinitely, although seed 2d says it stays stopped.
- **Change:** settle in the contract who sends the stop at the limit; I recommend the steward. Consider `StartLimitIntervalSec=` on the units as a separate change.
- **Owner cost:** a persistently failing service stays down until the owner acts, as already intended.

### F8. Should fix: steward failures are silent
- **Weakness:** skip reasons and SSH failures go only to the steward's local log.
- **Failure mode:** the timer dies and updates stop for months, or a close fails repeatedly, with no specific alert.
- **Change:** add two watcher alerts to the contract: no `gs-update` result for more than 8 days, and `stfront` still active one pull after `close`.
- **Owner cost:** two more alert types.

### F9. Should fix: exit codes are incomplete
- **Weakness:** ST-R12 fails closed on an "unexpected exit code", but codes for `ok`, `no_updates`, `install_failed`, `download_failed` and `cgroup_not_empty` are never defined. `refused_no_egress` uses `1`, the same as a generic script failure.
- **Change:** add one table pairing each result word with a unique exit code. Any mismatch sets the local mark.
- **Owner cost:** none.

### F10. Should fix: S2 deployment safety
- **Weakness and failure modes:**
  - A bad `sudoers.d` file can break the owner's `sudo`.
  - A bad `sshd` drop-in can stop new logins.
  - Restoring S2's saved `egress.nft` after W6 would silently remove W6's drop counters.
- **Change:**
  - Run `visudo -cf` on a temporary copy before installing it.
  - Run `sshd -t` before any reload.
  - Rollback refuses to restore `egress.nft` if the live file is not S2's version.
  - Remove the `gsstew` user only after the rules stop naming it.
- **Owner cost:** none.

### Notes

| # | Note | Suggested change |
|---|---|---|
| N1 | ST-C1 expects an expanded path, but `sshd -T` should print the literal `%u` | Expect `/etc/ssh/authorized_keys/%u` |
| N2 | A FIFO in place of the state file would hang the reader | Add `O_NONBLOCK` and `O_CLOEXEC` to ST-R13 |
| N3 | Until B1 step 2, a taken-over steward can reach the whole LAN | Add `IPAddressDeny=any` and `IPAddressAllow=<AMDServer>` in an untracked drop-in |
| N4 | All 13 touchless keys go live at S3, long before S4 uses 12 of them | Install only `update` at S3; costs one more Titan window |
| N5 | The source of the "verified" host key isn't stated | Read it at AMDServer's console, never from `osmon`'s `known_hosts` |
| N6 | `sudoers` run-as isn't pinned | Use `(root) NOPASSWD: NOSETENV:` |
| N7 | E8 puts `/etc/ssh/` in bucket U, while the spec puts `25-gsstew.conf` in P | Send the E8 edit to the royal chat |

### Open owner decisions
I agree with all five recommendations, with two conditions:
- **Decision 1 (unit list)** needs B1 and B3 fixed first.
- **Decision 4 (no automatic restarts)** needs F5 fixed first.

### Additions to the contract checklist
- The `installing` mark (B2).
- `pull_id` reset behaviour (F2).
- Who stops a unit at its limit (F7).
- The two new alerts (F8).
- The exit-code table (F9).

## 4. Verified vs. inferred

**Verified by reading repo files:**
- `stfront` is enabled at boot.
- `spm-proxy` requires `spm-engine`, and has up to 90 s of pre-start waits.
- Restart settings are as quoted, with no start limits in the stack's unit definitions.
- E8 requires that closing SSH ends a download.
- `gs-update`'s current behaviour and the order of rules in `egress.nft`.
- E8's bucket assignments.
- The order of marks, timeouts and rollback steps in the spec and plan.
- OpenSSH 10.6p1 on AMDServer, as recorded in the B1a plan.

**Inferred from experience, to be confirmed on the machine:**
- `PerSourcePenalties` defaults and their effect here (F1).
- `PathChanged=` behaviour while the service runs (F3).
- Bash `wait` on a background pipeline (F4).
- dnf5 `needs-restarting` scope and exit codes (F5).
- `sshd -T` printing `%u` (N1).

**Not checked:** anything live on either machine, man pages, web documentation, or the playbook. File access was limited to this worktree.

## 5. What is already solid

Leave these as they are:
- **The privilege chain:** one key per job, `restrict` plus a forced command, a fixed dispatcher, exact `sudoers` lines and root-owned wrappers. No client input reaches a command.
- **SSH isolation:** a separate drop-in, a root-owned `authorized_keys`, and forwarding, PTY and user RC all off.
- **Network block:** `gsstew` is denied all new outbound and loopback traffic, while SSH replies still work.
- **State file handling:** the neutral setgid folder, `O_NOFOLLOW`, `fstat` checks, size cap, strict schema and freshness window.
- **Numbers-only output:** one bounded line, raw `dnf` output kept in the journal, and stderr discarded.
- **Restart accounting:** the steward keeps its own count and records it before acting.
- **Split locks:** an update in progress doesn't block a stop.
- **Scope limits:** no ntfy token, no reboots, protected units refused, and Postgres left out.
- **Accepted gaps G1–G5:** stated honestly, each with a closing step.
