# W2: the watcher's pull job on aiserver, and its key on AMDServer (draft 0.3, the retry with W2.1)

Draft 0.3, 2027-01-01, by the royal chat: the retry with **W2.1** after the first try rolled back at B2
(section 10; what 0.3 changes: section 11). 0.1 was reviewed by Gemini (`docs/audits/w2_window_0.1_review_gemini.md`,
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
| P5 | The Proving Ground's run 2 of W2.1 passed (`apply`, `check` with `bin_t`, `unconfined_service_t` and 0 AVCs, `rollback`), and the royal chat inspected it (`AGENTS.md` step 6) | royal chat |

Not in this runbook: S1's network checks (next, with S1.1); W3 (phone alerts); the G1 question of moving `gsmon`'s
login to the tailnet address (section 7).

## 2. What gets installed (hashes on `main`)

| File | SHA-256 | Goes to (by `w2_install.sh apply`) |
|---|---|---|
| `nobility/watcher/w2/w2_install.sh` | `55bd77b172a92a2c2793cb1a75152ee6d35668a10b011a9bd77544d8c50cda5a` | run from `/root/run/w2_1/` |
| `nobility/watcher/w2/schema.py` | `014a65107ade799489789f4324ee5fece2227d9962e6901e725b258a15262135` | `/usr/local/lib/gs-watch/` |
| `nobility/watcher/w2/gs-watch-pull` | `e81b37f5941d95b6f185cbf6695aaa9f7b11cb8b37a44eb82b1fe733834ad822` | `/usr/local/sbin/` (`bin_t`) |
| `nobility/watcher/w2/gs-watch-liveness` | `42ae9985862f9b14eedc50da9c9cc38b9d6a136c5506b00b72bf8877c7679475` | `/usr/local/sbin/` (`bin_t`) |
| `nobility/watcher/w2/gs-watch-pull.service` | `d80c7614532413e758f9e30038fe7ac8d90a97e0e105e01e40ab769bbb04cac1` | `/etc/systemd/system/` |
| `nobility/watcher/w2/gs-watch-pull.timer` | `e41f929c285f41e23f83ea11e19d8d17826f88c583cd9d7311aae4469f7c453a` | `/etc/systemd/system/` |
| `nobility/watcher/w2/gs-watch-liveness.service` | `589b0eac561eed6df345057b4bee77383ca34b230ee77d35f4b05e32eff5b98c` | `/etc/systemd/system/` |
| `nobility/watcher/w2/gs-watch-liveness.timer` | `22d0088f409bb718a81199c6c9894d0c059b8053e74ce06c8982a0d181643a7e` | `/etc/systemd/system/` |

`apply` also removes the first try's programs from `/usr/local/lib/gs-watch/` if present, creates the `gs-watch` account and `/var/lib/gs-watch/` (layout in `W2_NOTES.md` section 1), generates
`gs-watch`'s ed25519 key inside the account (only the `.pub` leaves; **the first try's key was kept by its rollback, so
`apply` reuses it**), writes `/etc/gs-watch/config.json` (AMDServer's
address) and `/etc/gs-watch/known_hosts` (the pinned host key), and enables both timers.

Checked by the royal chat on 2027-01-01: all 82 watcher tests pass on an export of W2.1's branch tip (`00e911e0`),
including W2's test that runs the current W1 `gsmon-status` output through W2's strict validator.

## 3. Addresses and the host key (never in git or a transcript)

- The royal chat writes two files in its scratch folder, mode `0600`:
  - `amdserver_ip`: AMDServer's LAN address (from `ssh -G amdserver`).
  - `amdserver_hostkey`: one line, `<AMDServer LAN address> ssh-ed25519 <key>`, built from the single `ssh-ed25519`
    entry that `ssh-keygen -F` finds in aiserver's `~/.ssh/known_hosts` (its key type and key fields only; the
    `# Host` comment, other key types and any hashed host field are dropped), the key every Titan login has checked
    since E7. `w2_install.sh` refuses anything but exactly one such line. In part C the royal chat
    compares it with `/etc/ssh/ssh_host_ed25519_key.pub` on AMDServer itself.
- It copies both to `/tmp/` for the root route, with their SHA-256; the owner installs them into `/root/run/w2_1/`
  with the eight files and checks the hashes.
