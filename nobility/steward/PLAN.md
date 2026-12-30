# Steward cell build & verification plan (S1–S4)

Version 0.5 (draft), 2026-12-29. Companion to [`nobility/steward/SPEC.md`](SPEC.md) (v0.6).
**Nothing here is built.** Each increment requires an independent D6 review (Claude, using
`.claude/agents/security-architect.md`) and the owner's explicit go before any file is deployed.

## Ordering & deployment overview

All four increments follow `S1 -> S2 -> S3 -> S4`. To minimize standing touchless keys before S4 is
ready to arm (`SPEC.md` ST-R3):
- **S3** generates all 13 Ed25519 keypairs inside `gs-steward` on aiserver, but installs **only**
  `id_ed25519_update.pub` into `/etc/ssh/authorized_keys/gsstew` on AMDServer.
- **S4** installs the remaining 12 action public keys onto AMDServer when arming `gs-steward-act`.
- *(Optional optimization for S2/S3: running S3's aiserver root-route script right before S2 lets
  S2 install `id_ed25519_update.pub` in the same Titan window rather than using a throwaway S2 test
  key.)*

---

## Increment S1 — Castle-side `gs-update` guards & Interface 2 marks (AMDServer)

### Repo files
- **Modify:** `amdserver/e8/h1/gs-update`
  - Set `export LC_ALL=C PATH=/usr/sbin:/usr/bin`; preserve `--setopt=install_weak_deps=False`
    (with `/etc/dnf/libdnf5.conf.d/50-gs-exclude.conf` unchanged). Validate args (`""` or
    `"download"` only; invalid args exit `64`, `result=refused_args`).
  - Rewrite `log()` to write strictly to the journal (`logger -t gs-update -- "$*"`) with NO `echo`
    to stdout; reserve stdout exclusively for the single final `<= 256 B` fixed-word line.
  - Set `umask 077`, open fd 9 on `/run/gs-update.lock`, run `chmod 0600 /run/gs-update.lock`
    before `flock -n 9` (hardening even a pre-existing `0644` lock; exit `75`,
    `result=refused_locked`, never touch `last-result.json`).
  - If `/var/lib/gs-update/installing` exists (`-e` or `-L`): if `/var/lib/gs-update/unreviewed`
    already exists, remove only `installing` and `rpm-before.txt` (preserving the real package
    list); otherwise compute diff from `rpm-before.txt` (or note `interrupted_install`), atomically
    write `unreviewed`, remove `installing`/`rpm-before.txt`, and proceed to refusal (`76`).
  - If `/var/lib/gs-update/unreviewed` exists (`-e` or `-L`), exit `76` (`result=refused_unreviewed`)
    without touching `unreviewed` or `last-result.json`.
  - Check `egress-rules.service` active (exit `77`, `result=refused_no_egress`).
  - Keep the `EXIT`/`INT`/`TERM`/`HUP` traps killing `gs-update-dl.service`. Run
    `gs-update-dl.service` with `RuntimeMaxSec=3000`, `StandardOutput=journal`,
    `StandardError=journal` (NO `| logger` pipeline so `wait "$!"` returns `systemd-run`'s exact
    exit code; exit `78` on download failure, `79` on non-empty `update_cg`). While the download
    runs in the background, poll stdout (fd 1) every 5 s for `POLLERR`/`POLLHUP` (and once more
    immediately before offline install); on disconnect, `SIGKILL` `gs-update-dl.service`, wait for
    `update_cg` empty, and exit `78` (`download_failed`). *(Propose the polling method and `3000 s`
    limit as an E8 H1 edit to the royal chat.)*
  - Save `/var/lib/gs-update/rpm-before.txt` (`root:root 0644`, `rpm -qa --qf '%{NEVRA}\n' |
    LC_ALL=C sort`) and atomically write `/var/lib/gs-update/installing` (`root:root 0644`)
    immediately BEFORE `dnf upgrade -y --cacheonly`.
  - Route offline `dnf upgrade` output to the journal while capturing `dnf`'s own exit code
    (`install_rc`) independently of `logger` and without `set -e` aborting, then take the
    post-install RPM snapshot.
  - Compute `changed` (distinct `NAME.ARCH` packages added/upgraded/removed). If `changed > 0` OR
    `install_rc != 0`, atomically write `/var/lib/gs-update/unreviewed` (`root:root 0644`) BEFORE
    `needs-restarting`.
  - Run offline `dnf -C --repo=fedora --repo=updates needs-restarting` and `... -s` (logging raw
    `rc` to journal; set `restart_waiting=true` on non-zero `rc` OR non-empty `-s` output), PLUS
    scan `/proc/<pid>/maps` across active stack unit cgroups (`stfront`, `sillytavern`, `spm-proxy`,
    `spm-engine`, `llm-chat@hauhau`, `llm-embed`) for `(deleted)` files under `/usr/`.
  - Atomically write `/var/lib/gs-update/last-result.json` (`root:root 0644`, skipping
    `refused_args`, `refused_locked`, `refused_unreviewed`, and `download` mode), THEN remove
    `/var/lib/gs-update/installing` and `rpm-before.txt`, print the single `<= 256 B` fixed-word
    stdout line, and exit with the exact ST-R10 exit code (`0` / `64` / `75`–`80`).
