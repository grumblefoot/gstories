# Steward cell build & verification plan (S1–S4)

Version 0.10 (draft), 2027-01-01. Companion to [`nobility/steward/SPEC.md`](SPEC.md) (v0.10).
**Status:** S1 is live on AMDServer (2026-12-31; S1.1 staged for the network-checks window);
S2–S4 are not built. Each increment is reviewed under `AGENTS.md` ("Build-chat flow",
applying `docs/reviewers/security-architect.md`) and requires the owner's explicit go before any
file is deployed.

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
    `"download"` only; invalid args print `REFUSED_ARGS` and exit `64`).
  - Rewrite `log()` to write strictly to the journal (`logger -t gs-update -- "$*"`) with NO `echo`
    to stdout; reserve stdout exclusively for the single uppercase status word (`<= 64 B`,
    Contract §2.5).
  - Set `umask 077`, open fd 9 on `/run/gs-update.lock`, run `chmod 0600 /run/gs-update.lock`
    before `flock -n 9` (hardening even a pre-existing `0644` lock; if locked, print
    `REFUSED_LOCKED` and exit `75`, never touching `last-run.json`, `running`, `installing`, or
    `unreviewed`).
  - Immediately after acquiring the lock, remove any stale `/run/gs-update.running` left by a
    killed prior run. Then check with `lstat` (`-e` or `-L`) whether `/var/lib/gs-update/unreviewed`
    OR `/var/lib/gs-update/installing` exists (before checking `egress-rules`); if either exists,
    leave `unreviewed`, `installing`, and `last-run.json` untouched, print `REFUSED_UNREVIEWED`,
    and exit `76`.
  - Check `egress-rules.service` active (and table present); if not, record
    `refused_egress_inactive` in `last-run.json`, print `REFUSED_EGRESS_INACTIVE`, and exit `77`.
  - Atomically write `/run/gs-update.running` (`root:root 0644`) and remove it in the `EXIT` trap.
  - Keep the `EXIT`/`INT`/`TERM`/`HUP` traps killing `gs-update-dl.service`. Run
    `gs-update-dl.service` with `RuntimeMaxSec=3000`, `StandardOutput=journal`,
    `StandardError=journal` (E8 rev 0.13; NO `| logger` pipeline so `wait "$!"` returns
    `systemd-run`'s exact exit code; exit `78` `FAILED_DOWNLOAD` on download failure, `79`
    `FAILED_CG_NOT_EMPTY` on non-empty `update_cg`). While the download runs in the background,
    poll stdout (fd 1) every 5 s for `POLLERR`/`POLLHUP` (and once more immediately before offline
    install); on disconnect, `SIGKILL` `gs-update-dl.service`, wait for `update_cg` empty, record
    `failed_download`, print `FAILED_DOWNLOAD`, and exit `78`.
  - Atomically write `/var/lib/gs-update/installing` (`root:root 0644`, Contract §2.2 JSON) and
    snapshot `rpm -qa --qf '%{NEVRA}\n' | LC_ALL=C sort` immediately BEFORE
    `dnf upgrade -y --cacheonly`.
  - Route offline `dnf upgrade` output to the journal while capturing `dnf`'s own exit code
    (`install_rc`) independently of `logger` and without `set -e` aborting, then take the
    post-install RPM snapshot.
  - Compute `packages_count` (distinct `NAME.ARCH` packages added/upgraded/removed). If
    `packages_count > 0` OR `install_rc != 0`, atomically write `/var/lib/gs-update/unreviewed`
    (`root:root 0644`, Contract §2.2 JSON schema) BEFORE `needs-restarting`.
  - Run offline `dnf -C --repo=fedora --repo=updates needs-restarting` and `... -s` (logging raw
    `rc` to journal), PLUS scan `/proc/<pid>/maps` across active stack unit cgroups (`stfront`,
    `sillytavern`, `spm-proxy`, `spm-engine`, `llm-embed`, `forebuilding`, and the `llm-chat@*`
    instance in `{"active", "activating", "reloading", "deactivating"}` — ranking `active` first,
    then lexicographically — or else the single enabled `llm-chat@*` symlink in
    `/etc/systemd/system/multi-user.target.wants/` per Contract v1.1 §1.3/§2.3 and W1.2) for
    `(deleted)` files under `/usr/` (taking PIDs strictly from `cgroup.procs`, enforcing per-file
    byte and total wall-clock caps per N3, adding affected stack unit count to
    `services_waiting_count`, and computing `reboot_or_restart_waiting`).
  - Atomically write `/var/lib/gs-update/last-run.json` (`root:root 0644`, Contract §2.3 schema,
    skipping `REFUSED_ARGS`, `REFUSED_LOCKED`, `REFUSED_UNREVIEWED`, and `download` mode), THEN
    remove this run's `/var/lib/gs-update/installing` and `/run/gs-update.running`. On
    `ok_installed` or `failed_install`, for each of `gsmon-hash.service` and `gsmon-status.service`
    independently, if the unit exists (`systemctl cat <unit> >/dev/null 2>&1`), run
    `timeout 120 systemctl restart <unit> >/dev/null 2>&1 || log "<unit> refresh failed"`. Print
    the single uppercase status word and exit with the exact ST-R10 exit code (`0`/`64`/`75`–`80`).
