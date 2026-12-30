# Steward cell build & verification plan (S1–S4)

Version 0.1 (draft), 2026-12-29. Companion to [`cells/steward/SPEC.md`](SPEC.md) (v0.2).
**Nothing here is built.** Each increment requires an independent D6 review (Claude, using
`.claude/agents/security-architect.md`) and the owner's explicit go before any file is deployed.

## Ordering & deployment overview

All four increments follow `S1 -> S2 -> S3 -> S4`. One optional optimization between S2 and S3: if
the owner runs S3's aiserver root-route script first (creating `gs-steward` and generating the 13
Ed25519 keypairs on aiserver, with the timer disabled), S2's royal-chat Titan window can install the
real public keys onto AMDServer in a **single** Titan window instead of testing S2 with a throwaway
key and opening a second Titan window in S3.

---

## Increment S1 — Castle-side `gs-update` guards & Interface 2 marks (AMDServer)

### Repo files
- **Modify:** `amdserver/e8/h1/gs-update`
  - Set `export LC_ALL=C PATH=/usr/sbin:/usr/bin`; validate args (`""` or `"download"` only).
  - Acquire `/run/gs-update.lock` (`flock -n 9`; exit `75`, `result=refused_locked`, never touch
    `last-result.json`).
  - Check `[[ -e /var/lib/gs-update/unreviewed || -L /var/lib/gs-update/unreviewed ]]` (exit `76`,
    `result=refused_unreviewed`, never touch `unreviewed` or `last-result.json`).
  - Check `egress-rules.service` active (exit `1`, `result=refused_no_egress`).
  - Route all download and offline `dnf upgrade` output strictly to `logger -t gs-update` (remove
    `-s` and `tail -40`).
  - Capture before/after `rpm -qa --qf '%{NEVRA}\n' | LC_ALL=C sort` snapshots around
    `install_rc=0; dnf upgrade -y --cacheonly "${REPO[@]}" 2>&1 | logger -t gs-update || install_rc=$?`.
  - Compute `changed` (distinct `NAME.ARCH` packages added/upgraded/removed). If `changed > 0`,
    atomically write `/var/lib/gs-update/unreviewed` (`root:root 0644`) before `needs-restarting`.
  - Run two offline DNF5 checks (`dnf -C --repo=fedora --repo=updates needs-restarting` and
    `... -s`) with exit codes guarded under `set -e`.
  - Atomically write `/var/lib/gs-update/last-result.json` (`root:root 0644`, skipping
    `refused_locked`, `refused_unreviewed`, and `download` mode) and print the single `<= 256 B`
    fixed-word stdout line.
- **Create:** `amdserver/e8/s1_gs_update_deploy.sh` (`apply | check | rollback`, backing up
  `/usr/local/sbin/gs-update` to `/root/s1-backup/gs-update.pre-s1`).
- **Record:** `amdserver/e8/s1_expression_record.md` + `amdserver/AGENT.md` (and live `~/AGENT.md`).

### Target paths on AMDServer
- `/usr/local/sbin/gs-update` (`root:root 0755`, `bin_t`, bucket P)
- `/var/lib/gs-update/` (`root:root 0755`, `var_lib_t`)
- `/var/lib/gs-update/last-result.json` and `/var/lib/gs-update/unreviewed` (`root:root 0644`)

### Deployment route & prerequisites
- **Route:** Royal chat, in an owner-opened Titan SSH window.
- **Prerequisites:** `SPEC.md` Claude D6 LGTM, Interface 2 field names agreed with Watcher chat,
  Owner confirms Open Decision 4, owner's go for S1.

### Checks (`ST-C7`, `ST-C8` castle half)
1. `sudo /usr/local/sbin/gs-update download`: verify stdout `<= 256 B` matching `download_only_ok`,
   full `dnf` output in `journalctl -t gs-update`, `update_cg` empty, no `unreviewed` created.
2. Hold `flock -x /run/gs-update.lock` in background; run `gs-update`: exit `75`, `refused_locked`,
   `last-result.json` untouched.
3. Create synthetic `/var/lib/gs-update/unreviewed` (test regular file and symlink); run
   `gs-update`: exit `76`, `refused_unreviewed`, zero downloads, `unreviewed` and `last-result.json`
   untouched; remove test file.