- **Create:** `amdserver/e8/s1_gs_update_deploy.sh` (`apply | check | rollback`, backing up
  `/usr/local/sbin/gs-update` to `/root/s1-backup/gs-update.pre-s1`).
- **Record:** `amdserver/e8/s1_expression_record.md` + `amdserver/AGENT.md` (and live `~/AGENT.md`).

### Interim owner-only mark clearing (until Watcher W4's baseline refresh lands)
When a real update creates `/var/lib/gs-update/unreviewed` (or leaves `installing`) before W4
exists, the owner inspects `/var/lib/gs-update/unreviewed` in a Titan window, records the reviewed
package update in `amdserver/AGENT.md` (and live `~/AGENT.md`), and clears by opening
`/run/gs-update.lock` **in place** (never replacing it) and refusing if locked (`flock -n`):
`sudo bash -c 'umask 077; exec 9>>/run/gs-update.lock; chmod 0600 /run/gs-update.lock; flock -n 9 || { echo "update running; nothing cleared"; exit 75; }; rm -f /var/lib/gs-update/unreviewed /var/lib/gs-update/installing /var/lib/gs-update/rpm-before.txt'`.

### Deployment route & prerequisites
- **Route:** Royal chat, in an owner-opened Titan SSH window.
- **Prerequisites:** `SPEC.md` + `PLAN.md` Claude D6 LGTM, royal chat accepts the two proposed E8
  H1 edits (stdout polling in place of `--pipe`, and `RuntimeMaxSec=3000`), Interface 2 field names
  agreed with Watcher chat, Owner confirms Open Decision 4, owner's go for S1.

### Checks (`ST-C7`, `ST-C8` castle half)
1. Confirm no real `/var/lib/gs-update/unreviewed` or `installing` exists before synthetic tests.
2. Verify `/run/gs-update.lock` is created `0600` (and test with a pre-existing `0644` lock file,
   proving `gs-update` tightens it to `0600`), and verify `dnf5 needs-restarting` runs offline.
3. `download` mode: stdout `<= 256 B` (`download_only_ok`, exit `0`), full `dnf` output in journal,
   `update_cg` empty, `last-result.json` untouched, no `unreviewed`.
4. `flock` contention: exit `75` (`refused_locked`), `last-result.json` untouched; also verify the
   interim owner clearing command refuses (exit `75`) and removes nothing while the lock is held.
5. Synthetic `unreviewed` (file + symlink): exit `76` (`refused_unreviewed`), zero downloads,
   `unreviewed` and `last-result.json` untouched; remove synthetic file.
6. Synthetic leftover `installing`: (a) without `unreviewed` → promotes to `unreviewed`, removes
   `installing`, exits `76`; (b) WITH existing `unreviewed` → preserves existing `unreviewed`
   contents, removes `installing`, exits `76`; remove synthetic files.
7. `refused_no_egress` (quiet window or unit-level test): exits `77`.
8. SSH drop mid-download (test **both** with a terminal `ssh -t` and without a terminal) & forced
   download failure: `gs-update-dl.service` killed, `update_cg` empty, nothing installed (exit `78`).
9. Known-positive deleted-`/usr/` mapping check: verify `restart_waiting=true` triggers when a
   monitored test process maps a deleted file under `/usr/`.
10. Live `sudo /usr/local/sbin/gs-update` in a quiet window: verify `no_updates` (`0`) or `ok`
    (`0`, `unreviewed` + `last-result.json` created, `installing`/`rpm-before.txt` removed),
    **0 `egress` drops** during offline `needs-restarting`, and 0 SELinux AVCs. Record runtime and
    `dnf5` findings in `SPEC.md` §9.