- **Create:** `amdserver/e8/s1_gs_update_deploy.sh` (`apply | check | rollback`, backing up
  `/usr/local/sbin/gs-update` to `/root/s1-backup/gs-update.pre-s1`).
- **Record:** `amdserver/e8/s1_expression_record.md` + `amdserver/AGENT.md` (and live `~/AGENT.md`).

### Interim owner-only mark clearing (until Watcher W4's baseline refresh lands)
When a real update creates `/var/lib/gs-update/unreviewed` (or leaves `installing`) before W4
exists, first confirm no `dnf` or `rpm` process is running. If `/var/lib/gs-update/installing`
exists (with or without `unreviewed`), inspect `dnf history info last` and `journalctl -t gs-update`
and finish or undo any interrupted transaction first. Then inspect `/var/lib/gs-update/unreviewed`
in a Titan window, record the reviewed package update in `amdserver/AGENT.md` (and live
`~/AGENT.md`), and clear by opening `/run/gs-update.lock` **in place** (never replacing it) and
refusing if locked (`flock -n`):
`sudo bash -c 'umask 077; exec 9>>/run/gs-update.lock; chmod 0600 /run/gs-update.lock; flock -n 9 || { echo "update running; nothing cleared"; exit 75; }; rm -f /var/lib/gs-update/unreviewed /var/lib/gs-update/installing /run/gs-update.running'`.

### Deployment route & prerequisites
- **Route:** Royal chat, in an owner-opened Titan SSH window.
- **Prerequisites:** `SPEC.md` v0.10 + `PLAN.md` v0.10 reviewed, E8 rev 0.14 signed off (done,
  `ANSWERS.md`), Owner Decision 4 + N1 approved (done, `ANSWERS.md`),
  `nobility/CONTRACT_state_file.md` frozen as v1.1 by the owner (done, `ANSWERS.md`), and
  owner's hash check + go for S1/S1.1.

### Checks (`ST-C7`, `ST-C8` castle half)
1. Confirm no real `/var/lib/gs-update/unreviewed` or `installing` exists before synthetic tests.
2. Verify `/run/gs-update.lock` is created `0600` (and test with a pre-existing `0644` lock file,
   proving `gs-update` tightens it to `0600`), and verify `dnf5 needs-restarting` runs offline.
3. `download` mode: stdout `<= 64 B` (`DOWNLOAD_ONLY_OK`, exit `0`), full `dnf` output in journal,
   `update_cg` empty, `last-run.json` untouched, no `unreviewed`, `/run/gs-update.running` cleaned up.
4. `flock` contention: exit `75` (`REFUSED_LOCKED`), `last-run.json` untouched; also verify the
   interim owner clearing command refuses (exit `75`) and removes nothing while synthetic marks are
   present and the lock is held.
5. Synthetic `unreviewed` (file + symlink): exit `76` (`REFUSED_UNREVIEWED`), zero downloads,
   `unreviewed` and `last-run.json` untouched; remove synthetic file.
6. Synthetic leftover `installing` (file and symlink), both with and without `unreviewed`: exit
   `76` (`REFUSED_UNREVIEWED`), zero downloads, both marks and `last-run.json` unchanged (and any
   stale `/run/gs-update.running` cleared after acquiring the lock); remove synthetic files.
