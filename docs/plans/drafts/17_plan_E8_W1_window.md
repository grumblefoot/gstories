# W1 window on AMDServer (draft 0.2)

Draft 0.2, 2026-12-31, by the royal chat. 0.1 was reviewed by Gemini (`docs/audits/w1_window_0.1_review_gemini.md`,
LGTM with changes; all five findings applied, map in section 9). **Nothing here runs without the owner's go.** Installs the watcher's
W1 (numbers-only status writer and `gsmon` login, W1.1 + W1.2 + W1.3 + W1.4 + W1.4.1) on AMDServer in one owner
Titan window. It follows the W1 + S1 window (`16_plan_E8_W1_S1_window.md` 0.2, run 2026-12-31): S1 went live
there and W1 was rolled back because it misread `spm-postgres` (`amdserver/AGENT.md`, 2026-12-31). This runbook
reuses that one's W1 part, with the fixes and lessons since.

What changed since the first try:
- **W1.4 / W1.4.1:** `spm-postgres` is read from its cgroup (`cgroup.events`), not through `spm`'s user manager;
  `check` now has a 31st line, `spm-postgres is active while spm exists and lingers`, and prints `[SKIP]` instead of
  passing silently.
- **Rehearsed on the real shape:** the Proving Ground's castle now holds the v0.1 stack with a lingering Quadlet
  `spm-postgres` (job 4); the W1.4.1 rehearsal passed there (`nobility/proving_ground/HANDOFF.md`, 2026-12-31:
  31/31, the three `spm-postgres` states, `pg_isready` twice, `cancel` and `rollback`, 0 denials).
- **Lessons** (`nobility_seed.md` section 6, fourth batch): hash root copies with `sudo sh -c`; diagnose with
  `systemd-run --collect` from the service's context; redact the LAN address as output arrives.

## 1. Before it starts

| # | Precondition | Who |
|---|---|---|
| P0 | The W1.4.1 rehearsal record is merged into `main`, and the files it rehearsed match section 2 | royal chat, owner |
| P1 | The files on `main` match section 2 (owner's own `sha256sum -c`) | owner |
| P2 | This runbook reviewed (Gemini, the royal chat wrote it) and the owner's go | owner |
| P3 | A quiet time the owner picks. Nothing restarts the v0.1 stack; `sshd` and `journald` reload once | owner |
| P4 | The Titan with the owner, for each SSH connection, and at the key from the start of B | owner |
| P5 | aiserver's LAN address known to the royal chat at run time (W1's `AISERVER_IP`); never written to git | royal chat |