11. Audit `gs-update` for zero paths removing/overwriting an existing `/var/lib/gs-update/unreviewed`.

### Rollback
`sudo bash /root/s1_gs_update_deploy.sh rollback`:
- **Refuses** if `/etc/sudoers.d/gsstew` exists (never expose unguarded `gs-update` to `gsstew`).
- Preserves any real `/var/lib/gs-update/unreviewed` mark (never `rm -rf /var/lib/gs-update/`).
- Restores `/root/s1-backup/gs-update.pre-s1` → `/usr/local/sbin/gs-update` (`0755`, `restorecon`),
  verifies pre-S1 SHA-256.

---

## Increment S2 — `gsstew` account, SSH/dispatch boundary, persistent front-door drop-in, wrappers, `sudoers.d`, egress rule 2 (AMDServer)

### Repo files
- **Create:** `amdserver/e8/s2/gsstew-dispatch` (`root:root 0755`, `bin_t`): `unset
  SSH_ORIGINAL_COMMAND`, requires `$# -eq 2 && "$1" == "-c"`, hardcoded `case "$2"` executing exact
  `/usr/bin/sudo -n /usr/local/sbin/...` from `SPEC.md` ST-R6, `* ) exit 64 ;;`.
- **Create:** `amdserver/e8/s2/20-gs-front-closed.conf` (`/etc/systemd/system/stfront.service.d/`,
  `root:root 0644`, bucket P): `[Unit]` + `AssertPathExists=!/var/lib/gs-front/closed`.
- **Create:** `amdserver/e8/s2/gs-stop-front` (`root:root 0755`, `bin_t`): `$# -eq 0` (else `64`,
  `result=refused_args`); attempts atomic write of `/var/lib/gs-front/closed` (`root:root 0644`,
  preserving existing file if present) without aborting on failure (`mark=ok|failed`); ALWAYS
  stops `stfront.service`; maps `systemctl is-active` through hardcoded `case`; emits
  `gs-stop-front state=<word> mark=<ok|failed>` and exits per ST-R7 table (`0`/`81`/`82`).
- **Create:** `amdserver/e8/s2/gs-svc` (`root:root 0755`, `bin_t`): `$# -eq 2`, `$1` in
  `{stop, restart}`, `$2` mapped from `[a-z0-9-]` slug (refuses `stop stfront` and protected/unknown
  units with `64`); refuses `restart stfront` if `closed` exists (`78`); refuses `restart
  llm-chat-hauhau` if `heat-trip` exists (`77`); refuses `restart spm-proxy` unless `spm-engine` is
  active (`79`); runs `systemctl reset-failed` before `restart`; emits ST-R7 fixed-word line and
  exits `0` or `83`.
- **Create:** `amdserver/e8/s2/gsstew.sudoers` (`/etc/sudoers.d/gsstew`, `root:root 0440`):
  `Defaults:gsstew !requiretty, !fqdn, env_reset, !mail_badpass, !lecture, secure_path="/usr/sbin:/usr/bin"`,
  exact `gsstew ALL=(root) NOPASSWD: NOSETENV:` lines with trailing `""` for `gs-update ""` and
  `gs-stop-front ""`.
- **Create:** `amdserver/e8/s2/25-gsstew.sshd.conf` template (populated at install with aiserver's
  LAN IPv4, never committed): global `AllowUsers gsstew@<addr>` and
  `PerSourcePenaltyExemptList <addr>/32`, `Match User gsstew` (ST-R5 incl. `ClientAliveInterval 30`,
  `ClientAliveCountMax 3`), `Match all`.
- **Modify:** `amdserver/e8/h1/egress.nft`: add `meta skuid "gsstew" counter drop` in rule 2 (or
  `goto drop_other` if Watcher W6 has already landed).
- **Create:** `amdserver/e8/s2/s2_build.sh` (`prep | apply | cancel | rollback | unprep`):
  - **Pre-install gates in `apply`:** creates `/var/lib/gs-front` (`root:root 0755`, `restorecon`);
    validates `gsstew.sudoers` with `visudo -cf` on a temporary copy *before* installing to
    `/etc/sudoers.d/gsstew`; validates `sshd -t` *before* reloading `sshd`; validates `nft -c -f`
    *before* restarting `egress-rules.service`; saves the exact SHA-256 of the S2-installed
    `egress.nft`.
  - Sets 5-minute dead-man's switch (`s2-deadman.timer`), restarting `tailscaled`, all 7a stack
    units, and `spm-postgres.service` (`user@986.service`) in both `apply` and `rollback`.
