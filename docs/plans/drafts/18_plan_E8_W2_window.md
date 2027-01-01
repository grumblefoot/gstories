# W2: the watcher's pull job on aiserver, and its key on AMDServer (draft 0.2)

Draft 0.2, 2027-01-01, by the royal chat. 0.1 was reviewed by Gemini (`docs/audits/w2_window_0.1_review_gemini.md`,
LGTM with changes; all findings applied, map in section 9). **Nothing here runs without the owner's go.** Installs the watcher's W2
(`nobility/watcher/w2/`, merged 2026-12-30; `W2_NOTES.md`) on aiserver through the root route, then puts W2's public
key on AMDServer in one short Titan step, and proves the first live pull. W1 went live on AMDServer on 2027-01-01
(`amdserver/AGENT.md`), so `gsmon` and `gsmon-dump` are waiting with an empty `authorized_keys/gsmon`.

**What W2 gives, and what it doesn't yet.** Every 15 minutes `gs-watch` (a new system account on aiserver) logs in to
AMDServer as `gsmon`, fetches `status.json` (16 KB cap, strict schema and freshness check), keeps 30 days of history
in `/var/lib/gs-watch/data/` (readable by `gs-watch` and root only), and writes fixed-word alerts (`status_stale`,
`ssh_failed`, `pull_missed`, …) to the journal. Nobody is notified yet (phone alerts are W3), and the royal chat
can't read the pulled data yet (its read-only export is W7).

## 1. Before it starts

| # | Precondition | Who |
|---|---|---|
| P1 | The eight W2 files on `main` match section 2 (owner's own `sha256sum -c`) | owner |
| P2 | This runbook reviewed (Gemini; the royal chat wrote it) and the owner's go | owner |
| P3 | The owner at aiserver as `osmonadmin` (root route) for part B, and with the Titan for part C | owner |
| P4 | The royal chat has AMDServer's LAN address, aiserver's LAN address and AMDServer's ed25519 host key in scratch files, never in git or a transcript (section 3) | royal chat |

Not in this runbook: S1's network checks (next, with S1.1); W3 (phone alerts); the G1 question of moving `gsmon`'s
login to the tailnet address (section 7).

## 2. What gets installed (hashes on `main`)

| File | SHA-256 | Goes to (by `w2_install.sh apply`) |
|---|---|---|
| `nobility/watcher/w2/w2_install.sh` | `8bb8eeb3059ac6f3775e53407ba49b38f177fd7a13315637119eccf37ed25195` | run from `/root/run/w2/` |
| `nobility/watcher/w2/schema.py` | `014a65107ade799489789f4324ee5fece2227d9962e6901e725b258a15262135` | `/usr/local/lib/gs-watch/` |
| `nobility/watcher/w2/gs-watch-pull` | `971a3d421c4408677cfbffa0e08ab7ec66a79f9c0b837904df7ee7f316ee50be` | `/usr/local/lib/gs-watch/` |
| `nobility/watcher/w2/gs-watch-liveness` | `3559a1c7953a714eb0f84f8919122843c2b7c23a3ca8aac44d0cfe790d436718` | `/usr/local/lib/gs-watch/` |
| `nobility/watcher/w2/gs-watch-pull.service` | `02e04195cbb98556f8f5f1af689ae87484abceb77f1cd8f280d69e1215de92ba` | `/etc/systemd/system/` |
| `nobility/watcher/w2/gs-watch-pull.timer` | `e41f929c285f41e23f83ea11e19d8d17826f88c583cd9d7311aae4469f7c453a` | `/etc/systemd/system/` |
| `nobility/watcher/w2/gs-watch-liveness.service` | `05eb300127b2589d047bd74ca4cb72ed2fc668b5e958d9e51c9626a6779d35f1` | `/etc/systemd/system/` |
| `nobility/watcher/w2/gs-watch-liveness.timer` | `22d0088f409bb718a81199c6c9894d0c059b8053e74ce06c8982a0d181643a7e` | `/etc/systemd/system/` |

`apply` also creates the `gs-watch` account and `/var/lib/gs-watch/` (layout in `W2_NOTES.md` section 1), generates
`gs-watch`'s ed25519 key inside the account (only the `.pub` leaves), writes `/etc/gs-watch/config.json` (AMDServer's
address) and `/etc/gs-watch/known_hosts` (the pinned host key), and enables both timers.