- aiserver's LAN address (for the `from=` option in part C) stays in the royal chat's scratch file from the W1
  window; it goes into AMDServer's `authorized_keys/gsmon` only, typed by no one.
- Output that could carry an address is piped through `sed` before it is pasted or recorded (commands below).

## 4. Steps

### A. Royal chat, before the owner starts (nothing changes)

1. Create `/tmp/w2_1/` (mode `0700`), export the eight files from `main` into it, check them against section 2,
   write the two files of section 3 into it, and give the owner the ten hashes.

### B. aiserver, root route (owner, as `osmonadmin`)

1. Copy and hash:
   ```bash
   sudo install -d -o root -g root -m 0700 /root/run/w2_1
   sudo bash -c 'set -euo pipefail; for f in w2_install.sh schema.py gs-watch-pull gs-watch-liveness \
     gs-watch-pull.service gs-watch-pull.timer gs-watch-liveness.service gs-watch-liveness.timer \
     amdserver_ip amdserver_hostkey; do install -o root -g root -m 0700 "/tmp/w2_1/$f" "/root/run/w2_1/$f"; done'
   sudo bash -c 'set -euo pipefail; cd /root/run/w2_1 && sha256sum w2_install.sh schema.py gs-watch-pull \
     gs-watch-liveness gs-watch-pull.service gs-watch-pull.timer gs-watch-liveness.service \
     gs-watch-liveness.timer amdserver_ip amdserver_hostkey'
   ```
   Ten lines, the files named one by one (a missing file fails the command); check them against the royal chat's
   list **before** anything runs.
2. Apply and check (both addresses read from the root-owned copies, output redacted):
   ```bash
   sudo bash -c 'set -euo pipefail; cd /root/run/w2_1; A=$(cat amdserver_ip); R=${A//./\\.}
     AMDSERVER_IP="$A" AMDSERVER_HOSTKEY_FILE=/root/run/w2_1/amdserver_hostkey bash w2_install.sh apply 2>&1 |
     sed "s/$R/<amdserver-lan>/g"'
   sudo bash -c 'set -euo pipefail; cd /root/run/w2_1; A=$(cat amdserver_ip); R=${A//./\\.}
     bash w2_install.sh check 2>&1 | sed "s/$R/<amdserver-lan>/g"'
   ```
   Paste the output to the royal chat. `apply` ends by printing `gs-watch`'s public key (`ssh-ed25519 … gs-watch@aiserver`):
   it must be **the same key as the first try** (the royal chat compares). `check` must pass every line, including W2.1's
   new ones: both programs `bin_t`, no programs left in `/usr/local/lib/gs-watch/`, both units in
   `unconfined_service_t`, `auditd` active and 0 SELinux denials since `check` started. The live pull in `check` fails
   until part C, **on the login** (`ALERT: ssh_failed reason=nonzero_exit`, then a `WARN (N2)` line): expected.
   A `pull_missed` line from the liveness check is also expected if the first try's `pull_state.json` is over an hour old.
   `spawn_error`, `init_t` or any denial is a `FAIL`, and B3 applies.