- **Record:** `amdserver/e8/s2_expression_record.md` + `amdserver/AGENT.md`.
- **Proposal to royal chat:** Submit narrow E8 rev 0.12 edit placing `25-gsstew.conf` in bucket P.

### Deployment route & prerequisites
- **Route:** Royal chat, in an owner-opened Titan SSH window during a **quiet window** (restarting
  `egress-rules.service` restarts the stack, and `ST-C11` includes one real reboot while closed).
- **Prerequisites:** S1 deployed, Owner settles Open Decision 1, owner's go for S2.

### Checks (`ST-C1`–`ST-C6`, `ST-C8` wrappers half, `ST-C11` castle half)
1. Keep a separate Titan lifeline session open; run `s2_build.sh prep && s2_build.sh apply`; verify
   admin login from a **new** Titan SSH session (`AllowUsers` accumulation intact), `@tailscaled_cg`
   non-empty, all stack units + `spm-postgres` + `tailscaled` active; run `s2_build.sh cancel`.
2. `ST-C1`: `sshd -T -C user=gsstew,addr=<aiserver-LAN>` verifies `authorizedkeysfile
   /etc/ssh/authorized_keys/%u`, `persourcepenaltyexemptlist <aiserver>/32`, `clientaliveinterval
   30`, `clientalivecountmax 3`, and all ST-R5 directives; non-aiserver address refused;
   `25-gsstew.conf` ends with `Match all`.
3. `ST-C3`: `sudo -l -U gsstew` lists only exact `(root) NOPASSWD: NOSETENV:` wrappers with `""`
   on zero-arg commands.
4. `ST-C4`, `ST-C5`: Direct root calls to `gs-svc` refuse protected/unknown units (`64`),
   `heat-trip` (`77`), `front-closed` (`78`), and `spm-proxy` when `spm-engine` is stopped (`79`).
5. `ST-C11` (castle half, including failed-write test FIRST and real reboot):
   - **Failed mark write first** (with `/var/lib/gs-front/closed` absent and `stfront.service`
     confirmed `active`): bind-mount `/var/lib/gs-front` read-only, run `gs-stop-front`, verify
     exit `81` (`mark=failed`) AND `stfront.service` is `inactive`. Undo the read-only bind-mount
     and start `stfront.service` back up.
   - **Normal closure and reboot:** run `gs-stop-front` → verify `/var/lib/gs-front/closed`
     created, `stfront` inactive, exit `0` (`mark=ok`), `gs-svc restart stfront` exits `78`
     (`refused_front_closed`), and **reboot AMDServer once** in the quiet window proving
     `stfront.service` remains stopped after boot (`AssertPathExists=!`).
   - Remove test `/var/lib/gs-front/closed` and start `stfront.service`.
6. `ST-C6`: `nft list table inet egress` shows `gsstew` in rule 2; test socket connect as `gsstew`
   fails and increments drop counter; nested `sudo -u gsstew /usr/local/bin/gsstew-dispatch -c
   stop-front` *(works because `!requiretty` is set)* increments **0 drops** and **0 AVCs**;
   **immediately remove the test `/var/lib/gs-front/closed` and start `stfront.service` back up**.
7. `ST-C2`: Confirm no real `/var/lib/gs-update/unreviewed` exists, set a synthetic `unreviewed`
   mark, and over SSH with the `update` key (real S3 key or temporary S2 test key) test `'id'`,
   `-t`, `-A`, and `-L`: all ignored/refused, `refused_unreviewed` (`76`) returned, 0 SELinux AVCs;
   remove the synthetic `unreviewed` mark (and temporary key if used).
8. `ST-C8` & final check: Audit S2 wrappers + `sudoers` for zero paths removing/overwriting
   `unreviewed` or `closed`; **confirm `/var/lib/gs-front/closed` is absent and `stfront.service`
   is `active`** before closing the window.

### Rollback
Auto-rollback at 5 min if `s2-deadman.timer` is not cancelled, or `sudo bash /root/s2_build.sh
rollback && sudo bash /root/s2_build.sh unprep`:
- Removes `25-gsstew.conf`, `authorized_keys/gsstew`, `sudoers.d/gsstew`, and wrappers; validates
  `sshd -t` and reloads `sshd`.