Checked by the royal chat on 2027-01-01: all 78 watcher tests pass on an export of `main`, including W2's test that
runs the current W1 `gsmon-status` output through W2's strict validator (the 17 unit keys W1 emits on AMDServer
match `EXPECTED_UNIT_KEYS`).

## 3. Addresses and the host key (never in git or a transcript)

- The royal chat writes two files in its scratch folder, mode `0600`:
  - `amdserver_ip`: AMDServer's LAN address (from `ssh -G amdserver`).
  - `amdserver_hostkey`: one line, `<AMDServer LAN address> ssh-ed25519 <key>`, built from the single `ssh-ed25519`
    entry that `ssh-keygen -F` finds in aiserver's `~/.ssh/known_hosts` (its key type and key fields only; the
    `# Host` comment, other key types and any hashed host field are dropped), the key every Titan login has checked
    since E7. `w2_install.sh` refuses anything but exactly one such line. In part C the royal chat
    compares it with `/etc/ssh/ssh_host_ed25519_key.pub` on AMDServer itself.
- It copies both to `/tmp/` for the root route, with their SHA-256; the owner installs them into `/root/run/w2/`
  with the eight files and checks the hashes.
- aiserver's LAN address (for the `from=` option in part C) stays in the royal chat's scratch file from the W1
  window; it goes into AMDServer's `authorized_keys/gsmon` only, typed by no one.
- Output that could carry an address is piped through `sed` before it is pasted or recorded (commands below).

## 4. Steps

### A. Royal chat, before the owner starts (nothing changes)

1. Create `/tmp/w2/` (mode `0700`), export the eight files from `main` into it, check them against section 2,
   write the two files of section 3 into it, and give the owner the ten hashes.

### B. aiserver, root route (owner, as `osmonadmin`)

1. Copy and hash:
   ```bash
   sudo install -d -o root -g root -m 0700 /root/run/w2
   sudo bash -c 'set -euo pipefail; for f in w2_install.sh schema.py gs-watch-pull gs-watch-liveness \
     gs-watch-pull.service gs-watch-pull.timer gs-watch-liveness.service gs-watch-liveness.timer \
     amdserver_ip amdserver_hostkey; do install -o root -g root -m 0700 "/tmp/w2/$f" "/root/run/w2/$f"; done'
   sudo bash -c 'set -euo pipefail; cd /root/run/w2 && sha256sum w2_install.sh schema.py gs-watch-pull \
     gs-watch-liveness gs-watch-pull.service gs-watch-pull.timer gs-watch-liveness.service \
     gs-watch-liveness.timer amdserver_ip amdserver_hostkey'
   ```
   Ten lines, the files named one by one (a missing file fails the command); check them against the royal chat's
   list **before** anything runs.
2. Apply and check (both addresses read from the root-owned copies, output redacted):
   ```bash
   sudo bash -c 'set -euo pipefail; cd /root/run/w2; A=$(cat amdserver_ip); R=${A//./\\.}
     AMDSERVER_IP="$A" AMDSERVER_HOSTKEY_FILE=/root/run/w2/amdserver_hostkey bash w2_install.sh apply 2>&1 |
     sed "s/$R/<amdserver-lan>/g"'
   sudo bash -c 'set -euo pipefail; cd /root/run/w2; A=$(cat amdserver_ip); R=${A//./\\.}
     bash w2_install.sh check 2>&1 | sed "s/$R/<amdserver-lan>/g"'
   ```
   Paste the output to the royal chat. `apply` ends by printing `gs-watch`'s public key (`ssh-ed25519 … gs-watch@aiserver`);
   `check` must pass every line. The first pulls will log `ssh_failed` until part C: expected.
3. **Roll back here if:** `apply` or `check` fails: `sudo bash /root/run/w2/w2_install.sh rollback`
   (`W2_NOTES.md` section 3).