4. Run `sudo /usr/local/sbin/gs-update` in a quiet window: verify `no_updates` (0 changes → no
   `unreviewed`) or `ok` (>=1 changes → `unreviewed` + `last-result.json`), **0 `egress` drops**
   during offline `needs-restarting`, and 0 SELinux AVCs. Record runtime and `dnf5` findings in
   `SPEC.md` §9.
5. Audit `gs-update` for zero delete/truncate paths targeting `/var/lib/gs-update/unreviewed`.

### Rollback
`sudo bash /root/s1_gs_update_deploy.sh rollback`: restores pre-S1 `/usr/local/sbin/gs-update`
(`0755`, `restorecon`), removes `/var/lib/gs-update/`, verifies pre-S1 SHA-256.

---

## Increment S2 — `gsstew` account, SSH/dispatch boundary, wrappers, `sudoers.d`, egress rule 2 (AMDServer)

### Repo files
- **Create:** `amdserver/e8/s2/gsstew-dispatch` (`root:root 0755`, `bin_t`): `unset
  SSH_ORIGINAL_COMMAND`, requires `$# -eq 2 && "$1" == "-c"`, hardcoded `case "$2"` executing
  exact `/usr/bin/sudo -n /usr/local/sbin/...` from `SPEC.md` ST-R6, `* ) exit 64 ;;`.
- **Create:** `amdserver/e8/s2/gs-stop-front` (`root:root 0755`, `bin_t`): `$# -eq 0`, stops
  `stfront.service`, maps `systemctl is-active` through hardcoded `case` to
  `active|inactive|failed|activating|deactivating|unknown`, prints `gs-stop-front state=<word>`.
- **Create:** `amdserver/e8/s2/gs-svc` (`root:root 0755`, `bin_t`): `$# -eq 2`, `$1` in
  `{stop, restart}`, `$2` mapped from `[a-z0-9-]` slug to allowlisted unit (refuses `stop stfront`
  and all protected/unknown units with exit `64`, `result=refused_unit`); checks
  `/var/lib/gsmon/heat-trip` before `restart llm-chat-hauhau` (exit `77`, `result=refused_heat_trip`);
  runs `systemctl reset-failed` before `restart`; emits `gs-svc action=<act> unit=<slug> result=<ok|failed> state=<word>`.
- **Create:** `amdserver/e8/s2/gsstew.sudoers` (`/etc/sudoers.d/gsstew`, `root:root 0440`):
  `Defaults:gsstew !requiretty, !fqdn, env_reset, !mail_badpass, !lecture, secure_path="/usr/sbin:/usr/bin"`,
  exact `NOPASSWD:` lines with trailing `""` for `gs-update ""` and `gs-stop-front ""`.
- **Create:** `amdserver/e8/s2/25-gsstew.sshd.conf` template (populated at install with aiserver's
  LAN IPv4, never committed): `AllowUsers gsstew@<addr>`, `Match User gsstew` (ST-R5), `Match all`.
- **Modify:** `amdserver/e8/h1/egress.nft`: add `meta skuid "gsstew" counter drop` in rule 2 (or
  `goto drop_other` if Watcher W6 has already landed).
- **Create:** `amdserver/e8/s2/s2_build.sh` (`prep | apply | cancel | rollback | unprep`) with
  5-minute dead-man's switch (`s2-deadman.timer`), restarting `tailscaled`, all 7a stack units, and
  `spm-postgres.service` (`user@986.service`) in both `apply` and `rollback`.
- **Record:** `amdserver/e8/s2_expression_record.md` + `amdserver/AGENT.md`.

### Target paths on AMDServer
- System user `gsstew` (`--no-create-home --home-dir /`, shell `/usr/local/bin/gsstew-dispatch`,
  password `*`)
- `/etc/ssh/authorized_keys/gsstew` (`root:gsstew 0640`, `etc_t`, bucket P)
- `/etc/ssh/sshd_config.d/25-gsstew.conf` (`root:root 0600`, `etc_t`, bucket P)
- `/etc/sudoers.d/gsstew` (`root:root 0440`, `etc_t`, bucket P)
- `/usr/local/bin/gsstew-dispatch`, `/usr/local/sbin/gs-stop-front`, `/usr/local/sbin/gs-svc`
  (`root:root 0755`, `bin_t`, bucket P)