Not in this window: W2 (aiserver's pull job, root route right after, section 6); S1's network checks (section 5);
W3 alerts.

## 2. What gets installed (hashes on `main`)

| File | SHA-256 | Goes to |
|---|---|---|
| `nobility/watcher/w1/w1_build.sh` | `30fd9b30e9b0a85ccddcef38ac2a63aa13941b5b8b53517f3f9ccc81e1b0f7b9` | `/root/run/w1/`, then `/root/w1_build.sh` (it copies itself, replacing the first try's copy) |
| `nobility/watcher/w1/gsmon-status` | `e383b5d630e34732cf0eb9375647214b0559b03664cfa26186ce4ee73c456338` | `/usr/local/sbin/gsmon-status` |
| `nobility/watcher/w1/gsmon-dump` | `1336fc699bb4ef4a715f71255fc5a7c04b33e020487b622d7a0419510a1b0978` | `/usr/local/bin/gsmon-dump` |
| `nobility/watcher/w1/gsmon-status.service` | `32d31455bea6e5fe3e0b0b7b3d727795125cc22a6af04e968e13173d72c32339` | `/etc/systemd/system/` |
| `nobility/watcher/w1/gsmon-status.timer` | `bdde469d4d7be8a4ce97a8d4abe65235defe08db3630b7861f709636f2889e79` | `/etc/systemd/system/` |
| `nobility/watcher/w1/50-gs-caps.conf` | `99390e7f5666862e897845f789e2b95b85d87ec6a32b4b26430297a494790e82` | `/etc/systemd/journald.conf.d/` |
| `nobility/watcher/w1/gs-app-logs.logrotate` | `11676f5d0790f1c9acb49c0e722db85e15fa6e84f28bbecf254c58bfca1779a2` | `/etc/logrotate.d/gs-app-logs` |

W1 also writes `/etc/ssh/sshd_config.d/20-gsmon.conf` (`AllowUsers gsmon@<aiserver LAN address>`, `Match User
gsmon`), an empty `/etc/ssh/authorized_keys/gsmon` (W2's key comes later), `/var/lib/gsmon/`, and changes
`gsmon`'s shell to `gsmon-dump` (`W1_NOTES.md` section 1).

**Left from the first try** (`amdserver/AGENT.md`, 2026-12-31): `/root/w1_build.sh` (the old `25eabe13…`, replaced
by `apply`), `/root/w1-backup/` (its `.absent` markers record the pre-W1 state, which the rollback restored, so
they still hold), `/var/lib/gsmon/` (a stale `status.json`, rewritten by `apply`'s first run), and
`/root/run/w1s1/` (kept for S1's rollback; this window doesn't touch it).

## 3. Access and staging

- Every connection is `ssh amdserver` (Titan key); each new connection needs the owner's touch. The royal chat
  keeps one connection open for the window and opens a **second, fresh** one (`ssh -S none -o ControlMaster=no
  amdserver true`) before W1's `cancel`.
- **aiserver's LAN address never appears in a typed command or a transcript.** The royal chat reads it at run time
  into a shell variable from a scratch file (`ip -4 route get <AMDServer address>`, checked against `SSH_CLIENT` on
  AMDServer), and only `apply` takes it: `check` and `cancel` read the copy `apply` saves in
  `/root/w1-backup/aiserver_ip` (`w1_build.sh` lines 338–341). Every window command runs with `set -o pipefail`
  and `2>&1 | sed 's/<address>/<aiserver-lan>/g'`, so failures on stderr are redacted too and a failing exit code
  isn't hidden by the pipe.
- **Stage:** `scp` the seven files into `/home/amdserveradmin/staging-w1/` (full paths; `~` under `sudo` is root's).
- **Copy to root, then hash the copies:**
  1. `sudo install -d -o root -g root -m 0700 /root/run/w1`
  2. `sudo install -o root -g root -m 0700 /home/amdserveradmin/staging-w1/<file> /root/run/w1/<file>` for each.
  3. `sudo sh -c 'cd /root/run/w1 && sha256sum w1_build.sh gsmon-status gsmon-dump gsmon-status.service
     gsmon-status.timer 50-gs-caps.conf gs-app-logs.logrotate'`: seven lines, checked against section 2 **by the
     owner**, from the royal chat's terminal output, before anything runs.

## 4. Steps

### A. Look first (nothing changes)

1. Note the wall-clock time (`date +%T`) as the window's start, for the denial checks in B4.
2. `getenforce` (`Enforcing`); `sudo sshd -T | grep -i ^allowusers` (`amdserveradmin` only); `systemctl --failed`
   (none); `systemctl is-active egress-rules tailscaled llm-chat@hauhau llm-embed sillytavern stfront spm-engine
   spm-proxy` (all active).
3. `spm-postgres`, both ways: `cat /sys/fs/cgroup/user.slice/user-$(id -u spm).slice/user@$(id -u spm).service/app.slice/spm-postgres.service/cgroup.events`
   (`populated 1`, what W1 will read) and the `pg_isready` command from B4 (accepting connections).
4. S1 is as it was left: `sudo sha256sum /usr/local/sbin/gs-update` is `72187d3e…`; `/var/lib/gs-update/` holds no
   `unreviewed` or `installing`.
5. W1 is absent: no `/etc/ssh/sshd_config.d/20-gsmon.conf`, no `gsmon-status` unit, `gsmon`'s shell is `nologin`;
   `sudo ls /root/w1-backup/` shows the eight `.absent` markers, and `sudo cat /root/w1-backup/gsmon.shell` reads
   `/sbin/nologin` (`apply` keeps this file, so it must hold the pre-W1 shell).
7. `spm` still lingers: `test -f /var/lib/systemd/linger/spm` (a lost linger would show as `[SKIP]` in B2; catch it
   here, before the timer starts).
6. `chronyc tracking` (keep the numbers for B4).

### B. W1 (the dead-man's switch gives 10 minutes from `apply` to `cancel`)

Have every command for B2–B5 ready before B1.

1. `sudo AISERVER_IP="$IP" bash /root/run/w1/w1_build.sh apply` (`$IP` from the scratch file, section 3): arms `w1-deadman.timer`
   (10 min), installs, checks `sshd -t`, reloads `sshd` and `journald`, starts the status writer once.
2. `sudo bash /root/w1_build.sh check` (the saved address): expect **31/31**, including `[PASS] spm-postgres is
   active while spm exists and lingers`. **Any `[SKIP]` line rolls W1 back** (B6); investigate it afterwards, off
   the timer (lost linger on AMDServer is itself a fault, watcher W1.4.1).
3. **Fresh login** (owner touch): `ssh -S none -o ControlMaster=no amdserver true` succeeds.
4. **Window only** (what `check` doesn't cover):
   - **Denials:** `sudo ausearch --input-logs -m avc,user_avc -ts <A1 time>`: `<no matches>` after `gsmon-status`
     ran; then `sudo systemctl start logrotate.service` and the same check.
   - **Status contents:** read `/var/lib/gsmon/status.json` and check: `tailscale.online == true`; `units` shows
     `spm-postgres` and every stack unit `active`, including `llm-chat`; `gpus` and `cpu` report `sensors_ok:
     true`, and **record their sensor labels** (missed in the first try); `time_sync` is `synced: true` with a
     small `offset_ms` (an upper bound; compare with A6).
   - **`pg_isready`, twice, about 30 seconds apart** (the Proving Ground's exact command):
     `sudo -u spm -H bash -c 'cd /var/lib/spm && HOME=/var/lib/spm XDG_RUNTIME_DIR="/run/user/$(id -u)" podman exec spm-postgres pg_isready -U spm_user -d spm'`:
     `accepting connections` both times (W1's `spm-postgres` field means "has processes", not "healthy";
     `SPEC.md` W-R4).
   - **Which failures roll back (B6), decided now, not in the window:**
     - any SELinux denial;
     - any `[SKIP]` or `[FAIL]` line in `check`;
     - `tailscale.online == false` while `tailscale status` shows the node online;
     - a stack unit or `spm-postgres` misreported;
     - `pg_isready` failing either time (Postgres not ready while W1 reports it `active` is exactly the case the
       field can't see; investigate `spm-postgres` off the timer).
   - **Which keep W1** (record, send to the watcher as a follow-up): `sensors_ok: false` or an odd sensor label
     while `amdgpu` and the stack run normally; a `time_sync` offset that is merely imprecise. These are
     telemetry quality, not safety.
   - **Diagnosing in the window:** probe from the service's own context with `systemd-run --collect --wait --pipe`
     (never `sudo -u` alone), so nothing is left behind; check `systemctl --failed` before leaving.
5. `sudo bash /root/w1_build.sh cancel` (the saved address): re-runs `check` and cancels the switch only if all pass.
   Then confirm: `systemctl is-active w1-deadman.timer` reads `inactive`; `journalctl -u w1-deadman.service` shows no
   entries; `20-gsmon.conf` exists; `gsmon-status.timer` is `active`.
6. If anything in B2–B4 calls for it: let the switch roll W1 back (or run `sudo bash /root/w1_build.sh rollback`),
   confirm `sshd -t`, `AllowUsers amdserveradmin` and a fresh login, and report to the watcher.

### C. After

1. Record W1 in `amdserver/AGENT.md` (live and repo mirror, identical) and an expression record, with the hashes,
   the check results and the timings, the LAN address redacted.
2. Record W1's discovery items in the watcher's `SPEC.md` section 9, numbers only: GPU and CPU sensor labels,
   `status.json` size, `llm-chat@` discovery, the `nft -j` set format, kernel error counts on this boot, `amdgpu`
   message strings, `logrotate` denials (`W1_NOTES.md` section 4).
3. Remove the staging folder: `rm -rf /home/amdserveradmin/staging-w1/`. Keep `/root/run/w1/` (and `/root/run/w1s1/`).
4. The Proving Ground re-applies W1.4.1 on its castle and saves it, so the castle matches AMDServer again.
5. Leave the session (`ssh -O exit amdserver`); the next connection needs a touch again.

## 5. Still to come: S1's network checks

S1 checks 3 and 7–11 (download mode, `REFUSED_EGRESS_INACTIVE`, SSH drop mid-download, the deleted-file mapping, a
live `gs-update`, refresh with `gsmon-status` present) run in a later short window, after W2, when the watcher is
pulling and can see the result. They must all pass before S2 deploys `gsstew`'s sudoers rule (window runbook 0.2,
section 5).

## 6. Right after: W2 on aiserver

W2 (`nobility/watcher/w2/`, merged) installs through aiserver's root route, then its public key goes into
`/etc/ssh/authorized_keys/gsmon` on AMDServer (a short Titan step), and the live check "`gsmon` is refused from any
other address" runs then (`W1_NOTES.md` section 2). Its staging and hashes come with it, in its own short runbook.

**Open point for G1:** W1 lets `gsmon` in from aiserver's **LAN** address. G1 moves admin access to the tailnet; if
aiserver's pulls move too, `20-gsmon.conf` needs the tailnet address (a W1 follow-up, not now).

## 7. Review

Root, SSH and AMDServer: one review (plan D); the royal chat wrote this, so the reviewer is not Claude: a Gemini
round. Then the owner's go and a time.

## 8. Timing

About 30 minutes: A 5, staging 5, B 10 (inside the switch), C 10. The household can keep chatting; the v0.1 stack
isn't touched.

## 9. Gemini round 1 (on 0.1): where each finding is handled

| # | Severity | Finding | Where in 0.2 |
|---|---|---|---|
| 1 | Should-fix | `[SKIP]`, `pg_isready` failure and `sensors_ok: false` ambiguous under the timer | B2 (any `[SKIP]` rolls back); B4 "roll back" and "keep" lists |
| 2 | Should-fix | Literal address in typed commands; `sed` misses stderr and hides exit codes | Section 3 (address from a scratch file, only `apply` takes it; `pipefail`, `2>&1`); B1, B2, B5 |
| 3 | Should-fix | Stale `C`/`C4` references from 0.2 | P4, A1, A3, A6 |
| 4 | Note | Check linger and `gsmon.shell` before the timer | A5, A7 |
| 5 | Note | The reviewer couldn't hash files | Covered by P1 and section 3 step 3 (owner's checks), as the reviewer says |