### C. AMDServer, Titan step (royal chat, owner touches)

No `sshd` reload and no dead-man switch: `authorized_keys/gsmon` is read at each `gsmon` login and touches no other
account. Every command, on either machine, runs with `set -o pipefail` and `2>&1 | sed` redacting both LAN addresses
(dots escaped).

0. **Start and look first:** note `date +%T` as C's start (for D's denial check); `getenforce` is `Enforcing`;
   `gsmon-status.timer` is active; `/etc/ssh/authorized_keys/gsmon` is empty and `root:gsmon 640`.
1. **Host key:** the fingerprints match: `ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub` on AMDServer and
   `ssh-keygen -lf amdserver_hostkey` on aiserver, each printed as fingerprint and type only
   (`| awk '{print $2, $NF}'`: the second prints the address in its comment field otherwise).
2. **Install the key:** the royal chat builds the line `restrict,from="<aiserver LAN address>" <the public key from
   B2>` from its scratch file and writes it as the only line of `/etc/ssh/authorized_keys/gsmon`: on AMDServer, into a
   `mktemp` file (`0600`), then `sudo install -o root -g gsmon -m 0640` it into place, `rm -f` the temporary file at
   once, and `sudo restorecon -v` the key file. Undo: `sudo truncate -s 0` on the same file.
3. **W1 still holds:** `sudo bash /root/w1_build.sh check`: ALL PASS, now with `[PASS] authorized_keys/gsmon is
   root:gsmon 640 (all keys restricted to <aiserver-lan>)`.
4. **Refused from another address:** from AMDServer's admin session,
   `ssh -o BatchMode=yes -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null gsmon@127.0.0.1 true` fails,
   and `sudo journalctl -u sshd --since -2min | grep -c "User gsmon from 127.0.0.1 not allowed"` is at least 1
   (sshd refuses by address before any key is tried). If the count is 0 because the connection never reached `sshd`
   (H1's egress rules may drop the admin's loopback connection; the `ssh` error says timeout or refused), record
   "not reached by sshd" and rely on C3's `sshd -T` checks plus the key's `from=`; don't loosen any rule to make the
   test run. From aiserver's tailnet address the connection can't reach `sshd` either (AMDServer's tailnet zone opens
   8000 only), so it isn't counted.

### D. First live pull (owner, root route, aiserver)

```bash
sudo systemctl start gs-watch-pull.service
sudo journalctl -u gs-watch-pull.service -n 5 --no-pager -o cat
sudo systemctl start gs-watch-liveness.service
sudo journalctl -u gs-watch-liveness.service -n 3 --no-pager -o cat
systemctl list-timers 'gs-watch-*' --no-pager
```
Expect `EVENT=pull_ok bytes=<~2700> status_age_s=<small>`, no `ALERT:` line from either unit, and both timers
scheduled. On AMDServer (same Titan session as C): `sudo journalctl -u sshd --since -5min | grep -c "Accepted
publickey for gsmon"` is at least 1, and `sudo ausearch --input-logs -m avc,user_avc -ts today <C start>` shows no
matches.

**Which failures roll back, decided now.** "Roll back both" means section 5, then its checks.
- **Roll back both:**
  - C3 (`w1_build.sh check`) fails after C2;
  - any SELinux denial on AMDServer or aiserver, or a W2 unit failing to start on aiserver (sandbox, permissions);
  - `ssh_failed` or `ssh_timeout` after C that C1 and C2 don't explain within 10 minutes;
  - `Accepted publickey for gsmon` count `0` on AMDServer while aiserver logs a pull attempt.
- **Keep W2 and the key, report to the watcher as a W2.x item** (telemetry quality, not safety; the pull is
  read-only and alerts are journal lines): `status_schema_invalid`, `status_oversize`, `status_stale` (then check
  `gsmon-status.timer` on AMDServer), and liveness alerts (`pull_missed`, `pull_state_future_skew`) that stop once
  pulls succeed.

### E. After

