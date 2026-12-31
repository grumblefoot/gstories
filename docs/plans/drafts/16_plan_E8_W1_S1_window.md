# W1 + S1 window on AMDServer (draft 0.2)

Draft 0.2, 2026-12-31, by the royal chat. 0.1 was reviewed by Gemini (`docs/audits/w1_s1_window_0.1_review_gemini.md`,
LGTM with changes; all eight findings applied, map in section 9). **Nothing here runs without the owner's go.**
Installs two reviewed, rehearsed cells on AMDServer in one owner Titan window:

- **S1:** the steward's guarded `gs-update` (`amdserver/e8/s1_gs_update_deploy.sh` + `amdserver/e8/h1/gs-update`).
- **W1:** the watcher's numbers-only status writer and `gsmon` login (`nobility/watcher/w1/`, W1.1 + W1.2 + W1.3).

Both passed the Proving Ground on 2026-12-31 (Fedora 45, SELinux enforcing): S1 in job 2, W1.3 in the re-run
(30/30, `cancel` and `rollback` OK, 0 denials). The Proving Ground had no GPUs, no model server, no live v0.1
stack and no `tailscale`; the checks marked **(window only)** below cover what it couldn't.

## 1. Before it starts

| # | Precondition | Who |
|---|---|---|
| P0 | The Proving Ground's W1.3 pass is merged into `main` (`nobility/proving_ground/HANDOFF.md`, 2026-12-31 "W1.3 rehearsal re-run: PASS"), and the files it rehearsed match section 2 | royal chat, owner |
| P1 | The files on `main` match the hashes in section 2 (owner's own `sha256sum -c`) | owner |
| P2 | This runbook reviewed (done, section 9) and the owner's go | owner |
| P3 | A quiet time the owner picks. Nothing restarts the v0.1 stack; `sshd` and `journald` reload once | owner |
| P4 | The Titan with the owner, for each SSH connection (section 3) | owner |
| P5 | aiserver's LAN address known to the royal chat at run time (W1's `AISERVER_IP`); never written to git | royal chat |