- `/etc/nftables/egress.nft` (`root:root 0644`, `etc_t`, bucket P)

### Deployment route & prerequisites
- **Route:** Royal chat, in an owner-opened Titan SSH window during a **quiet window** (restarting
  `egress-rules.service` restarts the stack).
- **Prerequisites:** S1 deployed (or bundled), Owner settles Open Decision 1, owner's go for S2.

### Checks (`ST-C1`–`ST-C6`, `ST-C8` wrappers half)
1. Keep a separate Titan lifeline session open; run `s2_build.sh prep && s2_build.sh apply`; verify
   admin login from a **new** SSH session, `@tailscaled_cg` non-empty, all stack units +
   `spm-postgres` + `tailscaled` active; run `s2_build.sh cancel`.
2. `ST-C1`: `sshd -T -C user=gsstew,addr=<aiserver-LAN>` verifies all ST-R5 directives; non-aiserver
   address refused; `25-gsstew.conf` ends with `Match all`.
3. `ST-C3`: `visudo -cf /etc/sudoers.d/gsstew` OK; `sudo -l -U gsstew` lists only exact wrappers
   with `""` on zero-arg commands.
4. `ST-C4`: Direct root calls to `gs-svc` for `egress-rules`, `tailscaled`, `sshd`, `gpu-tune`,
   `gs-heat-guard`, `stop stfront`, and `../etc/passwd` all exit `64` (`result=refused_unit`).
5. `ST-C5`: With synthetic `/var/lib/gsmon/heat-trip`, `gs-svc restart llm-chat-hauhau` exits `77`
   (`result=refused_heat_trip`) before invoking `systemctl`; remove synthetic trip file.
6. `ST-C6`: `nft list table inet egress` shows `gsstew` in rule 2; test socket connect as `gsstew`
   fails and increments drop counter; `sudo -u gsstew /usr/local/bin/gsstew-dispatch -c stop-front`
   (in quiet window, restarting `stfront` after) increments **0 drops** and **0 AVCs**.
7. `ST-C2`: Over SSH with a `gsstew` key (real S3 key or temporary S2 key removed after), test
   `'id'`, `-t`, `-A`, and `-L`: all ignored/refused, 0 SELinux AVCs.
8. `ST-C8`: Audit all S2 wrappers + `sudoers` for zero paths modifying `/var/lib/gs-update/unreviewed`.

### Rollback
Auto-rollback at 5 min if `s2-deadman.timer` is not cancelled, or `sudo bash /root/s2_build.sh
rollback && sudo bash /root/s2_build.sh unprep` (restores `egress.nft`, removes `25-gsstew.conf`,
`authorized_keys/gsstew`, `sudoers.d/gsstew`, wrappers, and `gsstew` user, reloads `sshd`, restarts
`egress-rules` + `tailscaled` + stack + `spm-postgres`).

---

## Increment S3 — `gs-steward` account, keygen, root-owned code, & disabled timer (aiserver + pubkeys)

### Repo files
- **Create:** `cells/steward/src/steward.py` (stdlib-only Python 3.15): S3 entrypoints
  `check-config` and `run-update` implementing `ST-R12`, `ST-R13`, `ST-R17` (hardened `ssh -F
  /dev/null ...`, 256 B stdout cap, fail-closed `unreviewed` marking).
- **Create:** `cells/steward/systemd/gs-steward-update.service` (`TimeoutStartSec=4200`, full
  `ST-R18` hardening) and `cells/steward/systemd/gs-steward-update.timer` (Open Decision 3
  schedule, `RandomizedDelaySec=1800`, `Persistent=false`, installed **disabled**).
- **Create:** `aiserver/steward/gs_steward_s3.sh` (`apply | check | rollback`):
  - Reads `AMDSERVER_IP` and `AMDSERVER_HOSTKEY` from root-only `/root/run/steward.bootstrap.env`
    (never in git).
  - Creates system user `gs-steward` (`--shell /usr/sbin/nologin`, no `wheel`, no `sudo`).
  - Creates `/var/lib/gs-steward` and `/var/lib/gs-steward/keys` (`gs-steward:gs-steward 0700`),
    and `/var/lib/gstories/cell-state` (`root:gs-steward 0750`, upgraded to `gs-watch:gs-steward
    2750` once `gs-watch` exists).
  - Generates the 13 Ed25519 keypairs as `gs-steward` (`runuser -u gs-steward -- ssh-keygen ...`),
    writing public-only `restrict,from=...,command=...` lines to `/root/run/gsstew_authorized_keys`
    for AMDServer deployment.
  - Installs `/usr/local/lib/gs-steward/steward.py` (`root:root 0755`),
    `/etc/gstories/steward.local.conf` (`root:gs-steward 0640`),
    `/etc/gstories/steward_known_hosts` (`root:gs-steward 0640`), and systemd units (asserting
    `gs-steward-update.timer` stays `disabled` and `inactive`).