- **If `/var/lib/gs-front/closed` exists (real closure active):** KEEP `20-gs-front-closed.conf`
  and leave `stfront.service` stopped until the owner explicitly clears the mark.
- **Checks live `/etc/nftables/egress.nft` SHA-256 against S2's saved hash**: if unchanged,
  restores pre-S2 `egress.nft` and restarts `egress-rules` + `tailscaled` + stack (respecting
  `closed`) + `spm-postgres` **BEFORE** running `userdel gsstew`. If modified (e.g. by Watcher W6),
  refuses to overwrite `egress.nft` and exits instructing manual removal of the `gsstew` rule
  before `userdel`.

---

## Increment S3 — `gs-steward` account, keygen, root-owned code, `run-update` tests, & disabled timer (aiserver + `update.pub` to AMDServer)

### Repo files
- **Create:** `nobility/steward/src/steward.py` (stdlib-only Python 3.15): S3 entrypoints
  `check-config` and `run-update` implementing `ST-R12` and `ST-R17` (`update-inflight` pre-write +
  promotion, hardened `ssh -F /dev/null ...` with `3900 s` subprocess timeout, 256 B stdout cap,
  ST-R10 exit-code/word table verification, fail-closed `unreviewed` marking). Because
  `nobility/CONTRACT_state_file.md` is not frozen until S4, S3's `run-update` does NOT implement the
  ST-R13 state-file reader yet and always refuses live runs with `skip_state_missing` (wiring the
  ST-R13 reader in S4 once the contract is frozen).
- **Create:** `nobility/steward/tests/test_steward.py` (S3 offline `unittest` suite with mock `ssh`
  and a test-only gate living strictly in `test_steward.py` — never as a flag or env var in
  `steward.py` — covering `update-inflight` promotion, oversized/hostile stdout, SSH exit `255`,
  and ST-R10 exit-code/result mismatch `ST-C13`; `ST-C10` state-file validation tests are added in
  S4 alongside the ST-R13 reader).
- **Create:** `nobility/steward/systemd/gs-steward-update.service` (`TimeoutStartSec=4500`, full
  `ST-R18` hardening) and `nobility/steward/systemd/gs-steward-update.timer` (Open Decision 3
  schedule, `RandomizedDelaySec=1800`, `Persistent=false`, installed **disabled**).