7. `REFUSED_EGRESS_INACTIVE` (quiet window or unit-level test): exits `77` and records
   `refused_egress_inactive` in `last-run.json`.
8. SSH drop mid-download (test **both** with a terminal `ssh -t` and without a terminal) & forced
   download failure: `gs-update-dl.service` killed, `update_cg` empty, nothing installed (exit `78`,
   `FAILED_DOWNLOAD`).
9. Known-positive deleted-`/usr/` mapping check: verify `services_waiting_count` rises and
   `reboot_or_restart_waiting=true` when a monitored test process maps a deleted file under `/usr/`.
10. Live `sudo /usr/local/sbin/gs-update` in a quiet window: verify `OK_NONE` (`0`) or
    `OK_INSTALLED` (`0`, `unreviewed` + `last-run.json` written, `installing` and `running`
    removed), **0 `egress` drops** during offline `needs-restarting`, and 0 SELinux AVCs. Record
    runtime and `dnf5` findings in `SPEC.md` §9.
11. `gsmon` refresh independence: test post-install refresh with (a) neither `gsmon-hash` nor
    `gsmon-status` present, (b) only `gsmon-status` present, and (c) a failing `gsmon-hash` unit —
    verify `gsmon-status` still runs, `running` is already removed before refresh, and the final
    stdout status word is always printed.
12. Audit `gs-update` for zero paths removing/overwriting an existing `/var/lib/gs-update/unreviewed`
    or a pre-existing `/var/lib/gs-update/installing`.

### Rollback
- **From S1.1 back to S1 (preserving S1's guards):** Stage S1.1 in its own root-owned directory
  (e.g., `/root/run/s1_1/` with `h1/gs-update`), leaving `/root/run/w1s1/h1/gs-update` at S1
  (`72187d3e`). To revert S1.1 back to S1, run
  `sudo bash /root/run/w1s1/s1_gs_update_deploy.sh apply`.
- **Full rollback to pre-S1:** `sudo bash /root/run/w1s1/s1_gs_update_deploy.sh rollback`:
  - **Refuses** if `/etc/sudoers.d/gsstew` exists (never expose unguarded `gs-update` to `gsstew`).
  - Preserves any real `/var/lib/gs-update/unreviewed` or `/var/lib/gs-update/installing` mark
    (never `rm -rf /var/lib/gs-update/`), warning that pre-S1 does not honor them.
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
  units with `64`; for `llm-chat` per Owner N1 / Contract §1.3: `stop` stops all loaded
  `llm-chat@*.service`, `restart` targets the single enabled `llm-chat@*.service` and refuses with
  `83` `state=unknown` if not exactly one is enabled, never guessing `hauhau`); refuses `restart
  stfront` if `closed` exists (`78`); refuses `restart llm-chat` if `heat-trip` exists (`77`);
  refuses `restart spm-proxy` unless `spm-engine` is active (`79`); runs `systemctl reset-failed`
  before `restart`; emits ST-R7 fixed-word line and exits `0` or `83`.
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
- **E8 bucket-P status:** Done in E8 rev 0.13 (`ANSWERS.md`: `25-gsstew.conf` and `20-gsmon.conf`
  are in bucket P).

### Deployment route & prerequisites
- **Route:** Royal chat, in an owner-opened Titan SSH window during a **quiet window** (restarting
  `egress-rules.service` restarts the stack, and `ST-C11` includes one real reboot while closed).
- **Prerequisites:** S1 deployed, Decision 1 + Owner N1 approved (done, `ANSWERS.md`), owner's go
  for S2.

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
   `heat-trip` (`77`), `front-closed` (`78`), `spm-proxy` when `spm-engine` is stopped (`79`), and
   `restart llm-chat` when 0 or >1 `llm-chat@*.service` profiles are enabled (`83`, never guessing
   `hauhau`).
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
   `-t`, `-A`, and `-L`: all ignored/refused, `REFUSED_UNREVIEWED` (`76`) returned, 0 SELinux AVCs;
   remove the synthetic `unreviewed` mark (and temporary key if used).