1. Record: `nobility/watcher/w2/expression_record_aiserver.md` (hashes, checks, timings, no addresses); an entry in
   `amdserver/AGENT.md` (live and mirror) for the key; the watcher's `SPEC.md` section 9 (first pull's size and age,
   numbers only); the state of the realm.
2. Remove `/tmp/w2/`; keep `/root/run/w2/` (rollback needs `w2_install.sh`).
3. Tell the watcher W2 is live; the Proving Ground has no W2 to mirror (W2 runs on aiserver, not the castle).
4. Leave the AMDServer session (`ssh -O exit amdserver`); the next connection needs a touch again.

## 5. Rollback (whole)

- AMDServer: `sudo truncate -s 0 /etc/ssh/authorized_keys/gsmon` (W1's `check` accepts the empty file).
- aiserver: `sudo bash /root/run/w2/w2_install.sh rollback` (keeps the `gs-watch` account and its key and data
  unless `PURGE_DATA=1`; `W2_NOTES.md` section 3).
- **Then check:** on AMDServer, `sudo bash /root/w1_build.sh check` passes (the empty key file passes); on aiserver,
  `systemctl is-active gs-watch-pull.timer gs-watch-liveness.timer` reads `inactive` twice.

## 6. Timing

About 25 minutes: A 5 (royal chat, before), B 10, C 5, D 5. Nothing restarts on either machine; the household can
keep chatting.

## 7. Open point for G1

`gsmon` is let in from aiserver's **LAN** address (W1's `20-gsmon.conf` and this key's `from=`). If G1 moves admin
access to the tailnet and the pulls follow, both need the tailnet address, and AMDServer's tailnet zone would have to
open 22 to aiserver. A W1/W2 follow-up for G1, not now.

## 8. Review

Root on aiserver, SSH on AMDServer: one review (plan D). The royal chat wrote this, so the reviewer is not Claude: a
Gemini round. Then the owner's go and a time.

## 9. Gemini round 1 (on 0.1): where each finding is handled

| # | Severity | Finding | Where in 0.2 |
|---|---|---|---|
| 1 | Should-fix | C1's `ssh-keygen -lf` on aiserver prints AMDServer's address | C1 (`awk` to fingerprint and type) |
| 2 | Note | `sed` dots act as wildcards; `ssh-keygen -F` output needs one clean line | B2 (`${A//./\\.}`), C intro; section 3 |
| 3 | Should-fix | SELinux denial left W2 pulling | D: roll back both |
| 4 | Should-fix | Failure matrix incomplete (`ssh_timeout`, `status_stale`, liveness, accepted count 0, C3) | D: both lists |
| 5 | Note | No checks after rollback | Section 5, "Then check" |
| 6 | Should-fix | `sh -c` with `pipefail` | B1, B2 use `bash -c` with `set -euo pipefail` |
| 7 | Should-fix | B1 loop could fail silently; globs | B1 names all ten files; A1 creates `/tmp/w2` `0700` |
| 8 | Should-fix | `ausearch` without `sudo`; C's start not recorded | C0 records it; D uses `sudo` |
| 9 | Should-fix | No `ssh -O exit`; temp key file left on AMDServer | E4; C2 `mktemp` and `rm -f` |

## 10. First try, 2027-01-01: rolled back at B2

Part B: 10/10 hashes matched in `/root/run/w2/`; `apply` finished and printed the key; `check` failed one line,
`forbidden journal line: ALERT: ssh_failed reason=spawn_error`. Rolled back on B3's rule (`rollback` clean, both
timers `inactive`; account, key and empty data folder kept). Parts C to E did not run; AMDServer untouched.
Cause: SELinux denied `init_t` execute on `ssh_exec_t`. The programs were in `/usr/local/lib/gs-watch/`
(`lib_t`), so systemd ran the W2 services in `init_t`. Fix: W2.1 (`nobility/watcher/ANSWERS.md`, 2027-01-01),
rehearsed in the Proving Ground first (`nobility/proving_ground/ANSWERS.md`, 2027-01-01). The retry needs a
0.3 of this runbook: new hashes, and the key from the first try is reused (the rollback kept it).