- **Create:** `aiserver/steward/gs_steward_s3.sh` (`apply | check | rollback`):
  - Reads `AMDSERVER_IP` and `AMDSERVER_HOSTKEY` (obtained from AMDServer's console or verified
    Titan session, NEVER from `osmon`'s `known_hosts`) from root-only
    `/root/run/steward.bootstrap.env`.
  - Creates system user `gs-steward` (`--shell /usr/sbin/nologin`, no `wheel`, no `sudo`).
  - Creates `/var/lib/gs-steward` and `/var/lib/gs-steward/keys` (`gs-steward:gs-steward 0700`),
    and `/var/lib/gstories/cell-state` (`root:gs-steward 0750`, upgraded to `gs-watch:gs-steward
    2750` once `gs-watch` exists).
  - Generates all 13 Ed25519 keypairs as `gs-steward` (`runuser -u gs-steward -- ssh-keygen ...`),
    writing **only** the `update` public key line to `/root/run/gsstew_authorized_keys.s3` (and
    saving the full 13-key public file in `/root/run/gsstew_authorized_keys.s4` for S4).
  - Installs `/usr/local/lib/gs-steward/steward.py` (`root:root 0755`),
    `/etc/gstories/steward.local.conf` (`root:gs-steward 0640`),
    `/etc/gstories/steward_known_hosts` (`root:gs-steward 0640`), untracked
    `/etc/systemd/system/gs-steward-update.service.d/10-addr.conf` (`IPAddressDeny=any`,
    `IPAddressAllow=<AMDSERVER_IP>/32`), and systemd units (asserting `gs-steward-update.timer`
    stays `disabled` and `inactive`).
- **Record:** `nobility/steward/records/s3_expression_record.md` + `amdserver/AGENT.md`.

### Deployment route & prerequisites
- **Route:** Owner root route on aiserver (verify script SHA-256 against independent Claude D6
  reviewer output); Royal chat installs `/root/run/gsstew_authorized_keys.s3` (`update` key only) to
  AMDServer `/etc/ssh/authorized_keys/gsstew` in a Titan window.
- **Prerequisites:** S1 & S2 ready; Open Decisions 3, 4, 5 settled; owner's go for S3.

### Checks (`ST-C9`, `ST-C8` aiserver half, `ST-C13` update half, `ST-C14` update unit, live `ST-C2`)
1. Run `python3 -m unittest nobility/steward/tests/test_steward.py` verifying all S3 `run-update`
   offline failure/promotion/mismatch (`ST-C13`) cases pass before deployment.
2. `ST-C9`: As `osmon`, `ls`/`cat` on `/var/lib/gs-steward/`, `/var/lib/gs-steward/keys/`,
   `/etc/gstories/steward.*` fail `EACCES`; `osmon` cannot write `/usr/local/lib/gs-steward/` or
   `/var/lib/gstories/cell-state/`. As `gs-steward`, zero access to `/var/lib/gs-watch/` or ntfy.
3. `ST-C14`: `systemctl show gs-steward-update.service` confirms all `ST-R18` directives including
   `IPAddressDeny=any` and `IPAddressAllow=<AMDSERVER_IP>/32`.
4. `gs-steward-update.timer` is `disabled` and `inactive`; manual `steward.py run-update` as
   `gs-steward` fails closed (`skip_state_missing`, 0 SSH calls).
5. Live `ST-C2`: As `gs-steward`, run hardened `ssh` with `id_ed25519_update` passing `'id'`, `-t`,
   `-A`, `-L` (with synthetic castle `unreviewed` set so `gs-update` exits `76` harmlessly): `'id'`
   ignored, forwarding/PTY refused, `refused_unreviewed` returned; remove synthetic `unreviewed`.
6. `ST-C8`: Audit `steward.py` confirming zero code paths delete `/var/lib/gs-steward/unreviewed`.

### Rollback
`sudo bash /root/run/gs_steward_s3.sh rollback`: stops/disables units, removes unit files and
`gs-steward-update.service.d/10-addr.conf`, `/usr/local/lib/gs-steward`, `/etc/gstories/steward.*`,
`/var/lib/gs-steward`, and `userdel gs-steward`.

---

## Increment S4 — State-file reader, front-door & unit actions, and arming (aiserver + action pubkeys)

### Repo files
- **Modify:** `nobility/steward/src/steward.py` — **replace S3's `skip_state_missing` stub in
  `run-update` with the ST-R13 reader and ST-R12 alerts-open gate**, and add the `act` entrypoint
  implementing `ST-R13`–`ST-R17` (`O_NOFOLLOW|O_NONBLOCK|O_CLOEXEC` + `fstat`/`st_nlink==1`/
  `(mode & 0o027)==0`/`<=4096 B`, strict JSON schema, `timestamp_epoch` freshness `<= 2700 s` /
  `<= +60 s` skew, `act.lock` vs `update.lock` split, priority order `close` → all requested and
  at-limit unit `stop`s [even during `close`, failed `gs-stop-front`, or held `update.lock`] → max
  1 under-limit `restart` per run [`spm-engine` before `spm-proxy`], state re-read before each
  action and before exit, `acted.json` + `restarts.json` pruning/corrupt-state handling, budget
  refund on refusals `77`/`78`/`79`, stop-at-limit for looping units, ST-R7 exit-code/word
  verification).
- **Create:** `nobility/steward/systemd/gs-steward-act.{service,path,timer}` (`TimeoutStartSec=600`,
  `PathChanged=/var/lib/gstories/cell-state/steward_state.json`, 5-min fallback timer, full
  `ST-R18` hardening + `/etc/systemd/system/gs-steward-act.service.d/10-addr.conf`).
- **Modify:** `nobility/steward/tests/test_steward.py` — extend offline `unittest` suite for **both
  `run-update` and `act`**: `ST-C10` (all invalid state-file cases against both entrypoints),
  `ST-C11` (`close` + requested and at-limit unit `stop`, `mark=failed` retry, mid-restart `close`,
  `pull_id` change, corrupt state), `ST-C12` (`spm-engine` before `spm-proxy`, `refused_dependency`
  budget refund, stop-at-limit, future timestamp), `ST-C13` (wrapper exit-code mismatch), and
  `ST-C15` (under-limit restart deferral under `update.lock`, plus at-limit stop still executing
  under `update.lock` and during `close`).
- **Create:** `aiserver/steward/gs_steward_s4.sh` (`apply | check | disarm | rollback`).
- **Record:** `nobility/steward/records/s4_expression_record.md` + `amdserver/AGENT.md`.

### Deployment route & prerequisites
- **Route:** Royal chat installs `/root/run/gsstew_authorized_keys.s4` (all 13 keys) onto AMDServer
  `/etc/ssh/authorized_keys/gsstew` in a Titan window; Owner deploys S4 on aiserver via root route.
- **Prerequisites:**
  - `nobility/CONTRACT_state_file.md` reviewed by both cells and **frozen** by the owner.
  - Owner settles Open Decision 2 (restart cooldown window).
  - Watcher milestones live: **W1–W4** (status, ntfy, update drift, baseline refresh), **W6 + 1
    full week of idle drop counters**, and **W7** (actively writing `steward_state.json`).
  - Owner's go for S4.

### Checks (`ST-C10`–`ST-C15`)
1. **Offline tests:** Run `python3 -m unittest nobility/steward/tests/test_steward.py` proving all
   `ST-C10`, `ST-C11` edge cases, `ST-C12` edge cases, `ST-C13`, and `ST-C15` assertions pass.
2. **`ST-C14` (act unit):** `systemctl show gs-steward-act.service` verifies all `ST-R18` directives
   and `gs-steward-act.service.d/10-addr.conf`.
3. **Live quiet-window check (`ST-C11`):** Briefly pause W7 writer; as `gs-watch`, write fresh
   `steward_state.json` with `front_door_action: "close"`, `llm-embed: "stop"`, and
   `sillytavern: "restart"`. Verify `PathChanged=` fires immediately, `/var/lib/gs-front/closed` is
   created, `stfront` stops, `llm-embed` ALSO stops, `sillytavern` is NOT restarted, remaining stack
   units stay active, `gs-steward-update` refuses, and `gs-svc restart stfront` exits `78`. Clear
   `/var/lib/gs-front/closed` and restore `stfront` + `llm-embed` via Titan window.
4. **Live quiet-window check (`ST-C12`):**
   - Stop `llm-embed`; write fresh `steward_state.json` (`pull_id: N`) requesting `restart`: verify
     it restarts once and updates `restarts.json` + `acted.json`. Stop it again and write
     `pull_id: N+1` requesting `restart`: verify `restart_limit_reached`, 0 restart calls, and
     `stop-llm-embed` keeps it stopped.
   - Stop `spm-engine` (which also stops `spm-proxy`); write `steward_state.json` requesting
     `restart spm-proxy`: verify `gs-svc` returns `refused_dependency` (`79`), `spm-engine` stays
     stopped, and `spm-proxy`'s 24 h budget is refunded. Then request `restart` for BOTH
     `spm-engine` and `spm-proxy`: verify `spm-engine` restarts first. Restore units, clean test
     `restarts.json`/`acted.json`, and re-enable W7.
5. **Live `run-update` gate check & arming:** With a fresh `alerts: "clear"` state file and a
   synthetic castle `/var/lib/gs-update/unreviewed` mark set (confirming no real mark exists
   first), run `gs-steward-update.service` once manually and verify it passes the ST-R12 gate,
   reaches `gs-update`, receives `76` (`refused_unreviewed`), and sets aiserver's `unreviewed`
   (proving S3's `skip_state_missing` stub is gone). Owner then clears both synthetic marks.
   Finally verify `gs-steward-act.{path,timer}` and `gs-steward-update.timer` are `enabled` and
   `active`, and Watcher's next pull is green.

### Rollback / Disarm
- **Immediate disarm:** `sudo bash /root/run/gs_steward_s4.sh disarm` (`systemctl disable --now
  gs-steward-act.{path,timer} gs-steward-update.timer`, keeping keys and logs intact).
- **Full rollback:**
  1. On aiserver: `sudo bash /root/run/gs_steward_s4.sh rollback` (disarms, removes `act` units,
     `gs-steward-act.service.d/10-addr.conf`, and `{restarts,acted}.json`, restores S3 `steward.py`).
  2. On AMDServer (Royal chat, Titan window): reinstall `/root/run/gsstew_authorized_keys.s3`
     (`update` key only) to `/etc/ssh/authorized_keys/gsstew` so the 12 action keys are no longer
     live on AMDServer.

---

## Contract coordination checklist (for reviewing Watcher's `nobility/CONTRACT_state_file.md`)

Verify all **14 points** before the owner freezes the contract:
1. **Neutral `setgid` path & explicit `chmod 0640`:** `/var/lib/gstories/cell-state/steward_state.json`
   (`gs-watch:gs-steward 2750` dir; Watcher atomically writes temp file, explicitly `chmod 0640`,
   then renames). Never under `0700` `/var/lib/gs-watch/`.
2. **Required Interface 1 fields & single timestamp format:** `schema_version` (`1`), monotonic
   `pull_id`, `timestamp_epoch` (integer UTC epoch seconds, max age `2700 s`, max future skew
   `60 s`), `alerts` (`"clear"` | `"open"`), `front_door_action` (`"none"` | `"close"`),
   `stfront_active` (`bool`), and per-unit `{"desired": "none"|"stop"|"restart", "observed_active":
   bool}`.
3. **`pull_id` monotonicity across reinstalls:** `pull_id = max(previous + 1, current_epoch)` so a
   watcher reinstall never resets `pull_id` below prior values; Steward also uses `!=` (different
   `pull_id`) for `close` and at-limit stops.
4. **Identical `[a-z0-9-]` unit slug dictionary:** `stfront`, `sillytavern`, `spm-proxy`,
   `spm-engine`, `llm-chat-hauhau`, `llm-embed`, with `stfront` excluded from
   `units["stfront"].desired == "stop"`.
5. **Schema-invalid `status.json` host trigger:** Watcher MUST still write a *fresh*
   `steward_state.json` with `alerts: "open", front_door_action: "close"` so Steward closes the
   front door instead of failing closed on a stale file.
6. **Who stops a looping unit at its limit:** Steward sends `stop-<slug>` when a unit hits its
   24 h restart limit (and note adding `StartLimitIntervalSec=` to AMDServer stack units as a
   separate royal-chat follow-up).
7. **Interface 2 `installing` mark & age:** Watcher H2 treats `/var/lib/gs-update/installing`
   identically to `unreviewed` for bucket-U update drift and reports `installing_age_sec`
   (int/null) in `status.json`.
8. **Interface 2 `front_closed` status:** Watcher reports `front_closed` (`bool`, presence of
   `/var/lib/gs-front/closed`) in `status.json` so Watcher distinguishes deliberate closure from a
   failed `stfront` and does not request `stfront` restarts while closed.
9. **Interface 2 `last-result.json` schema & exit-code tables:** Freeze `schema_version`,
   `timestamp_epoch`, `result` (ST-R10 10-word enum + exit codes `0`/`64`/`75`–`80`, plus ST-R7
   wrapper exit codes `0`/`64`/`77`–`79`/`81`–`83`), `changed_count` (distinct `NAME.ARCH`
   packages changed), `reboot_waiting`, `restart_waiting`, with no overwrite on
   `refused_args`/`refused_locked`/`refused_unreviewed`/`download`.
10. **Option A package-list read path:** `gsmon-dump` owner-only `detail` reads
    `/var/lib/gs-update/unreviewed` with strict line regex and byte cap.
11. **Interface 3 idempotent clearing under lock:** Owner baseline refresh opens
    `/run/gs-update.lock` **in place** (never replacing it), tightens it to `0600`, acquires
    `flock -n` (refusing and clearing nothing if an update is running), refreshes H2 bucket-U
    baselines first, then clears `/var/lib/gs-update/unreviewed`, any leftover
    `/var/lib/gs-update/installing` + `rpm-before.txt`, and `/var/lib/gs-steward/unreviewed`
    (`rm -f`). `/var/lib/gs-front/closed` is cleared separately.
12. **Watcher alerts for silent steward failures:** Alert if (a) no fresh `gs-update` result in
    `last-result.json` for > 8 days (when not paused by `unreviewed`), and (b) `stfront` is still
    active one pull after `front_door_action == "close"` was written.
13. **Watcher W4 bucket-P coverage:** Include `/etc/ssh/authorized_keys/gsstew`,
    `/etc/ssh/sshd_config.d/25-gsstew.conf` (with proposed E8 edit to royal chat),
    `/etc/sudoers.d/gsstew`, `/etc/systemd/system/stfront.service.d/20-gs-front-closed.conf`,
    `gsstew-dispatch`, `gs-update`, `gs-stop-front`, and `gs-svc`.
14. **Watcher W6 drop routing:** Route `meta skuid "gsstew"` to `drop_other`.