Not in this window: W2 (aiserver's pull job, root route right after, section 6), the S1 checks that
download, install or need a deliberate failure (section 5), W3 alerts.

## 2. What gets installed (hashes on `main`)

| File | SHA-256 | Goes to |
|---|---|---|
| `amdserver/e8/s1_gs_update_deploy.sh` | `e195befb427ed143b38c4ac1ca8c8932a03cd24d97edbea4d96cb7dab1a989de` | `/root/run/w1s1/` (runs and stays there, for a later S1 rollback) |
| `amdserver/e8/h1/gs-update` | `72187d3e1571259bf205c5f63b9c9b34db6f8d252e9e81d0f4e0397b209df7f2` | `/root/run/w1s1/h1/`, then `/usr/local/sbin/gs-update` |
| `nobility/watcher/w1/w1_build.sh` | `25eabe13fd290b258c2fb1f91f4b9609d338ce8f7c46368c741c7f8d42a8adaf` | `/root/run/w1s1/`, then `/root/w1_build.sh` (it copies itself) |
| `nobility/watcher/w1/gsmon-status` | `9ed20f53ac50ca9a79b9c3bed888787b403f35d2f5a272acbd2ecdcc234a866e` | `/usr/local/sbin/gsmon-status` |
| `nobility/watcher/w1/gsmon-dump` | `1336fc699bb4ef4a715f71255fc5a7c04b33e020487b622d7a0419510a1b0978` | `/usr/local/bin/gsmon-dump` |
| `nobility/watcher/w1/gsmon-status.service` | `32d31455bea6e5fe3e0b0b7b3d727795125cc22a6af04e968e13173d72c32339` | `/etc/systemd/system/` |
| `nobility/watcher/w1/gsmon-status.timer` | `bdde469d4d7be8a4ce97a8d4abe65235defe08db3630b7861f709636f2889e79` | `/etc/systemd/system/` |
| `nobility/watcher/w1/50-gs-caps.conf` | `99390e7f5666862e897845f789e2b95b85d87ec6a32b4b26430297a494790e82` | `/etc/systemd/journald.conf.d/` |
| `nobility/watcher/w1/gs-app-logs.logrotate` | `11676f5d0790f1c9acb49c0e722db85e15fa6e84f28bbecf254c58bfca1779a2` | `/etc/logrotate.d/gs-app-logs` |

W1 also writes `/etc/ssh/sshd_config.d/20-gsmon.conf` (`AllowUsers gsmon@<aiserver LAN address>`,
`Match User gsmon`), an empty `/etc/ssh/authorized_keys/gsmon` (W2's key comes later), `/var/lib/gsmon/`,
and changes `gsmon`'s shell to `gsmon-dump` (`W1_NOTES.md` section 1).

## 3. Access and staging

- Every connection is `ssh amdserver` (Titan key, `IdentitiesOnly`); each new connection needs the owner's
  touch. The royal chat keeps one connection open for the window and opens a **second, fresh** one
  (`ssh -S none amdserver true`) to prove W1 didn't lock the admin out, before W1's `cancel`.
- **Stage:** the royal chat copies the nine files with `scp` into `/home/amdserveradmin/staging-w1s1/`
  (`h1/gs-update` under `h1/`, as `s1_gs_update_deploy.sh` expects). Use full paths: `~` under `sudo` is root's.
- **Copy to root, then hash the copies** (the G1 0.4 lesson: `amdserveradmin` can write `staging-w1s1/`):
  1. `sudo install -d -o root -g root -m 0700 /root/run /root/run/w1s1 /root/run/w1s1/h1`
  2. `sudo install -o root -g root -m 0700 /home/amdserveradmin/staging-w1s1/<file> /root/run/w1s1/<file>`
     for each file (and `h1/gs-update` into `/root/run/w1s1/h1/`).
  3. `sudo sh -c 'cd /root/run/w1s1 && sha256sum s1_gs_update_deploy.sh h1/gs-update w1_build.sh gsmon-status gsmon-dump gsmon-status.service gsmon-status.timer 50-gs-caps.conf gs-app-logs.logrotate'`
     (nine lines; a bare `sudo sha256sum /root/run/w1s1/*` expands the glob as the caller, who can't read
     the folder, and hashes nothing; found in the 2026-12-31 window), checked against section 2 **by the
     owner**, from the royal chat's terminal output, before anything runs.

## 4. Steps

### A. Look first (nothing changes)

1. Note the wall-clock time (`date +%T`) as the window's start, for the denial checks in C4.
2. `getenforce` (expect `Enforcing`), `rpm -q openssh-server chrony`, `systemctl is-active egress-rules
   tailscaled spm-postgres` and the six stack units, `sudo sshd -T | grep -i ^allowusers`.
3. Current `/usr/local/sbin/gs-update` hash: expect `b2f1c494…` (the 2026-12-29 weak-deps fix,
   `amdserver/AGENT.md`). If it differs, stop and find out why.
4. No real update marks: `/var/lib/gs-update/unreviewed` and `installing` absent (S1 check 1).
5. `grep -n '^rtcsync' /etc/chrony.conf` (W1.3 needs it, **window only**); `chronyc tracking` (keep the
   numbers for C4).

### B. S1 (about 10 minutes)

1. `sudo bash /root/run/w1s1/s1_gs_update_deploy.sh apply`: backs up the old `gs-update` to
   `/root/s1-backup/` and installs S1's.
2. `sudo bash /root/run/w1s1/s1_gs_update_deploy.sh check`: owner, mode, syntax, SHA-256, `REFUSED_ARGS`.
3. The castle-side checks that touch no network (`nobility/steward/PLAN.md` S1 checks). **`gs-update` only
   ever runs here with a refusal guaranteed** (a held lock or a synthetic mark), because without one it
   goes on to `egress-rules` and a real download: it tightens the lock to `0600` and checks the marks
   before any network step (`gs-update` lines 790–815).
   - **2 + 5 together:** create a synthetic `unreviewed` file, and leave a pre-existing `0644`
     `/run/gs-update.lock`; run `sudo /usr/local/sbin/gs-update`: exit `76`, the lock is now `0600`,
     nothing downloaded. Repeat with `unreviewed` as a symlink: exit `76`.
   - **4:** hold the lock from a second shell (`flock` on `/run/gs-update.lock`) and run `gs-update`:
     exit `75`; the owner's clearing command also refuses (exit `75`) and removes nothing.
   - **6:** a synthetic leftover `installing` (file, then symlink), with and without `unreviewed`: exit `76`.
   - **Offline `needs-restarting`** (S1 check 2's second half): `sudo dnf -C --repo=fedora --repo=updates
     needs-restarting` runs from the cache without network.
   - Remove every synthetic mark and confirm `/var/lib/gs-update/` holds no `unreviewed` or `installing`.
4. If any check fails: remove any synthetic marks first (S1's rollback deliberately keeps them), then
   `sudo bash /root/run/w1s1/s1_gs_update_deploy.sh rollback`, confirm `/var/lib/gs-update/` is clean, stop
   the window (W1 doesn't start), and report the finding to the steward chat.

### C. W1 (the dead-man's switch gives 10 minutes from `apply` to `cancel`)

Have every command for C2–C6 ready before C1.

1. `sudo AISERVER_IP=<aiserver LAN address> bash /root/run/w1s1/w1_build.sh apply`: arms `w1-deadman.timer`
   (10 min), installs, checks `sshd -t`, reloads `sshd` and `journald`, starts the status writer once.
2. `sudo AISERVER_IP=<…> bash /root/w1_build.sh check`: expect **30/30**.
3. **Fresh login** (owner touch): `ssh -S none amdserver true` succeeds.
4. **Window only** (`check` doesn't cover these: it validates only the schema, freshness and the egress flag):
   - **Denials:** `sudo ausearch --input-logs -m avc -ts <A1 time>`: `<no matches>` after `gsmon-status` ran
     (which includes its `tailscale` call); then `sudo systemctl start logrotate.service` and the same check.
   - **Status contents:** read `/var/lib/gsmon/status.json` (numbers and fixed words only, about 2.5 KB) and
     check: `tailscale.online == true`; `units` shows `spm-postgres` and the six stack units `active`,
     including `llm-chat`; `gpus` and `cpu` report `sensors_ok: true`; `time_sync` is `synced: true` with a
     small `offset_ms`, compared with A5's `chronyc tracking` (`offset_ms` is an upper bound, so it can read
     a few ms higher).
   - **Which failures roll back:** a denial, `tailscale.online == false` while `tailscale status` shows the
     node online, or a stack unit misreported → roll back (C6). A sensor label or `time_sync` that is merely
     imprecise → keep W1, record it, and send it to the watcher as a follow-up.
5. `sudo AISERVER_IP=<…> bash /root/w1_build.sh cancel`: re-runs `check` and cancels the switch only if all
   pass. Then confirm: `systemctl is-active w1-deadman.timer` reads `inactive`; `journalctl -u
   w1-deadman.service` shows no entries; `/etc/ssh/sshd_config.d/20-gsmon.conf` exists;
   `gsmon-status.timer` is `active`.
6. If anything in C2–C4 calls for it: let the switch roll W1 back (or run `sudo bash /root/w1_build.sh
   rollback`), confirm `sshd -t` and a fresh login, then decide with the owner whether S1 stays (it's
   independent of W1).

### D. After

1. Record both in `amdserver/AGENT.md` (live and repo mirror) and an expression record, with the hashes,
   the check results and the timings. **Redact aiserver's LAN address**: `w1_build.sh` prints it in its
   `check` lines; never paste that output into git as is.
2. Record W1's discovery items (`W1_NOTES.md` section 4: `openssh-server` version, `status.json` size, GPU
   and CPU sensor labels, `llm-chat@` discovery, the `nft -j` set format, kernel error counts on this boot,
   `amdgpu` message strings, `logrotate` AVCs) in the watcher's `SPEC.md` section 9, numbers only.
3. Remove the staging folder: `rm -rf /home/amdserveradmin/staging-w1s1/`. Keep `/root/run/w1s1/` (S1's
   rollback runs from `/root/run/w1s1/s1_gs_update_deploy.sh`; the steward updates `PLAN.md`'s
   `/root/s1_gs_update_deploy.sh` path to match).
4. Mark both on the Proving Ground's "Castle contents" list as live.
5. Leave the session; the next connection needs a touch again.

## 5. Not in this window: S1's network checks

S1 checks **3** (download mode), **7** (`REFUSED_EGRESS_INACTIVE`), **8** (SSH drop mid-download), **9** (the
deleted-file mapping), **10** (a live `gs-update` in a quiet window, which may install packages) and **11**
(refresh with `gsmon-status` present) download, install or need a deliberate failure. They run in a separate
short window after W2, when the watcher is pulling and can see the result. Deferring them is safe now because
only root can run `gs-update`. **They must all pass before S2 deploys `gsstew`'s sudoers rule,** so
`gs-update` is never exposed to a non-root caller with untested download, disconnect or egress-refusal paths.

## 6. Right after: W2 on aiserver

W2 (`nobility/watcher/w2/`, merged) installs through aiserver's root route, then its public key goes into
`/etc/ssh/authorized_keys/gsmon` on AMDServer (a short Titan step), and the live check "`gsmon` is refused
from any other address" runs then (`W1_NOTES.md` section 2). Its own staging and hashes come with it.

**Open point for G1:** W1 lets `gsmon` in from aiserver's **LAN** address. G1 moves admin access to the
tailnet; if aiserver's pulls move too, `20-gsmon.conf` needs the tailnet address (a W1 follow-up, not now).

## 7. Review

Root, SSH and AMDServer: one review (plan D), and since the royal chat wrote this, the reviewer is not
Claude: Gemini round 1 on 0.1, findings applied in 0.2 (section 9). Then the owner's go and a time.

## 8. Timing

About 45 minutes: A 5, staging 5, B 10, C 10 (inside the switch), D 15. The household can keep chatting;
the v0.1 stack isn't touched.

## 9. Gemini round 1 (on 0.1): where each finding is handled

| # | Severity | Finding | Where in 0.2 |
|---|---|---|---|
| 1 | Blocking | The W1.3 rehearsal pass isn't on `main` | P0 (merge it before the window) |
| 2 | Blocking | S1 check 2 alone would start a real download | B3: `gs-update` runs only with a held lock or a synthetic mark; check 2 joined with 5; offline `needs-restarting` added |
| 3 | Should-fix | `check` misses silent collector failures | C4 "Status contents" and "Which failures roll back" |
| 4 | Should-fix | S1's deferred checks need a gate before S2 | Section 5: they must pass before S2's sudoers rule |
| 5 | Should-fix | Staging modes, full paths, cleanup, S1 rollback path | Section 3 (G1 0.5's exact `install -d -o root -g root -m 0700`, full paths); D3 |
| 6 | Should-fix | Synthetic marks left after an S1 rollback | B4: remove marks first, confirm clean |
| 7 | Note | `check` prints the LAN address | D1: redact before git |
| 8 | Note | `ausearch -ts recent`; confirming the switch never ran | A1 start time, C4 `-ts <A1 time>`; C5 `journalctl` and file checks |