8. `ST-C8` & final check: Audit S2 wrappers + `sudoers` for zero paths removing/overwriting
   `unreviewed`, `installing`, or `closed`; **confirm `/var/lib/gs-front/closed` is absent and
   `stfront.service` is `active`** before closing the window.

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
  ST-R10 exit-code/word table verification, fail-closed `unreviewed` marking). Because Watcher W7
  is not deployed yet and S4 wires the ST-R13 state-file reader, S3's `run-update` keeps a
  `skip_state_missing` stub that always refuses live runs until S4 replaces it.
- **Create:** `nobility/steward/tests/test_steward.py` (S3 offline `unittest` suite with mock `ssh`
  and a test-only gate living strictly in `test_steward.py` — never as a flag or env var in
  `steward.py` — covering `update-inflight` promotion, oversized/hostile stdout, SSH exit `255`,
  and ST-R10 exit-code/result mismatch `ST-C13`; `ST-C10` state-file validation tests are added in
  S4 alongside the ST-R13 reader).
- **Create:** `nobility/steward/systemd/gs-steward-update.service` (`TimeoutStartSec=4500`, full
  `ST-R18` hardening) and `nobility/steward/systemd/gs-steward-update.timer` (Decision 3 approved
  schedule: Sunday 04:00, `RandomizedDelaySec=1800`, `Persistent=false`, installed **disabled**).