- **Record:** `cells/steward/records/s3_expression_record.md` + `amdserver/AGENT.md` when pubkeys
  land.

### Deployment route & prerequisites
- **Route:** Owner root route on aiserver (verify script SHA-256 against independent Claude D6
  reviewer output); Royal chat installs `/etc/ssh/authorized_keys/gsstew` on AMDServer in a Titan
  window.
- **Prerequisites:** S1 & S2 ready; Open Decisions 3, 4, 5 settled; owner's go for S3.

### Checks (`ST-C9`, `ST-C8` aiserver half, live `ST-C1`/`ST-C2`)
1. `ST-C9`: As `osmon`, verify `ls`/`cat` on `/var/lib/gs-steward/`, `/var/lib/gs-steward/keys/`,
   `/etc/gstories/steward.local.conf`, and `/etc/gstories/steward_known_hosts` all fail `EACCES`;
   verify `osmon` cannot write `/usr/local/lib/gs-steward/` or `/var/lib/gstories/cell-state/`. As
   `gs-steward`, verify zero access to `/var/lib/gs-watch/` or ntfy config/tokens.
2. Verify `gs-steward-update.timer` is `disabled` and `inactive`, and running `steward.py
   run-update` manually as `gs-steward` fails closed (`skip_state_missing`, 0 SSH calls).
3. Live `ST-C2`: As `gs-steward`, run hardened `ssh` with `id_ed25519_update` passing `'id'`, `-t`,
   `-A`, `-L` (with a synthetic castle `unreviewed` mark set so `gs-update` exits `76` harmlessly):
   verify `'id'` ignored, forwarding/PTY refused, and `gs-update` returns `refused_unreviewed`.
4. `ST-C8`: Audit `steward.py` confirming zero code paths delete `/var/lib/gs-steward/unreviewed`.

### Rollback
`sudo bash /root/run/gs_steward_s3.sh rollback`: stops/disables units, removes unit files,
`/usr/local/lib/gs-steward`, `/etc/gstories/steward.{local.conf,known_hosts}`, `/var/lib/gs-steward`,
and `userdel gs-steward`.

---

## Increment S4 — State-file reader, front-door & unit actions, and arming (aiserver)

### Repo files
- **Modify:** `cells/steward/src/steward.py` — add `act` entrypoint implementing `ST-R13`–`ST-R17`
  (`O_NOFOLLOW` + `fstat`/`st_nlink==1`/`(mode & 0o027)==0`/`<=4096 B`, strict JSON schema,
  freshness `<= 2700 s` / `<= +60 s` skew, `act.lock` vs `update.lock` split, `acted.json` pull-ID
  deduplication, `restarts.json` 24 h cooldown written before SSH, host-level trigger precedence).
- **Create:** `cells/steward/systemd/gs-steward-act.{service,path,timer}` (`TimeoutStartSec=180`,
  `PathChanged=/var/lib/gstories/cell-state/steward_state.json`, 5-min fallback timer, full
  `ST-R18` hardening).
- **Create:** `cells/steward/tests/test_steward.py` (offline stdlib `unittest` suite with mock
  `ssh` covering `ST-C10`, `ST-C12`, `ST-C13`).
- **Create:** `aiserver/steward/gs_steward_s4.sh` (`apply | check | disarm | rollback`).
- **Record:** `cells/steward/records/s4_expression_record.md`.

### Deployment route & prerequisites
- **Route:** Owner root route on aiserver.
- **Prerequisites:**
  - `cells/CONTRACT_state_file.md` reviewed by both cells and **frozen** by the owner.
  - Owner settles Open Decision 2 (restart cooldown window).
  - Watcher milestones live: **W1–W4** (status, ntfy, update drift, baseline refresh), **W6 + 1
    full week of idle drop counters**, and **W7** (actively writing `steward_state.json`).
  - Owner's go for S4.

