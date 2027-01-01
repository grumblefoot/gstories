# Watcher Increment W1.1 Notes

Implements `nobility/watcher/SPEC.md` v0.9 (W-R1, W-R2, W-R4–W-R7) and addresses all findings
(`B1`–`B2`, `S1`–`S6`, `N1`–`N10`) from `docs/audits/watcher_w1_code_review_claude.md`. **No
AMDServer changes have been made.** Deployed by the royal chat in a Titan window only after D6
code review LGTM and the owner's separate deploy go.

## 1. Files installed on AMDServer by `w1_build.sh apply`

| Repo source | AMDServer destination | Owner:Group | Mode | SELinux / Notes |
|---|---|---|---|---|
| `nobility/watcher/w1/gsmon-dump` | `/usr/local/bin/gsmon-dump` | `root:root` | `0755` | `bin_t`; `gsmon` login shell & `ForceCommand` (`python3 -IB`, stdlib only, fd 2 → `/dev/null`) |
| `nobility/watcher/w1/gsmon-status` | `/usr/local/sbin/gsmon-status` | `root:root` | `0755` | `bin_t`; 5-minute numbers-only status writer (`python3 -IB`, stdlib only, absolute paths, isolated collectors) |
| `nobility/watcher/w1/gsmon-status.service` | `/etc/systemd/system/gsmon-status.service` | `root:root` | `0644` | `Type=oneshot`, `After=egress-rules.service`, `TimeoutStartSec=120s`, `MemoryMax=256M`, `OOMPolicy=continue`, `TasksMax=32`, `ProtectSystem=strict`, `ReadWritePaths=/var/lib/gsmon`, `NoNewPrivileges=yes` |
| `nobility/watcher/w1/gsmon-status.timer` | `/etc/systemd/system/gsmon-status.timer` | `root:root` | `0644` | Runs `gsmon-status.service` every 5 min (`OnBootSec=1min`) |
| `nobility/watcher/w1/50-gs-caps.conf` | `/etc/systemd/journald.conf.d/50-gs-caps.conf` | `root:root` | `0644` | Bucket P: `SystemMaxUse=2G`, `SystemKeepFree=10G` |
| `nobility/watcher/w1/gs-app-logs.logrotate` | `/etc/logrotate.d/gs-app-logs` | `root:root` | `0644` | Bucket P: `su spm spm`, size-only (`size 50M`) runaway safety net on `/var/lib/spm/logs/*.log` |
| *(generated from `AISERVER_IP`)* | `/etc/ssh/sshd_config.d/20-gsmon.conf` | `root:root` | `0600` | Global `AllowUsers gsmon@<AISERVER_IP>` + `Match User gsmon` + `Match all` |
| *(empty file; key added at W2)* | `/etc/ssh/authorized_keys/gsmon` | `root:gsmon` | `0640` | Inside `/etc/ssh/authorized_keys` (`root:root 0755`) |
| *(directories)* | `/var/lib/gsmon/`, `/var/lib/gsmon/detail/` | `root:gsmon` | `0750` | Holds atomic `status.json` (`0640`) and `detail/p_egress_live.txt` (`0640`) |

Account change on AMDServer: `usermod --shell /usr/local/bin/gsmon-dump -p '*' gsmon` (previous
shell backed up to `/root/w1-backup/gsmon.shell`).

## 2. Checks (`w1_build.sh check` + royal chat verification)

1. `sudo AISERVER_IP=<aiserver_lan_ip> bash <staged-w1-dir>/w1_build.sh apply`
   - Copies `w1_build.sh` to `/root/w1_build.sh` and records `.absent` markers in `/root/w1-backup/`
     so a second `apply` stays rollback-safe.
   - Arms `trap do_rollback ERR INT TERM HUP` until the 10-minute `w1-deadman.timer` is armed.
   - Runs `sshd -t` before reloading `sshd`.