- **Create:** `aiserver/steward/gs_steward_s3.sh` (`apply | check | rollback`):
  - Reads `AMDSERVER_IP` and `AMDSERVER_HOSTKEY` (obtained from AMDServer's console or verified
    Titan session, NEVER from `osmon`'s `known_hosts`) from root-only
    `/root/run/steward.bootstrap.env`.
  - Creates system user `gs-steward` (`--shell /usr/sbin/nologin`, no `wheel`, no `sudo`).
  - Creates `/var/lib/gs-steward` and `/var/lib/gs-steward/keys` (`gs-steward:gs-steward 0700`),
    and `/var/lib/gs-cells/watcher-state` (`root:gs-steward 0750`, upgraded to `gs-watch:gs-steward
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
- **Prerequisites:** S1 & S2 ready; Decisions 3, 4, 5 approved (done, `ANSWERS.md`); owner's go
  for S3.

### Checks (`ST-C9`, `ST-C8` aiserver half, `ST-C13` update half, `ST-C14` update unit, live `ST-C2`)
1. Run `python3 -m unittest nobility/steward/tests/test_steward.py` verifying all S3 `run-update`
   offline failure/promotion/mismatch (`ST-C13`) cases pass before deployment.
2. `ST-C9`: As `osmon`, `ls`/`cat` on `/var/lib/gs-steward/`, `/var/lib/gs-steward/keys/`,
   `/etc/gstories/steward.*` fail `EACCES`; `osmon` cannot write `/usr/local/lib/gs-steward/` or
   `/var/lib/gs-cells/watcher-state/`. As `gs-steward`, zero access to `/var/lib/gs-watch/` or
   ntfy.
3. `ST-C14`: `systemctl show gs-steward-update.service` confirms all `ST-R18` directives including
   `IPAddressDeny=any` and `IPAddressAllow=<AMDSERVER_IP>/32`.
4. `gs-steward-update.timer` is `disabled` and `inactive`; manual `steward.py run-update` as
   `gs-steward` fails closed (`skip_state_missing`, 0 SSH calls).
5. Live `ST-C2`: As `gs-steward`, run hardened `ssh` with `id_ed25519_update` passing `'id'`, `-t`,
   `-A`, `-L` (with synthetic castle `unreviewed` set so `gs-update` exits `76` harmlessly): `'id'`
   ignored, forwarding/PTY refused, `REFUSED_UNREVIEWED` returned; remove synthetic `unreviewed`.
6. `ST-C8`: Audit `steward.py` confirming zero code paths delete `/var/lib/gs-steward/unreviewed`.

### Rollback
`sudo bash /root/run/gs_steward_s3.sh rollback`: stops/disables units, removes unit files and
`gs-steward-update.service.d/10-addr.conf`, `/usr/local/lib/gs-steward`, `/etc/gstories/steward.*`,
`/var/lib/gs-steward`, removes `/var/lib/gs-cells/watcher-state` if empty (or resets its group to
`root` so it is never left owned by a deleted group), and runs `userdel gs-steward`.

---

## Increment S4 — State-file reader, front-door & unit actions, and arming (aiserver + action pubkeys)

### Repo files
- **Modify:** `nobility/steward/src/steward.py` — **replace S3's `skip_state_missing` stub in
  `run-update` with the ST-R13 reader and ST-R12 alerts-open gate**, and add the `act` entrypoint
  implementing `ST-R13`–`ST-R17` (`O_NOFOLLOW|O_NONBLOCK|O_CLOEXEC` + `fstat`/`st_nlink==1`/
  `gid == gs-steward`/`(mode & 0o7777) == 0o640`/`<= 4096 B` (S6), strict JSON schema (including
  N4 `source_status_at` cross-field checks and R3 Note 5 containment handling of combined `close` +
  `restart`), exact zero-padded UTC `generated_at`
  freshness `<= 2400 s` / `<= +60 s` skew, `act.lock` vs `update.lock` split, priority order
  `close` → all requested and fresh-status-guarded at-limit unit `stop`s [even during `close`,
  failed `gs-stop-front`, or held `update.lock`] → max 1 under-limit `restart` per run
  [`spm-engine` before `spm-proxy`, with proactive `spm-proxy` suppression when `spm-engine` is
  latched `"stop"` or at its 24 h limit per N-f/N5], `state.json` re-read before each action and
  before exit, `acted.json`-before-`restarts.json` write order, pruning/corrupt-state handling,
  budget refund on refusals `77`/`78`/`79`, ST-R7 exit-code/word verification).
- **Create:** `nobility/steward/systemd/gs-steward-act.{service,path,timer}` (`TimeoutStartSec=600`,
  `PathChanged=/var/lib/gs-cells/watcher-state/state.json`, 5-min fallback timer, full
  `ST-R18` hardening + `/etc/systemd/system/gs-steward-act.service.d/10-addr.conf`).
- **Modify:** `nobility/steward/tests/test_steward.py` — extend offline `unittest` suite for **both
  `run-update` and `act`**: `ST-C10` (all invalid state-file cases against both entrypoints,
  including wrong `gid`, non-`0640` modes, N4 `source_status_at` cross-field violations, unpadded
  timestamps, `> 2400 s`, and the frozen v1.0 golden `state.json` fixture), `ST-C11` (`close` +
  requested and at-limit unit `stop`, `mark=failed` retry, mid-restart `close`, `generated_at`
  change, corrupt state), `ST-C12` (0 stop calls on 5-min tick / stale `source_status_at` /
  backward clock step; `spm-engine` before `spm-proxy`, proactive `spm-proxy` suppression when
  `spm-engine` is latched `"stop"` or at its 24 h limit, `refused_dependency` budget refund,
  stop-at-limit, future timestamp), `ST-C13` (wrapper exit-code mismatch), and `ST-C15`
  (under-limit restart deferral under `update.lock`, plus at-limit stop still executing under
  `update.lock` and during `close`).
- **Create:** `aiserver/steward/gs_steward_s4.sh` (`apply | check | disarm | rollback`; `apply`
  sets `steward_armed_at` to current UTC in `/etc/gs-watch/config.json` per Contract §2.4 N6,
  `check` verifies it is a valid non-future UTC timestamp, and `disarm`/`rollback` reset it to
  `null`).
- **Record:** `nobility/steward/records/s4_expression_record.md` + `amdserver/AGENT.md`.

### Deployment route & prerequisites
- **Route:** Royal chat installs `/root/run/gsstew_authorized_keys.s4` (all 13 keys) onto AMDServer
  `/etc/ssh/authorized_keys/gsstew` in a Titan window; Owner deploys S4 on aiserver via root route.
- **Prerequisites:**
  - `nobility/CONTRACT_state_file.md` frozen as v1.0 by the owner.
  - E8 rev 0.14 (`installing` mark in update-drift relaxation) — done (`ANSWERS.md`).
  - Decision 2 approved (done, `ANSWERS.md`).
  - Watcher milestones live: **W1–W4** (status, ntfy, update drift, baseline refresh), **W6 + 1
    full week of idle drop counters**, and **W7** (actively writing `state.json`).
  - Owner's go for S4.

### Checks (`ST-C10`–`ST-C15`)
1. **Offline tests:** Run `python3 -m unittest nobility/steward/tests/test_steward.py` proving all
   `ST-C10`, `ST-C11` edge cases, `ST-C12` edge cases, `ST-C13`, and `ST-C15` assertions pass.
2. **`ST-C14` (act unit):** `systemctl show gs-steward-act.service` verifies all `ST-R18` directives
   and `gs-steward-act.service.d/10-addr.conf`.
3. **Live quiet-window check (`ST-C11`):** Pause W7 writer (keep paused through check 5); as
   `gs-watch`, write fresh `state.json` with `front_door: "close"`, `unit_actions: {"llm-embed":
   "stop", "sillytavern": "restart"}`. Verify `PathChanged=` fires immediately,
   `/var/lib/gs-front/closed` is created, `stfront` stops, `llm-embed` ALSO stops, `sillytavern` is
   NOT restarted, remaining stack units stay active, `gs-steward-update` refuses, and `gs-svc
   restart stfront` exits `78`. Clear `/var/lib/gs-front/closed` and restore `stfront` +
   `llm-embed` via Titan window.
4. **Live quiet-window check (`ST-C12`):**
   - Stop `llm-embed`; write fresh `state.json` (`generated_at: T1`) requesting `restart`: verify
     it restarts once and updates `acted.json` then `restarts.json`. Stop it again and write
     `generated_at: T2 > T1` with `source_status_at > restarts["llm-embed"] + 180` requesting
     `restart`: verify `restart_limit_reached`, 0 restart calls, and `stop-llm-embed` keeps it
     stopped.
   - Stop `spm-engine` (which also stops `spm-proxy`); write `state.json` requesting
     `restart spm-proxy`: verify `gs-svc` returns `refused_dependency` (`79`), `spm-engine` stays
     stopped, and `spm-proxy`'s 24 h budget is refunded. Then request `restart` for BOTH
     `spm-engine` and `spm-proxy`: verify `spm-engine` restarts first. Restore units and clean test
     `restarts.json`/`acted.json`.
5. **Live `run-update` gate check & arming (W7 still paused):** Write a full, valid fresh
   `state.json` with `update_gate: "clear"`, `unreviewed_on_castle: false`, and `front_door:
   "normal"`. Confirm no real castle `/var/lib/gs-update/unreviewed` exists, set a synthetic
   castle `unreviewed` mark, and run `gs-steward-update.service` once manually: verify it passes
   the ST-R12 gate, reaches `gs-update`, receives `76` (`REFUSED_UNREVIEWED`), and sets aiserver's
   `unreviewed` (proving S3's `skip_state_missing` stub is gone). Owner then clears both synthetic
   marks and **re-enables W7**. Finally verify `steward_armed_at` is set to a valid non-future UTC
   timestamp in `/etc/gs-watch/config.json` (N6), `gs-steward-act.{path,timer}` and
   `gs-steward-update.timer` are `enabled` and `active`, and Watcher's next pull is green.

### Rollback / Disarm
- **Immediate disarm:** `sudo bash /root/run/gs_steward_s4.sh disarm` (`systemctl disable --now
  gs-steward-act.{path,timer} gs-steward-update.timer`, resets `steward_armed_at` to `null` in
  `/etc/gs-watch/config.json`, keeping keys and logs intact).
- **Full rollback:**
  1. On aiserver: `sudo bash /root/run/gs_steward_s4.sh rollback` (disarms, resets
     `steward_armed_at` to `null`, removes `act` units, `gs-steward-act.service.d/10-addr.conf`,
     and `{restarts,acted}.json`, restores S3 `steward.py`).
  2. On AMDServer (Royal chat, Titan window): reinstall `/root/run/gsstew_authorized_keys.s3`
     (`update` key only) to `/etc/ssh/authorized_keys/gsstew` so the 12 action keys are no longer
     live on AMDServer.

---

## Contract coordination status (`nobility/CONTRACT_state_file.md` v1.1 frozen)

Contract v1.1 (`116a9dfa…e146`) and its 32 golden examples (`nobility/CONTRACT_state_file_examples.json`,
`3fb46b52…0e00`) are **frozen** on `main` (owner, 2026-12-31, after Steward's 3/3 `FITS` check).
S1.1 aligns `gs-update` with v1.1 (`forebuilding.service` in `STATIC_STACK_UNITS` and W1.2's
`.wants/` fallback scan); S2–S4 build against v1.1.