3. **Roll back here if:** `apply` or `check` fails: `sudo bash /root/run/w2_1/w2_install.sh rollback` (the W2.1
   copy, never the first try's `/root/run/w2/`), then section 5's aiserver checks; the royal chat removes `/tmp/w2_1/`.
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
sudo bash -c 'set -uo pipefail; T=$(date +%s); H=$(LC_ALL=C date +%H:%M:%S)
  systemctl start gs-watch-pull.service; systemctl start gs-watch-liveness.service
  journalctl --sync
  echo "== pull"; journalctl -u gs-watch-pull.service --since "@$T" --no-pager -o cat
  echo "== liveness"; journalctl -u gs-watch-liveness.service --since "@$T" --no-pager -o cat
  echo "== denials"; LC_ALL=C ausearch --input-logs -m avc,user_avc -ts today "$H" 2>&1 | tail -5
  echo "== timers"; systemctl list-timers "gs-watch-*" --no-pager'
```
Expect: `SELINUX_DOMAIN=unconfined_service_t` and `EVENT=pull_ok bytes=<~2700> status_age_s=<small>` from the pull;
`SELINUX_DOMAIN=unconfined_service_t` and no `ALERT:` from the liveness check (a `pull_missed` left from the first
try's kept `pull_state.json` can appear once before a successful pull; it must not repeat after `pull_ok`);
`<no matches>` under denials; both timers scheduled. On AMDServer (same Titan session as C):
`sudo journalctl -u sshd --since -5min | grep -c "Accepted publickey for gsmon"` is at least 1, and
`sudo LC_ALL=C ausearch --input-logs -m avc,user_avc -ts today <C start>` shows no matches.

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
2. Remove `/tmp/w2_1/`; keep `/root/run/w2_1/` (rollback needs `w2_install.sh`); the first try's `/root/run/w2/` can go.
3. Tell the watcher W2 is live; the Proving Ground has no W2 to mirror (W2 runs on aiserver, not the castle).
4. Leave the AMDServer session (`ssh -O exit amdserver`); the next connection needs a touch again.

## 5. Rollback (whole)

- AMDServer: `sudo truncate -s 0 /etc/ssh/authorized_keys/gsmon` (W1's `check` accepts the empty file).
- aiserver: `sudo bash /root/run/w2_1/w2_install.sh rollback` (keeps the `gs-watch` account and its key and data
  unless `PURGE_DATA=1`; `W2_NOTES.md` section 3).
- **Then check:** on AMDServer, `sudo bash /root/w1_build.sh check` passes (the empty key file passes); on aiserver,
  `systemctl is-active gs-watch-pull.timer gs-watch-liveness.timer` reads `inactive` twice, and
  `test ! -e /usr/local/sbin/gs-watch-pull && test ! -e /usr/local/sbin/gs-watch-liveness && echo removed` prints
  `removed` (catches the first try's script used by mistake). The royal chat removes `/tmp/w2_1/`.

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
| 7 | Should-fix | B1 loop could fail silently; globs | B1 names all ten files; A1 creates `/tmp/w2_1` `0700` |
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

## 11. What 0.3 changes (for the retry)

- W2.1's files and hashes (section 2); the programs go to `/usr/local/sbin/`, and `apply` removes the first try's.
- A fresh staging and root folder, `/tmp/w2_1/` and `/root/run/w2_1/`; the first try's `/root/run/w2/` stays until the
  retry is done.
- P5: the Proving Ground's run 2 must have passed first (`AGENTS.md` step 6, widened 2027-01-01).
- B2: the key must match the first try's; `check`'s new SELinux lines; the live pull must fail on the login, never on
  starting `ssh`.
- Parts C to E are unchanged.
- Gemini's review of 0.3 (`docs/audits/w2_window_0.3_review_gemini.md`, LGTM with changes, no blocking): D now
  reads the units' journals since the start time (W2.1 logs more lines per run), checks denials on aiserver too, and
  sets `LC_ALL=C` for `ausearch`; B2 names the exact expected pull alert and the possible `pull_missed`; B3 and
  section 5 check the `sbin` programs are gone and remove `/tmp/w2_1/`. Its note that `W2_NOTES.md` still names
  `/root/run/w2/` goes to the watcher (its file). P4/P5 reordered.
- P5 is met: run 2 passed (`nobility/proving_ground/HANDOFF.md`, 2027-01-01, merged `d3ebe56a`). Run 3 (W2.1 over
  the first try's leftovers, in one guest) was asked for on 2027-01-01 and must pass too.

## 12. Retry, 2027-01-01: W2 live

Runbook 0.3. A: staged, 8/8 against section 2; address and host-key files identical to the first try's. B: 10/10
hashes in `/root/run/w2_1/` (owner); `apply` printed the first try's key; `check` all OK. C (start 20:57): Enforcing,
timer active, key file empty; fingerprints match; key installed (130 B, `etc_t`, temp removed); W1 `check` 32
`[PASS]`; refused from 127.0.0.1 (1 line). D: `pull_ok` 2746 B, age 58 s, `pull_missed` resolved, `liveness_ok`,
both units `unconfined_service_t`, 0 AVCs on both machines, 1 accepted login, 0 failed units. E: records
(`nobility/watcher/w2/expression_record_aiserver.md`, `amdserver/AGENT.md` live and mirror `5b42ec73…`, watcher
`SPEC.md` section 9), `/tmp/w2_1/` removed, session closed (`ssh -O exit`). `/root/run/w2/` (the first try) can be
deleted by the owner; `/root/run/w2_1/` stays for rollback.