2. `sudo AISERVER_IP=<aiserver_lan_ip> bash /root/w1_build.sh check`
   - Normalizes OpenSSH 10.6p1 CamelCase `sshd -T` keywords (`awk '{ $1 = tolower($1); print }'`)
     and proves `amdserveradmin` stays in `AllowUsers` (without inheriting `ForceCommand`),
     exactly one `gsmon` `AllowUsers` entry exists matching `gsmon@<ip>` (no bare `gsmon` or
     `gsmon@*`), and all 9 `Match User gsmon` restrictions apply.
   - Proves `gsmon` has shell `/usr/local/bin/gsmon-dump`, password `*`, no supplemental groups,
     no `sudo`, and H1's egress table drops `gsmon`.
   - Proves modes of `20-gsmon.conf` (`0600`), `/etc/ssh/authorized_keys` (`0755`),
     `authorized_keys/gsmon` (`0640`, empty pre-W2 or all lines `restrict,from=...` post-W2),
     SELinux `bin_t` labels, `status.json` (`0640`, `<= 16384` B), and `detail/p_egress_live.txt`.
   - Proves `gsmon-dump` serves valid v1 `status` with fresh `generated_at` (`<= 600s`) and
     `egress_rules_active == true` (printing `spm-postgres` and `time_sync`), and returns 0 bytes
     + non-zero exit for `id`.
   - Proves effective journald caps, `logrotate -d`, `gsmon-status.timer` active, and 0 recent
     AVCs (`ausearch --input-logs`).
   - **Expected `[PASS]` count:** **32** on AMDServer (`12` `sshd -T` + `5` `gsmon` account/egress
     + `8` file modes/SELinux labels + `3` `gsmon-dump` & `spm`-linger gate + `4`
     journald/logrotate/timer/`ausearch`). Two lines are conditional: `check_spm_linger_gate` (+1
     `[PASS]` only when `spm` exists and `/var/lib/systemd/linger/spm` is present; `[SKIP]`
     otherwise) and `ausearch` (+1 `[PASS]` only when `ausearch` is installed). That explains 31 in
     minimal guests lacking one of the two and 32 on AMDServer.
   - *(Note: live "gsmon refused from any other address" SSH test runs at W2 once `gs-watch`'s key
     is installed in `/etc/ssh/authorized_keys/gsmon`.)*
3. **Royal chat post-deploy checks (before `cancel`):**
   - Open a **new** Titan SSH session (`ssh -S none amdserver true`).
   - Run `sudo systemctl start logrotate.service` once and check `ausearch --input-logs -m avc -ts recent`
     for 0 AVCs (`var_lib_t`, S3).
   - Run `pg_isready` once by hand against `spm-postgres` (e.g. `sudo -u spm podman exec spm-postgres pg_isready -U spm_user -d spm`) to confirm Postgres is actually healthy, since the cgroup2 `populated 1` check reports process presence rather than DB readiness (W1.4.1).
4. `sudo AISERVER_IP=<aiserver_lan_ip> bash /root/w1_build.sh cancel` — runs `check` first,
   verifies `w1-deadman.timer` is still active and `w1-deadman.service` has not fired, and cancels
   the timer only if all checks pass.
5. Record deployment in `amdserver/AGENT.md` (live + repo mirror) and write expression record.

## 2.5 W2 Validator Note (N6)

`gsmon-status` **always** emits the three Gatehouse keys (`gatehouse-home`, `gatehouse-front`,
`gatehouse-watcher`) inside `units` (with `active: "not-found"` until Gatehouse is installed).
`SPEC.md` W-R5 matches this behavior; the W2 strict `status.json` validator MUST include all three
keys in the expected `units` key set unconditionally, while `required_units` in
`/etc/gs-watch/config.json` controls which units alert before Gatehouse lands.

## 3. Rollback

`sudo bash /root/w1_build.sh rollback` (also triggered automatically by `ERR` during `apply` or by
`w1-deadman.timer` after 10 minutes if not cancelled):
- disables `gsmon-status.timer` and stops `gsmon-status.service` separately;
- restores every replaced file from `/root/w1-backup/` or removes every newly added file (using
  `.absent` markers);
- restores `gsmon`'s original login shell from `/root/w1-backup/gsmon.shell`;
- validates `sshd -t` and reloads `sshd`, `systemd-journald`, and `systemd`.
- *Leftover runtime files:* `/var/lib/gsmon/status.json`, `/var/lib/gsmon/detail/`, and
  `/var/lib/gsmon/.egress-last-bad` remain in `/var/lib/gsmon/` on rollback (harmless; delete
  manually if desired).

## 4. Discovery to record in `SPEC.md` §9 after W1.1 deploy

- `rpm -q openssh-server` on AMDServer (B1).
- Actual `status.json` byte size (verify ample headroom under `16384` bytes).
- Exact `hwmon` sensor labels and readings on both RX 6800 XTs (`0c`, `0f`) and `k10temp` (`Tdie`
  vs `Tctl`), confirming `sensors_ok: true` on all three.
- Exact `llm-chat@*.service` discovery (`systemctl show -p Id -p ActiveState`) and `spm-postgres`
  cgroup2 `app.slice/spm-postgres.service/cgroup.events` (`populated 1` → `active`/`running`,
  `restarts: 0`, availability-only; no user D-Bus or SELinux change).
- Exact JSON representation of `cgroupsv2` set elements (`tailscaled_cg`) in
  `nft -j list table inet egress` (N10), plus `p_egress_live.txt` line count and size.
- Fresh-boot kernel error counts under the anchored NS1/NS2/NS3 regexes (confirm 0 false positives
  on clean boot, including `pcieport ...: AER: enabled with IRQ ...`).
- Confirm exact `amdgpu` `ring ... timeout` and `GPU reset` message strings against the installed
  patched `amdgpu` kernel module (R1 note 12).
- Whether `logrotate.service` produces 0 AVCs on `/var/lib/spm/logs/` and whether `/var/lib/st/`
  writes any file logs outside journald.