### Checks (`ST-C10`, `ST-C11`, `ST-C12`, `ST-C13`)
1. **Offline tests (`ST-C10`, `ST-C12`, `ST-C13`):** Run `python3 -m unittest
   cells/steward/tests/test_steward.py` proving every invalid state-file condition (missing,
   symlink, wrong uid, `0660`, `0644`, `>4096 B`, bad JSON, unknown key, invalid word, future
   `>+60 s`, stale `>2700 s`) makes 0 SSH calls; proving oversized/hostile SSH stdout (`300 B` +
   ANSI/newlines) is rejected with 0 raw bytes logged; proving SSH exit `255` during `run-update`
   sets `/var/lib/gs-steward/unreviewed`.
2. **Live quiet-window check (`ST-C11`):** Briefly pause W7 writer; as `gs-watch`, write fresh
   `steward_state.json` with `front_door_action: "close"` + `sillytavern: "restart"`. Verify
   `PathChanged=` fires immediately, `stfront.service` stops on AMDServer, `sillytavern` is NOT
   restarted, all other stack units stay active, `gs-steward-update` refuses, and the next 5-min
   tick makes 0 redundant SSH calls. Restore `stfront` via Titan window.
3. **Live quiet-window check (`ST-C12`):** Stop one benign listed unit (`llm-embed`); write fresh
   `steward_state.json` (`pull_id: N`) requesting `restart`: verify unit restarts once and
   `restarts.json` + `acted.json` update. Stop it again and write `pull_id: N+1` requesting
   `restart`: verify `restart_limit_reached` (0 SSH calls) and unit stays stopped. Restore unit,
   clear test `restarts.json`/`acted.json`, re-enable W7.
4. **Arming:** Verify `gs-steward-act.{path,timer}` and `gs-steward-update.timer` are `enabled` and
   `active`, and Watcher's next pull is green.

### Rollback / Disarm
- **Immediate disarm:** `sudo bash /root/run/gs_steward_s4.sh disarm` (`systemctl disable --now
  gs-steward-act.{path,timer} gs-steward-update.timer`, keeping keys and logs intact).
- **Full rollback:** `sudo bash /root/run/gs_steward_s4.sh rollback` (disarms, removes `act` units
  and `{restarts,acted}.json`, restores S3 `steward.py`).

---

## Contract coordination checklist (for reviewing Watcher's `cells/CONTRACT_state_file.md`)

Verify all 8 points before the owner freezes the contract:
1. Neutral `setgid` path `/var/lib/gstories/cell-state/steward_state.json` (`gs-watch:gs-steward
   2750` dir, `0640` file); not under `0700` `/var/lib/gs-watch/`.
2. Required Interface 1 fields: `schema_version`, monotonic `pull_id`, epoch/UTC timestamp,
   `alerts` (`"clear"` | `"open"`), `front_door_action` (`"none"` | `"close"`), `stfront_active`
   (`bool`), and per-unit `{"desired": "none"|"stop"|"restart", "observed_active": bool}`.
3. Identical `[a-z0-9-]` unit slug dictionary (`stfront`, `sillytavern`, `spm-proxy`, `spm-engine`,
   `llm-chat-hauhau`, `llm-embed`), with `stfront` excluded from `units[*].desired == "stop"`.
4. Explicit rule that a schema-invalid `status.json` (Seed 2d host-level trigger) still writes a
   *fresh* `steward_state.json` with `alerts: "open", front_door_action: "close"` so steward closes
   the front door instead of failing closed on a stale file.
5. Exact `/var/lib/gs-update/last-result.json` schema and `changed_count` definition (distinct
   `NAME.ARCH` packages changed), with no overwrite on `refused_locked`/`refused_unreviewed`/`download`.
6. Option A package-list read path (`gsmon-dump` owner-only `detail`) with byte/regex cap on
   `/var/lib/gs-update/unreviewed`.
7. Interface 3 owner baseline refresh clears BOTH `unreviewed` files idempotently (`rm -f`) only
   *after* new H2 bucket-U baselines are written.
8. Watcher W4 bucket-P coverage for `25-gsstew.conf` and all `gsstew` files, and W6 routing
   `gsstew` to `drop_other`.

